"""Erfolgsquote im Spiel (Welle 7): Export handel\\grobexport\\erfolgsquote.py und der Reiter Analysen › Erfolgsquote in GrobAnalysen.lua.

Export: Felder und Kuerzel aus erfolgsquote.stand, Quote in ganzen Prozent wie die Seite (round), Namen in der Spielsprache, Kacheln der
Umsetzung (uj, ua, uq) wie _reiter_erfolg, Deckel (schlimmster Fall unter dem Budget, Umsetzung faellt zuerst), gleiche Daten -> gleiche
Bytes, leere Datenbank -> kein Abschnitt, ein Fehler kostet nur den Abschnitt.
Lua (mit lua5.1, sonst uebersprungen): Rauchtest mit den Attrappen aus tests\\test_grob_bereiche_ags.py in Deutsch und Englisch (6,5 px
je Zeichen): Kacheln (eine Reihe, nicht gekuerzt), Karten und Tabellen in 760 x 500 ohne Ueberlappung, Spaltenkoepfe passen, Zeichnen
baut nichts neu, im Kampf nichts; mit und ohne Abschnitt (dann ein ruhiger Satz). Lua liest nur Feldnamen, die der Export schreibt.
"""

import re
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from handel import addon_export as ae
from handel import sprache
from handel.auswertung import erfolgsquote as eq
from handel.grobexport import erfolgsquote as ge
from tests import hilfe
from tests.test_grob_bereiche_ags import HARNESS
from tests.test_grob_fenster import QUELLE, ohne_kommentare, sprachtabelle, text
from tests.test_grob_kalender import LUA

JETZT = 1796400000


def art(schluessel, **werte):
    r = eq._leer(schluessel)
    r.update(werte)
    r["quote"] = eq.quote(r["richtig"], r["faelle"])
    if r["getan_faelle"] is not None:
        r["getan_quote"] = eq.quote(r["getan_richtig"], r["getan_faelle"])
    return r


def um(schluessel, name, empfohlen, ja, teilweise, nein, offen):
    x = dict(art=schluessel, name=name, empfohlen=empfohlen, ja=ja, teilweise=teilweise, nein=nein, offen=offen, erster=None, letzter=None)
    x["abgeschlossen"] = ja + teilweise + nein
    x["quote"] = eq.quote(ja + teilweise, x["abgeschlossen"])
    return x


def stand(arten=None, umsetzung=None):
    if arten is None:
        arten = [art(a[0]) for a in eq.ARTEN]
    return dict(arten=arten, umsetzung=umsetzung or [], unklar=224, seit=JETZT - eq.TAGE * 86400, tage=eq.TAGE, min_faelle=eq.MIN_FAELLE)


def beispiel():
    """Wie Robs Daten am 04.12.2026: die Engine noch offen, Investition und Chancen mit Quote, Eingestellt nur getan."""
    arten = []
    for a in eq.ARTEN:
        k = a[0]
        if k == "investition":
            arten.append(art(k, empfohlen=53, faelle=17, richtig=11, offen=36, naechster=JETZT + 3600))
        elif k == "chance":
            arten.append(art(k, empfohlen=177, faelle=81, richtig=72, offen=96, naechster=JETZT + 7200, nicht_messbar=3))
        elif k == "eingestellt":
            arten.append(art(k, getan_faelle=13, getan_richtig=13, offen=7, naechster=JETZT + 600))
        else:
            arten.append(art(k, empfohlen=142, offen=142, naechster=JETZT + 86400))
    umsetzung = [um("einstellen", "Am AH einstellen", 356, 22, 0, 55, 279), um("kaufen", "Kaufen", 314, 25, 11, 240, 38),
                 um("herstellen", "Herstellen", 264, 0, 0, 258, 6)]
    return stand(arten, umsetzung)


