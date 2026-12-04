"""GROB Welle 4 "luecken" (handel\\grobexport\\luecken.py): die letzten "kommt"-Reiter in Versorgung, Handeln und Listen.

  versVerbrauch  Versorgung > Verbrauch  -> GrobVersorgung.lua ZeichneVerbrauch
  versBuffs      Versorgung > Buffs      -> GrobVersorgung.lua ZeichneBuffs
  handelnChancen Handeln > Chancen       -> GrobHandeln.lua ZeichneChancen
  listenZiele    Listen > Ziel           -> GrobListen.lua ZeichneZiel
  (Listen > Itemsuche braucht keinen Abschnitt.)

Geprueft: Felder, Deckel, Budget, Verhalten ohne Daten, Fehler kosten nur den eigenen Teil, Lua liest nur Felder, die der Export
schreibt, und ein Rauchtest mit Lua 5.1 (wenn vorhanden) baut und zeichnet die Reiter mit Testdaten in DE und EN.
"""

import re
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from handel import addon_export as ae
from handel import grobexport
from handel.grobexport import luecken
from tests.test_daten_schema3 import _lua51
from tests.test_grob_fenster import funktionen, ohne_kommentare, ohne_text, text
from tests.geld_lua import buchstaben

T = 1796000000
QUELLE = Path(luecken.__file__)
ORDNER = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel"
RAUCH = Path(__file__).resolve().parent / "daten" / "grob_luecken_rauch.lua"


def abend(art, beginn, nutzung, alt=False):
    return dict(art=art, beginn=beginn, nutzung=nutzung, alt=alt)


def je_item(l, name, kat, mittel=None, abende=0, urteil="zu wenig Abende", vorschlag=None):
    return dict(item_id=l, name=name, katalog_je_abend=kat, gemessen_je_abend=mittel, abende=abende, urteil=urteil, vorschlag=vorschlag)


def stand(*items):
    return dict(items=[dict(item_id=l, name=n, bestand=b, je_abend=j) for l, n, b, j in items])


class Verbrauch(unittest.TestCase):
    def test_vor_dem_ersten_abend_rechnet_reicht_mit_dem_katalog(self):
        a = dict(abende=[abend("dungeon", T, {13446: 3}), abend("raid", T - 99, {13446: 1}, alt=True)], summe=dict(abende=0, katalog_kosten_je_abend=1292371),
                 je_item=[je_item(13510, "Flask", 2.0), je_item(13446, "Major Healing", 8.0), je_item(5634, "Free Action", 2.5)])
        d = luecken.verbrauchsliste(a, stand((13510, "Flask", 5, 2.0), (13446, "Major Healing", 3, 8.0)))
        self.assertEqual((d["n"], d["kk"], d["runs"]), (0, 1292371, 1))
        self.assertNotIn("letzt", d)
        self.assertNotIn("k", d)
        # das knappste zuerst; 2.5 bleibt Kommazahl, 2.0 wird 2
        self.assertEqual([(z["id"], z["r"], z["rq"]) for z in d["i"]], [(5634, 0, "k"), (13446, 0, "k"), (13510, 2, "k")])
        self.assertEqual(d["i"][0]["kat"], 2.5)
        self.assertEqual(d["i"][2]["kat"], 2)
        self.assertNotIn("l", d["i"][0])                  # kein Raidabend: keine Spalte "letzter"
        self.assertEqual(d["i"][0]["u"], "wenig")

    def test_gemessen_letzter_abend_und_urteil(self):
        raid = [abend("raid", T, {13510: 2, 13446: 9}), abend("raid", T + 86400 * 7, {13510: 1}), abend("raid", T + 86400 * 14, {}, alt=True)]
        a = dict(abende=raid, summe=dict(abende=2, kosten_je_abend=500000, katalog_kosten_je_abend=600000),
                 je_item=[je_item(13510, "Flask", 2.0, 1.5, 2, "passt", 3), je_item(13446, "Major Healing", 8.0, 4.5, 2, "Katalog zu hoch", 11)])
        d = luecken.verbrauchsliste(a, stand((13510, "Flask", 7, 2.0), (13446, "Major Healing", 10, 8.0)))
        self.assertEqual((d["n"], d["k"], d["letzt"]), (2, 500000, T + 86400 * 7))
        f, h = sorted(d["i"], key=lambda z: z["id"])[::-1]
        self.assertEqual((f["m"], f["l"], f["r"], f["rq"], f["u"], f["v"]), (1.5, 1, 4, "m", "passt", 3))
        self.assertEqual((h["m"], h["l"], h["r"], h["u"]), (4.5, 0, 2, "hoch"))

    def test_deckel_und_leer(self):
        a = dict(abende=[], summe={}, je_item=[je_item(1000 + i, "Item %d" % i, 1.0) for i in range(luecken.MAX_VERBRAUCH + 10)])
        self.assertEqual(len(luecken.verbrauchsliste(a, stand())["i"]), luecken.MAX_VERBRAUCH)
        self.assertIsNone(luecken.verbrauchsliste(dict(je_item=[]), stand()))


