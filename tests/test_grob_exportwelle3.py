"""GROB Welle 3 (handel\\addon_export.py): neue freiwillige Abschnitte fuer die Reiter, die bisher "kommt" zeigten.

  lagerhueter  Lager > Liegt lange (lagerhueter.liste)            -> GrobLager.lua
  kapital      Lager > Gebundenes Kapital (positionen.liste)      -> GrobLager.lua
  farmRadar, deineStunde  Aktivitaeten > Farm-Radar (beschaffung) -> GrobAktivitaeten.lua
  pot          freiwilliges Feld je Zeile von auftraege (Zahlen der Engine) -> GrobHandeln.lua

Geprueft: Felder und Kuerzel, Obergrenzen, Budgets, Schema und addon_ab unveraendert, Einbau in baue(), und dass die Lua-Seite nur
Feldnamen liest, die der Export schreibt.
"""

import re
import unittest
from unittest import mock

from handel import addon_export as ae
from tests.test_grob_fenster import funktionen, ohne_kommentare, text

T = 1764600000
MARKT = object()


def lh_zeile(i, urteil="liegt", **mehr):
    z = dict(item="i:%d" % (100 + i), name="Item %d" % i, qualitaet=1, menge=5, seit_tagen=3.7, seit_beginn=False, urteil=urteil,
             regel="nie_eingestellt", wert=1000 * (100 - i), gebuehren_verloren=50, eingestellt=2, verkauft=1, abgelaufen=1,
             abgelaufen_seit_verkauf=1, tage_seit_verkauf=4, einstand=None, empfehlung=dict(aktion="ah", text="x"))
    z.update(mehr)
    return z


def kap_zeile(i, **mehr):
    z = dict(item="i:%d" % (200 + i), name="Ware %d" % i, qualitaet=2, menge=4, im_lager=3, in_auktion=1, einstand=40000 - i, wert=30000,
             preis=8000, deckung=45000, deckung_quote=0.666, aktion="unter_einstand", tage=12.9)
    z.update(mehr)
    return z


def lua_teil(datei, name):
    return dict(funktionen(ohne_kommentare(text(datei))))[name]


class Lagerhueter(unittest.TestCase):
    def baue(self, zeilen):
        with mock.patch("handel.auswertung.lagerhueter.liste", return_value=zeilen):
            return ae.lagerhueterliste(None, None, T, (MARKT, []))

    def test_felder_und_summen(self):
        d = self.baue([lh_zeile(1, "Lagerhüter", seit_beginn=True, regel="nie_eingestellt_lange"), lh_zeile(2, "läuft", tage_seit_verkauf=None, einstand=777),
                       lh_zeile(3, seit_tagen=None), dict(lh_zeile(4), item="i:1::2:3")])
        self.assertEqual(d["zahl"], dict(lagerhueter=1, liegt=2, laeuft=1))
        self.assertEqual(d["anzahl"], 4)
        self.assertEqual(d["wert"], 99000 + 98000 + 97000 + 96000)
        self.assertEqual(d["gebuehren"], 200)
        self.assertEqual([x["id"] for x in d["items"]], [101, 102, 103])          # Variante ohne Nummer: nur in den Summen
        a, b, c = d["items"]
        self.assertEqual((a["urteil"], a["regel"], a["tage"], a["seitBeginn"], a["empfehlung"]), ("lagerhueter", "nie_eingestellt_lange", 3, True, "ah"))
        self.assertEqual((b["urteil"], b["einstand"]), ("laeuft", 777))
        self.assertNotIn("tageVerkauf", b)
        self.assertNotIn("tage", c)
        self.assertNotIn("seitBeginn", b)
        for k in ("id", "name", "q", "menge", "urteil", "regel", "wert", "gebuehren", "eingestellt", "verkauft", "abgelaufen", "seitVerkauf", "empfehlung"):
            self.assertIn(k, a, k)

    def test_obergrenze_und_leer(self):
        d = self.baue([lh_zeile(i) for i in range(ae.MAX_LAGERHUETER + 15)])
        self.assertEqual(len(d["items"]), ae.MAX_LAGERHUETER)
        self.assertEqual(d["anzahl"], ae.MAX_LAGERHUETER + 15)
        self.assertIsNone(self.baue([]))
        with mock.patch("handel.auswertung.lagerhueter.liste", side_effect=RuntimeError("kaputt")):
            self.assertIsNone(ae.lagerhueterliste(None, None, T, (MARKT, [])))


