r"""GROB-Bereich Listen (Welle 3, Ein Fenster EF4; addon\RobsHandel\GrobListen.lua): Strukturtests ohne Lua-Interpreter, im Stil von
test_grob_lager.

Geprueft: Syntax und Bloecke, keine Globalen, CreateFrame nur in Baue-Funktionen, kein OnUpdate, kein AH; geschrieben wird nur ueber
RH.Liste (ListenEdit.lua, tests\test_listen_edit.py), nie direkt ins Journal; Anmeldung am Dateiende ueber RH.GrobBereich mit den Reitern
aus Grob.lua, Neuzeichnen nur gedrosselt, eigene Texte in Deutsch und Englisch mit gleichen Platzhaltern, Paketfelder passen zu
addon_export, Listenfelder zur Sicht in Kern.lua, Charakterfelder zu Bestand.lua, benutzte Bausteine gibt es, keine Klassennamen,
Spalten und Zeilen passen in die Seitenflaeche.
"""

import re
import unittest

from handel import addon_installation
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import EXPORT, KLASSEN, funktionen, ohne_kommentare, sprachtabelle, text

DATEI = "GrobListen.lua"


def listen():
    return text(DATEI)


def teile():
    return dict(funktionen(ohne_kommentare(listen())))


class GrobListen(unittest.TestCase):
    def test_syntax_und_bloecke(self):
        roh = listen()
        p = pruefe(roh)
        self.assertEqual({n: z for n, z in p.global_gelesen.items() if n in p.lokal_irgendwo}, {})
        kern = ohne_text(roh)
        woerter = re.findall(r"\b(function|if|do|end|then|elseif|repeat|until|for|while)\b", kern)
        zahl = {w: woerter.count(w) for w in set(woerter)}
        self.assertEqual(zahl.get("end", 0), zahl.get("function", 0) + zahl.get("if", 0) + zahl.get("do", 0))
        self.assertEqual(zahl.get("then", 0), zahl.get("if", 0) + zahl.get("elseif", 0))
        self.assertEqual(zahl.get("do", 0), zahl.get("for", 0) + zahl.get("while", 0))          # kein freistehendes do ... end
        for auf, zu in ("()", "{}", "[]"):
            self.assertEqual(kern.count(auf), kern.count(zu), auf + zu)
        self.assertNotRegex(kern, r"!=|\+=|-=|\+\+|//|\bcontinue\b|\bgoto\b")

    def test_keine_globalen(self):
        p = pruefe(listen())
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())                     # RobsHandelDB wird nur gelesen
        kern = ohne_text(listen())
        self.assertNotRegex(kern, r"_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertNotRegex(listen(), r'CreateFrame\("\w+", "')                # kein globaler Rahmenname
        self.assertNotRegex(kern, r"RobsHandelDB\.\w+\s*=[^=]|db\.\w+\s*=[^=]")

    def test_create_frame_nur_in_baue_funktionen(self):
        stuecke = funktionen(ohne_kommentare(listen()))
        for funktion, abschnitt in stuecke:
            if "CreateFrame" in abschnitt:
                self.assertRegex(funktion.split(".")[-1], r"^Baue", funktion)
        self.assertNotIn("CreateFrame", stuecke[0][1])

    def test_kein_onupdate_und_nur_anzeige(self):
        kern = ohne_text(listen())
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|SecureActionButtonTemplate")
        self.assertNotRegex(kern, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell)")
        self.assertNotRegex(kern, r"RH\.daten\s*[.\[]")                       # Paket nur ueber GB.Daten
        # Kein direkter Journal-Eintrag, kein Dialog des AH-Fensters: Aenderungen gehen nur ueber RH.Liste (ListenEdit.lua)
        self.assertNotRegex(kern, r"ListenAenderung|RH\.Eintrag|OeffneDialog|PruefePreis|ZeigeImAH")
        schreibt = set(re.findall(r"RH\.Liste\.(\w+)\(", kern))
        self.assertEqual(schreibt & {"Neu", "Setze", "Entferne", "Abschliessen", "Loesche"}, {"Neu", "Setze", "Entferne", "Abschliessen", "Loesche"})
        edit = text("ListenEdit.lua")
        for f in schreibt:
            self.assertIn("function Liste.%s(" % f, edit, f)
        self.assertIn("KannSchreiben()", teile()["Anlegen"])                   # ohne ListenEdit.lua nur Anzeige

    def test_anmeldung_und_reiter(self):
        roh = listen()
        grob = text("Grob.lua")
        self.assertIn('{ "listen", { "listen_uebersicht", "ziel", "profile", "itemsuche", "charaktere" } },', grob)
        ende = roh[roh.rindex("if RH.GrobBereich then"):]
        self.assertIn('RH.GrobBereich("listen", BaueListen, ZeichneListen, { "BAG_UPDATE_DELAYED" })', ende)
        self.assertTrue(roh.rstrip().endswith("end"))
        z = teile()["ZeichneListen"]
        self.assertLess(z.index("GB.Kampf()"), z.index("reiter =="))
        for r in ("listen_uebersicht", "profile", "charaktere"):
            self.assertIn('reiter == "%s"' % r, z)
        for r in ("ziel", "itemsuche"):                                        # Welle 4: beide mit Inhalt
            self.assertIn('reiter == "%s"' % r, z)
        self.assertIn("ZeichneKommt(p, reiter)", z)                            # nur noch fuer Unbekanntes
        self.assertIn('RH.LF("kommt"', roh)

    def test_neuzeichnen_nach_listenaenderung_gedrosselt(self):
        roh = ohne_kommentare(listen())
        t = teile()
        # Nachhaken auf das Neuzeichnen des AH-Fensters, nur wenn RobsHandelDB.nr gewachsen ist, hoechstens einmal je NACHHAKEN
        self.assertIn('hooksecurefunc(RH, "Zeichne"', roh)
        g = t["ListenGeaendert"]
        self.assertIn("nachhakenGeplant or nr == gezeichnetNr or not rahmen or not rahmen:IsVisible()", g)
        self.assertIn("RH.Spaeter(NACHHAKEN, Nachhaken)", g)
        n = t["Nachhaken"]
        self.assertIn("not GB.Kampf()", n)
        self.assertIn("rahmen:IsVisible()", n)
        self.assertIn("gezeichnetNr = ", t["ZeichneListen"])
        self.assertEqual(re.findall(r'RH\.Bei\("(\w+)"', roh), [])              # Ereignisse nur ueber die Anmeldestelle
        # RH.Zeichne gibt es seit Paket 5 in Kern.lua beim Laden (Kern.lua steht in der TOC vor den GROB-Dateien); es plant nur
        # GROBs gedrosseltes Neuzeichnen, der Haken hier haengt dahinter.
        kern = text("Kern.lua")
        zeichne = kern[kern.index("function RH.Zeichne()"):kern.index("\nend\n", kern.index("function RH.Zeichne()"))]
        self.assertIn("RH.Grob.Plane()", zeichne)
        self.assertNotRegex(zeichne, r"CreateFrame|SetScript|C_Timer|ReloadUI")
        self.assertIn("db.nr = (db.nr or 0) + 1", text("Kern.lua"))                # jeder Eintrag (auch jede Listenaenderung) zaehlt nr hoch

    def test_texte_in_beiden_sprachen(self):
        roh = listen()
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        self.assertEqual(len(de), len(set(de)))
        self.assertEqual(set(de), set(en))
        self.assertIn('ort == "deDE"', roh)
        for k in de:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local DE = {"):roh.index("local EN = {")]).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local EN = {"):]).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
        kern = ohne_kommentare(roh)
        benutzt = set(re.findall(r'\bTF?\("(\w+)"[,)]', kern))
        benutzt |= {p + a for a in ("wagen", "vorrat", "wunsch") for p in ("art_", "erkl_")}           # T("art_" .. art), T("erkl_" .. art)
        felder = set(re.findall(r'"(\w+)"', re.search(r"(?s)local FELDER = \{(.*?)\}\s*\}", roh).group(1)))
        self.assertEqual(felder, {"min", "ziel", "max", "kauflimit", "notiz", "menge", "zielpreis"})
        benutzt |= {"f_" + f for f in felder}                                                         # TF("f_" .. feld, ...), T("f_notiz")
        benutzt |= {"w_" + w for w in re.findall(r"(\w+) = GB\.", re.search(r"local WIRKUNG_FARBE = \{(.*?)\}", roh, re.S).group(1))}
        benutzt |= {"w_vorrat_voll"}
        benutzt |= {"teil_" + x for x in re.findall(r'"(\w+)"', re.search(r"local TEILE = \{([^}]*)\}", roh).group(1))}
        benutzt |= {"zweck_" + x for x in re.findall(r'"(\w+)"', re.search(r"local ZWECKE = \{([^}]*)\}", roh).group(1))}   # T("zweck_" .. z)
        # Runde 2 der Exportfelder: T("topf_" .. name) im Budget, T("weg_" .. w) bei den Zutaten, T("beruf_" .. k) je Beruf
        # (Kennungen wie der Symbolsatz beruf_... in GrobSymbole.lua)
        benutzt |= {"topf_" + x for x in ("versorgung", "handel", "berufe")}
        benutzt |= {"weg_" + x for x in ("kaufen", "herstellen", "farmen", "beobachten")}
        symbole = set(re.findall(r'\["(beruf_\w+)"\]', text("GrobSymbole.lua")))
        self.assertEqual({k for k in de if k.startswith("beruf_") and k not in ("beruf_stufe", "beruf_stufe_offen")}, symbole)
        benutzt |= symbole
        # S4 Berufsvorlagen: T("bv_z_" .. ziel) je Vorlage, texte["bv_f_" .. code] je Fehlercode des Programms (berufsauftrag.py)
        benutzt |= {"bv_z_" + x for x in ("rang", "gold")}   # bv_z_300, bv_z_plus100: Schluessel mit Ziffern liest dieser Test nicht
        benutzt |= {"bv_f_" + x for x in ("unbekannt", "fertig", "kein_weg", "nichts", "budget", "unterbrochen", "fehler")}
        self.assertEqual(benutzt - set(de), set())
        self.assertEqual(set(de) - benutzt, set())                            # kein toter Text
        sprache = text("GrobSprache.lua")
        gemeinsam = set(sprachtabelle(sprache, "DE"))
        for k in set(re.findall(r'\bL\["(\w+)"\]', kern)) | set(re.findall(r'RH\.LF\("(\w+)"', kern)):
            self.assertIn(k, gemeinsam)
        for r in ("listen_uebersicht", "ziel", "profile", "itemsuche", "charaktere"):
            self.assertIn("reiter_" + r, gemeinsam)

    def test_spalten_passen(self):
        """S2d: Flaeche 760 x 500 (RH.Grob.Flaeche); die genaue Lage pruefen die Rauchtests in tests\\test_grob_listen_s2d.py."""
        roh = listen()
        zahl = lambda n: int(re.search(r"local %s = (-?\d+)" % n, roh).group(1))
        self.assertIn("return 760, 500", teile()["Flaeche"])
        self.assertIn("RH.Grob.Flaeche", teile()["Flaeche"])
        # Karte der Liste: Kacheln 42 + 8, "Alle Listen" (Kopf 14, Zeilen je 18, Fuss 18, Karte +32) + 8, darin Kopf/Itemfeld/Meldung,
        # die Zeilen und das Blaettern (20)
        karte = 500 - (zahl("KACHEL_HOCH") + zahl("ABSTAND")) - (14 + zahl("ALLE_ZEILEN") * 18 + 18 + 32) - zahl("ABSTAND")
        innen = karte - 26 - 6
        self.assertLessEqual(-zahl("ED_Y") + zahl("ED_ZEILEN") * zahl("ED_HOCH") + 2 + 20, innen)
        # Spalten einer Listenzeile: von rechts, ohne Ueberlappung, rechts bleiben 20 px fuer "x", der Name endet davor
        block = re.search(r"local SP_ED = \{(.*?)\n\}", roh, re.S).group(1)
        spalten = [(k, int(x), int(b)) for k, x, b in re.findall(r'\{ "(\w+)", (\d+), (\d+) \}', block)]
        self.assertEqual([k for k, _, _ in spalten], ["hast", "fehlt", "markt", "kosten"])
        rechts = None
        for k, x, b in spalten:
            if rechts is not None:
                self.assertLessEqual(x - b, rechts, k)                         # endet links von der naechsten (x zaehlt von rechts)
            rechts = x
        self.assertGreaterEqual(spalten[-1][1] - spalten[-1][2], 20 + 6)
        self.assertGreaterEqual(zahl("NAME_RECHTS"), spalten[0][1] + 6)
        # Geldregel D-G3: Betraege in Kacheln und Zeilen ueber GB.Geld, Limits genau (tests\test_geldregel_addon.py)
        self.assertIn("GB.Geld(kupfer)", teile()["Mindestens"])

    def test_paketfelder_aus_dem_export(self):
        kern = ohne_kommentare(listen())
        export = EXPORT.read_text(encoding="utf8")
        felder = set(re.findall(r'GB\.Daten\("(\w+)"\)', kern))
        # Welle 4: Itemsuche liest dazu versorgung, einkauf, raid, auftraege; Ziel liest listenZiele (handel/grobexport/luecken.py,
        # geprueft in tests/test_grob_luecken.py)
        # EF4: vorlagen liest jetzt GrobProfile.lua (tests\test_listen_edit.py)
        self.assertEqual(felder, {"erzeugt", "tooltip", "listenBestand", "charaktere", "versorgung", "einkauf", "raid", "auftraege",
                                  "listenZiele", "listenBudget", "berufVorlage"})
        felder.discard("listenZiele")
        # Runde 2 (doku\Spielfenster-Exportfelder-2026-12-03.md): listenBudget, listenZiele[].t, charaktere[].b, listen.listen[].reserve/.stand
        felder.discard("listenBudget")
        felder.discard("berufVorlage")                     # S4: handel\grobexporterufsvorlage.py (tests	est_berufsvorlage_spiel.py)
        self.assertIn('aus["listenBudget"] = lb', export)
        self.assertIn("aus = dict(t=t, reserve=", export)
        self.assertIn('e["b"] = je[e["s"]]', export)
        self.assertIn('aus["reserve"] = _kurz(p["reserve_wochen"])', export)
        self.assertIn('aus["stand"] = stand', export)
        luecken = (EXPORT.parent / "grobexport" / "luecken.py").read_text(encoding="utf8")
        self.assertIn("e = dict(id=nummer, b=", luecken)
        for f in felder:
            self.assertRegex(export, r"\b%s=" % f, f)
        # listenBestand: {item: dict(g, orte=[dict(n, t, b)])}
        self.assertIn("aus[n] = dict(g=gesamt, orte=je)", export)
        self.assertIn("tonumber(e.g)", kern)
        self.assertIn("o.n == ich", kern)
        # charaktere: s, k
        self.assertIn("dict(s=_text(c[\"schluessel\"], 80), k=", export)
        # Listenfelder wie im Export (listen) und in der Sicht (Kern.lua)
        for f in ("vorlage", "aktivitaet", "abende", "besitzer", "zweck", "frist", "fuer", "gekauft", "zustand", "unterwegs", "kauflimit",
                  "zielpreis", "gerechnet", "notiz"):
            self.assertRegex(export, r"\b%s=|[\[(, ]\"%s\"[\]),]" % (f, f), f)
        kernlua = text("Kern.lua")
        for f in ("l.vorlage", "l.aktivitaet", "l.abende", "l.wartet", "z.wartet", "s.gekauft", "s.wartet"):
            self.assertIn(f, kernlua, f)

    def test_charakterfelder_wie_bestand_lua(self):
        bestand = text("Bestand.lua")
        self.assertIn("z.ident = { zeit = time(), k = klasse, r = rasse, f = fraktion, s = stufe, g = gilde, gr = gildenRealm }", bestand)
        self.assertIn("z.gold = { zeit = time(), k = k }", bestand)
        self.assertIn("db.bestand[name]", bestand)
        c = ohne_text(teile()["Charaktere"])
        self.assertIn("ident.s", c)
        self.assertIn("ident.k", c)
        self.assertIn("z.gold.k", c)
        self.assertIn("db.bestand", c)

    def test_bausteine_und_rh_vorhanden(self):
        kern = ohne_kommentare(listen())
        bausteine = text("GrobBausteine.lua") + text("GrobSymbole.lua")             # GB.Sym steht im Symbolsatz
        for f in set(re.findall(r"\bGB\.(\w+)\(", kern)):
            self.assertIn("function GB.%s(" % f, bausteine, f)
        alle = "".join(text(n) for n in ("Kern.lua", "Grob.lua", "KaufLage.lua", "GrobSprache.lua"))   # Fenster.lua entfiel mit Paket 5 (RH.Zeichne jetzt in Kern.lua, RH.ListenLage in KaufLage.lua)
        for f in set(re.findall(r"\bRH\.(\w+)\(", kern)):
            self.assertRegex(alle, r"function RH\.%s\(" % f, f)

    def test_keine_klassennamen(self):
        self.assertIsNone(re.search(KLASSEN, listen()))

    def test_toc_wenn_eingetragen(self):
        toc = addon_installation.toc_dateien()
        if DATEI not in toc:
            self.skipTest("GrobListen.lua steht noch nicht in RobsHandel.toc")
        self.assertLess(toc.index("Grob.lua"), toc.index(DATEI))
        self.assertNotIn("Fenster.lua", toc)                                       # Paket 5: das alte AH-Fenster ist weg
        self.assertLess(toc.index("Kern.lua"), toc.index(DATEI))                   # RH.Zeichne gibt es dann schon


if __name__ == "__main__":
    unittest.main()