class Buffs(unittest.TestCase):
    def test_ergebnis_ohne_nachweise(self):
        a = dict(abende=[abend("raid", T, {13510: 1}), abend("raid", T + 7 * 86400, {13510: 1, 250068: 2}), abend("raid", T + 9e5, {13510: 1}, alt=True)])
        st = stand((13510, "Flask", 3, 2.0), (250068, "Stew", 10, 14.0), (8948, "Bolete", 5, 0.0), (14530, "Bandage", 1, 0.0))
        bb = dict(buffs=[dict(item=13510, buff="Flask of the Titans", dauer=7200, wirkung_n=2, raid="hält", tod="bleibt"),
                         dict(item=250068, buff="Well Fed", dauer=900, wirkung_n=6, raid="fällt ab"),
                         dict(item=250068, buff="Mark of the Wild", dauer=3600, wirkung_n=4),
                         dict(item=8948, buff="Well Fed", dauer=900, wirkung_n=3),
                         dict(item=14530, buff="Retribution Aura", dauer=None, wirkung_n=17),     # Aura ohne Dauer: faellt weg
                         dict(item=999, buff="Fremd", dauer=600, wirkung_n=1)],                   # nicht im Katalog
                  nutzung=[dict(item=13510, n=5, raid=3), dict(item=250068, n=17, raid=2)],
                  paare=[dict(item_a=250068, item_b=8948, urteil="überschreibt"), dict(item_a=13510, item_b=250068, urteil="stapelt")])
        d = luecken.buffliste(a, st, bb)
        self.assertEqual(d["n"], 2)
        nach = {z["id"]: z for z in d["i"]}
        self.assertEqual(set(nach), {13510, 250068, 8948})          # Bandage: nur Aura, kein Raidverbrauch; 999 nicht im Katalog
        self.assertEqual(nach[13510], dict(id=13510, name="Flask", buff="Flask of the Titans", d=7200, ab=2, nz=5, nr=3, raid="haelt", tod="bleibt"))
        self.assertEqual((nach[250068]["buff"], nach[250068]["ab"], nach[250068]["raid"], nach[250068]["x"]), ("Well Fed", 1, "faellt", [8948]))
        self.assertEqual(nach[8948]["x"], [250068])
        self.assertEqual(d["i"][0]["id"], 13510)                     # am haeufigsten an Raidabenden zuerst

    def test_leer(self):
        self.assertIsNone(luecken.buffliste(dict(abende=[]), stand((1, "x", 0, 0.0)), dict(buffs=[])))