class Export(unittest.TestCase):
    def test_felder_und_kuerzel(self):
        with sprache.mit_sprache("en"):
            a = ge.abschnitt(beispiel())
        self.assertEqual((a["v"], a["t"], a["mf"], a["un"]), (1, eq.TAGE, eq.MIN_FAELLE, 224))
        self.assertEqual([z["k"] for z in a["a"]], [x[0] for x in eq.ARTEN])           # Reihenfolge der Seite
        je = {z["k"]: z for z in a["a"]}
        self.assertEqual(je["investition"], dict(k="investition", n="Craft (investment)", w="inv", e=53, f=17, r=11, q=65, o=36, nx=JETZT + 3600))
        self.assertEqual(je["chance"]["q"], 89)
        self.assertEqual(je["chance"]["nm"], 3)
        self.assertEqual(je["einstellen"], dict(k="einstellen", n="Post", w="engine", e=142, f=0, r=0, gf=0, gr=0, o=142, nx=JETZT + 86400))
        self.assertNotIn("q", je["einstellen"])                                           # unter MIN_FAELLE keine Quote
        self.assertEqual(je["eingestellt"], dict(k="eingestellt", n="Posted and sold", w="addon", gf=13, gr=13, gq=100, o=7, nx=JETZT + 600))
        self.assertEqual(a["u"][1], dict(k="kaufen", n="Buy", e=314, j=25, tw=11, nn=240, o=38, q=13))
        self.assertNotIn("tw", a["u"][0])
        # Kachel "Von dir umgesetzt" wie _reiter_erfolg: (22 + 25 + 11) von (77 + 276 + 258)
        self.assertEqual((a["uj"], a["ua"], a["uq"]), (58, 611, round(58 / 611 * 100)))
        with sprache.mit_sprache("de"):
            de = ge.abschnitt(beispiel())
        self.assertEqual([z["n"] for z in de["a"]], [x[1] for x in eq.ARTEN])           # deutsch die Namen der Seite
        self.assertEqual(de["u"][0]["n"], "Am AH einstellen")

    def test_namen_fuer_alle_arten(self):
        self.assertEqual(set(ge.NAMEN), {x[0] for x in eq.ARTEN})
        from handel.auswertung import historie
        self.assertEqual(set(ge.UMSETZUNG_NAMEN), set(historie.ART_NAME))
        self.assertEqual(set(ge.MESSWEG), {x[2] for x in eq.ARTEN})
        self.assertLessEqual(len(historie.ART_NAME), ge.MAX_UMSETZUNG)

    def test_quote_wie_die_seite(self):
        """Die Seite schreibt "%d %%" % round(q * 100) (Python rundet .5 zur geraden Zahl); der Export liefert genau diese Zahl."""
        for richtig, faelle in ((1, 8), (3, 8), (5, 8), (7, 8), (11, 17), (0, 5), (5, 5)):
            q = eq.quote(richtig, faelle)
            self.assertEqual(ge._prozent(q), int("%d" % round(q * 100)), (richtig, faelle))
        self.assertIsNone(ge._prozent(None))

    def test_gleiche_daten_gleiche_bytes(self):
        for s in ("de", "en"):
            with sprache.mit_sprache(s):
                eins = ae._lua(ge.abschnitt(beispiel()))
                zwei = ae._lua(ge.abschnitt(beispiel()))
            self.assertEqual(eins, zwei)
        with sprache.mit_sprache("de"):
            de = ae._lua(ge.abschnitt(beispiel()))
        self.assertNotEqual(de, eins)                                                       # nur die Namen sind anders
        self.assertEqual(re.sub(r'n = "[^"]*"', "", de), re.sub(r'n = "[^"]*"', "", eins))

    def test_schlimmster_fall_unter_budget(self):
        """Alle Arten mit allen Feldern und riesigen Zahlen (gekappt), dazu viele Arten der Umsetzung mit langen Namen: unter BUDGET;
        die Arten bleiben ganz, die Umsetzung wird von hinten gekuerzt."""
        riesig = 10 ** 12
        arten = [art(a[0], empfohlen=None if a[0] == "eingestellt" else riesig, faelle=riesig, richtig=riesig // 3, offen=riesig,
                     naechster=9999999999, nicht_messbar=riesig, getan_faelle=riesig if a[2] == "engine" or a[0] == "eingestellt" else None,
                     getan_richtig=riesig // 7) for a in eq.ARTEN]
        umsetzung = [um("art_mit_langem_schluessel_%02d" % i, "Ein sehr langer Name einer Art der Historie %d" % i, riesig, riesig, riesig,
                        riesig, riesig) for i in range(30)]
        for s in ("de", "en"):
            with sprache.mit_sprache(s):
                a = ge.abschnitt(stand(arten, umsetzung))
            b = ae.groessen({"erfolg": a})["abschnitte"]["erfolg"]["bytes"]
            self.assertLess(b, ge.BUDGET["erfolg"], s)
            self.assertEqual(ge._groesse(a), b)                                             # die eigene Messung ist die von addon_export
            self.assertEqual(len(a["a"]), len(eq.ARTEN))
            self.assertLess(len(a.get("u") or []), ge.MAX_UMSETZUNG)                        # gekuerzt
            self.assertTrue(all(z["e"] == ge.HOECHSTENS for z in a["a"] if "e" in z))
            self.assertTrue(all(len(z["n"]) <= ge.NAME for z in a["a"] + a.get("u", [])))
        # ohne Umsetzung: die Arten allein mit allen Feldern
        with sprache.mit_sprache("de"):
            a = ge.abschnitt(stand(arten, []))
        self.assertLess(ge._groesse(a), ge.BUDGET["erfolg"] - ge.RESERVE)

    def test_ohne_alles_kein_abschnitt(self):
        self.assertIsNone(ge.abschnitt(stand()))
        self.assertIsNone(ge.abschnitt(dict(arten=[], umsetzung=[], unklar=0, tage=45, min_faelle=5)))
        # nur eine Umsetzung reicht fuer einen Abschnitt
        self.assertIsNotNone(ge.abschnitt(stand(None, [um("kaufen", "Kaufen", 1, 0, 0, 0, 1)])))


class MitDatenbank(unittest.TestCase):
    def setUp(self):
        self.con, self.k, self.ordner = hilfe.neue_db("grob_erfolgsquote")
        self.addCleanup(hilfe.raeume_auf, self.con, self.ordner)
        hilfe.feste_uhr(self, JETZT)

    def test_leere_datenbank_kein_abschnitt(self):
        self.assertEqual(ge.abschnitte(self.con, self.k, JETZT, {}), {})

    def test_aus_stand(self):
        with mock.patch("handel.auswertung.erfolgsquote.stand", return_value=beispiel()):
            with sprache.mit_sprache("en"):
                a = ge.abschnitte(self.con, self.k, JETZT, {})
        self.assertEqual(list(a), ["erfolg"])
        self.assertEqual(a["erfolg"]["a"][6]["q"], 65)

    def test_fehler_kostet_nur_den_abschnitt(self):
        with mock.patch("handel.auswertung.erfolgsquote.stand", side_effect=RuntimeError("kaputt")):
            self.assertEqual(ge.abschnitte(self.con, self.k, JETZT, {}), {})


# ---------------------------------------------------------------------------
# Lua
# ---------------------------------------------------------------------------

DATEI = "GrobAnalysen.lua"


def _er_teil():
    kern = ohne_kommentare(text(DATEI))
    return kern[kern.index("ER.SPALTEN_ART = {"):kern.index("local function BaueAnalysen(")] + \
        kern[kern.index("function ER.Quote("):kern.index("local function ZeichneAnalysen(")]


class Lua(unittest.TestCase):
    def test_liest_nur_exportierte_felder(self):
        teil = _er_teil()
        self.assertLessEqual(set(re.findall(r"\bd\.(\w+)", teil)), {"a", "u", "t", "mf", "un", "uj", "ua", "uq"})
        felder = set(re.findall(r"\b[ax]\.(\w+)", teil))
        self.assertLessEqual(felder, {"k", "n", "w", "e", "f", "r", "q", "gf", "gr", "gq", "o", "nx", "nm", "j", "tw", "nn"})
        self.assertIn('GB.Daten("erfolg")', teil)

    def test_wie_export_und_seite(self):
        roh = text(DATEI)
        self.assertIn("MIN_FAELLE = %d," % eq.MIN_FAELLE, roh)
        self.assertEqual(set(re.findall(r'(\w+) = "er_mw_', roh)), set(ge.MESSWEG.values()))
        de = dict(re.findall(r'(?m)^  (er_\w+) = "(.*)",$', roh[roh.index("local DE = {"):roh.index("local EN = {")]))
        self.assertEqual(de["er_zu_wenig"], "zu wenig Fälle")                              # das Wort der Seite
        self.assertEqual(de["er_t_arten"], "Erfolgsquote je Art")
        self.assertEqual(de["er_mw_engine"], eq.ENGINE_HORIZONT_TEXT.join(("Engine, ", "")))
        for _, _, _, messweg, _, _ in eq.ARTEN:
            self.assertIn(messweg.split(",")[0], " ".join(de.values()))

    def test_texte_in_beiden_sprachen(self):
        roh = text(DATEI)
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        neu = [k for k in de if k.startswith("er_")]
        self.assertGreater(len(neu), 40)
        self.assertEqual(set(neu), {k for k in en if k.startswith("er_")})
        benutzt = set(re.findall(r'T[F]?\("(er_\w+)"', roh)) | set(re.findall(r'"(er_mw_\w+)"', roh))
        self.assertEqual(benutzt, set(neu))                                                 # keine toten und keine fehlenden Texte

    def test_kein_tool(self):
        from tests.test_name_programm import sichtbar_tool
        self.assertEqual(sichtbar_tool(text(DATEI)), [])

    def test_bauen_und_zeichnen_getrennt(self):
        from tests.test_grob_fenster import funktionen
        for name, abschnitt in funktionen(ohne_kommentare(text(DATEI))):
            if not (name.startswith("ER.") or name.endswith("Erfolg")):
                continue
            if re.search(r"CreateFrame|CreateTexture|CreateFontString|GB\.Baue|BaueTabellenKarte", abschnitt):
                self.assertEqual(name, "BaueErfolg")
            if ":Show()" in abschnitt:
                self.assertEqual(name, "ZeichneErfolg")
        self.assertIn("p.erfolg = BaueErfolg(p, w, h)", text(DATEI))


ZUSATZ = r"""
assert(loadfile(ordner .. "/GrobSymbole.lua"))("RobsHandel", RH)
local tipp = {}
GameTooltip.AddLine = function(self, s) table.insert(tipp, tostring(s)) end
GameTooltip.SetText = function(self, s) tipp = { tostring(s) } end
local function Erfolg()
  local a = {}
  for _, k in ipairs({ "einstellen", "halten", "egal", "herstellen", "wette", "haendler" }) do
    table.insert(a, { k = k, n = "Name " .. k, w = "engine", e = 142, f = 0, r = 0, gf = 0, gr = 0, o = 142, nx = JETZT + 86400 })
  end
  a[2].n = "Hold"
  a[3].n = "No difference with a long name"
  table.insert(a, { k = "investition", n = "Craft (investment)", w = "inv", e = 53, f = 17, r = 11, q = 65, o = 36, nx = JETZT + 3600 })
  table.insert(a, { k = "chance", n = "Market chance", w = "chance", e = 177, f = 81, r = 72, q = 89, o = 96, nx = JETZT + 7200, nm = 3 })
  table.insert(a, { k = "eingestellt", n = "Posted and sold", w = "addon", gf = 13, gr = 13, gq = 100, o = 7, nx = JETZT + 600 })
  local u = {}
  for i, k in ipairs({ "einstellen", "haendler", "verarbeiten", "kaufen", "behalten", "herstellen", "farmen", "pruefen", "halten" }) do
    table.insert(u, { k = k, n = "Art " .. k, e = 300 + i, j = 20 + i, tw = (i == 4) and 11 or nil, nn = 50 + i, o = 9, q = 29 + i })
  end
  u[3].q = nil
  return { v = 1, t = 45, mf = 5, un = 224, a = a, u = u, uj = 58, ua = 611, uq = 9 }
end
local function Teile(p, name)
  local r = p.erfolg
  Aus(name .. ".hinweis", r.hinweis._shown and tostring(r.hinweis._text) or "")
  Aus(name .. ".kacheln", r.kacheln.gezeigt or 0)
  local t = r.artKarte.tabelle
  local z = t.zeilen and t.zeilen[1]
  if z and z._scripts and z._scripts.OnEnter then
    tipp = {}
    z._scripts.OnEnter(z)
    Aus(name .. ".tipp", table.concat(tipp, " / "))
  end
end
RH.daten = { erzeugt = JETZT - 600, quittung = JETZT - 700, erfolg = Erfolg() }
Teile(Neu("analysen", "erfolg", "er"), "er")
Teile(Mit("analysen", "erfolg", "er.seite2", function(p) local t = p.erfolg.umKarte.tabelle; t.weiter._scripts.OnClick(t.weiter) end), "er.seite2")
-- danach wieder Bilanz und Zeitstrahl: die Erfolgsquote ist weg
local pb = Neu("analysen", "bilanz", "er.bilanz")
Aus("er.bilanz.er", pb.erfolg._shown and "an" or "aus")
-- ohne Umsetzung und ohne Quote
local e = Erfolg()
e.u, e.uj, e.ua, e.uq = nil, nil, nil, nil
for _, x in ipairs(e.a) do x.q, x.gq = nil, nil end
RH.daten = { erzeugt = JETZT - 600, erfolg = e }
Teile(Neu("analysen", "erfolg", "er.ohne_quote"), "er.ohne_quote")
-- altes Programm ohne Abschnitt, gar kein Paket
RH.daten = { erzeugt = JETZT - 600 }
Teile(Neu("analysen", "erfolg", "er.alt"), "er.alt")
RH.daten = { erzeugt = 0 }
Teile(Neu("analysen", "erfolg", "er.nichts"), "er.nichts")
RH.daten = { erzeugt = JETZT - 600, erfolg = { v = 1, a = "kaputt" } }
Teile(Neu("analysen", "erfolg", "er.kaputt"), "er.kaputt")
"""

ANSICHTEN = ("er", "er.seite2", "er.ohne_quote", "er.alt", "er.nichts", "er.kaputt")


def lauf(locale):
    roh = HARNESS.split("-- Analysen und System mit Daten")[0] + ZUSATZ
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "er.lua"
        skript.write_text(roh, encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale], capture_output=True, text=True, timeout=120, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = {"enUS": lauf("enUS"), "deDE": lauf("deDE")}

    def test_lage_neu_kampf(self):
        for loc, w in self.w.items():
            for a in ANSICHTEN:
                with self.subTest(locale=loc, ansicht=a):
                    self.assertEqual(w[a + ".ok"], "true")
                    self.assertEqual(w[a + ".fehler"], "")
                    self.assertEqual(w[a + ".neu"], "0")
                    self.assertEqual(w[a + ".kampf"], "0")
                    self.assertLessEqual(int(w[a + ".unten"]), 500)

    def test_mit_abschnitt(self):
        for loc, w in self.w.items():
            with self.subTest(locale=loc):
                self.assertEqual(w["er.kacheln"], "5")                                     # eine Reihe wie die Seite
                self.assertEqual(w["er.hinweis"], "")
                self.assertEqual(w["er.weg"], "")                                           # keine Spalte faellt weg
                self.assertEqual(w["er.bilanz.er"], "aus")
                self.assertEqual(w["er.ohne_quote.kacheln"], "5")
        de, en = self.w["deDE"], self.w["enUS"]
        for teil in ("Arten mit Quote", "3 von 9", "Abgeschlossen", "Noch offen", "Engine", "Von dir umgesetzt", "9 %", "58 von 611",
                     "Erfolgsquote je Art", "Was du umgesetzt hast", "Craft (investment)", "65 %", "89 %", "100 %", "zu wenig Fälle",
                     "Fälle der letzten 45 Tage, Stand ", "3 nicht messbar", "ab ", "nächster am ", "nach 7 Tagen"):
            self.assertIn(teil, de["er.text"] + de["er.karten"], teil)
        for teil in ("Kinds with a rate", "3 of 9", "Closed", "Still open", "Done by you", "9%", "Success rate per kind", "What you carried out",
                     "65%", "too few cases", "Cases of the last 45 days, as of ", "3 unmeasurable", "Recommended", "Right, done"):
            self.assertIn(teil, en["er.text"] + en["er.karten"] + en["er.koepfe"], teil)
        self.assertIn("0 von 9", de["er.ohne_quote.text"])
        self.assertIn("zu wenig Fälle", de["er.ohne_quote.text"])
        self.assertIn("Engine, 7 days", en["er.tipp"])                                     # Messweg im Tooltip der Zeile
        self.assertIn("0 of 0 closed cases right", en["er.tipp"])
        self.assertIn("142 still open, the next closes on", en["er.tipp"])
        self.assertIn("Engine, 7 Tage", de["er.tipp"])

    def test_ohne_abschnitt(self):
        de, en = self.w["deDE"], self.w["enUS"]
        for a in ("er.alt", "er.nichts", "er.kaputt"):
            self.assertIn("Programm", de[a + ".hinweis"])
            self.assertIn("program", en[a + ".hinweis"])
            self.assertEqual(de[a + ".kacheln"], "0")
            self.assertEqual(de[a + ".karten"], "")
        for a in ANSICHTEN:
            self.assertNotRegex(de[a + ".text"] + en[a + ".text"], r"(?i)\btool\b|RobsHandel|companion")


if __name__ == "__main__":
    unittest.main()
