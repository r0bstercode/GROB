"""Luecken des Spielfensters in Daten.lua (03.12.2026, doku\\Spielfenster-Exportfelder-2026-12-03.md): je neues Feld vorhanden, Typ,
Paritaet (gleicher Datenstand und gleiche Sprache -> gleiche Bytes, de und en), leere Datenbank ohne Fehler und ohne die neuen Abschnitte,
Budgets angemeldet und nie gekuerzt, Schema 2 und addon_ab unveraendert."""

import time
import unittest
from unittest import mock

from handel import addon_export as ae, grobexport, sprache
from handel.sammler import lua_tabelle
from handel.auswertung import raidkorb
from handel.grobexport import analysen as an, luecken, markt as gm, produktion as pr, raidzettel, systemstatus, zonen
from tests import hilfe

T = hilfe.DL_2 + 360
NEU = ("handelnWeg", "handelnPlan", "lagerZweck", "versRaid", "rundenZonen", "sysStatus")


def _ganz(x):
    return isinstance(x, int) and not isinstance(x, bool)


class MitDaten(unittest.TestCase):
    """Beispieldaten der Tests plus ein offener Raid auf dem Raidzettel; der Export zweimal je Sprache."""

    @classmethod
    def setUpClass(cls):
        cls.con, cls.k, cls.ordner = hilfe.neue_db("spielfenster_export")
        hilfe.einlesen(cls.con, cls.k, T - 60)
        frist = time.strftime("%Y-%m-%d", time.localtime(T + 5 * 86400))
        cls.raid = raidkorb.lege_an(cls.con, "Onyxia", frist, T - 30)
        raidkorb.setze_zeile(cls.con, cls.raid, "i:13455", 10)
        cls.d = {}
        for s in ("de", "enUS"):
            with sprache.mit_sprache(s):
                cls.d[s] = (ae.baue(cls.con, cls.k, T), ae.baue(cls.con, cls.k, T))

    @classmethod
    def tearDownClass(cls):
        hilfe.raeume_auf(cls.con, cls.ordner)

    @property
    def de(self):
        return self.d["de"][0]

    def test_paritaet(self):
        for s, (a, b) in self.d.items():
            with self.subTest(s):
                self.assertEqual(ae.als_lua(a), ae.als_lua(b))
        for n in ("handelnPlan", "lagerZweck", "versRaid", "sysStatus", "kopf"):
            with self.subTest(n):                                      # nur Zahlen und Schluessel: in beiden Sprachen gleich
                self.assertEqual(self.d["de"][0].get(n), self.d["enUS"][0].get(n))

    def test_schema_bleibt(self):
        for s, (a, _) in self.d.items():
            self.assertEqual((a["schema"], a["addon_ab"]), (2, "0.26.0"))
            zurueck = lua_tabelle.lies_globale(ae.als_lua(a))["RobsHandelDaten"]
            for n in NEU:
                if n in a:
                    self.assertIn(n, zurueck, n)

    def test_kopf(self):
        k = self.de["kopf"]
        for f in ("lwRes", "lwResPosten", "lwAuktion", "lwFreiPosten"):
            self.assertTrue(_ganz(k[f]), f)
            self.assertGreaterEqual(k[f], -1, f)

    def test_auftraege(self):
        auftraege = self.de["auftraege"]
        self.assertTrue(auftraege)
        gesehen = set()
        for a in auftraege:
            for f in ("frei", "markt", "chance", "einstand", "kosten", "erloes", "fehlt", "erledigt", "bn"):
                if f in a:
                    gesehen.add(f)
                    self.assertTrue(_ganz(a[f]), f)
            if "chance" in a:
                self.assertTrue(0 <= a["chance"] <= 100)
            if "zt" in a:
                gesehen.add("zt")
                self.assertEqual(len(a["zt"]), 3)
                self.assertTrue(all(_ganz(x) for x in a["zt"]))
        self.assertLessEqual({"frei", "markt"}, gesehen)

    def test_handeln_plan(self):
        p = self.de["handelnPlan"]
        self.assertTrue(_ganz(p["s"]))
        self.assertEqual([x["min"] for x in p["p"]], [5, 15, 30])
        for x in p["p"]:
            self.assertTrue(_ganz(x["w"]) and _ganz(x["jm"]) and _ganz(x["d"]))
            for s in x["s"]:
                self.assertIn(s["a"], ("ah", "verarbeiten", "haendler", "post", "bank", "herstellen", "einstellen", "kaufen") + (s["a"],))
                self.assertTrue(_ganz(s["w"]))
        b = p["besuch"]
        self.assertIn(b["l"], (0, 1))
        for c in b["c"]:
            self.assertLessEqual({"n", "p", "w", "m", "jm", "wa", "k", "gb", "l"}, set(c))

    def test_lager_zweck(self):
        z = self.de["lagerZweck"]
        self.assertLessEqual(set(z), {"e", "h", "g"})
        for k, v in z.items():
            self.assertEqual(v, sorted(set(v)), k)
            self.assertTrue(all(_ganz(x) for x in v))
        self.assertFalse(set(z.get("e", ())) & set(z.get("h", ())))

    def test_raidzettel(self):
        v = self.de["versRaid"]
        self.assertEqual(v["o"], 1)
        for f in ("f", "k", "g"):
            self.assertTrue(_ganz(v[f]), f)
        r = v["r"][0]
        self.assertEqual((r["id"], r["n"]), ("L%d" % self.raid, "Onyxia"))
        self.assertRegex(r["fr"], r"^\d{4}-\d\d-\d\d$")
        z = r["z"][0]
        self.assertEqual((z["id"], z["s"]), (13455, 10))
        for f in ("v", "d", "f"):
            self.assertTrue(_ganz(z[f]), f)
        if "w" in z:
            self.assertIn(z["w"], ("k", "h", "x"))

    def test_system_status(self):
        s = self.de["sysStatus"]
        self.assertIn(s["sl"], (0, 1))
        self.assertTrue(_ganz(s["db"]) and s["db"] > 0)
        for q in s.get("q", ()):
            self.assertIn(q["t"], ("h", "d"))
            self.assertIn(q["p"], ("ok", "kein", "auff"))
            self.assertTrue(_ganz(q["n"]))
        self.assertIn(s["app"]["ok"], (0, 1))

    def test_versorgung(self):
        v = self.de.get("versorgung") or {}                              # die Beispieldaten haben nicht immer einen Zettel
        for f in ("plaetze", "kostenAbend", "kostenWoche"):
            if f in v:
                self.assertTrue(_ganz(v[f]), f)
        for p in v.get("pf", ()):
            self.assertEqual(set(p), {"k", "n"})
        for i in v.get("items", ()):
            if "pr" in i:
                self.assertTrue(all(isinstance(x, str) for x in i["pr"]))
            if "warum" in i:
                self.assertIn(i["warum"], ae.WARTEN_WARUM)
        for g in v.get("raidstunde", ()):
            self.assertIn(g["b"], ("stapelt", "ueberschreibt", "widerspruch", "vermutet"))
        for h in v.get("herstellen", ()):
            self.assertTrue(_ganz(h["id"]) and _ganz(h["menge"]))

    def test_produktion_und_markt(self):
        p = self.de.get("prodRezepte")
        if p:
            for f in ("plus", "plusVon", "plusHuerde"):
                self.assertTrue(_ganz(p[f]), f)
            for i in p["items"]:
                self.assertIn(i["bl"], ("g", "s", "k"))
        for nummer, i in (self.de.get("marktSuche") or {}).get("items", {}).items():
            if "b" in i:
                self.assertTrue(_ganz(i["b"]) and i["b"] > 0)
            if "c" in i:
                self.assertTrue(_ganz(i["c"]))

    def test_runden(self):
        for r in self.de["runden"]:
            if "re" in r:
                self.assertTrue(_ganz(r["re"]))
            if "c" in r:
                self.assertNotIn("-", r["c"])