class Chancen(unittest.TestCase):
    def chance(self, i, **mehr):
        c = dict(art="duenn", item_id=100 + i, name="Ware %d" % i, menge=10, kaufgrenze=900, gesamt=9000, einsatz=7000, gold=4000, zeit=T,
                 grund="x", handlung="y", verwerfen="z", beleg=dict(verkaeufe_je_tag=4.0, orderbuch=False, orderbuch_alt=True))
        c.update(mehr)
        return c

    def test_felder_und_deckel(self):
        liste = [self.chance(0, art="haendler", beleg=dict(orderbuch=True, verkaeufe_je_tag=40.0)), self.chance(1, art="neu"),
                 self.chance(2, beleg={})] + [self.chance(3 + i) for i in range(30)]
        d = luecken.chancenliste(liste, True, len(liste))
        self.assertEqual((d["g"], d["n"], d["z"]), (1, 33, T))
        self.assertEqual(len(d["i"]), luecken.MAX_CHANCEN)
        a, b, c = d["i"][:3]
        self.assertEqual(a, dict(id=100, name="Ware 0", a="haendler", m=10, g=900, e=7000, p=4000, ob=1, t=0.2, z=T))
        self.assertNotIn("a", b)                                      # unbekannte Art: kein Wort
        self.assertEqual((b["ob"], b["t"]), (2, 2.5))
        self.assertEqual(c["ob"], 0)
        self.assertNotIn("t", c)

    def test_ankerpruefung_nicht_bestanden(self):
        self.assertEqual(luecken.chancenliste([self.chance(0)], False), dict(g=0))

    def test_ohne_marktstand_kein_abschnitt(self):
        with mock.patch("handel.auswertung.marktdaten.markt", return_value=None):
            self.assertIsNone(luecken._chancen(None, None, T))
        with mock.patch("handel.auswertung.marktdaten.markt", return_value=dict(id=1, geprueft=None)), \
                mock.patch("handel.auswertung.marktdaten.letzter_stand", return_value=dict(quellzeit=T)):
            self.assertEqual(luecken._chancen(None, None, T), dict(g=0))


class Ziele(unittest.TestCase):
    def test_herkunft(self):
        self.assertEqual(luecken.ziel_aus_herkunft("ziel:verkaufen:i:13510:20;rezept:17635"), ("verkaufen", "i:13510", 20, 17635))
        self.assertEqual(luecken.ziel_aus_herkunft("ziel:herstellen:i:13446:5"), ("herstellen", "i:13446", 5, None))
        for h in ("ziel:beruf:Alchemie:1:300", "auffuellen:L3", None, "ziel:herstellen:i:1:x"):
            self.assertIsNone(luecken.ziel_aus_herkunft(h), h)
        # passt zu dem, was ziele.speichere schreibt
        q = (QUELLE.parent.parent / "auswertung" / "ziele.py").read_text(encoding="utf8")
        self.assertIn('herkunft = "ziel:%s:%s:%d" % (erg["art"], erg["produkt"], erg["stueck"])', q)
        self.assertIn('herkunft += ";rezept:%d" % erg["rezept"]["zauber"]', q)

    def test_zeile(self):
        erg = dict(art="verkaufen", produkt="i:13510", name="Flask", stueck=20, herstellungen=20, kosten=9120000, zukauf=6000000,
                   fertig=dict(kupfer=10000000, rest=0), fertig_billiger=False, ohne_angebot=0, rezept=dict(bekannt=True),
                   wagen=[dict(fehlt=3), dict(fehlt=0), dict(fehlt=1)], verkauf=dict(gewinn=1500000, schwelle=480000, tage=4))
        self.assertEqual(luecken.zielzeile(7, erg), dict(l="L7", id=13510, name="Flask", art="v", s=20, h=20, k=9120000, zk=6000000, f=10000000,
                                                          kann=1, zu=2, vg=1500000, vs=480000, vt=4))
        ohne = dict(art="herstellen", produkt="i:1", name="X", stueck=2, kosten=None, fertig=dict(kupfer=500, rest=2), rezept=None, ohne_angebot=1)
        self.assertEqual(luecken.zielzeile(8, ohne), dict(l="L8", id=1, name="X", art="h", s=2, oa=1))
        ohne["rezept"] = dict(bekannt=False)
        self.assertEqual(luecken.zielzeile(8, ohne)["kann"], 0)

    def test_nur_ziellisten_und_deckel(self):
        listen = [dict(id=i, herkunft="ziel:herstellen:i:%d:5" % (100 + i), besitzer=None) for i in range(luecken.MAX_ZIELE + 3)]
        listen.insert(0, dict(id=99, herkunft="auffuellen:L1"))
        erg = dict(art="herstellen", produkt="i:100", name="X", stueck=5, fertig={})
        with mock.patch("handel.auswertung.listen.offene_listen", return_value=listen), \
                mock.patch("handel.auswertung.ziele.rechne", return_value=erg) as rechne:
            d = luecken._ziele(None, None, T, object())
        self.assertEqual(len(d), luecken.MAX_ZIELE)
        self.assertEqual(rechne.call_args_list[0].args[3:6], ("herstellen", "i:100", 5))
        with mock.patch("handel.auswertung.listen.offene_listen", return_value=[]):
            self.assertIsNone(luecken._ziele(None, None, T, object()))


