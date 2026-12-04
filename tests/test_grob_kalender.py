"""GROB-Bereich "Kalender" (Welle 4): addon\\RobsHandel\\GrobKalender.lua und der Export handel\\grobexport\\kalender.py.

Lua (ohne Interpreter): Syntax und Bloecke, keine Globale, Anmeldung ueber RH.GrobBereich am Dateiende, CreateFrame nur in
Baue-Funktionen, Zeigen nur in Zeichne-Funktionen, kein OnUpdate, Kampfregel, langsamer Takt nur bei sichtbarem Bereich, Texte in
Deutsch und Englisch, Lua liest nur Feldnamen, die der Export schreibt, die Listen nur lesend.
Lua (mit lua5.1, sonst uebersprungen): Rauchtest mit Attrappen fuer alle drei Reiter mit Paket, nur mit eigenen Listen und ohne alles.
Export: Felder und Kuerzel, Deckel, Budget (Gesamt 12000 Bytes), Fehler kosten nur den Teil, Einbau in grobexport.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from handel import addon_export as ae
from handel import addon_installation, grobexport
from handel.grobexport import kalender as kal
from tests.test_addon import ohne_text
from tests.test_addon_listen import pruefe
from tests.test_grob_fenster import KLASSEN, QUELLE, funktionen, ohne_kommentare, sprachtabelle, text
from tests.test_lua_syntax import _kandidaten, _version

DATEI = "GrobKalender.lua"
EXPORT = Path(kal.__file__)
T = 1764633600                     # 2025-12-02 00:00 UTC; Daten im Plan sind frei gewaehlt


def teile():
    return dict(funktionen(ohne_kommentare(text(DATEI))))


def lua_interpreter():
    for p in _kandidaten():
        if p.is_file() and not p.name.lower().startswith("luac") and "5.1" in _version(p):
            return p
    return None


LUA = lua_interpreter()


# ---------------------------------------------------------------------------
# Lua: Struktur
# ---------------------------------------------------------------------------

class GrobKalenderLua(unittest.TestCase):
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
        self.assertNotRegex(kern, r"(?m)^\s*do\s*$")                                        # keine freistehenden do-Bloecke

    def test_keine_globalen(self):
        p = pruefe(text(DATEI))
        self.assertEqual(set(p.global_geschrieben), set())
        self.assertEqual(set(p.feld_geschrieben), set())
        kern = ohne_text(text(DATEI))
        self.assertNotRegex(kern, r"RobsHandelDB|_G\s*[\[.]|\brawset\s*\(|\bsetglobal\b|SLASH_|SlashCmdList")
        self.assertEqual(re.findall(r'CreateFrame\("\w+", "', text(DATEI)), [])

    def test_anmeldung_am_ende(self):
        kern = ohne_kommentare(text(DATEI)).rstrip()
        self.assertTrue(kern.endswith('if RH.GrobBereich then\n  RH.GrobBereich("kalender", BaueKalender, ZeichneKalender)\nend'))
        self.assertIn('{ "kalender", { "woche", "termine", "ziele" } },', text("Grob.lua"))
        z = teile()["ZeichneKalender"]
        for r in ("termine", "ziele", "woche"):
            self.assertIn(r, z)

    def test_create_frame_nur_in_baue_und_show_nur_in_zeichne(self):
        for name, abschnitt in funktionen(ohne_kommentare(text(DATEI))):
            if "CreateFrame" in abschnitt or "CreateTexture" in abschnitt or "CreateFontString" in abschnitt:
                self.assertRegex(name, r"^Baue", name)
            if ":Show()" in abschnitt:
                self.assertRegex(name, r"^Zeichne", name)
        self.assertNotIn("CreateFrame", funktionen(ohne_kommentare(text(DATEI)))[0][1])

    def test_kein_onupdate_und_nur_anzeige(self):
        kern = ohne_text(text(DATEI))
        self.assertNotIn("OnUpdate", kern)
        self.assertNotRegex(kern, r"C_AuctionHouse|SendSearchQuery|ReloadUI|RegisterEvent|SendChatMessage|SendAddonMessage|"
                                  r"\b(io|os|loadstring|dofile|require)\s*[.(]|hooksecurefunc|SecureActionButtonTemplate|C_Timer")
        self.assertNotRegex(kern, r"\b(PickupContainerItem|UseContainerItem|BuyMerchantItem|RunMacroText|CastSpell)")
        self.assertNotIn("RH.Bei(", ohne_kommentare(text(DATEI)))

    def test_kampfregel_und_takt(self):
        t = teile()
        z = t["ZeichneKalender"]
        self.assertLess(z.index("GB.Kampf()"), z.index(":Show()"))
        takt = t["PlaneTakt"]
        self.assertIn("if taktGeplant then", takt)
        self.assertIn("RH.Spaeter(TAKT", takt)
        self.assertIn("p:IsVisible() and not GB.Kampf()", takt)
        self.assertGreaterEqual(int(re.search(r"(?m)^local TAKT = (\d+)", text(DATEI)).group(1)), 30)

    def test_texte_in_beiden_sprachen(self):
        roh = text(DATEI)
        de, en = sprachtabelle(roh, "DE"), sprachtabelle(roh, "EN")
        self.assertEqual(len(de), len(set(de)))
        self.assertEqual(set(de), set(en))
        for k in de:
            d = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local DE = {"):roh.index("local EN = {")]).group(1)
            e = re.search(r'(?m)^  %s = "(.*)",$' % k, roh[roh.index("local EN = {"):]).group(1)
            self.assertEqual(re.findall(r"%[sd]", d), re.findall(r"%[sd]", e), k)
        kern = ohne_kommentare(roh)
        benutzt = {k for k in re.findall(r'\bTF?\("(\w+)"', kern) if not k.endswith("_")}
        benutzt |= {"sp_" + s for s in re.findall(r'(?m)^  \{ "(\w+)", \d+, \d+', kern)}
        benutzt |= {"k_" + s for s in re.findall(r"(\w+) = true", re.search(r"(?m)^local KIND = \{([^}]*)\}", kern).group(1))}
        benutzt |= {"a_" + s for s in re.findall(r"(\w+) = true", re.search(r"(?m)^local ZIELART = \{([^}]*)\}", kern).group(1))}
        benutzt |= {"wt_" + s for s in re.findall(r'"(\w+)"', re.search(r"(?m)^local WT = \{([^}]*)\}", kern).group(1))}
        for tabelle in ("ART_WORT", "BETRIFFT"):
            benutzt |= set(re.findall(r'= "(\w+)"', re.search(r"(?ms)^local %s = \{(.*?)\}" % tabelle, kern).group(1)))
        self.assertEqual(benutzt - set(de), set())
        self.assertEqual(len(re.findall(r'(?m)^local WT = \{ ("\w+", ){6}"\w+" \}', kern)), 1)            # sieben Wochentage
        self.assertIn('ort == "deDE"', roh)

    def test_paketfelder_aus_dem_export(self):
        kern = ohne_kommentare(text(DATEI))
        self.assertEqual(re.findall(r"RH\.daten\s*[.\[]", kern), [])
        felder = set(re.findall(r'GB\.Daten\("(\w+)"\)', kern))
        self.assertEqual(felder, {"kalWoche", "kalTermine", "kalZiele", "erzeugt", "einkaufFrist"})
        self.assertLessEqual({"kalWoche", "kalTermine", "kalZiele"}, set(kal.BUDGET))
        export = (Path(ae.__file__)).read_text(encoding="utf8")
        for f in ("erzeugt", "einkaufFrist"):
            self.assertRegex(export, r"\b%s=" % f)
        quelle = EXPORT.read_text(encoding="utf8")
        code = quelle[quelle.index('HERKUNFT = '):]
        geschrieben = set(re.findall(r'\b(?:e|z|d|teil)\["(\w+)"\]|\b(\w+)=', code))
        geschrieben = {a or b for a, b in geschrieben}
        geschrieben |= set(re.findall(r'\("\w+", "(\w+)"\)', code))                          # (feld, kurz)-Paare
        eigene = {"h", "k", "n", "d", "b"}                                                      # Eintraege aus RH.ListenSicht
        lesen = ohne_text(kern)
        for var, erlaubt in (("e", geschrieben | eigene), ("ziel", geschrieben | {"vers"}), ("tag", {"t", "e", "m", "mf"}),
                             ("paket", {"z", "alle", "fh"})):
            gelesen = set(re.findall(r"\b%s\.(\w+)" % var, lesen))
            self.assertTrue(gelesen, var)
            self.assertEqual(gelesen - erlaubt, set(), var)
        for f in ("h", "k", "n", "ea", "u", "kz", "b", "po", "g", "ko", "i", "p", "w", "v", "d", "e", "s", "ist", "f", "bis", "no"):
            self.assertIn(f, geschrieben, f)

    def test_listen_nur_lesend(self):
        kern = ohne_text(teile()["EigeneFristen"])
        self.assertIn("pcall(RH.ListenSicht)", kern)
        self.assertNotRegex(kern, r"\b(l|s)\.\w+\s*=[^=]")
        for f in set(re.findall(r"\bl\.(\w+)", kern)):
            self.assertIn(f, ("frist", "name", "entfernt"))
        kern_lua = text("Kern.lua")
        self.assertIn("frist = e.frist", kern_lua)
        self.assertIn("frist=l[\"frist\"]", Path(ae.__file__).read_text(encoding="utf8"))
        self.assertIn("frist", teile()["EigeneFristen"])

    def test_keine_klassennamen(self):
        self.assertIsNone(re.search(KLASSEN, text(DATEI)))

    def test_toc_wenn_eingetragen(self):
        toc = addon_installation.toc_dateien()
        if DATEI not in toc:
            self.skipTest("GrobKalender.lua steht noch nicht in RobsHandel.toc")
        self.assertLess(toc.index("Grob.lua"), toc.index(DATEI))


# ---------------------------------------------------------------------------
# Lua: Rauchtest mit Attrappen
# ---------------------------------------------------------------------------

HARNESS = r"""
local ordner, locale = arg[1], arg[2]
local texte = {}
local function Attrappe()
  local o = { _shown = false }
  return setmetatable(o, { __index = function(t, k)
    if string.match(k, "^%l") then
      return nil                                   -- Felder (z. B. zeile.spark) gibt es nur, wenn der Code sie setzt
    elseif k == "SetText" then
      return function(self, s) self._text = s; table.insert(texte, tostring(s)) end
    elseif k == "Show" then
      return function(self) self._shown = true end
    elseif k == "Hide" then
      return function(self) self._shown = false end
    elseif k == "IsVisible" then
      return function() return true end
    elseif string.match(k, "^Create") then
      return function() return Attrappe() end
    end
    return function() return nil end
  end })
