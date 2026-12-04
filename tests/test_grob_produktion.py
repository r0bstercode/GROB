"""GROB-Bereich Produktion (Welle 4): Export handel\\grobexport\\produktion.py und addon\\RobsHandel\\GrobProduktion.lua.

Export: Felder und Kuerzel je Abschnitt (prodRezepte, prodChargen, prodWege, prodBeruf), Urteil in denselben Zweigen wie die Seite
(produktionseiten._handel_urteil), Deckel, Budget (zusammen hoechstens 40 000 Bytes, auch bei vollen Listen), ein Fehler kostet nur
seinen Abschnitt, Anmeldung in grobexport.
Lua (Strukturtests wie test_grob_lager): Syntax und Bloecke, keine Globalen, CreateFrame nur in Baue-Funktionen, kein OnUpdate und nur
Anzeige, Anmeldung am Dateiende, Texte in Deutsch und Englisch mit gleichen Platzhaltern, Lua liest nur Feldnamen, die der Export
schreibt, Felder aus Berufe.lua, keine Klassennamen.
"""

import re
import unittest
from unittest import mock

from handel import addon_export as ae
from handel import grobexport
from handel.grobexport import produktion as pr
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, funktionen, ohne_kommentare, sprachtabelle, text

DATEI = "GrobProduktion.lua"
T = 1764600000


class Markt:
    def zeile(self, schluessel):
        return dict(name="Ware " + str(schluessel), H=10, N=100)


def prod(**mehr):
    p = dict(name="Produkt", qualitaet=2, vq=0.5, vpt=3.0, min=None)
    p.update(mehr)
    return p


def rezept(i, **mehr):
    z = dict(bekannt=True, zauber=i, beruf="blacksmithing", rezept="Rezept %d" % i, produkt="i:%d" % (1000 + i), prod=prod(name="Ein ziemlich langer Produktname %d" % i),
             charaktere=["Tom--00B1C2D3"], mal=1, aus_lager=0, stueck=1, kosten=50000, netto=80000, potenzial=30000, fehlt=0, unbekannt=[], geschaetzt=0,
             verloren=0, ab_preis=55000, katalog=None)
    z.update(mehr)
    return z


def schluessel(lua_text, name):
    """Wie test_grob_fenster.sprachtabelle, aber auch Schluessel mit Ziffern (beruf_164, rez_info2)."""
    start = lua_text.index("local %s = {" % name)
    ende = lua_text.index("\n}", start)
    return re.findall(r'(?m)^\s*([a-z_0-9]+)\s*=\s*"', lua_text[start:ende])


def lua():
    return text(DATEI)


def lua_teil(name):
    return dict(funktionen(ohne_kommentare(lua())))[name]


def export_felder():
    """Schluessel, die das Exportmodul schreibt: dict(...)-Namen, e["..."]-Zuweisungen, _wert(e, "...") und die Kuerzel der Wege."""
    with open(pr.__file__, encoding="utf8") as f:
        quelle = f.read()
    felder = set(re.findall(r"\b(\w+)=", quelle)) | set(re.findall(r'\w\["(\w+)"\] = ', quelle)) | set(re.findall(r'_wert\(\w+, "(\w+)"', quelle))
    return felder | set(pr.WEG.values())


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

class Urteil(unittest.TestCase):
    def test_gleiche_zweige_wie_die_seite(self):
        from handel.fenster import produktionseiten as ps
        wort = {"lohnt": "lohnt", "lohnt nicht": "nicht", "zu klein": "klein", "Verkaufspreis prüfen": "pruefen", None: "offen"}
        faelle = {
            "kein_preis": rezept(1, netto=None, potenzial=None),
            "zutat": rezept(2, potenzial=None, unbekannt=["Erz"]),
            "minus": rezept(3, potenzial=-5),
            "klein": rezept(4, potenzial=9000),
            "selten": rezept(5, prod=prod(vq=0.1, vpt=0.5)),
            "billiger": rezept(6, prod=prod(min=40000)),
            "": rezept(7),
        }
        for grund, z in faelle.items():
            with self.subTest(grund):
                u, r, mehr = pr.urteil(z)
                self.assertEqual(r, grund)
                self.assertEqual(u, wort[ps._handel_urteil(z)[0]])
        self.assertEqual(pr.urteil(faelle["klein"])[2], dict(gr=10000))
        self.assertEqual(pr.urteil(faelle["selten"])[2], dict(vq=10, vpt=0.5))


