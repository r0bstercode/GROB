"""GROB-Bereich Versorgung (Welle 2): GrobVersorgung.lua als Strukturtest ohne Lua-Interpreter (Stil test_grob_fenster) und der neue
freiwillige Abschnitt "versorgung" in Daten.lua (addon_export.versorgungsliste, gerechnet wie die Seite /versorgung)."""

import re
import unittest
from unittest import mock

from handel import addon_export
from handel.sammler import lua_tabelle
from tests import hilfe
from tests.test_addon import T, konfig_mit_spiel, ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import EXPORT, KLASSEN, funktionen, ohne_kommentare, sprachtabelle, text

DATEI = "GrobVersorgung.lua"


def teile():
    return dict(funktionen(ohne_kommentare(text(DATEI))))


class GrobVersorgungLua(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        roh = text(DATEI)
        p = pruefe(roh)
        self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
        kern = ohne_text(roh)
        woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
        zahl = {w: woerter.count(w) for w in set(woerter)}
        self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
        self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")

    def test_keine_globalen(self):
        p = pruefe(text(DATEI))
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        kern = ohne_text(text(DATEI))
        self.assertNotRegex(kern, r"RobsHandelDB|_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertEqual(re.findall(r'CreateFrame\("\w+", "', text(DATEI)), [])                       # kein globaler Rahmenname

    def test_anmeldung_am_ende(self):
        roh = ohne_kommentare(text(DATEI)).rstrip()
        letzte = roh.splitlines()[-1]
        self.assertEqual(letzte, 'RH.GrobBereich("versorgung", BaueVersorgung, ZeichneVersorgung, { "BAG_UPDATE_DELAYED" })')
        # Alle Reiter aus Grob.lua werden gezeichnet (nichts faellt durch): einkauf, raidzettel, verbrauch, buffs, sonst vorrat.
        reiter = re.search(r'\{ "versorgung", \{([^}]*)\} \}', text("Grob.lua")).group(1)
        self.assertEqual(re.findall(r'"(\w+)"', reiter), ["vorrat", "einkauf", "verbrauch", "buffs", "raidzettel"])
        zeichne = teile()["ZeichneVersorgung"]
        for r in ("einkauf", "raidzettel", "verbrauch", "buffs"):
            self.assertIn('reiter == "%s"' % r, zeichne)
        self.assertIn("return ZeichneVorrat(p)", zeichne)

    def test_create_frame_nur_in_baue_und_kein_onupdate(self):
        for funktion, abschnitt in funktionen(ohne_kommentare(text(DATEI))):
            if "CreateFrame" in abschnitt or "CreateFontString" in abschnitt or "GB.Baue" in abschnitt:
                with self.subTest(funktion):
                    self.assertRegex(funktion.split(".")[-1], r"^Baue")
        kern = ohne_text(text(DATEI))
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate|RH\.Bei\(")
        self.assertNotRegex(kern, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell|PlaceAuctionBid)")

    def test_kampfregel(self):
        zeichne = teile()["ZeichneVersorgung"]
        self.assertLess(zeichne.index("GB.Kampf()"), zeichne.index("ZeigeKarten("))

    def test_texte_de_und_en(self):
        roh = text(DATEI)
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        self.assertEqual(len(de), len(set(de)))
        self.assertEqual(set(de), set(en))
        self.assertIn('ort == "deDE"', roh)
        kern = ohne_kommentare(roh)
        benutzt = set(re.findall(r'\bTF?\("(\w+)"[,)]', kern))
        benutzt |= {k for spalten in re.findall(r'\{ "(spalte_\w+)", \d+ \}', kern) for k in [spalten]}
        for tabelle, vorsilbe in (("ZUSTAND_FARBE", "zustand_"), ("TUN", "tun_"), ("LAGE_FARBE", "lage_")):
            zeile = re.search(r"(?m)^local %s = \{([^}]*)\}" % tabelle, kern).group(1)
            benutzt |= {vorsilbe + k for k in re.findall(r"(\w+) = ", zeile)}
        self.assertEqual(benutzt - set(de), set())
        teil_de, teil_en = roh[roh.index("local DE = {"):roh.index("local EN = {")], roh[roh.index("local EN = {"):]
        for k in de:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_de).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_en).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)

    def test_zustaende_und_aktionen_wie_im_export(self):
        kern = ohne_kommentare(text(DATEI))
        zustand = set(re.findall(r"(\w+) = ", re.search(r"(?m)^local ZUSTAND_FARBE = \{([^}]*)\}", kern).group(1)))
        self.assertEqual(zustand, set(addon_export.VERSORGUNG_ZUSTAND.values()))
        tun = set(re.findall(r"(\w+) = ", re.search(r"(?m)^local TUN = \{([^}]*)\}", kern).group(1)))
        quelle = EXPORT.read_text(encoding="utf8")
        aktion = quelle[quelle.index("def _versorgung_aktion"):quelle.index("def versorgungsliste")]
        self.assertEqual(tun, set(re.findall(r'return "(\w+)"', aktion)) | {"farmen", "quest"})
        # Preislage wie einkaufsliste (lage = zustand_preis aus vorratskauf)
        self.assertIn('["zu wenig Daten"] = "wenig"', kern)

    def test_liest_nur_felder_aus_dem_export(self):
        kern = ohne_kommentare(text(DATEI))
        self.assertEqual(re.findall(r"RH\.daten\s*[.\[]", kern), [])
        felder = set(re.findall(r'GB\.Daten\("(\w+)"\)', kern))
        # Welle 4: versVerbrauch und versBuffs kommen aus handel\grobexport\luecken.py (geprueft in tests\test_grob_luecken.py)
        # Ein Fenster: kaufliste kommt aus handel\grobexport\kaufliste.py (Reiter Einkauf zeigt nur die Zusammenfassung)
        # S2d: Herstellen und Beleg aus auftraege (addon_export.auftragsliste), Kachel "Raid reicht fuer" aus uebersicht (grobexport/uebersicht.py)
        self.assertEqual(felder, {"versorgung", "einkauf", "einkaufSumme", "einkaufFrist", "raid", "raidCharakter", "versVerbrauch", "versBuffs",
                                  "kaufliste", "auftraege", "uebersicht", "versRaid"})
        felder -= {"versVerbrauch", "versBuffs", "kaufliste", "uebersicht", "versRaid"}
        # Raidzettel (Exportluecken 03.12.2026): grobexport/raidzettel.py; Felder der Raids und Zeilen wie dort
        rz = (EXPORT.parent / "grobexport" / "raidzettel.py").read_text(encoding="utf8")
        self.assertIn('return {"versRaid": d}', rz)
        z = dict(funktionen(ohne_kommentare(text(DATEI))))["ZeichneRaidzettel"]
        for var in ("d", "r", "z"):
            for f in set(re.findall(r"\b%s\.(\w+)" % var, ohne_text(z))):
                self.assertRegex(rz, r"\b%s=|\[\"%s\"\]" % (f, f), (var, f))
        uebersicht = (EXPORT.parent / "grobexport" / "uebersicht.py").read_text(encoding="utf8")
        self.assertIn('aus["raid"] = raid', uebersicht)
        quelle = EXPORT.read_text(encoding="utf8")
        for f in felder:
            self.assertRegex(quelle, r"\b%s=|aus\[\"%s\"\]" % (f, f), f)
        t = teile()

        def felder_von(name, var):
            return set(re.findall(r"\b%s\.(\w+)" % var, ohne_text(t[name])))
        vs = quelle[quelle.index("def versorgungsliste"):quelle.index("def raidliste")]
        for f in felder_von("ZeichneVorrat", "x") | felder_von("JetztBestand", "v") | {"profil", "kostenMindest", "kostenZiel", "items"}:
            self.assertRegex(vs, r"\b%s=|\[\"%s\"\]" % (f, f), f)
        self.assertLessEqual(felder_von("ZeichneVorrat", "v"), {"items", "profil", "kostenMindest", "kostenZiel"})
        self.assertLessEqual(felder_von("MeineOrte", "o"), {"n", "t", "b"})
        ek = quelle[quelle.index("def einkaufsliste"):quelle.index("def _zahl")]
        for f in felder_von("ZeichneEinkauf", "e"):
            self.assertRegex(ek, r"\b%s=" % f, f)
        rl = quelle[quelle.index("def raidliste"):quelle.index("def orte_der_zeile")]
        for f in felder_von("ZeichneTaschencheck", "r"):
            self.assertRegex(rl, r"\b%s=" % f, f)
        al = quelle[quelle.index("def auftragsliste"):quelle.index("def datenstand_felder")]
        for f in felder_von("Auftraege", "a") | felder_von("ZeichneEinkauf", "a"):
            self.assertRegex(al, r"\b%s=" % f, f)

    def test_keine_klassennamen_und_andere_dateien_unberuehrt(self):
        self.assertIsNone(re.search(KLASSEN, text(DATEI)))
        for name in ("Kern.lua", "KaufLage.lua", "AHAktion.lua", "Grob.lua", "GrobBausteine.lua", "GrobSprache.lua"):   # Fenster.lua entfiel mit Paket 5
            self.assertNotIn("GrobVersorgung", text(name), name)