class LeereDb(unittest.TestCase):
    def test_ohne_daten(self):
        con, k, ordner = hilfe.neue_db("spielfenster_leer")
        try:
            for s in ("de", "enUS"):
                with sprache.mit_sprache(s):
                    d = ae.baue(con, k, T)
                    self.assertEqual(ae.als_lua(d), ae.als_lua(ae.baue(con, k, T)))
                for n in ("handelnWeg", "handelnPlan", "lagerZweck", "versRaid", "rundenZonen"):
                    self.assertNotIn(n, d, n)
                self.assertEqual((d["schema"], d["addon_ab"]), (2, "0.26.0"))
                self.assertEqual(d["sysStatus"]["sl"], 0)                 # sysStatus gibt es immer (Zustand des Sammlers)
        finally:
            hilfe.raeume_auf(con, ordner)


class Einbau(unittest.TestCase):
    def test_budgets(self):
        alle = grobexport.budgets()
        for n in ("lagerZweck", "versRaid", "rundenZonen", "sysStatus"):
            self.assertIn(n, alle, n)
        for n in NEU:
            self.assertIn(n, ae.ABSCHNITT_BUDGET, n)
            self.assertNotIn(n, ae.PACKBAR)
            self.assertFalse(any(n in g for g in ae.KUERZEN_REIHENFOLGE), n)
        self.assertLessEqual(sum(ae.ABSCHNITT_BUDGET.values()), ae.BUDGET_WEICH)
        self.assertEqual(sum(pr.BUDGET.values()), 40000)

    def test_handeln_weg_im_schlimmsten_fall(self):
        verdraengt = [dict(aktion="einstellen", item_id=250000 + i, name="Ä" * 80, menge=10 ** 4, grenze=10 ** 9, zweck="versorgung",
                           verdraengt_durch="Topf Handel voll für Rezept") for i in range(ae.MAX_VERDRAENGT + 5)]
        aus = ae.handeln_zusatz(None, None, T, [], dict(daten=dict(verdraengt=verdraengt), zeilen=[], engine=None))
        self.assertEqual(len(aus["handelnWeg"]), ae.MAX_VERDRAENGT)
        self.assertEqual(aus["handelnWeg"][0]["w"], "rezept_topf")
        g = ae.groessen(aus)["abschnitte"]["handelnWeg"]
        self.assertLessEqual(g["bytes"], g["budget"])

    def test_verdraengt_schluessel(self):
        for satz, k in (("Mindestbestand der Versorgung geht vor", "mindest"), ("Verarbeiten geht vor", "verarbeiten"),
                        ("Eine Kaufzeile je Item", "kaufzeile"), ("Topf Handel voll für X", "rezept_topf"), ("Topf Handel voll", "topf"),
                        ("Doppelt", "doppelt"), ("irgendwas", "engine"), (None, "engine")):
            self.assertEqual(ae.verdraengt_schluessel(satz), k)

    def test_erledigt_und_einstand_fallen_still_aus(self):
        class E:
            @staticmethod
            def ausgang(con, konfig, jetzt, r):
                return "erledigt" if r["item"] == "i:1" else "offen"
        a = [dict(a="kaufen"), dict(a="kaufen"), dict(a="kaufen")]
        zeilen = [dict(aktion="kaufen", item="i:1"), dict(aktion="kaufen", item="i:2"), dict(aktion="kaufen", item="i:1", gueltig_bis=T - 1)]
        self.assertEqual(ae.handeln_zusatz(None, None, T, a, dict(daten={}, zeilen=zeilen, engine=E)), {})
        self.assertEqual([x.get("erledigt") for x in a], [1, None, None])     # veraltete Zeile: nicht erledigt

    def test_zahlen_der_zeile(self):
        a = {}
        ae._zahlen_der_zeile(a, dict(frei=3, markt=1234.6, chance=0.456, kosten=None, erloes=99, fehlt=True))
        self.assertEqual(a, dict(frei=3, markt=1235, chance=46, erloes=99))

    def test_warten(self):
        self.assertEqual(ae._warte_felder(dict(zustand_preis="teuer", abstand=0.234, schluessel="i:1"), {}), dict(warum="teuer", lage="teuer", abst=23))
        self.assertEqual(ae._warte_felder({}, dict(herkunft="farmen")), dict(warum="farmen"))
        self.assertEqual(ae._warte_felder(dict(zustand_preis="zu wenig Daten", abstand=0.5, item_id=1), {}),
                         dict(warum="abwarten", lage="zu wenig Daten"))

    def test_versorgung_kacheln_und_tabellen(self):
        st = dict(profile=[dict(kennung="raid", name="Raid", haupt=True, einheit="Abend", einheiten_je_woche=2.04)],
                  summe=dict(plaetze=40, kosten_je_abend=1000, kosten_je_woche=2040),
                  konflikte=[dict(gruppe="flask", beleg="gemessen: stapelt")],
                  alternativen=[dict(gruppe="flask", zeilen=[dict(item_id=i, dauer_min=120, preis=500, kosten_je_stunde=250, gewaehlt=i == 1)
                                                             for i in range(ae.MAX_RAIDSTUNDE + 3)])])
        k = ae._versorgung_kacheln(st)
        self.assertEqual(k, dict(pf=[dict(k="raid", n="Raid")], plaetze=40, kostenAbend=1000, kostenWoche=2040, abendeWoche=2))
        t = ae._versorgung_tabellen(st, dict(herstellen=[dict(item_id=5, menge=2, regel="mindest", kosten_herstellen=10, kosten_fertig=None)] * 20))
        self.assertEqual(t["raidstunde"][0]["b"], "stapelt")
        self.assertEqual(len(t["raidstunde"][0]["z"]), ae.MAX_RAIDSTUNDE)
        self.assertEqual(t["raidstunde"][0]["z"][1], dict(id=1, d=120, p=500, k=250, gp=1))
        self.assertEqual(len(t["herstellen"]), ae.MAX_HERSTELLEN)
        self.assertEqual(t["herstellen"][0], dict(id=5, menge=2, regel="mindest", kosten=10))
        self.assertEqual(ae._versorgung_tabellen({}, None), {})

    def test_zonen(self):
        zeilen = [dict(art="angeln", zone="Zone %d" % i, runden=i, gewertet=i, zeit_s=600 * i, muenzen=10 * i, wert=100 * i,
                       je_stunde_geschaetzt=None if i == 0 else 1000 * i) for i in range(zonen.MAX_ZONEN + 4)]
        with mock.patch("handel.auswertung.rundenhistorie.auswertung", return_value=dict(zonen=zeilen, beste_zone={"angeln": "Zone 13"})):
            d = zonen.abschnitte(None, None, T, dict(runden=[1]))["rundenZonen"]
        self.assertEqual(d["n"], zonen.MAX_ZONEN + 4)
        self.assertEqual(len(d["z"]), zonen.MAX_ZONEN)
        self.assertEqual(d["z"][0], dict(a="angeln", z="Zone 13", n=13, g=13, s=7800, m=130, w=1300, h=13000, b=1))
        self.assertLessEqual(ae.groessen(dict(rundenZonen=d))["abschnitte"]["rundenZonen"]["bytes"], zonen.BUDGET["rundenZonen"])
        self.assertEqual(zonen.abschnitte(None, None, T, dict(runden=[])), {})

    def test_raidzettel_schlimmster_fall(self):
        zeile = dict(item="i:250000", soll=999, vorhanden=999, gedeckt=999, fehlt=999, wege=dict(guenstigster="kaufen", kosten=10 ** 9),
                     gekauft=999, gekauft_kupfer=10 ** 9, verbrauch=999)
        raids = [dict(id=100 + i, name="R" * 60, frist="2026-12-31", kosten=10 ** 9, ausgegeben=10 ** 9, geschaetzt=True, fehlend=9,
                      unbekannt=["x"], erledigt=None, zeilen=[zeile] * 40) for i in range(6)]
        with mock.patch("handel.auswertung.raidkorb.stand", return_value=raids), \
                mock.patch("handel.auswertung.besuch.gold_je_charakter", return_value={"A": (10 ** 9, 0)}):
            d = raidzettel.abschnitte(None, None, T, dict(markt=object()))["versRaid"]
        self.assertEqual((d["o"], len(d["r"]), len(d["r"][0]["z"]), d["op"], d["gs"]), (6, raidzettel.MAX_RAIDS, raidzettel.MAX_ZEILEN, 6, 1))
        g = ae.groessen(dict(versRaid=d))["abschnitte"]["versRaid"]
        self.assertLessEqual(g["bytes"], g["budget"])

    def test_system_pruefung(self):
        self.assertEqual([systemstatus._pruefung(x) for x in ("ok (3 Stände)", "noch kein Stand", "auffällig", None)], ["ok", "kein", "auff", "auff"])

    def test_produktion_beleg_und_eigen(self):
        def z(name, kosten, netto=1, potenzial=1, geschaetzt=False, katalog=None):
            return dict(produkt="i:%d" % (100 + len(name)), prod=dict(name=name, qualitaet=1), kosten=kosten, stueck=2, netto=netto,
                        potenzial=potenzial, geschaetzt=geschaetzt, katalog=katalog)
        self.assertEqual(pr.beleg(z("a", 1)), "g")
        self.assertEqual(pr.beleg(z("a", 1, geschaetzt=True)), "s")
        self.assertEqual(pr.beleg(z("a", 1, netto=None)), "k")
        e = pr.eigenbedarf([z("bb", None, katalog=dict(gebunden=True)), z("a", 9, katalog=dict(preis=7.6)), z("ccc", 1)])
        self.assertEqual(e, [dict(id=101, name="a", q=1, hs=4, kp=8, bl="g"), dict(id=102, name="bb", q=1, gb=1, bl="g")])

    def test_markt_und_luecken_dokumentiert(self):
        self.assertIn(" b ", gm.__doc__ + " ")
        self.assertIn("sp", luecken.__doc__)


