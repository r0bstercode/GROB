"""Kauflage fuer GROB (Ein Fenster, 02.12.2026): addon\\RobsHandel\\KaufLage.lua (RH.Kauf) ueber den Abschnitt "kaufliste".

Lua 5.1 mit Attrappen (ohne Interpreter uebersprungen): 3 von 10 unter dem Limit kosten nur diese 3 (nie Menge x billigster
Preis), alte gegen frische Preisstufen (Scan oder mitgelesene Suche neuer als bz ersetzt die Stufen des Companions), Alter als
Sekunden + Quelle und als Text, Kaeufe zaehlen genau einmal und nur nach Bestaetigung (kauf_ok ueber der Quittung; Suche,
abgebrochener Kauf und Scan nie), Filter nach Liste und Art, Vorrat als Maximum und Wunsch addiert, Sortierung nach Rang, Summe und
Teilsumme live, Zeilen ohne Preis bleiben, fehlende Felder.
"""

import re
import unittest

from tests.test_addon import ohne_text
from tests.test_ahaktion import LUA, QUELLE, lauf

# Ein Paket wie handel\grobexport\kaufliste.py es schreibt (Felder laut Auftrag). Zeit: uhr aus PRELUDE.
PAKET = r"""
Lade()
RH.daten.kaufliste = {
  stand = uhr - 600, gold = 9000000, reserve = 500000, summe = 1, teil = nil,
  zeilen = {
    { item = 13510, name = "Flask of the Titans", q = 1, bedarf = 10, limit = 100,
      teile = { { art = "vorrat", l = "L1", n = "Vorrat: Raid", zweck = "versorgung", offen = 10, limit = 100, ok = true, rang = 12 } },
      preis = 90, unter = 3, kosten = 280, stufen = { { p = 90, m = 2 }, { p = 100, m = 1 }, { p = 101, m = 50 } }, bq = "markt",
      bz = uhr - 6 * 3600, rang = 12, bez = true, warum = "Vorrat unter Mindest", kid = "kaufen|i:13510|x" },
    { item = 2589, name = "Linen Cloth", bedarf = 6, limit = 20,
      teile = { { art = "vorrat", l = "L1", offen = 4, limit = 15, ok = false, rang = 3 },
                { art = "vorrat", l = "L2", offen = 2, limit = 12, ok = false, rang = 4 },
                { art = "wunsch", l = "W1", offen = 2, limit = 20, ok = true, rang = 5 } },
      stufen = { { p = 18, m = 100 } }, bq = "scan", bz = uhr - 60, rang = 3 },
    { item = 999, name = "Firebloom", bedarf = 100, limit = 21, teile = { { art = "wette", l = "R1", offen = 100, limit = 21, ok = true, rang = 20 } },
      preis = 19, rang = 20 },
    { item = 777 },
  },
  warten = { { item = 555, name = "Teuer", bedarf = 2, limit = 10, stufen = { { p = 50, m = 9 } }, bz = uhr - 60, rang = 30,
               teile = { { art = "wunsch", l = "W1", offen = 2, limit = 10, ok = false, rang = 30 } } } },
}
function Z(zeilen, item) for _, r in ipairs(zeilen) do if r.item == item then return r end end end
"""


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Kosten(unittest.TestCase):
    def test_drei_von_zehn_unter_limit_kosten_nur_diese(self):
        w = lauf(PAKET + r"""
local zeilen, kopf = RH.Kauf.Liste()
local f = Z(zeilen, 13510)
P("offen", f.offenJetzt); P("unter", f.unterJetzt); P("kosten", f.kostenJetzt); P("limit", f.limitJetzt); P("preis", f.preisJetzt)
P("quelle", f.quelleJetzt); P("live", f.live)
P("teil", kopf.teil); P("ohnePreis", kopf.ohnePreis); P("summe", kopf.summe); P("anzahl", kopf.anzahl); P("alt", kopf.alt)
P("reihe", zeilen[1].item .. "," .. zeilen[2].item .. "," .. zeilen[3].item .. "," .. zeilen[4].item)
local fb = Z(zeilen, 999)
P("fb", tostring(fb.unterJetzt) .. ":" .. tostring(fb.kostenJetzt) .. ":" .. tostring(fb.ohnePreis) .. ":" .. tostring(fb.preisJetzt))
local leer = Z(zeilen, 777)
P("leer", leer.offenJetzt .. ":" .. tostring(leer.erledigt))
P("warten", #kopf.warten .. ":" .. tostring(kopf.warten[1].wartet) .. ":" .. kopf.warten[1].unterJetzt)
P("goldJetzt", kopf.goldJetzt)
""")
        self.assertEqual((w["offen"], w["unter"], w["kosten"], w["limit"], w["preis"]), ("10", "3", "280", "100", "90"))   # nicht 10 x 90
        self.assertEqual((w["quelle"], w["live"]), ("markt", "false"))
        self.assertEqual((w["teil"], w["ohnePreis"]), ("true", "1"))                 # Firebloom ohne Stufen
        # Linen Cloth: nur der Wunsch-Teil (2 Stueck, Limit 20) ist ok; die Vorrat-Teile (Limit 15/12) kaufen bei 18 nicht
        # (wie kaufliste.py: unter/kosten zaehlen nur ok-Teile).
        self.assertEqual(w["summe"], str(280 + 2 * 18))
        self.assertEqual((w["anzahl"], w["alt"]), ("3", "1"))
        self.assertEqual(w["reihe"], "2589,13510,999,777")                          # nach Rang, ohne Rang ans Ende
        self.assertEqual(w["fb"], "nil:nil:true:19")                                 # bleibt in der Liste, Preis laut Paket
        self.assertEqual(w["leer"], "0:true")                                        # fehlende Felder: kein Fehler
        self.assertEqual(w["warten"], "1:true:0")
        # S21: frei = min(Gold dieses Charakters jetzt, gold des Pakets (schon minus Reserve) - seit dem Stand Gekauftes)
        self.assertEqual(w["goldJetzt"], str(min(10000000, 9000000)))

    def test_frische_stufen_ersetzen_alte(self):
        w = lauf(PAKET + r"""
local function F() local z = RH.Kauf.Liste(); return Z(z, 13510) end
local f = F()
local sek, quelle, live = RH.Kauf.Alter(f)
P("alt.sek", sek); P("alt.quelle", quelle); P("alt.live", live); P("alt.text", RH.Kauf.AlterText(sek))
-- ein Scan von vor dem Stand des Companions ersetzt nichts
Gescannt(13510, { { p = 10, m = 99, e = 0 } }, 7 * 3600)
P("aelter", F().quelleJetzt .. ":" .. F().unterJetzt)
-- eine mitgelesene Suche von jetzt ersetzt die Stufen
ware[13510] = { { unitPrice = 95, quantity = 4 }, { unitPrice = 99, quantity = 1, numOwnerItems = 1 }, { unitPrice = 100, quantity = 20 } }
Feuer("COMMODITY_SEARCH_RESULTS_UPDATED", 13510)
f = F()
P("neu", f.quelleJetzt .. ":" .. tostring(f.live) .. ":" .. f.unterJetzt .. ":" .. f.kostenJetzt .. ":" .. f.preisJetzt)
P("neu.text", RH.Kauf.AlterText((RH.Kauf.Alter(f))))
-- frisch gelesen und kein Angebot: 0 unter Limit, kein Betrag aus alten Stufen
ware[13510] = {}
Vergehe(5)
Feuer("COMMODITY_SEARCH_RESULTS_UPDATED", 13510)
f = F()
P("kein", tostring(f.keinAngebot) .. ":" .. f.unterJetzt .. ":" .. f.kostenJetzt .. ":" .. tostring(f.preisJetzt))
P("t1", RH.Kauf.AlterText(30)); P("t2", RH.Kauf.AlterText(300)); P("t3", RH.Kauf.AlterText(3 * 86400)); P("t4", RH.Kauf.AlterText(nil))
""")
        self.assertEqual((w["alt.sek"], w["alt.quelle"], w["alt.live"]), (str(6 * 3600), "markt", "false"))
        self.assertEqual(w["alt.text"], "last 6 h ago")
        self.assertEqual(w["aelter"], "markt:3")
        self.assertEqual(w["neu"], "suche:true:10:%d:95" % (4 * 95 + 6 * 100))
        self.assertEqual(w["neu.text"], "just now")
        self.assertEqual(w["kein"], "true:0:0:nil")
        self.assertEqual((w["t1"], w["t2"], w["t3"], w["t4"]), ("just now", "last 5 min ago", "last 3 days ago", "age unknown"))

    def test_deutsch(self):
        w = lauf("Lade()\nP('t', RH.Kauf.AlterText(6 * 3600 + 100))\nlocal n = 0\n"
                 "for k in pairs(RH.Kauf.TEXTE.de) do assert(RH.Kauf.TEXTE.en[k], k); n = n + 1 end\nP('n', n)", locale="deDE")
        self.assertEqual(w["t"], "zuletzt vor 6 Std.")
        self.assertGreater(int(w["n"]), 3)


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Gekauft(unittest.TestCase):
    def test_nur_bestaetigt_genau_einmal(self):
        w = lauf(PAKET + r"""
local function F() local z, k = RH.Kauf.Liste(); return Z(z, 13510), k end
-- Suche, Scan, Kaufaufruf ohne Bestaetigung, abgebrochener Kauf: zaehlen nicht
ware[13510] = { { unitPrice = 90, quantity = 2 } }
Feuer("COMMODITY_SEARCH_RESULTS_UPDATED", 13510)
RH.Eintrag("scan", { item = 13510, zeilen = {} })
RH.Eintrag("kauf", { item = 13510, menge = 2, ware = 1 })
P("ohne", RH.Kauf.Gekauft(13510)); P("ohne.offen", F().offenJetzt)
-- bestaetigt (Messung.lua schreibt kauf_ok nach der Erfolgsmeldung)
RH.Eintrag("kauf_ok", { item = 13510, menge = 2, kupfer = 180 })
local m, um = RH.Kauf.Gekauft(13510)
P("eins", m); P("um", um == uhr)
local f, k = F()
P("eins.offen", f.offenJetzt); P("eins.kosten", f.kostenJetzt); P("eins.gekauft", f.gekauft); P("eins.summe", k.summe)
RH.Eintrag("kauf_ok", { item = 2589, menge = 1 })
P("anderes", RH.Kauf.Gekauft(13510))
-- Abgleich: der Companion hat bis nr quittiert und den Kauf im neuen bedarf (8) -> nicht noch einmal abziehen
RH.daten.quittung = RobsHandelDB.nr
RH.daten.kaufliste.zeilen[1].bedarf = 8
P("quittiert", RH.Kauf.Gekauft(13510)); P("quittiert.offen", F().offenJetzt)
-- danach neuer Kauf: zaehlt wieder
RH.Eintrag("kauf_ok", { item = 13510, menge = 8 })
P("alles", F().offenJetzt .. ":" .. tostring(F().erledigt) .. ":" .. F().kostenJetzt)
-- fremde Ablage (Quittung gilt nicht): nichts als quittiert ansehen
RH.quittungGilt = false
P("fremd", RH.Kauf.Gekauft(13510))
""")
        self.assertEqual((w["ohne"], w["ohne.offen"]), ("0", "10"))
        self.assertEqual((w["eins"], w["um"]), ("2", "true"))
        # Die mitgelesene Suche (2 zu 90) ist frischer als die Stufen des Companions und gilt fuer die Kosten, zaehlt aber nicht als Kauf.
        self.assertEqual((w["eins.offen"], w["eins.kosten"], w["eins.gekauft"]), ("8", "180", "2"))
        self.assertEqual(w["eins.summe"], str(180 + 2 * 18))
        self.assertEqual(w["anderes"], "2")
        self.assertEqual((w["quittiert"], w["quittiert.offen"]), ("0", "8"))
        self.assertEqual(w["alles"], "0:true:0")
        self.assertEqual(w["fremd"], "10")


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Filter(unittest.TestCase):
    def test_liste_art_und_verteilung(self):
        w = lauf(PAKET + r"""
local function L(f) local z, k = RH.Kauf.Liste(f); local s = {}; for _, r in ipairs(z) do table.insert(s, r.item .. "/" .. r.bedarf .. "/" .. r.offenJetzt .. "/" .. tostring(r.limitJetzt)) end; return table.concat(s, " "), k end
P("alle", (L()))
P("L1", (L({ liste = "L1" })))
P("L2", (L({ liste = "L2" })))
P("vorrat", (L({ art = "vorrat" })))
P("wunsch", (L({ art = "wunsch" })))
P("wette", (L({ art = "wette" })))
P("nichts", (L({ liste = "gibtsnicht" })))
local _, k = L({ art = "wunsch" })
P("wunsch.warten", #k.warten)
-- 3 Stueck Leinen gekauft: zuerst der Teil mit ok (Wunsch, 2), dann der Vorrat (Rest 1)
RH.Eintrag("kauf_ok", { item = 2589, menge = 3 })
P("k.alle", (L())); P("k.wunsch", (L({ art = "wunsch" }))); P("k.vorrat", (L({ art = "vorrat" })))
P("liste.kein.filter", (L("unsinn")))
""")
        self.assertEqual(w["alle"], "2589/6/6/20 13510/10/10/100 999/100/100/21 777/0/0/nil")
        self.assertEqual(w["L1"], "2589/4/4/15 13510/10/10/100")
        self.assertEqual(w["L2"], "2589/2/2/12")
        self.assertEqual(w["vorrat"], "2589/4/4/15 13510/10/10/100")            # Vorrat: Maximum, nicht 4 + 2
        self.assertEqual(w["wunsch"], "2589/2/2/20")
        self.assertEqual(w["wette"], "999/100/100/21")
        self.assertEqual(w["nichts"], "")
        self.assertEqual(w["wunsch.warten"], "1")
        self.assertEqual(w["k.alle"], "2589/6/3/20 13510/10/10/100 999/100/100/21 777/0/0/nil")
        self.assertEqual(w["k.wunsch"], "2589/2/0/20")
        self.assertEqual(w["k.vorrat"], "2589/4/3/15 13510/10/10/100")
        self.assertEqual(w["liste.kein.filter"], w["k.alle"])

    def test_ohne_paket(self):
        w = lauf("Lade()\nlocal z, k = RH.Kauf.Liste()\nP('n', #z); P('leer', k.leer); P('summe', k.summe)")
        self.assertEqual((w["n"], w["leer"], w["summe"]), ("0", "true", "0"))


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class ReserveLive(unittest.TestCase):
    """S21: Die Kaufliste ist bis zu einer Stunde alt; KaufLage rechnet live gegen das Gold nach. Nach Rang bedient, der Rest
    zurueckgestellt mit Grund (bez = false, zurueckLive, fehltLive, zgrund); nichts verschwindet, ein spaeterer billiger passt noch."""

    def test_rang_reserve_und_gekauftes(self):
        w = lauf(PAKET + r"""
local function Zeig(n, f)
  local z, k = RH.Kauf.Liste(f)
  local s = {}
  for _, r in ipairs(z) do s[#s + 1] = r.item .. "=" .. tostring(r.bez) .. ":" .. tostring(r.fehltLive) end
  P(n, table.concat(s, " ")); P(n .. ".frei", k.goldJetzt); P(n .. ".zurueck", k.zurueckLive)
  local l = Z(z, 13510); P(n .. ".grund", l and l.zgrund)
  return z, k
end
-- Rang 3 (2589) kostet 36, Rang 12 (13510) 280; 999 ohne Stufen zaehlt nicht
RH.daten.kaufliste.gold = 300                                   -- verfuegbar laut Companion (Gold minus Reserve)
Zeig("a")
RH.daten.kaufliste.gold = 9000000
RH.Eintrag("kauf_ok", { item = 4711, menge = 1, kupfer = 9000000 - 300 })   -- seit dem Stand ausgegeben: frei 300
Zeig("b")
Zeig("f", { liste = "L2" })                                     -- Filter: Rangfolge ueber die ganze Liste
GetMoney = function() return 100 end                            -- dieser Charakter hat nur 100
Zeig("c")
RH.daten.kaufliste.reserve = 0
RH.daten.kaufliste.gold = nil
GetMoney = function() return 400 end                            -- ohne gold im Paket: Gold jetzt minus reserve (0)
Zeig("d")
""")
        self.assertEqual(w["a"], "2589=nil:nil 13510=false:16 999=nil:nil 777=nil:nil")        # 36 + 280 > 300: es fehlen 16
        self.assertEqual((w["a.frei"], w["a.zurueck"]), ("300", "1"))
        self.assertEqual(w["a.grund"], "Purchase would break into the iron reserve (16c missing, checked now)")
        self.assertEqual(w["b"], w["a"])                                                       # Gekauftes seit dem Stand zaehlt ab
        self.assertEqual(w["f"], "2589=nil:nil")                                               # L2: nur Linen, passt nach Rang
        self.assertEqual(w["c"], "2589=nil:nil 13510=false:216 999=nil:nil 777=nil:nil")       # 100 auf diesem Charakter
        self.assertEqual(w["c.grund"], "Not enough gold on this character (2s 16c missing)")   # der Geldbeutel begrenzt, nicht die Reserve
        self.assertEqual(w["d"], "2589=nil:nil 13510=true:nil 999=nil:nil 777=nil:nil")         # 316 <= 400
        self.assertEqual(w["d.frei"], "400")

    def test_reserve_null_heisst_gold_reicht_nicht(self):
        w = lauf(PAKET + r"""
RH.daten.kaufliste.gold, RH.daten.kaufliste.reserve = 50, 0
local z = RH.Kauf.Liste()
P("g", Z(z, 13510).zgrund); P("bez", Z(z, 2589).bez)
""", locale="deDE")
        self.assertEqual(w["g"], "Gold reicht nicht (fehlt 2s 66c, jetzt geprüft)")
        self.assertEqual(w["bez"], "nil")