class Einbau(unittest.TestCase):
    def test_budget_und_namen(self):
        self.assertIn("luecken", grobexport.MODULE)
        self.assertEqual(set(luecken.BUDGET), {"versVerbrauch", "versBuffs", "handelnChancen", "listenZiele"})
        self.assertLessEqual(sum(luecken.BUDGET.values()), 40000)
        for k, v in luecken.BUDGET.items():
            self.assertEqual(ae.ABSCHNITT_BUDGET[k], v)
        # Deckel passen ins Budget (grob: laengste Zeilen mal Deckel)
        groesste = dict(id=250068, name="x" * 60, kat=12.5, m=12.5, l=99, a=99, b=9999, r=999, rq="m", u="niedrig", v=99)
        self.assertLess(len(ae._lua(dict(n=9, k=10 ** 9, kk=10 ** 9, runs=99, letzt=T, i=[groesste] * luecken.MAX_VERBRAUCH), 2).encode()),
                        luecken.BUDGET["versVerbrauch"])
        buff = dict(id=250068, name="x" * 60, buff="y" * 40, d=7200, ab=9, nz=999, nr=99, raid="beides", tod="verloren", x=[250000] * 4)
        self.assertLess(len(ae._lua(dict(n=9, i=[buff] * luecken.MAX_BUFFS), 2).encode()), luecken.BUDGET["versBuffs"])
        ch = dict(id=250068, name="x" * 60, a="haendler", m=9999, g=10 ** 7, e=10 ** 8, p=10 ** 8, ob=2, t=99.5, z=T)
        self.assertLess(len(ae._lua(dict(g=1, n=999, z=T, i=[ch] * luecken.MAX_CHANCEN), 2).encode()), luecken.BUDGET["handelnChancen"])
        zl = dict(l="L99999", id=250068, name="x" * 60, art="v", s=9999, h=9999, k=10 ** 9, zk=10 ** 9, f=10 ** 9, fb=1, oa=9, kann=1, zu=9,
                  vg=-10 ** 9, vs=10 ** 7, vt=99)
        self.assertLess(len(ae._lua([zl] * luecken.MAX_ZIELE, 2).encode()), luecken.BUDGET["listenZiele"])

    def test_fehler_kostet_nur_den_teil(self):
        with mock.patch.object(luecken, "_versorgung", side_effect=RuntimeError("kaputt")), \
                mock.patch.object(luecken, "_chancen", return_value=dict(g=0)), mock.patch.object(luecken, "_ziele", return_value=None):
            self.assertEqual(luecken.abschnitte(None, None, T, {}), dict(handelnChancen=dict(g=0)))
        # und grobexport.alle laesst nur die Abschnitte aus BUDGET durch
        with mock.patch.object(luecken, "abschnitte", return_value=dict(handelnChancen=dict(g=0), fremd=1)):
            self.assertEqual(grobexport.alle(None, None, T, {}).get("handelnChancen"), dict(g=0))
            self.assertNotIn("fremd", grobexport.alle(None, None, T, {}))


# ---------------------------------------------------------------------------
# Lua liest dieselben Feldnamen
# ---------------------------------------------------------------------------

def teil(datei, name):
    return ohne_text(dict(funktionen(ohne_kommentare(text(datei))))[name])


def felder(code, var):
    return set(re.findall(r"\b%s\.(\w+)" % var, code))


def export_felder(funktion):
    q = QUELLE.read_text(encoding="utf8")
    start = q.index("def %s(" % funktion)
    ende = q.find("\ndef ", start + 1)
    return set(re.findall(r"\b(\w+)=", q[start:ende if ende > 0 else None])) | set(re.findall(r'z\["(\w+)"\]', q[start:ende if ende > 0 else None]))