class Kapital(unittest.TestCase):
    def baue(self, zeilen, posten=()):
        with mock.patch("handel.auswertung.positionen.liste", return_value=zeilen):
            return ae.kapitalliste(None, None, T, (MARKT, list(posten)))

    def test_felder_summen_und_je_charakter(self):
        posten = [dict(item="i:201", orte={("Tom Eiche-Realm", "tasche"): 3, ("Lager Dienst-Realm", "bank"): 1}),
                  dict(item="i:202", orte={("Lager Dienst-Realm", "post"): 2})]
        d = self.baue([kap_zeile(1, einstand=40000, wert=20000), kap_zeile(2, einstand=10000, wert=None, preis=None, deckung=None, deckung_quote=None, aktion="pruefen")], posten)
        self.assertEqual((d["anzahl"], d["einstand"], d["wert"]), (2, 50000, 20000))
        a, b = d["items"]
        self.assertEqual((a["id"], a["lager"], a["ah"], a["quote"], a["tage"], a["urteil"], a["preis"], a["deckung"]), (201, 3, 1, 67, 12, "unter_einstand", 8000, 45000))
        self.assertNotIn("wert", b)
        self.assertNotIn("quote", b)
        je = {c["n"]: c for c in d["jeCharakter"]}
        self.assertEqual(je["Tom Eiche"], dict(n="Tom Eiche", einstand=30000, wert=15000))          # 3 von 4 Stueck
        self.assertEqual(je["Lager Dienst"], dict(n="Lager Dienst", einstand=15000, wert=5000))    # i:202: 2 von 4 Stueck (Rest im AH zaehlt keinem)
        self.assertEqual(d["jeCharakter"][0]["n"], "Tom Eiche")                                      # groesster Einstand zuerst

    def test_obergrenze_und_leer(self):
        d = self.baue([kap_zeile(i) for i in range(ae.MAX_KAPITAL + 5)])
        self.assertEqual(len(d["items"]), ae.MAX_KAPITAL)
        self.assertEqual(d["anzahl"], ae.MAX_KAPITAL + 5)
        self.assertIsNone(self.baue([]))


class FarmRadar(unittest.TestCase):
    RADAR = [dict(art="bergbau", zone="Winterspring", runden=3, runden_alle=4, stunden=0.84, gold_je_stunde_damals=190198, gold_je_stunde_heute=210270,
                  absetzbar_je_stunde=210270, eigenbedarf_je_stunde=0, muenzen_je_stunde=0, gedeckelt=[], urteil="am meisten", grund="Kurz."),
             dict(art="dungeon", zone="Blackrock Spire", runden=1, runden_alle=1, stunden=1.3, gold_je_stunde_damals=None, gold_je_stunde_heute=None,
                  absetzbar_je_stunde=0, eigenbedarf_je_stunde=5119, muenzen_je_stunde=30039,
                  gedeckelt=[dict(name="A"), dict(name="B"), dict(name="C"), dict(name="D")], urteil="zu wenig Runden", grund="Der erste Teilsatz ist laenger als fuenfzig Zeichen geschrieben; " + "x" * 300)]
    STUNDE = dict(wert=168087, quelle="...", runden=12, stunden=9.71, je_art=dict(angeln=dict(wert=None, runden=1), bergbau=dict(wert=149258, runden=6)))

    def baue(self, runden=("r",)):
        with mock.patch("handel.auswertung.beschaffung.farmradar", return_value=self.RADAR) as fr, \
                mock.patch("handel.auswertung.beschaffung.gold_je_stunde", return_value=self.STUNDE):
            aus = ae.farmradarliste(None, None, T, MARKT, list(runden))
            return aus, fr

    def test_felder(self):
        (radar, stunde), fr = self.baue()
        self.assertIs(fr.call_args[0][4], MARKT)                                                      # derselbe Markt wie baue()
        a, b = radar
        self.assertEqual((a["art"], a["zone"], a["runden"], a["alle"], a["stunden"], a["heute"], a["damals"], a["urteil"]),
                         ("bergbau", "Winterspring", 3, 4, 0.8, 210270, 190198, "am_meisten"))
        self.assertNotIn("heute", b)
        self.assertEqual((b["urteil"], b["eigen"], b["muenzen"], b["gedeckelt"]), ("zu_wenig", 5119, 30039, ["A", "B", "C"]))
        self.assertEqual(b["grund"], "Der erste Teilsatz ist laenger als fuenfzig Zeichen geschrieben.")                                                    # satzweise gekuerzt
        self.assertEqual(stunde, dict(runden=12, stunden=9.7, min=3, wert=168087, jeArt=dict(angeln=dict(runden=1), bergbau=dict(runden=6, wert=149258))))
        self.assertEqual(set(ae.FARMRADAR_URTEIL.values()), {"am_meisten", "weniger", "kein_vergleich", "zu_wenig"})

    def test_ohne_runden_kein_abschnitt(self):
        (radar, stunde), _ = self.baue(runden=())
        self.assertEqual((radar, stunde), (None, None))

    def test_satzweise(self):
        self.assertEqual(ae._satzweise("kurz", 10), "kurz")
        self.assertEqual(ae._satzweise("Eins zwei. Drei vier fuenf sechs", 20), "Eins zwei.")
        self.assertEqual(ae._satzweise("Ab. " + "y" * 40, 20), "Ab. " + "y" * 16)                # Satzende zu weit vorn: hart gekuerzt
        self.assertEqual(len(ae._satzweise("x" * 50, 20)), 20)