end
CreateFrame = function() return Attrappe() end
GetLocale = function() return locale end
GameTooltip = Attrappe()
InCombatLockdown = function() return false end
C_Item = { GetItemNameByID = function(i) if i == 13510 then return "Flask of the Titans" end return nil end }
time = os.time
date = os.date
local function Tag(n) return os.date("%Y-%m-%d", os.time() + n * 86400) end
local RH = {}
RH.daten = {
  erzeugt = os.time() - 600, einkaufFrist = Tag(5),
  kalWoche = {
    { t = Tag(0), e = { { h = "tz", k = "fenster", i = 13510, p = -8, w = 2, v = 20, b = "Versorgung" } }, m = 4 },
    { t = Tag(2), e = { { h = "kal", k = "vermutet", n = "Erster wöchentlicher Raid-Reset nach der Öffnung", ea = "Reset", b = "Lager" },
                        { h = "wt", k = "fenster", i = 999, p = 30, w = 3 } }, mf = 2 },
    { t = Tag(5), e = { { h = "vers", k = "aktion", po = 16, g = 4, ko = 1650985, b = "Versorgung" } } },
  },
  kalTermine = { alle = 20, z = {
    { h = "kal", k = "bestaetigt", n = "Raidöffnung", d = Tag(-2), e = Tag(1), kz = "läuft schon" },
    { h = "kal", k = "eigen", n = "Alt", d = Tag(-5) },
    { h = "vers", k = "aktion", po = 16, g = 4, ko = 1650985, d = Tag(5), b = "Versorgung" },
  } },
  kalZiele = { alle = 3, fh = 2, z = {
    { n = "Gold", a = "gold", s = 5000000, ist = 2828300, f = 2171700, bis = Tag(3), no = "Notiz" },
    { n = "Flasks", a = "item", s = 20, ist = 20, f = 0, i = 13510 },
    { n = "Ruf", a = "ruf", s = 21000 },
  } },
}
local bereiche = {}
RH.GrobBereich = function(k, baue, zeichne) bereiche[k] = { baue, zeichne } end
RH.Sicher = function(_, f, ...) return f(...) end
RH.Spaeter = function() end
RH.GrobZeichne = function() end
RH.ListenSicht = function() return { folge = { "L1", "L2" }, listen = { L1 = { name = "Raid Mittwoch", frist = Tag(1) }, L2 = { name = "ohne" } } } end
for _, f in ipairs({ "GrobSprache.lua", "GrobBausteine.lua", "GrobKalender.lua" }) do
  assert(loadfile(ordner .. "/" .. f))("RobsHandel", RH)