class Rezepte(unittest.TestCase):
    def baue(self, zeilen):
        with mock.patch("handel.fenster.produktionseiten.rezepte_daten", return_value=zeilen), \
                mock.patch.object(pr, "_besitzer", return_value={"Tom--00B1C2D3": "Tom Eiche"}):
            return pr.rezepte(None, None, T, Markt())

    def test_felder_sortierung_und_zahlen(self):
        d = self.baue([rezept(1, potenzial=None, unbekannt=["Erz"]), rezept(2, potenzial=60000, mal=3, stueck=6, aus_lager=3, katalog={"x": 1}),
                       rezept(3, prod=prod(min=40000)), rezept(4, beruf="first-aid", potenzial=-1, fehlt=2), dict(rezept(5), produkt="i:5::1")])
        self.assertEqual(d["anzahl"], 5)
        self.assertEqual(d["zahl"], dict(lohnt=2, klein=0, nicht=1, pruefen=1, offen=1))
        self.assertEqual(d["ausLager"], 1)
        self.assertEqual(d["lohntSumme"], 90000)
        self.assertEqual([x["id"] for x in d["items"]], [1002, 1003, 1004, 1001])             # nach Potenzial, offen zuletzt, Variante ohne Nummer weg
        a, b, c, e = d["items"]
        self.assertEqual((a["u"], a["n"], a["m"], a["al"], a["eig"], a["wer"], a["l"]), ("lohnt", 6, 3, 3, True, ["Tom Eiche"], 164))
        self.assertNotIn("r", a)
        self.assertNotIn("ab", a)                                                              # Mindestpreis nur fuer "billiger"
        self.assertEqual((b["u"], b["r"], b["ab"], b["min"]), ("pruefen", "billiger", 55000, 40000))
        self.assertEqual((c["u"], c["r"], c["f"], c["l"]), ("nicht", "minus", 2, 129))
        self.assertEqual((e["u"], e["r"], e["ohne"]), ("offen", "zutat", ["Erz"]))
        self.assertNotIn("p", e)

    def test_deckel_und_leer(self):
        d = self.baue([rezept(i) for i in range(pr.MAX_REZEPTE + 30)])
        self.assertEqual(len(d["items"]), pr.MAX_REZEPTE)
        self.assertEqual(d["anzahl"], pr.MAX_REZEPTE + 30)
        self.assertIsNone(self.baue([]))


def charge(i, **mehr):
    c = dict(id=i, produkt="i:%d" % (500 + i), stueck=10, verkauft=4, erloes=40000, ueberschuss=9000, rest=6, gebunden=20000, storniert=None,
             status="teilweise verkauft", zeit=T - i, entscheidung=dict(alternativ=30000, zukauf=5000, vorteil=7000))
    c.update(mehr)
    return c


def produkt(i, pot=1000, **mehr):
    x = dict(produkt="i:%d" % (700 + i), absatz=dict(stueck=8, je_woche=2.333, median_preis=15000), im_lager=1, in_auktion=2, moeglich=3, vorschlag=2,
             plan=dict(name="Produkt %d" % i, vorteil=pot) if pot is not None else None)
    x.update(mehr)
    return x