class Potenzial(unittest.TestCase):
    def test_pot_aus_den_zahlen_der_engine(self):
        roh = dict(erzeugt=T, empfehlungen=[dict(kennung="a", aktion="einstellen", item="i:1", item_id=1, name="A", menge=2),
                                            dict(kennung="b", aktion="herstellen", item="i:2", item_id=2, name="B", menge=1),
                                            dict(kennung="c", aktion="kaufen", item="i:3", item_id=3, name="C", menge=1)])
        zahlen = dict(a=dict(potenzial=12345, erloes=99), b=dict(potenzial=None, erloes=777), c=dict(markt=5))
        with mock.patch("handel.auswertung.empfehlungen.liste_mit_zahlen", return_value=(roh, zahlen)), \
                mock.patch.object(ae, "_orte", return_value={}):
            aus, erzeugt = ae.auftragsliste(None, None, T)
        je = {a["id"]: a for a in aus}
        self.assertEqual(je["a"]["pot"], 12345)
        self.assertNotIn("pot", je["b"])                                       # nur potenzial, erloes wird nicht gemischt
        self.assertNotIn("pot", je["c"])
        self.assertEqual(erzeugt, T)

    def test_echte_engine_mit_zahlen_ersetzte_ohne(self):
        from handel.auswertung import empfehlungen as em
        with mock.patch.object(em, "liste_mit_zahlen", return_value=("d", {"k": {}})) as mz:
            self.assertEqual(ae._engine_liste(em, None, None, T), ("d", {"k": {}}))
            mz.assert_called_once()
        with mock.patch.object(em, "liste", return_value="nur liste"):
            self.assertEqual(ae._engine_liste(em, None, None, T), ("nur liste", {}))