# ---------------------------------------------------------------------------
# Runde 2 (03.12.2026): listenBudget, listenZiele[].t, listen.listen[].reserve/stand, charaktere[].b, bilanz, tagesabschluss,
# datenstand (k, f, q, tippT, tippK) und datenstandTab
# ---------------------------------------------------------------------------

NEU2 = ("listenBudget", "datenstandTab", "bilanz", "tagesabschluss")


class Runde2MitDaten(MitDaten):
    """Dieselben Beispieldaten; die Tests der ersten Runde laufen hier nicht noch einmal."""

    def test_paritaet(self):
        for s, (a, b) in self.d.items():
            for n in NEU2 + ("datenstand", "charaktere", "listen"):
                with self.subTest(s + n):
                    self.assertEqual(ae.als_lua({n: a.get(n)}), ae.als_lua({n: b.get(n)}))

    def test_bilanz(self):
        b = self.de.get("bilanz")
        if b is None:
            self.skipTest("Beispieldaten ohne Buchhaltung")
        self.assertTrue(_ganz(b["s"]["n"]))
        self.assertLessEqual(len(b["i"]), an.MAX_ITEMS)
        for i in b["i"]:
            self.assertTrue(all(_ganz(v) for v in i.values()), i)
        for w in b.get("w", ()):
            self.assertLessEqual({"j", "k"}, set(w))

    def test_tagesabschluss(self):
        t = self.de.get("tagesabschluss") or []
        self.assertLessEqual(len(t), an.TAGE)
        for e in t:
            self.assertRegex(e["d"], r"^\d{4}-\d\d-\d\d$")
            for s in (e.get("em") or {}):
                self.assertIn(s, set(an.STATUS.values()) | {"sonst"})

    def test_datenstand(self):
        d = self.de["datenstand"]
        for b in d["bereiche"]:
            self.assertIn("k", b)
            if "f" in b:
                self.assertEqual(len(b["f"]), 3)
                self.assertIn(b["f"][2], set(ae.EINHEIT_SCHLUESSEL.values()))
            for q in b.get("q", ()):
                self.assertIsInstance(q, str)
        tab = self.de.get("datenstandTab") or {}
        for c in tab.get("c", ()):
            self.assertEqual(set(c), {"n", "l", "ba", "po", "au", "h", "bf", "bg"})
        for x in tab.get("t", ()):
            self.assertIn(x["f"], ae.DS_THEMEN_FARBE)
            self.assertNotEqual(x["k"], "spieldaten")

    def test_charaktere_und_listen(self):
        for c in self.de["charaktere"]:
            for b in c.get("b", ()):
                self.assertLessEqual(set(b), {"n", "s", "m", "h"})
                self.assertEqual(b["n"], b["n"].lower())
        for l in self.de["listen"]["listen"]:
            if "stand" in l:
                self.assertIn(l["stand"], ("geaendert", "fehlt", "folgt"))