# ---------------------------------------------------------------------------
# Export: Abschnitt "versorgung"
# ---------------------------------------------------------------------------

def item(nummer, zustand, bestand=0, mindest=10, ziel=20, hoechst=40, kosten_ziel=1000, herkunft="ah", orte=None, name=None):
    return dict(schluessel="i:%d" % nummer, item_id=nummer, name=name or "Trank %d" % nummer, platz="Kampftrank", bestand=bestand, mindest=mindest, ziel=ziel,
                hoechst=hoechst, kosten_ziel=kosten_ziel, kosten_mindest=0, zustand=zustand, herkunft=herkunft, orte=orte or {})


def stand(items):
    return dict(items=items, summe=dict(kosten_mindest=5000, kosten_ziel=9000), profil=dict(id=1, name="Krieger Tank", besitzer="account", vorlage="kt"),
                vorlage=dict(kennung="kt", name="Krieger Tank", geprueft=True), fehler=[], profile=[], plaetze=[])


ITEMS = [
    item(1, "fehlt", kosten_ziel=None),
    item(2, "unter Mindest", bestand=4, orte={("Tom Eiche-PvP", "tasche"): 3, ("Tom Eiche-PvP", "bank"): 1, ("Lager Dienst-PvP", "post"): 9}),
    item(3, "unter Ziel", bestand=15),
    item(4, "gedeckt", bestand=25, kosten_ziel=0),
    item(5, "über Höchst", bestand=50, kosten_ziel=0),
    item(6, "kein Bedarf", mindest=0, ziel=0, hoechst=0),
    item(7, "fehlt", herkunft="farmen"),
    dict(item(8, "fehlt"), item_id=None, schluessel="i:8::2:3"),
]