class Chargen(unittest.TestCase):
    def baue(self, produkte, liste):
        with mock.patch("handel.auswertung.chargen.produkte", return_value=produkte), mock.patch("handel.auswertung.chargen.liste", return_value=liste):
            return pr.chargenliste(None, None, T, Markt())

    def test_felder_und_reihenfolge(self):
        d = self.baue([produkt(1, 500), produkt(2, None), produkt(3, 9000)],
                      [charge(3, status="verkauft", rest=0, verkauft=10), charge(2), charge(1, storniert=T, status="storniert", verkauft=0)])
        self.assertEqual((d["angelegt"], d["offen"], d["mitVerkauf"], d["gebunden"], d["ueberschuss"], d["produkteAlle"]), (3, 1, 2, 20000, 18000, 3))
        self.assertEqual([c["nr"] for c in d["chargen"]], [2, 3, 1])                         # laufende zuerst, storniert zuletzt
        c = d["chargen"][0]
        self.assertEqual((c["id"], c["n"], c["v"], c["ein"], c["s"], c["erl"], c["ue"], c["geb"], c["erw"]), (502, 10, 4, 35000, "teilweise", 40000, 9000, 20000, 7000))
        self.assertNotIn("erl", d["chargen"][2])
        self.assertEqual(d["chargen"][2]["s"], "storniert")
        self.assertEqual([x["id"] for x in d["produkte"]], [703, 701, 702])                  # nach Potenzial, ohne Plan zuletzt
        x = d["produkte"][0]
        self.assertEqual((x["verk"], x["woche"], x["best"], x["mgl"], x["vs"], x["mitte"], x["p"]), (8, 2.3, 3, 3, 2, 15000, 9000))

    def test_deckel_und_leer(self):
        d = self.baue([produkt(i) for i in range(40)], [charge(i) for i in range(30)])
        self.assertEqual((len(d["produkte"]), len(d["chargen"])), (pr.MAX_PRODUKTE, pr.MAX_CHARGEN))
        self.assertIsNone(self.baue([], []))


WEG = dict(item_id=13445, schluessel="i:13445", name="Elixir of Greater Defense", qualitaet=1, je_woche=3.0, gebunden=False, urteil="kaufen",
           wege=[dict(art="kaufen", kosten_je_woche=4395, gesamt_je_woche=4395, zeit_je_woche_min=None, beleg="geschätzt"),
                 dict(art="herstellen lassen", kosten_je_woche=8511, gesamt_je_woche=8511, zeit_je_woche_min=None, beleg="Vermutung"),
                 dict(art="farmen", kosten_je_woche=2562, gesamt_je_woche=343903, zeit_je_woche_min=248.4, beleg="Vermutung")])


class Wege(unittest.TestCase):
    def test_felder(self):
        d = pr.wegeliste(dict(wert=168927), [WEG, dict(WEG, item_id=None, schluessel="Fisch", urteil="herstellen lassen", gebunden=True, wege=[])])
        self.assertEqual((d["stunde"], d["anzahl"]), (168927, 2))
        a, b = d["items"]
        self.assertEqual((a["id"], a["wo"], a["u"]), (13445, 3.0, "kaufen"))
        self.assertEqual(a["w"], dict(k=dict(b="s", g=4395, kw=4395), l=dict(b="v", g=8511, kw=8511), f=dict(b="v", g=343903, kw=2562, z=248)))
        self.assertNotIn("id", b)
        self.assertEqual((b["u"], b["geb"], b["w"]), ("lassen", True, {}))

    def test_deckel_und_leer(self):
        d = pr.wegeliste(dict(wert=None), [WEG] * 50)
        self.assertEqual(len(d["items"]), pr.MAX_WEGE)
        self.assertNotIn("stunde", d)
        self.assertIsNone(pr.wegeliste(None, []))


def schritt(von, bis, weg="bekannt", fix=0):
    return dict(von=von, bis=bis, rezept=dict(name="Rezept %d" % von, produkt="i:%d" % (2000 + von), weg=weg, fix=fix), farben=["orange", "grün"],
                herstellungen=dict(gut=bis - von, erwartet=bis - von + 2, schlecht=bis - von + 5), je_punkt=404)