class Paket(unittest.TestCase):
    NEU = ("lagerhueter", "kapital", "farmRadar", "deineStunde")

    def test_budgets_und_vertrag(self):
        for n in self.NEU:
            self.assertIn(n, ae.ABSCHNITT_BUDGET)
        self.assertLessEqual(sum(ae.ABSCHNITT_BUDGET.values()), ae.BUDGET_WEICH)
        self.assertEqual((ae.SCHEMA, ae.ADDON_AB), (2, "0.26.0"))                                    # freiwillige Abschnitte: Vertrag bleibt
        kuerzbar = {n for g in ae.KUERZEN_REIHENFOLGE for n in g}
        self.assertFalse(kuerzbar & set(self.NEU))
        self.assertFalse(set(ae.PACKBAR) & set(self.NEU))

    def test_einbau_in_baue(self):
        with open(ae.__file__, encoding="utf8") as f:
            quelle = f.read()
        baue = quelle[quelle.index("def baue("):quelle.index("def listen_bestand(")]
        for n in ("lagerhueter=huter", "kapital=kapital", "farmRadar=radar, deineStunde=stunde"):
            self.assertIn("aus.update(%s)" % n, baue)
        self.assertIn("rundenliste(con, konfig, jetzt, alle_runden)", baue)                         # Runden einmal fuer beide

    def test_groesse_eines_vollen_abschnitts(self):
        with mock.patch("handel.auswertung.lagerhueter.liste", return_value=[lh_zeile(i, name="Ein ziemlich langer Itemname %d" % i) for i in range(200)]):
            lh = ae.lagerhueterliste(None, None, T, (MARKT, []))
        with mock.patch("handel.auswertung.positionen.liste", return_value=[kap_zeile(i) for i in range(200)]):
            kap = ae.kapitalliste(None, None, T, (MARKT, []))
        radar = [dict(FarmRadar.RADAR[1], zone="Zone %d" % i) for i in range(50)]
        with mock.patch("handel.auswertung.beschaffung.farmradar", return_value=radar), \
                mock.patch("handel.auswertung.beschaffung.gold_je_stunde", return_value=FarmRadar.STUNDE):
            fr, st = ae.farmradarliste(None, None, T, MARKT, ["r"])
        g = ae.groessen(dict(lagerhueter=lh, kapital=kap, farmRadar=fr, deineStunde=st))["abschnitte"]
        for n in self.NEU:
            self.assertLessEqual(g[n]["bytes"], g[n]["budget"], n)


def export_felder(funktion):
    """Schluessel, die eine Exportfunktion schreibt: Namen in dict(...)-Aufrufen und e["..."]-Zuweisungen."""
    with open(ae.__file__, encoding="utf8") as f:
        quelle = f.read()
    teil = quelle[quelle.index("def %s(" % funktion):]
    teil = teil[:teil.index("\ndef ", 1)]
    return set(re.findall(r"\b(\w+)=", teil)) | set(re.findall(r'\w\["(\w+)"\] = ', teil))


class LuaLiestExport(unittest.TestCase):
    def test_lager_liegt_lange(self):
        felder = export_felder("lagerhueterliste")
        for name in ("ZeichneLange", "LangeTipp"):
            gelesen = set(re.findall(r"\b(?:x|d|zahl)\.(\w+)", lua_teil("GrobLager.lua", name)))
            self.assertEqual(gelesen - felder, set(), name)
        regel = re.search(r"(?ms)^local REGEL = \{(.*?)\}", text("GrobLager.lua")).group(1)
        from handel.auswertung import lagerhueter
        self.assertEqual(set(re.findall(r"(\w+) = ", regel)), set(lagerhueter.REGELN))
        for feld in re.findall(r'= "(\w+)"', regel):
            self.assertIn(feld, felder)

    def test_lager_kapital(self):
        felder = export_felder("kapitalliste")
        for name in ("ZeichneKapital", "KapitalTipp"):
            gelesen = set(re.findall(r"\b(?:x|d|c)\.(\w+)", lua_teil("GrobLager.lua", name)))
            self.assertEqual(gelesen - felder, set(), name)
        roh = text("GrobLager.lua")
        for u in ("mit_gewinn", "deckt", "unter_einstand", "raus", "behalten", "pruefen"):
            self.assertIn("  u_%s = " % u, roh)
            self.assertIn("  k_%s = " % u, roh)
        for u in ae.LAGERHUETER_URTEIL.values():
            self.assertIn("  u_%s = " % u, roh)

    def test_aktivitaeten_farm_radar(self):
        felder = export_felder("farmradarliste")
        for name in ("ZeichneRadar", "RadarTipp", "StundeText", "StundeKacheln"):
            gelesen = set(re.findall(r"\b(?:x|st|d|erster)\.(\w+)", lua_teil("GrobAktivitaeten.lua", name)))
            self.assertEqual(gelesen - felder, set(), name)
        roh = text("GrobAktivitaeten.lua")
        for u in ae.FARMRADAR_URTEIL.values():
            self.assertIn("  u_%s = " % u, roh)
        self.assertIn('GB.Daten("farmRadar")', roh)
        self.assertIn('GB.Daten("deineStunde")', roh)


if __name__ == "__main__":
    unittest.main()