class VersorgungExport(unittest.TestCase):
    def liste(self, items=ITEMS, zettel=None):
        with mock.patch("handel.auswertung.versorgung.stand", return_value=stand(items)):
            return addon_export.versorgungsliste(None, None, T, zettel)

    def test_felder_und_auswahl(self):
        v = self.liste()
        self.assertEqual((v["profil"], v["vorlage"], v["kostenMindest"], v["kostenZiel"]), ("Krieger Tank", "Krieger Tank", 5000, 9000))
        self.assertEqual([i["id"] for i in v["items"]], [1, 2, 3, 4, 5, 7])                  # ohne Bedarf und ohne Item-ID fehlen
        eins, zwei = v["items"][0], v["items"][1]
        self.assertEqual(eins, dict(id=1, name="Trank 1", platz="Kampftrank", bestand=0, min=10, ziel=20, max=40, fehlt=20, kosten=0,
                                    zustand="fehlt", aktion="kaufen", ohnePreis=True))
        self.assertEqual(zwei["orte"], [dict(n="Tom Eiche", t=3, b=1)])                     # nur Taschen und Bank, Name ohne Realm
        self.assertEqual([i["zustand"] for i in v["items"]], ["fehlt", "unter_mindest", "unter_ziel", "gedeckt", "ueber_hoechst", "fehlt"])
        self.assertNotIn("orte", eins)
        self.assertEqual(v["items"][3]["fehlt"], 0)

    def test_aktion_nach_dem_zettel(self):
        # Ohne Zettel: was fehlt, ist zu kaufen (wie die Seite); farmen bleibt farmen.
        self.assertEqual([i["aktion"] for i in self.liste()["items"]], ["kaufen", "kaufen", "kaufen", "", "ueberschuss", "farmen"])
        zettel = dict(posten=[dict(item_id=2, schluessel="i:2", name="Trank 2")], warten=[dict(item_id=3, schluessel="i:3", name="Trank 3")])
        self.assertEqual([i["aktion"] for i in self.liste(zettel=zettel)["items"]], ["", "kaufen", "warten", "", "ueberschuss", "farmen"])

    def test_leer_oder_fehler_gibt_none(self):
        self.assertIsNone(self.liste(items=[]))
        self.assertIsNone(self.liste(items=[item(6, "kein Bedarf", mindest=0, ziel=0)]))
        with mock.patch("handel.auswertung.versorgung.stand", side_effect=RuntimeError("kaputt")):
            self.assertIsNone(addon_export.versorgungsliste(None, None, T))
        with mock.patch("handel.auswertung.versorgung.stand", return_value=dict(items=[dict(item_id=1, zustand="fehlt", bestand="viel")])):
            v = addon_export.versorgungsliste(None, None, T)
        self.assertEqual(v["items"][0]["bestand"], 0)

    def test_hoechstens_max(self):
        viele = [item(100 + i, "fehlt") for i in range(addon_export.MAX_VERSORGUNG + 5)]
        self.assertEqual(len(self.liste(items=viele)["items"]), addon_export.MAX_VERSORGUNG)

    def test_budget_und_vertrag(self):
        self.assertIn("versorgung", addon_export.ABSCHNITT_BUDGET)
        self.assertLessEqual(sum(addon_export.ABSCHNITT_BUDGET.values()), addon_export.BUDGET_WEICH)
        self.assertEqual((addon_export.SCHEMA, addon_export.ADDON_AB), (2, "0.26.0"))
        self.assertNotIn("versorgung", [n for g in addon_export.KUERZEN_REIHENFOLGE for n in g])
        viele = [item(100 + i, "unter Mindest", bestand=3, name="Greater Fire Protection Potion %d" % i,
                      orte={("Tom Eiche-PvP", "tasche"): 3, ("Lager Dienst-PvP", "bank"): 2}) for i in range(addon_export.MAX_VERSORGUNG)]
        g = addon_export.groessen(dict(versorgung=self.liste(items=viele)))
        self.assertLessEqual(g["abschnitte"]["versorgung"]["bytes"], addon_export.ABSCHNITT_BUDGET["versorgung"])