class Beruf(unittest.TestCase):
    def test_level(self):
        sicht = [dict(schluessel="Tom Eichenlaub-PvP", name="Tom Eichenlaub", berufe={"Alchemy": (1, 75), "Fishing": (292, 300), "Mining": (300, 300)})]
        erg = dict(schritte=[schritt(10, 15), schritt(15, 55, "lehrer", 50)] + [schritt(55 + i, 56 + i) for i in range(5)], kosten=dict(gut=1, erwartet=2, schlecht=3),
                   herstellungen=dict(erwartet=80), luecken=[1, 2, 3], lernen=[dict(name="x")])
        rechne = mock.Mock(return_value=erg)
        with mock.patch("handel.sammler.charaktere.sicht", return_value=sicht), \
                mock.patch("handel.auswertung.berufleveln.berufe", return_value=[("alchemy", 196), ("mining", 18)]), \
                mock.patch("handel.auswertung.berufleveln.rechne", rechne):
            d = pr.levelliste(None, None, T, Markt())
        rechne.assert_called_once()
        self.assertEqual(rechne.call_args[0][3:7], ("alchemy", 1, 75, "Tom Eichenlaub-PvP"))   # Fishing: keine Rezepte, Mining: Hoechstrang
        e, = d
        self.assertEqual((e["c"], e["l"], e["r"], e["mx"], e["bis"], e["k"], e["kg"], e["ks"], e["n"], e["lu"], e["lu1"], e["neu"], e["mehr"]),
                         ("Tom Eichenlaub", 171, 1, 75, 75, 2, 1, 3, 80, 3, 1, 1, 3))
        self.assertEqual(len(e["s"]), pr.MAX_SCHRITTE)
        s = e["s"][1]
        self.assertEqual((s["v"], s["bis"], s["id"], s["w"], s["x"], s["f"], s["f2"], s["h"], s["jp"]), (15, 55, 2015, "lehrer", 50, "orange", "gruen", 42, 404))
        self.assertNotIn("x", e["s"][0])
        self.assertNotIn("name", s)                                                            # Name kommt vom Client (Produkt)
        erg["schritte"] = [dict(schritt(1, 2), farben=["gelb"])]
        erg["schritte"][0]["rezept"]["produkt"] = None
        s, = pr._schritte(erg)
        self.assertEqual((s["f"], s["name"]), ("gelb", "Rezept 1"))
        self.assertNotIn("f2", s)
        self.assertNotIn("id", s)

    def test_fehlt(self):
        rez = dict(items=[dict(item_id=13510, name="Flask of the Titans", beruf="alchemy", fertigkeit=300, je_woche=4.0, ersparnis_je_woche=47912,
                               ersparnis_je_stueck=11978, rezept_preis=822999, rezept_item=dict(item_id=13519, name="Recipe"), amortisation_wochen=17.177,
                               rezept_quelle="ah", preise_fehlen=[]),
                          dict(item_id=None, schluessel="i:9", name="Suppe", beruf="cooking", fertigkeit=None, je_woche=2, ersparnis_je_woche=None,
                               rezept_item=None, rezept_quelle="unbekannt", preise_fehlen=["Fisch"])] * 10,
                   berufe=[dict(beruf="alchemy", fertigkeit=300, ersparnis_je_woche=191565, rezepte_preis=None, items=["a", "b"])] * 9)
        items, berufe = pr.fehltliste(rez)
        self.assertEqual((len(items), len(berufe)), (pr.MAX_FEHLT, pr.MAX_BERUFE))
        a, b = items[:2]
        self.assertEqual((a["id"], a["l"], a["fert"], a["wo"], a["spart"], a["sps"], a["rp"], a["rid"], a["am"], a["rq"]),
                         (13510, 171, 300, 4.0, 47912, 11978, 822999, 13519, 17.2, "ah"))
        self.assertEqual((b["id"], b["l"], b["rq"], b["ohne"]), (9, 185, "unbekannt", 1))
        self.assertNotIn("spart", b)
        self.assertEqual(berufe[0], dict(l=171, fert=300, spart=191565, n=2))
        self.assertEqual(pr._beruf_felder("Poisons"), dict(l=40))
        self.assertEqual(pr._beruf_felder("jewelcrafting"), dict(b="Jewelcrafting"))