end
local function Lauf(fall)
  for _, r in ipairs({ "woche", "termine", "ziele" }) do
    local b = bereiche.kalender
    local p = b[1](Attrappe())
    texte = {}
    local ok = b[2](p, r)
    print(fall .. "." .. r .. ".ok=" .. tostring(ok))
    print(fall .. "." .. r .. ".text=" .. table.concat(texte, " | "))
    print(fall .. "." .. r .. ".sichtbar=" .. tostring(p[r]._shown))
    local tipps = {}
    local tab = p[r].tabelle or p[r].danach
    for _, z in ipairs(tab and tab.daten or {}) do
      local t = z.tipp
      if type(t) == "table" then t = table.concat(t, " / ") end
      table.insert(tipps, tostring(t))
    end
    print(fall .. "." .. r .. ".tipps=" .. table.concat(tipps, " | "))
  end
end
Lauf("paket")
RH.daten = { erzeugt = 0 }
Lauf("listen")
RH.ListenSicht = nil
Lauf("leer")
"""


def rauchtest(locale="enUS"):
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "kalender.lua"
        skript.write_text(HARNESS, encoding="utf8")
        r = subprocess.run([str(LUA), str(skript), str(QUELLE), locale], capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Rauchtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = rauchtest("enUS")
        cls.de = rauchtest("deDE")

    def test_mit_paket(self):
        w = self.en
        self.assertEqual(w["paket.woche.ok"], "false")                         # Item 999 hat noch keinen Namen
        woche = w["paket.woche.text"]
        for teil in ("today", "tomorrow", "Flask of the Titans 20–24 h 8 % cheaper", "+4 more", "Raid reset", "Item 999 30 % pricier",
                     "+2 more under Dates", "Minimum stock due: 4 of 16 covered", "Due: Raid Mittwoch", "as of"):
            self.assertIn(teil, woche, teil)
        termine = w["paket.termine.text"]
        self.assertIn("running", termine)                                    # begann vor zwei Tagen, endet morgen (Spalte Uhrzeit)
        self.assertNotIn("Alt", termine)                                     # vorbei
        for teil in ("Due: Raid Mittwoch", "Minimum stock due: 4 of 16 covered", "Price window", "confirmed", "guess", "Deadline"):
            self.assertIn(teil, termine, teil)
        self.assertIn("and 21 more on the web page", termine)                # 17 Termine nur auf der Seite + 4 Preisfenster
        self.assertIn("in 5 days", w["paket.termine.tipps"])                 # Countdown im Tooltip der Zeile
        ziele = w["paket.ziele.text"]
        for teil in ("Supplies minimum stock", "16", "12", "done", "no data", "Notes about merkliste.toml: 2"):
            self.assertIn(teil, ziele, teil)
        for teil in ("25 %", "4 of 16 items", "56 %"):                        # Fortschritt im Tooltip der Zeile
            self.assertIn(teil, w["paket.ziele.tipps"], teil)

    def test_ohne_companion_und_ohne_alles(self):
        w = self.en
        self.assertIn("Due: Raid Mittwoch", w["listen.woche.text"])
        self.assertNotIn("coming", w["listen.woche.text"])
        self.assertIn("Due: Raid Mittwoch", w["listen.termine.text"])
        self.assertIn("Goals are coming", w["listen.ziele.text"])
        for r in ("woche", "termine", "ziele"):
            self.assertEqual(w["leer.%s.ok" % r], "true")
            self.assertIn("coming", w["leer.%s.text" % r])
            self.assertEqual(w["leer.%s.sichtbar" % r], "true")

    def test_deutsch(self):
        w = self.de
        self.assertIn("heute", w["paket.woche.text"])
        self.assertIn("Raidreset", w["paket.woche.text"])
        self.assertIn("läuft", w["paket.termine.text"])
        self.assertIn("erreicht", w["paket.ziele.text"])


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def tag(iso, *eintraege):
    return dict(tag=iso, wochentag="x", eintraege=list(eintraege))


def kal_eintrag(kennung, titel="Raidöffnung", sicherheit="bestätigt", **mehr):
    x = dict(art="termin", titel=titel, sicherheit=sicherheit, herkunft="kalender", kurz="Ein Satz.", uhrzeit=None, betrifft_kurz="Lager",
             kennung=kennung, ereignis_art="Raidöffnung", beginn="2025-12-04", ende=None, quelle_adresse="https://x")
    x.update(mehr)
    return x


def muster(i, prozent=-12.4, herkunft="wochentag"):
    return dict(art="muster", titel="m", sicherheit="Vermutung", herkunft=herkunft, item_id=100 + i, name="Item", prozent=prozent, wochen=3,
                von=20, betrifft_kurz="Versorgung")


VERS = dict(art="frist", titel="Mindestbestand bis 7.12.", sicherheit="bestätigt", herkunft="versorgung", posten=16, gedeckt=3, kosten=1650985,
            ohne_preis=0, betrifft_kurz="Versorgung")
RAID = dict(art="frist", titel="Raid „X“: Frist", sicherheit="bestätigt", herkunft="raidkorb", raid="X", posten=None, gedeckt=None, kosten=None)


def plan(tage=kal.TERMINE_TAGE):
    aus = [tag("2025-12-%02d" % (2 + i)) for i in range(7)] + [tag("2026-01-%02d" % (1 + i)) for i in range(tage - 7)]
    aus[0]["eintraege"] = [muster(i, herkunft="tageszeit") for i in range(5)]
    aus[2]["eintraege"] = [kal_eintrag("a", ende="2025-12-05", uhrzeit="20:00"), kal_eintrag("b", quelle_adresse="Rob"), RAID, muster(9, 30)]
    aus[3]["eintraege"] = [kal_eintrag("a", ende="2025-12-05", uhrzeit="20:00")]
    aus[5]["eintraege"] = [VERS]
    aus[9]["eintraege"] = [kal_eintrag("c", sicherheit="Vermutung", ereignis_art="Reset", beginn="2026-01-03")]
    return aus


class Export(unittest.TestCase):
    def baue(self, p=None):
        with mock.patch("handel.auswertung.wochenplan.plan", return_value=p if p is not None else plan()) as m:
            w, t = kal.woche_und_termine(None, None, T)
        self.assertEqual(m.call_args.kwargs.get("tage"), kal.TERMINE_TAGE)                      # ein Aufruf fuer beide Reiter
        return w, t

    def test_woche(self):
        w, _ = self.baue()
        self.assertEqual([d["t"] for d in w], ["2025-12-%02d" % (2 + i) for i in range(7)])
        heute = w[0]
        self.assertEqual(len(heute["e"]), kal.MUSTER_JE_TAG)
        self.assertEqual(heute["m"], 5 - kal.MUSTER_JE_TAG)
        self.assertEqual(heute["e"][0], dict(h="tz", k="fenster", i=100, p=-12, w=3, v=20, b="Versorgung"))
        d3 = w[2]["e"]
        self.assertEqual([e["h"] for e in d3], ["kal", "kal", "wt"])                            # Raidkorb nicht (Addon kennt seine Listen)
        self.assertEqual((d3[0]["k"], d3[0]["u"], d3[0]["ea"]), ("bestaetigt", "20:00", "Raidöffnung"))
        self.assertNotIn("kz", d3[0])
        self.assertNotIn("d", d3[0])
        self.assertEqual(d3[1]["k"], "eigen")
        self.assertEqual((d3[2]["p"], d3[2]["k"]), (30, "fenster"))
        self.assertNotIn("v", d3[2])
        self.assertEqual(w[5]["e"], [dict(h="vers", k="aktion", po=16, g=3, ko=1650985, b="Versorgung")])
        self.assertEqual(w[1]["e"], [])

    def test_deckel_fester_eintraege(self):
        p = plan()
        p[1]["eintraege"] = [kal_eintrag("x%d" % i) for i in range(kal.FEST_JE_TAG + 3)]
        w, _ = self.baue(p)
        self.assertEqual(len(w[1]["e"]), kal.FEST_JE_TAG)
        self.assertEqual(w[1]["mf"], 3)

    def test_termine(self):
        _, t = self.baue()
        z = t["z"]
        self.assertEqual([e["h"] for e in z], ["kal", "kal", "vers", "kal"])
        self.assertEqual([e["d"] for e in z], ["2025-12-04", "2025-12-04", "2025-12-07", "2026-01-03"])
        a = z[0]
        self.assertEqual((a["e"], a["kz"], a["n"]), ("2025-12-05", "Ein Satz.", "Raidöffnung"))     # zweitaegig: einmal
        self.assertEqual(z[2]["d"], "2025-12-07")
        self.assertEqual(z[3]["k"], "vermutet")
        self.assertFalse(any(e["h"] in ("wt", "tz") for e in z))
        self.assertEqual(t["alle"], 4)

    def test_termine_deckel_und_laengen(self):
        p = plan()
        lang = "x" * 300
        for i in range(30):
            p[10 + i]["eintraege"] = [kal_eintrag("k%d" % i, titel=lang, kurz=lang, ereignis_art=lang, uhrzeit=lang, betrifft_kurz=lang,
                                                  beginn=p[10 + i]["tag"], ende="2027-01-01")]
        w, t = self.baue(p)
        self.assertEqual(len(t["z"]), kal.MAX_TERMINE)
        self.assertEqual(t["alle"], 34)
        e = t["z"][-1]
        self.assertEqual((len(e["n"]), len(e["kz"]), len(e["ea"]), len(e["u"]), len(e["b"])), (kal.TITEL, kal.KURZ, kal.ART, 12, 20))

    def test_leer(self):
        w, t = self.baue([tag("2025-12-%02d" % (2 + i)) for i in range(10)])
        self.assertIsNone(w)
        self.assertIsNone(t)

    def ziele(self, ziele, fehler=()):
        with mock.patch("handel.auswertung.merkliste.stand", return_value=dict(ziele=ziele, fehler=list(fehler), datei=None)):
            return kal.ziele(None, None, T)

    def test_ziele(self):
        z = self.ziele([dict(kennung="g", titel="Gold" * 20, art="gold", soll=5000000, ist=2828300, fehlt=2171700, kosten=None, bis="2025-12-09",
                             notiz="n" * 100, schluessel=None),
                        dict(kennung="i", titel="Flasks", art="item", soll=20, ist=3, fehlt=17, kosten=12345, bis=None, notiz="", schluessel="i:13510"),
                        dict(kennung="v", titel="Variante", art="item", soll=2, ist=0, fehlt=2, kosten=None, bis=None, notiz="", schluessel="i:1::2:3"),
                        dict(kennung="r", titel="Ruf", art="ruf", soll=21000, ist=None, fehlt=None, kosten=None, bis=None, notiz="", schluessel=None)],
                       fehler=["kaputt"])
        a, b, c, d = z["z"]
        self.assertEqual(a, dict(n=("Gold" * 20)[:kal.ZIEL_TITEL], a="gold", s=5000000, ist=2828300, f=2171700, bis="2025-12-09", no="n" * kal.NOTIZ))
        self.assertEqual(b, dict(n="Flasks", a="item", s=20, ist=3, f=17, ko=12345, i=13510))
        self.assertNotIn("i", c)
        self.assertEqual(d, dict(n="Ruf", a="ruf", s=21000))
        self.assertEqual((z["alle"], z["fh"]), (4, 1))

    def test_ziele_deckel_und_leer(self):
        viele = [dict(kennung="k%d" % i, titel="Z", art="text", soll=None, ist=None, fehlt=None, kosten=None, bis=None, notiz="", schluessel=None)
                 for i in range(kal.MAX_ZIELE + 5)]
        z = self.ziele(viele)
        self.assertEqual(len(z["z"]), kal.MAX_ZIELE)
        self.assertEqual(z["alle"], kal.MAX_ZIELE + 5)
        self.assertNotIn("fh", z)
        self.assertIsNone(self.ziele([]))
        self.assertEqual(self.ziele([], ["Fehler"]), dict(z=[], alle=0, fh=1))

    def test_fehler_kostet_nur_den_teil(self):
        ziel = [dict(kennung="g", titel="Gold", art="gold", soll=1, ist=0, fehlt=1, kosten=None, bis=None, notiz="", schluessel=None)]
        with mock.patch("handel.auswertung.wochenplan.plan", side_effect=RuntimeError("kaputt")), \
                mock.patch("handel.auswertung.merkliste.stand", return_value=dict(ziele=ziel, fehler=[], datei=None)), \
                mock.patch("handel.protokoll.fehler"):
            a = kal.abschnitte(None, None, T, {})
        self.assertEqual(set(a), {"kalZiele"})
        with mock.patch("handel.auswertung.wochenplan.plan", return_value=plan()), \
                mock.patch("handel.auswertung.merkliste.stand", side_effect=RuntimeError("kaputt")), \
                mock.patch("handel.protokoll.fehler"):
            a = kal.abschnitte(None, None, T, {})
        self.assertEqual(set(a), {"kalWoche", "kalTermine"})

    def test_budget_im_schlimmsten_fall(self):
        self.assertEqual(sum(kal.BUDGET.values()), 12000 + 4400)   # +4400: kalTermine bis 20 Tage voraus (Spielfenster-Exportfelder 03.12.2026)
        lang = "Rä" * 150                                    # 1,5 Bytes je Zeichen: deutsche Woerter mit vielen Umlauten
        p = plan()
        for i in range(7):
            p[i]["eintraege"] = [VERS] + [kal_eintrag("w%d%d" % (i, j), titel=lang, kurz=lang, ereignis_art=lang, uhrzeit=lang, betrifft_kurz=lang,
                                                      quelle_adresse="Rob") for j in range(6)] + \
                                [muster(j, -123456.7, "tageszeit") for j in range(9)]
        for i in range(40):
            p[10 + i]["eintraege"] = [kal_eintrag("t%d" % i, titel=lang, kurz=lang, ereignis_art=lang, uhrzeit=lang, betrifft_kurz=lang,
                                                  beginn=p[10 + i]["tag"], ende="2027-01-01")]
        ziele = [dict(kennung="k%d" % i, titel=lang, art="gold", soll=10 ** 12, ist=10 ** 12, fehlt=10 ** 12, kosten=10 ** 12, bis="2025-12-09",
                      notiz=lang, schluessel="i:1234567") for i in range(30)]
        with mock.patch("handel.auswertung.wochenplan.plan", return_value=p), \
                mock.patch("handel.auswertung.merkliste.stand", return_value=dict(ziele=ziele, fehler=["x"] * 9, datei=None)):
            a = kal.abschnitte(None, None, T, {})
        d = dict(a, schema=2, erzeugt=T)
        g = ae.groessen(d)["abschnitte"]
        for name in kal.BUDGET:
            with self.subTest(name):
                self.assertLessEqual(g[name]["bytes"], kal.BUDGET[name])
                self.assertEqual(g[name]["budget"], kal.BUDGET[name])

    def test_einbau(self):
        self.assertIn("kalender", grobexport.MODULE)
        self.assertLessEqual(set(kal.BUDGET), set(grobexport.budgets()))
        for k, v in kal.BUDGET.items():
            self.assertEqual(ae.ABSCHNITT_BUDGET[k], v)
        with mock.patch("handel.auswertung.wochenplan.plan", return_value=plan()), \
                mock.patch("handel.auswertung.merkliste.stand", return_value=dict(ziele=[], fehler=[], datei=None)):
            a = grobexport.alle(None, None, T, dict(markt=None, posten=[], runden=None))
        self.assertLessEqual({"kalWoche", "kalTermine"}, set(a))
        self.assertNotIn("kalZiele", a)
        self.assertIn("kalZiele", kal.BUDGET)


if __name__ == "__main__":
    unittest.main()