class LuaFelder(unittest.TestCase):
    def test_versorgung(self):
        v = teil("GrobVersorgung.lua", "ZeichneVerbrauch")
        self.assertIn('GB.Daten("versVerbrauch")', dict(funktionen(ohne_kommentare(text("GrobVersorgung.lua"))))["ZeichneVerbrauch"])
        self.assertLessEqual(felder(v, "d"), export_felder("verbrauchsliste"))
        self.assertLessEqual(felder(v, "x"), export_felder("verbrauchsliste"))
        b = teil("GrobVersorgung.lua", "ZeichneBuffs")
        self.assertLessEqual(felder(b, "d") | felder(b, "x"), export_felder("buffliste") | {"i", "n"})
        # Woerter wie im Export
        kern = ohne_kommentare(text("GrobVersorgung.lua"))
        urteil = set(re.findall(r"(\w+) = ", re.search(r"(?m)^local URTEIL_FARBE = \{([^}]*)\}", kern).group(1)))
        self.assertEqual(urteil, set(luecken.URTEIL.values()))
        self.assertEqual(set(re.findall(r"(\w+) = ", re.search(r"(?m)^local IMRAID = \{([^}]*)\}", kern).group(1))), set(luecken.RAID.values()))
        self.assertEqual(set(re.findall(r"(\w+) = ", re.search(r"(?m)^local TOD = \{([^}]*)\}", kern).group(1))), set(luecken.TOD.values()))

    def test_handeln(self):
        z = teil("GrobHandeln.lua", "ZeichneChancen") + teil("GrobHandeln.lua", "ChanceTipp")
        self.assertLessEqual(felder(z, "d") | felder(z, "c"), export_felder("chancenliste") | {"i"})
        kern = ohne_kommentare(text("GrobHandeln.lua"))
        self.assertEqual(set(re.findall(r"(\w+) = true", re.search(r"(?m)^local CHANCE_ART = \{([^}]*)\}", kern).group(1))), set(luecken.ART))

    def test_listen(self):
        z = teil("GrobListen.lua", "ZielZeile")
        self.assertLessEqual(felder(z, "x"), export_felder("zielzeile"))
        self.assertIn('GB.Daten("listenZiele")', dict(funktionen(ohne_kommentare(text("GrobListen.lua"))))["ZeichneZiel"])

    def test_itemsuche_nur_anzeige(self):
        roh = ohne_kommentare(text("GrobListen.lua"))
        bau = dict(funktionen(roh))["BaueSuche"]
        self.assertIn('CreateFrame("EditBox", nil, r, "InputBoxTemplate")', bau)
        self.assertIn("SetAutoFocus(false)", bau)
        self.assertIn("ClearFocus()", bau)
        such = teil("GrobListen.lua", "ZeichneSuche")
        self.assertIn("string.find(Klein(name), text, 1, true)", dict(funktionen(roh))["ZeichneSuche"])   # ohne Muster
        self.assertNotRegex(such, r"ListenAenderung|RH\.Eintrag|C_AuctionHouse")
        # Kandidaten einmal je Paket und Listenstand
        self.assertIn("kandidaten.schluessel == schluessel", teil("GrobListen.lua", "Kandidaten"))


@unittest.skipUnless(_lua51(), "Lua 5.1 nicht gefunden")
class Rauchtest(unittest.TestCase):
    def lauf(self, sprache):
        r = subprocess.run([_lua51(), str(RAUCH), str(ORDNER), sprache], capture_output=True, text=True, encoding="utf8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return buchstaben(r.stdout)

    def test_englisch(self):
        aus = self.lauf("enUS")
        for satz in ("3 raid nights measured", "One night costs, measured", "123g 46s", "catalog high", "the best 2 of 4", "8g 44s 35c",
                     "The market anchor check did not pass", "2 goals, calculated like the page", "1 matches", "Type at least two letters.",
                     "No usage numbers yet.", "No buff data yet.", "No market chances yet."):
            self.assertIn(satz, aus)

    def test_deutsch(self):
        aus = self.lauf("deDE")
        for satz in ("3 Raidabende gemessen", "Ein Abend kostet, gemessen", "123g 46s", "Katalog hoch", "1,7", "Marktchancen", "2 Ziele", "Mindestens zwei Buchstaben"):
            self.assertIn(satz, aus)


if __name__ == "__main__":
    unittest.main()