class Abschnitte(unittest.TestCase):
    def test_budget_und_anmeldung(self):
        self.assertIn("produktion", grobexport.MODULE)
        self.assertEqual(set(pr.BUDGET), {"prodRezepte", "prodChargen", "prodWege", "prodBeruf"})
        self.assertLessEqual(sum(pr.BUDGET.values()), 40000)
        for n in pr.BUDGET:
            self.assertEqual(ae.ABSCHNITT_BUDGET[n], pr.BUDGET[n])
        kuerzbar = {n for g in ae.KUERZEN_REIHENFOLGE for n in g}
        self.assertFalse(kuerzbar & set(pr.BUDGET))

    def test_fehler_kostet_nur_den_abschnitt(self):
        kontext = dict(markt=Markt(), posten=[], runden=[])
        with mock.patch.object(pr, "rezepte", side_effect=RuntimeError("kaputt")), \
                mock.patch.object(pr, "chargenliste", return_value=dict(angelegt=0)), \
                mock.patch.object(pr, "_beschaffung", return_value=(None, dict(wert=1), [WEG])), \
                mock.patch.object(pr, "levelliste", side_effect=RuntimeError("kaputt")), \
                mock.patch("handel.auswertung.beschaffung.rezept_lohnt", return_value=dict(items=[], berufe=[dict(beruf="alchemy", items=[])])):
            d = pr.abschnitte(None, None, T, kontext)
        self.assertEqual(set(d), {"prodChargen", "prodWege", "prodBeruf"})
        self.assertEqual(set(d["prodBeruf"]), {"berufe"})
        with mock.patch.object(pr, "rezepte", return_value=None), mock.patch.object(pr, "chargenliste", return_value=None), \
                mock.patch.object(pr, "_beschaffung", side_effect=RuntimeError("kaputt")), mock.patch.object(pr, "levelliste", return_value=[]), \
                mock.patch("handel.auswertung.beschaffung.rezept_lohnt", return_value=dict(items=[], berufe=[])):
            self.assertEqual(pr.abschnitte(None, None, T, kontext), {})

    def test_groesse_voller_abschnitte(self):
        lang = "Ein ziemlich langer Itemname, der gekuerzt wird"
        with mock.patch("handel.fenster.produktionseiten.rezepte_daten",
                        return_value=[rezept(i, prod=prod(name=lang, min=10 ** 7), charaktere=["A--1", "B--2", "C--3"], unbekannt=["x" * 40] * 3, mal=9, fehlt=4,
                                             aus_lager=9, katalog={1: 1}) for i in range(300)]), \
                mock.patch.object(pr, "_besitzer", return_value={}):
            rez = pr.rezepte(None, None, T, Markt())
        with mock.patch("handel.auswertung.chargen.produkte", return_value=[produkt(i, plan=dict(name=lang, vorteil=123456)) for i in range(60)]), \
                mock.patch("handel.auswertung.chargen.liste", return_value=[charge(i, produkt="i:12345") for i in range(60)]):
            ch = pr.chargenliste(None, None, T, type("M", (), {"zeile": lambda self, s: dict(name=lang)})())
        wege = pr.wegeliste(dict(wert=123456), [dict(WEG, name=lang, wege=WEG["wege"] + [dict(art="herstellen", kosten_je_woche=10 ** 7, gesamt_je_woche=10 ** 7,
                                                                                                  zeit_je_woche_min=None, beleg="gemessen")])] * 60)
        erg = dict(schritte=[schritt(i, i + 1, "ah", 123456) for i in range(10)], kosten=dict(gut=10 ** 7, erwartet=10 ** 7, schlecht=10 ** 7),
                   herstellungen=dict(erwartet=999), luecken=[5], lernen=[1])
        for s in erg["schritte"]:
            s["rezept"]["name"] = lang
        sicht = [dict(schluessel="C%d" % i, name="Charakter Langname %d" % i, berufe={"Alchemy": (1, 75), "Tailoring": (1, 75)}) for i in range(6)]
        with mock.patch("handel.sammler.charaktere.sicht", return_value=sicht), \
                mock.patch("handel.auswertung.berufleveln.berufe", return_value=[("alchemy", 1), ("tailoring", 1)]), \
                mock.patch("handel.auswertung.berufleveln.rechne", return_value=erg):
            level = pr.levelliste(None, None, T, Markt())
        rez_fehlt = dict(items=[dict(item_id=13510, name=lang, beruf="alchemy", fertigkeit=300, je_woche=12.5, ersparnis_je_woche=4791200, ersparnis_je_stueck=1197800,
                                     rezept_preis=82299900, rezept_item=dict(item_id=13519), amortisation_wochen=17.177, rezept_quelle="ah", preise_fehlen=["a"])] * 30,
                         berufe=[dict(beruf="leatherworking", fertigkeit=300, ersparnis_je_woche=19156500, rezepte_preis=125078100, items=["a"] * 9)] * 9)
        fehlt, berufe = pr.fehltliste(rez_fehlt)
        g = ae.groessen(dict(prodRezepte=rez, prodChargen=ch, prodWege=wege, prodBeruf=dict(level=level, fehlt=fehlt, berufe=berufe)))["abschnitte"]
        for n in pr.BUDGET:
            self.assertLessEqual(g[n]["bytes"], pr.BUDGET[n], n)