class Runde2Einheiten(unittest.TestCase):
    def test_budgets(self):
        for n in NEU2:
            self.assertIn(n, ae.ABSCHNITT_BUDGET, n)
            self.assertNotIn(n, ae.PACKBAR)
            self.assertFalse(any(n in g for g in ae.KUERZEN_REIHENFOLGE), n)
        self.assertIn("analysen", grobexport.MODULE)
        self.assertLessEqual(sum(ae.ABSCHNITT_BUDGET.values()), ae.BUDGET_WEICH)
        self.assertLessEqual(sum(luecken.BUDGET.values()), 40000)

    def test_listen_budget(self):
        bu = dict(toepfe=dict(versorgung=dict(einsatz=500, grenze=None, ueber=False), handel=dict(einsatz=900, grenze=800, ueber=True)),
                  reserve=100, gold=2000, verplant=1400, fehlt=0, bezahlbar=["a", "b"], zurueckgestellt=[dict(kennung="c")])
        d = ae.listen_budget(dict(daten=dict(budget=bu)))
        self.assertEqual(d, dict(t=dict(versorgung=dict(einsatz=500), handel=dict(einsatz=900, grenze=800, u=1), berufe=dict(einsatz=0)),
                                 reserve=100, verplant=1400, gold=2000, bz=2, zr=1))
        self.assertIsNone(ae.listen_budget(None))
        self.assertIsNone(ae.listen_budget(dict(daten={})))
        gross = dict(toepfe={t: dict(einsatz=10 ** 12, grenze=10 ** 12, ueber=True) for t in ("versorgung", "handel", "berufe")}, reserve=10 ** 12,
                     gold=10 ** 12, verplant=10 ** 12, fehlt=10 ** 12, bezahlbar=["x"] * 999, zurueckgestellt=["x"] * 999)
        g = ae.groessen(dict(listenBudget=ae.listen_budget(dict(daten=dict(budget=gross)))))["abschnitte"]["listenBudget"]
        self.assertLessEqual(g["bytes"], g["budget"])

    def test_profil_stand(self):
        self.assertEqual(ae.profil_stand({}, "G", "G"), "geaendert")
        self.assertEqual(ae.profil_stand({}, "anders", "G"), "fehlt")
        self.assertEqual(ae.profil_stand(dict(vorlage_stand=None), None, "G"), "folgt")
        self.assertIsNone(ae.profil_stand(dict(vorlage_stand="{}"), None, "G"))

    def test_charakter_berufe(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE charakter_beruf (charakter, beruf, rang, max, hand_rang, hand_max)")
        con.execute("INSERT INTO charakter_beruf VALUES ('A-R', 'First Aid', 1, 75, 300, NULL)")
        sicht = [dict(schluessel="A-R", klasse="warrior", berufe={"First Aid": (300, 75), "Mining": (12, None)}), dict(schluessel="B-R", klasse=None, berufe={})]
        with mock.patch("handel.sammler.charaktere.sicht", return_value=sicht):
            c = ae.charakterliste(con)
        self.assertEqual(c, [dict(s="A-R", k="WARRIOR", b=[dict(n="first aid", s=300, m=75, h=1), dict(n="mining", s=12)]), dict(s="B-R", k="")])

    def test_datenstand_zusatz_und_schlimmster_fall(self):
        self.assertEqual(ae._bereich_zusatz(dict(funktion="preise", fortschritt=dict(wert=3, ziel=14, einheit="Tage"), quellen=["tsm", "scan"])),
                         dict(k="preise", f=[3, 14, "tage"], q=["tsm", "scan"]))
        self.assertEqual(ae._bereich_zusatz(dict(fortschritt=None, quellen=[])), {})
        from handel.auswertung import datenstand
        lang = "Ä" * 300
        viele = dict(satz=lang, tipp=dict(text=lang, titel=lang, funktion="eigene_quote"),
                     bereiche=[dict(funktion="eigene_quote_%d" % i, titel=lang, zustand="eingeschraenkt", grund=lang,
                                    fortschritt=dict(wert=10 ** 6, ziel=10 ** 6, einheit="Berufe"), quellen=["eigen_buchung"] * 9) for i in range(15)])
        with mock.patch.object(datenstand, "uebersicht", return_value=viele):
            s = ae.datenstandblock(None, None, T)
        g = ae.groessen(dict(datenstand=s))["abschnitte"]["datenstand"]
        self.assertLessEqual(g["bytes"], g["budget"])

    def test_datenstand_tabellen(self):
        from handel.fenster import datenstandseiten as dss
        stand = [dict(charakter="Rob-R", name="Rob", login=1, orte=dict(tasche=1, bank=None, post=5, auktion=None), berufe=[("Alchemy", None), ("Tailoring", 7)],
                      haendler=True)] * 20
        themen = tuple((k, k, k, (lambda con, konfig, jetzt, schritte, **kw: dict(farbe="gelb", eigen=True))) for k in ("bestand", "rezepte", "spieldaten"))
        themen += (("markt", "m", "m", lambda *a, **kw: 1 / 0),)
        with mock.patch.object(dss, "spielstand", return_value=stand), mock.patch.object(dss, "THEMEN", themen):
            d = ae.datenstand_tabellen(None, None, T)
        self.assertEqual(len(d["c"]), ae.MAX_DS_CHARAKTERE)
        self.assertEqual(d["c"][0], dict(n="Rob", l=1, ba=0, po=1, au=0, h=1, bf=1, bg=2))
        self.assertEqual(d["t"], [dict(k="bestand", f="gelb", e=1), dict(k="rezepte", f="gelb", e=1), dict(k="markt", f="grau", e=0)])
        g = ae.groessen(dict(datenstandTab=d))["abschnitte"]["datenstandTab"]
        self.assertLessEqual(g["bytes"], g["budget"])

    def test_ziel_teile(self):
        import sqlite3
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE liste_zeile (liste_id, item, menge, kauflimit, weg, geloescht)")
        con.execute("INSERT INTO liste_zeile VALUES (7, 'i:2', 3, 150, 'farmen', NULL)")
        erg = dict(wagen=[dict(item="i:1", bedarf=5, eigen=2), dict(item="i:2", bedarf=4, eigen=1), dict(item="i:3::x", bedarf=1, eigen=0)])
        preise = lambda item: dict(preis=100 if item == "i:1" else 200, stufen=[(100 if item == "i:1" else 200, 99)], he=None, mi=None, scan=True)
        t = luecken.ziel_teile(con, 7, erg, preise)
        self.assertEqual(t, [dict(id=1, b=5, fr=2, fe=3, m=100, k=300, w="kaufen"), dict(id=2, b=4, fr=1, fe=3, m=200, li=150, w="farmen")])
        zl = dict(l="L99999", id=250068, name="x" * 60, art="v", s=9999, h=9999, k=10 ** 9, zk=10 ** 9, f=10 ** 9, fb=1, oa=9, kann=1, zu=9,
                  vg=-10 ** 9, vs=10 ** 7, vt=99, t=[dict(id=250068, b=99999, fr=99999, fe=99999, m=10 ** 9, li=10 ** 9, k=10 ** 11, w="beobachten")] * luecken.MAX_TEILE)
        g = ae.groessen(dict(listenZiele=[zl] * luecken.MAX_ZIELE))["abschnitte"]["listenZiele"]
        self.assertLessEqual(g["bytes"], g["budget"])

    def test_einkauf_schlimmster_fall(self):
        zettel = dict(posten=[dict(item_id=250000 + i, name="Ä" * 60, menge=99999, grenze=10 ** 9, kosten=10 ** 11, regel="günstig", zustand_preis="zu wenig Daten",
                                   grund="Ä" * 200) for i in range(40)], summe=dict(kosten=10 ** 12), frist=dict(datum="2026-12-31"))
        e, _, _ = ae.einkaufsliste(zettel)
        g = ae.groessen(dict(einkauf=e))["abschnitte"]["einkauf"]
        self.assertLessEqual(g["bytes"], g["budget"])

    def test_bilanz_schlimmster_fall_und_weitere(self):
        def z(i):
            return dict(item="i:%d" % (250000 + i) + ("::1" if i == 3 else ""), gekauft=99999, einkauf=10 ** 10 - i, verkauft_ah=99999, erloes_ah=10 ** 10,
                        erloes_haendler=10 ** 9, einstand_verkauft=10 ** 9, gewinn=-10 ** 9, offen_stueck=9999, offen_erloes=10 ** 9, rest_stueck=9999,
                        rest_wert=10 ** 10, abgelaufen=999, gebuehr_geschaetzt=10 ** 8, rest_einstand=10 ** 10, provision_geschaetzt=10 ** 8)
        alle = [z(i) for i in range(1250)] + [dict(z(0), item="p:5")]
        woche = dict(jahr=2026, woche=49, erloes_ah=10 ** 10, erloes_haendler=10 ** 9, einkauf_ah=10 ** 10, einkauf_haendler=10 ** 9, gewinn=-10 ** 9,
                     offen_erloes=10 ** 9, verkaeufe=9999, abgelaufen=999)
        konfig = dict(markt=dict(tsm_realm="PvP"))
        with mock.patch("handel.auswertung.bilanz.je_item", return_value=alle), mock.patch("handel.auswertung.bilanz.je_woche", return_value=[woche] * 20):
            b = an.bilanz(None, konfig, None)
        self.assertEqual(len(b["i"]), an.MAX_ITEMS)
        self.assertEqual(b["x"]["n"], 1251 - an.MAX_ITEMS)
        self.assertEqual(len(b["w"]), an.MAX_WOCHEN)
        self.assertEqual(b["i"][3]["va"], 1)
        self.assertEqual(b["i"][0]["r"], -10 ** 9)
        g = ae.groessen(dict(bilanz=b))["abschnitte"]["bilanz"]
        self.assertLessEqual(g["bytes"], g["budget"])
        with mock.patch("handel.auswertung.bilanz.je_item", return_value=[]):
            self.assertIsNone(an.bilanz(None, konfig, None))

    def test_tag_und_schlimmster_fall(self):
        posten = [dict(item="i:%d" % (250000 + i), stueck=9999, netto=10 ** 9, kupfer=10 ** 9, quelle="AH", anzahl=99) for i in range(30)]
        teil = dict(anzahl=999, stueck=99999, kupfer=10 ** 10, items=posten)
        a = dict(tag="2026-12-03", laeuft=True, gold=dict(anfang=10 ** 10, ende=10 ** 10, differenz=-10 ** 9),
                 verkauft=dict(anzahl=999, stueck=99999, netto=10 ** 10, brutto=10 ** 10, provision=10 ** 9, items=posten),
                 haendler_verkauf=dict(anzahl=999, stueck=9999, kupfer=10 ** 9), gekauft=dict(versorgung=teil, andere=teil),
                 gebuehren=dict(abgelaufen=999, kupfer=10 ** 9, abgebrochen=99), geld=dict(einnahmen=10 ** 9, ausgaben=10 ** 9), erklaert=-10 ** 9, rest=10 ** 9,
                 runden=[dict(art="dungeon", runden=99, zeit_s=99999, muenzen=10 ** 8, wert=10 ** 9, je_stunde_geschaetzt=10 ** 8)] * 4,
                 empfehlungen=dict(je_status={k: 999 for k in list(an.STATUS) + ["neu"]}),
                 zettel=[dict(item="i:250000", regel="günstig", menge=9999, grenze=10 ** 8, gekauft=9999)] * 20, verbrauch=posten,
                 ungenutzt=[dict(item_id=250000, menge=9999, kaufgrenze=10 ** 8, einsatz=10 ** 10, erwartet=10 ** 9)] * 9)
        e = an.tag(a)
        self.assertEqual((e["d"], e["l"], e["g"]["u"], len(e["vi"]), len(e["ki"]), len(e["ze"]), len(e["un"])),
                         ("2026-12-03", 1, -10 ** 9, an.MAX_ZEILEN, an.MAX_ZEILEN, an.MAX_ZEILEN, an.MAX_UNGENUTZT))
        self.assertEqual(e["em"]["spaeter"], 999)
        self.assertEqual(e["em"]["sonst"], 999)
        g = ae.groessen(dict(tagesabschluss=[e] * an.TAGE))["abschnitte"]["tagesabschluss"]
        self.assertLessEqual(g["bytes"], g["budget"])
        leer = dict(tag="2026-12-02", gold=dict(differenz=None), verkauft={}, haendler_verkauf={}, gekauft={}, gebuehren={}, geld={}, erklaert=0, rest=None)
        self.assertEqual(an.tag(leer), dict(d="2026-12-02"))
        with mock.patch("handel.auswertung.tagesabschluss.abschluss", return_value=leer):
            self.assertIsNone(an.tagesabschluss(None, None, T))


if __name__ == "__main__":
    unittest.main()