class VersorgungInBaue(unittest.TestCase):
    def setUp(self):
        self.con, _, self.ordner = hilfe.neue_db("grob_versorgung")
        self.k = konfig_mit_spiel(self.ordner)
        hilfe.einlesen(self.con, self.k, T)

    def tearDown(self):
        hilfe.raeume_auf(self.con, self.ordner)

    def test_abschnitt_im_paket_und_lua(self):
        with mock.patch("handel.auswertung.versorgung.stand", return_value=stand(ITEMS)):
            d = addon_export.baue(self.con, self.k, T, zettel=None)
        self.assertEqual((d["schema"], d["addon_ab"]), (2, "0.26.0"))
        self.assertEqual([i["id"] for i in d["versorgung"]["items"]], [1, 2, 3, 4, 5, 7])
        zurueck = lua_tabelle.lies_globale(addon_export.als_lua(d))["RobsHandelDaten"]
        v = zurueck["versorgung"]
        self.assertEqual(v["profil"], "Krieger Tank")
        self.assertEqual(v["items"][1]["ohnePreis"], True)
        self.assertEqual(v["items"][2]["orte"][1], dict(n="Tom Eiche", t=3, b=1))

    def test_ohne_vorrat_fehlt_der_abschnitt(self):
        with mock.patch("handel.auswertung.versorgung.stand", side_effect=RuntimeError("kaputt")):
            d = addon_export.baue(self.con, self.k, T, zettel=None)
        self.assertNotIn("versorgung", d)
        self.assertIn("einkauf", d)


if __name__ == "__main__":
    unittest.main()