# ---------------------------------------------------------------------------
# Lua
# ---------------------------------------------------------------------------

class GrobProduktion(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        roh = lua()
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
        self.assertNotRegex(kern, r"(?m)^\s*do\s*$")                                       # keine freistehenden do-Bloecke

    def test_keine_globalen(self):
        p = pruefe(lua())
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())                                   # RobsHandelDB wird nur gelesen
        kern = ohne_text(lua())
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertNotRegex(lua(), r'CreateFrame\("\w+", "')

    def test_create_frame_nur_in_baue_funktionen(self):
        teile = funktionen(ohne_kommentare(lua()))
        for funktion, abschnitt in teile:
            if "CreateFrame" in abschnitt or "CreateFontString" in abschnitt:
                self.assertRegex(funktion.split(".")[-1], r"^Baue", funktion)
        self.assertNotIn("CreateFrame", teile[0][1])

    def test_kein_onupdate_und_nur_anzeige(self):
        kern = ohne_text(lua())
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|C_TradeSkillUI|DoTradeSkill|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate")
        self.assertNotRegex(kern, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell)")
        self.assertNotRegex(kern, r"RH\.daten\s*[.\[]")                                    # Paket nur ueber GB.Daten
        self.assertNotIn("RH.Bei(", kern)                                                  # gezeichnet wird beim Oeffnen und Wechseln

    def test_anmeldung_und_reiter(self):
        roh = lua()
        self.assertTrue(roh.rstrip().endswith('RH.GrobBereich("produktion", BaueProduktion, ZeichneProduktion)\nend'))
        self.assertIn('{ "produktion", { "rezepte", "chargen", "kaufen_oder_herstellen", "rezept_oder_beruf" } },', text("Grob.lua"))
        z = lua_teil("ZeichneProduktion")
        for r in ("rezepte", "chargen", "kaufen_oder_herstellen"):
            self.assertIn('reiter == "%s"' % r, z)
        for f in ("ZeichneRezepteLokal(p)", "ZeichneBerufLokal(p)", 'Kommt(p, T("kommt_chargen"))', 'Kommt(p, T("kommt_wege"))'):
            self.assertIn(f, z)                                                            # ohne Paket: was das Addon weiss, sonst ruhig "kommt"

    def test_texte_in_beiden_sprachen(self):
        roh = lua()
        de, en = schluessel(roh, "DE"), schluessel(roh, "EN")
        self.assertEqual(len(de), len(set(de)))
        self.assertEqual(set(de), set(en))
        self.assertIn('ort == "deDE"', roh)
        teil_de, teil_en = roh[roh.index("local DE = {"):roh.index("local EN = {")], roh[roh.index("local EN = {"):]
        for k in de:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_de).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, teil_en).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
        kern = ohne_kommentare(roh)
        benutzt = set(re.findall(r'\bTF?\("(\w+)"[,)]', kern))
        plan = re.search(r"(?ms)^local PLAN = \{(.*?)^\}", kern).group(1)
        benutzt |= set(re.findall(r'\{ "(\w+)", "\w+"', plan)) | set(re.findall(r'tipp = "(\w+)"', plan))   # Spaltenkoepfe und Kurzinfos
        benutzt |= {x for x in re.findall(r'"(f_\w+)"', re.search(r"(?m)^local MINDEST = (.*)$", kern).group(1))}
        # zusammengesetzte Schluessel: Urteile, Stand, Wege, Belege, Lernen, Farben, Berufe
        benutzt |= {"u_" + u for u in ("lohnt", "klein", "nicht", "pruefen", "offen")} | {"s_" + s for s in pr.STAND.values()}
        benutzt |= {"w_" + w for w in pr.WEG_URTEIL.values()} | {"weg_" + w for w in pr.WEG.values()} | {"b_" + b for b in set(pr.BELEG.values())}
        benutzt |= {"l_" + w for w in pr.LERNEN} | {"f_" + f for f in pr.FARBE.values()} | {"fe_nicht", "fe_unbekannt"}
        from handel.sammler import eigen_rezepte
        benutzt |= {"beruf_%d" % l for l in eigen_rezepte.LINIE}
        self.assertEqual(benutzt - set(de), set())
        gemeinsam = set(sprachtabelle(text("GrobSprache.lua"), "DE"))
        for k in set(re.findall(r'\bL\["(\w+)"\]', kern)) | set(re.findall(r'RH\.LF\("(\w+)"', kern)):
            self.assertIn(k, gemeinsam)
        for r in ("rezepte", "chargen", "kaufen_oder_herstellen", "rezept_oder_beruf"):
            self.assertIn("reiter_" + r, gemeinsam)

    def test_urteile_und_gruende_wie_der_export(self):
        roh = lua()
        for u in ("lohnt", "klein", "nicht", "pruefen", "offen"):
            self.assertIn("  u_%s = " % u, roh)
        with open(pr.__file__, encoding="utf8") as f:
            quelle = f.read()
        gruende = set(re.findall(r'return "\w+", "(\w+)"', quelle)) - {""}
        grund = lua_teil("RezeptGrund")
        for r in gruende:
            self.assertIn('r == "%s"' % r, grund)
            self.assertIn("  r_%s = " % r, roh)
        for s in pr.STAND.values():
            self.assertIn("%s = GB." % s, re.search(r"local STAND_FARBE = \{([^}]*)\}", roh).group(1))

    def test_lua_liest_nur_exportierte_felder(self):
        felder = export_felder()
        kern = ohne_kommentare(lua())
        self.assertEqual(set(re.findall(r'GB\.Daten\("(\w+)"\)', kern)), {"erzeugt", "prodRezepte", "prodChargen", "prodWege", "prodBeruf"})
        for name in ("RezeptGrund", "RezeptTipp", "ZeichneRezepte", "ChargeTipp", "ProduktTipp", "ZeichneChargen", "WegZelle", "WegeTipp", "ZeichneWege",
                     "Farben", "Lernen", "LevelZeilen", "FehltTipp", "ZeichneBeruf", "BerufKacheln", "BerufZeilenText", "BerufSchluessel",
                     "RezeptPasst", "BaueFilter"):
            gelesen = set(re.findall(r"\b(?:x|d|c|e|s|y|zahl|w)\.(\w+)", ohne_text(lua_teil(name))))
            self.assertEqual(gelesen - felder, set(), name)

    def test_felder_aus_berufe_lua(self):
        berufe = text("Berufe.lua")
        self.assertIn("RobsHandelDB.berufe[<Charaktername>][<Beruf, wie der Client ihn nennt>]", berufe)
        for f in ("--     linie ", "--     rang, max, zeit ", "--     rezepte               Liste { zauber, name, item, min, max, farbe", "--     rzeit "):
            self.assertIn(f, berufe)
        for f in ("optimal = \"orange\"", "medium = \"yellow\"", "easy = \"green\"", "trivial = \"grey\""):
            self.assertIn(f, berufe)
        lokal = ohne_text(lua_teil("Lokal"))
        self.assertEqual(set(re.findall(r"\be\.(\w+)", lokal)), {"rezepte", "linie", "rzeit", "zeit", "rang", "max"})
        self.assertEqual(set(re.findall(r"\br\.(\w+)", lokal)), {"item", "name", "farbe"})
        self.assertIn("db.berufe", lua())

    def test_spaltenplan_in_der_flaeche(self):
        """S2d: Tabellen (GB.BaueTabelle) in der Flaeche 760 x 500; ohne weg-Spalten bleiben dem Namen mindestens 180 px (ITEM_MIN),
        Koepfe mit 6,5 px je Zeichen (Englisch und Deutsch) passen in ihre Spalte. Lage und Zellen: tests\\test_grob_s2d_handeln_produktion.py."""
        roh = lua()
        self.assertIn("local FLAECHE_W, FLAECHE_H = 760, 500", roh)
        self.assertIn("local ITEM_MIN = 180", roh)
        self.assertIn("RH.Grob.Flaeche", roh)
        teil_de, teil_en = roh[roh.index("local DE = {"):roh.index("local EN = {")], roh[roh.index("local EN = {"):]
        plan = re.search(r"(?ms)^local PLAN = \{(.*?)^\}", ohne_kommentare(roh)).group(1)
        tabellen = re.findall(r"(?ms)^  (\w+) = \{(.*?)^  \},", plan)
        self.assertEqual({t for t, _ in tabellen}, {"rezepte", "rezepte_bl", "eigen", "lokal", "chargen", "produkte", "wege", "fehlt", "lernen",
                                                    "berufe"})
        for name, inhalt in tabellen:
            spalten = re.findall(r'(?m)^    \{ "(\w+)", "(\w+)"(?:, (\d+))?(.*)\},$', inhalt)
            with self.subTest(name):
                self.assertEqual(sum(1 for _, _, b, _ in spalten if not b), 1)
                bleiben = [int(b) for _, _, b, rest in spalten if b and "weg" not in rest]
                self.assertGreaterEqual(760 - 16 - sum(bleiben) - 6 * len(bleiben), 180)
                for k, _, b, rest in spalten:
                    if b and "kompakt" not in rest:                    # kompakte Spalte (nur Symbol): Titel in der Kurzinfo
                        for teil in (teil_de, teil_en):
                            wort = re.search(r'(?m)^  %s = "(.*)",$' % k, teil).group(1)
                            self.assertLessEqual(len(wort) * 6.5, int(b), (name, k, wort))
        # Woerter wie die Seite (Abschnitt 8): Potenzial statt Marge, "je Woche", "Herstellen lassen"
        for k, wort in (("sp_potenzial", "Potenzial"), ("sp_woche", "je Woche"), ("sp_lassen", "Herstellen lassen"), ("w_lassen", "Herstellen lassen"),
                        ("sp_kosten", "Kosten")):
            self.assertIn('  %s = "%s",' % (k, wort), teil_de)
        self.assertNotIn("Marge", teil_de)
        self.assertNotIn("machen lassen", teil_de)

    def test_bausteine_und_rh_vorhanden(self):
        kern = ohne_kommentare(lua())
        bausteine = text("GrobBausteine.lua")
        for f in set(re.findall(r"\bGB\.(\w+)\(", kern)):
            self.assertIn("function GB.%s(" % f, bausteine, f)
        alle = "".join(text(n) for n in ("Kern.lua", "Grob.lua", "KaufLage.lua", "GrobSprache.lua"))   # Fenster.lua entfiel mit Paket 5 (RH.Zeichne jetzt in Kern.lua, RH.ListenLage in KaufLage.lua)
        for f in set(re.findall(r"\bRH\.(\w+)\(", kern)):
            self.assertRegex(alle, r"function RH\.%s\(" % f, f)

    def test_keine_klassennamen(self):
        self.assertIsNone(re.search(KLASSEN, lua()))


if __name__ == "__main__":
    unittest.main()