# RH.ListenLage (seit Paket 5 am Ende von KaufLage.lua; bis dahin in Fenster.lua): Kurzlage fuer Leisten-Tooltip und GROB-Uebersicht.
SICHT = r"""
RH.Realm = function() return "Realm" end
C_Item.GetItemCount = function(i, bank) if i == 13446 then return bank and 9 or 7 end return 0 end
RH.daten.listenBestand = { [13446] = { g = 5, orte = { { n = "Tester", t = 3, b = 2 } } }, [3928] = { g = 4 } }
besitzer = "Tester-Realm"
function RH.ListenSicht()
  return {
    folge = { "V1", "V2", "W1" },
    listen = { V1 = { id = "V1", art = "vorrat", name = "Raidvorrat" },
               V2 = { id = "V2", art = "vorrat", name = "Krieger (Tester)", vorlage = "kt", besitzer = besitzer },
               W1 = { id = "W1", art = "wagen", name = "Zettel" } },
    zeilen = { { id = "Z3", liste = "V1", item = 2589, ziel = 10 },
               { id = "Z1", liste = "V2", item = 13446, min = 10, ziel = 20, unterwegs = 2 },   -- 9 (Bank, live) + 2 unterwegs < 20
               { id = "Z2", liste = "V2", item = 3928, min = 4 },                               -- 4 auf anderen Charakteren: genug
               { id = "Z4", liste = "W1", item = 13510, menge = 5 },                            -- Einkaufszettel: kein Vorrat
               { id = "Z5", liste = "V2", item = "kaputt", ziel = 3 } },                        -- ohne Item-Id: uebergangen
  }
end
function Lage(n)
  local l = RH.ListenLage()
  for _, k in ipairs({ "kaufenOffen", "kaufbereit", "zurueck", "fehlen", "vorratPosten", "vorratName", "profil" }) do P(n .. "." .. k, l[k]) end
end
"""


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class ListenLage(unittest.TestCase):
    def test_kaufen_aus_der_kaufliste(self):
        w = lauf(PAKET + SICHT + r"""
RH.ListenSicht = nil
Lage("a")
RH.daten.kaufliste.zeilen[1].bez = false                  -- Companion: jetzt nicht bezahlbar -> zurueckgestellt, nicht kaufbereit
Lage("b")
RH.Eintrag("kauf_ok", { item = 13510, menge = 10 })       -- bestaetigt gekauft: nicht mehr offen
Lage("c")
""")
        # 13510 (3 unter Limit) und 2589 (2 unter Limit) kaufbereit; 999 ohne Preisstufen offen, aber nicht kaufbereit; 777 nicht offen;
        # dazu zaehlt kopf.warten (555, Wunsch ueber dem Limit) als offen (KaufLage.lua RH.ListenLage).
        self.assertEqual((w["a.kaufenOffen"], w["a.kaufbereit"], w["a.zurueck"]), ("4", "2", "0"))
        self.assertEqual((w["a.fehlen"], w["a.vorratPosten"], w["a.vorratName"], w["a.profil"]), ("0", "0", "nil", "false"))   # ohne Sicht
        self.assertEqual((w["b.kaufenOffen"], w["b.kaufbereit"], w["b.zurueck"]), ("4", "1", "1"))
        self.assertEqual((w["c.kaufenOffen"], w["c.kaufbereit"], w["c.zurueck"]), ("3", "1", "0"))

    def test_vorrat_aus_der_listensicht(self):
        w = lauf(PAKET + SICHT + r"""
Lage("eigen")
besitzer = "Anderer-Realm"                                 -- kein Profil dieses Charakters: alle Vorratslisten
Lage("alle")
function RH.ListenSicht() return { listen = {} } end      -- kaputte Sicht: nur Kaufen
Lage("kaputt")
RH.daten.kaufliste = nil
function RH.ListenSicht() return nil end
Lage("leer")
""")
        self.assertEqual((w["eigen.vorratName"], w["eigen.profil"]), ("Krieger (Tester)", "true"))
        self.assertEqual((w["eigen.vorratPosten"], w["eigen.fehlen"]), ("2", "1"))          # nur das Profil: Z1 fehlt, Z2 genug
        self.assertEqual((w["alle.vorratName"], w["alle.profil"]), ("Raidvorrat", "false"))   # Name der ersten Vorratszeile
        self.assertEqual((w["alle.vorratPosten"], w["alle.fehlen"]), ("3", "2"))            # Z3 (2589: nichts da) fehlt dazu
        self.assertEqual((w["kaputt.vorratPosten"], w["kaputt.fehlen"], w["kaputt.kaufenOffen"]), ("0", "0", "4"))
        self.assertEqual((w["leer.kaufenOffen"], w["leer.vorratPosten"], w["leer.vorratName"]), ("0", "0", "nil"))


class Quelltext(unittest.TestCase):
    def test_liest_ueber_abschnitt_kein_ah_kein_takt(self):
        roh = (QUELLE / "KaufLage.lua").read_text(encoding="utf8")
        code = ohne_text(roh)
        self.assertIn('RH.Abschnitt("kaufliste")', roh)
        self.assertNotRegex(code, r"RH\.daten\.kaufliste|C_AuctionHouse|OnUpdate|C_Timer|CreateFrame|SetScript|RegisterEvent|RH\.Eintrag")
        self.assertNotRegex(code, r"\b(?!GetBuybackItem(?:Info|Link)\b)\w*(Buy|Purchase|Bid)\w*\s*\(")
        self.assertIn("RH.PruefeKauf(stufen, grenze, menge", code)


if __name__ == "__main__":
    unittest.main()
