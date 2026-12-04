"""AH-Kern fuer GROB (Ein Fenster, 02.12.2026): addon\\RobsHandel\\AHAktion.lua (RH.AH).

Lua 5.1 mit nachgebautem C_AuctionHouse (ohne Interpreter uebersprungen): Suche mit Wiederholung bis die Itemdaten da sind,
Liste scannen nur ueber Scan.lua, Mitlesen von Robs eigenen Suchen (ohne eigene Angebote), Einstellen in zwei Klicks mit allen
Sicherungen, Bestaetigung verfaellt bei Aenderung und nach Zeit, Sperre gegen Doppelklick, verzoegerte Antwort, AH schliesst
waehrend der Aktion, Abbrechen nur mit eindeutiger auctionID und Bestaetigung, Nachlauf zaehlt neben Fenster.lua genau einmal.
Text: kein OnUpdate, kein C_Timer, kein Kauf, genau eine Stelle je AH-Aufruf.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_addon import ohne_text
from tests.test_daten_schema3 import _lua51

QUELLE = Path(__file__).resolve().parent.parent / "addon" / "RobsHandel"
LUA = _lua51()

# Gemeinsame Attrappen fuer test_ahaktion und test_kauflage. Uhr: time() = uhr, GetTime() = gt; Vergehe(s) laesst beide laufen
# und feuert faellige RH.Spaeter-Zeitgeber in Zeitfolge.
PRELUDE = r"""
QUELLE = arg[1]
LOCALE = arg[2] or "enUS"
uhr, gt = 1796000000, 1000
function time() return uhr end
function GetTime() return gt end
function GetLocale() return LOCALE end
geld = 10000000
function GetMoney() return geld end
function P(k, v) print(k .. "=" .. tostring(v)) end

RH = {}
haken = {}
function RH.Bei(ev, f) haken[ev] = haken[ev] or {}; table.insert(haken[ev], f) end
function Feuer(ev, ...) for _, f in ipairs(haken[ev] or {}) do f(...) end end
zeitgeber = {}
function RH.Spaeter(s, f) table.insert(zeitgeber, { um = gt + s, f = f }) end
function Vergehe(s)
  local ziel, start, ustart = gt + s, gt, uhr
  while true do
    local best = nil
    for i, z in ipairs(zeitgeber) do
      if z.um <= ziel and (not best or z.um < zeitgeber[best].um) then best = i end
    end
    if not best then break end
    local z = table.remove(zeitgeber, best)
    if z.um > gt then gt = z.um end
    uhr = ustart + math.floor(gt - start)
    z.f()
  end
  gt = ziel
  uhr = ustart + math.floor(ziel - start)
end
function RH.Fehler(was, text) error(tostring(was) .. ": " .. tostring(text)) end
function RH.Sicher(was, f, ...) return f(...) end
function RH.Name() return "Tester" end
function RH.Geld(k, art, bilder) return tostring(k) .. "c" .. (art == "genau" and bilder and "" or "?") end
RobsHandelDB = { nr = 0, eintraege = {}, zustand = {}, eigenePosts = {} }
function RH.Eintrag(art, t)
  t = t or {}
  RobsHandelDB.nr = RobsHandelDB.nr + 1
  t.nr, t.art, t.zeit = RobsHandelDB.nr, art, time()
  table.insert(RobsHandelDB.eintraege, t)
  return t
end
RH.daten = { erzeugt = uhr, quittung = 0 }
RH.ahOffen = true

aufrufe = {}
local function Log(name, ...) table.insert(aufrufe, { name = name, args = { ... } }) end
function Zahl(name) local n = 0; for _, a in ipairs(aufrufe) do if a.name == name then n = n + 1 end end; return n end
function Letzter(name) local l; for _, a in ipairs(aufrufe) do if a.name == name then l = a end end; return l end

Enum = { ItemCommodityStatus = { Unknown = 0, Item = 1, Commodity = 2 } }
ware, stuecke, keyInfo, artVon = {}, {}, {}, {}
haendler = { [13510] = 1000, [2589] = 10 }
gebuehrFalsch = false
local STUNDEN = { [1] = 2, [2] = 8, [3] = 24 }
C_AuctionHouse = {
  MakeItemKey = function(item) return { itemID = item } end,
  GetItemKeyInfo = function(k) if keyInfo[k.itemID] == false then return nil end return {} end,
  SendSearchQuery = function(k) Log("SendSearchQuery", k.itemID) end,
  GetNumCommoditySearchResults = function(item) return #(ware[item] or {}) end,
  GetCommoditySearchResultInfo = function(item, i) return ware[item][i] end,
  HasFullCommoditySearchResults = function() return true end,
  GetNumItemSearchResults = function(k) return #(stuecke[k.itemID] or {}) end,
  GetItemSearchResultInfo = function(k, i) return stuecke[k.itemID][i] end,
  HasFullItemSearchResults = function() return true end,
  IsThrottledMessageSystemReady = function() return true end,
  IsSellItemValid = function() return true end,
  GetItemCommodityStatus = function(o) return artVon[o.item] or Enum.ItemCommodityStatus.Commodity end,
  CalculateCommodityDeposit = function(item, code, menge)
    local g = math.max(1, math.floor((haendler[item] or 0) * menge * STUNDEN[code] * 25 / 1000))
    if gebuehrFalsch then return g + 1 end
    return g
  end,
  CalculateItemDeposit = function(o, code, menge) return math.max(1, math.floor((haendler[o.item] or 0) * menge * STUNDEN[code] * 25 / 1000)) end,
  PostCommodity = function(...) Log("PostCommodity", ...) end,
  PostItem = function(...) Log("PostItem", ...) end,
  CancelAuction = function(...) Log("CancelAuction", ...) end,
  QueryOwnedAuctions = function(...) Log("QueryOwnedAuctions", ...) end,
}
C_Item = { IsItemDataCachedByID = function() return true end }
taschen = {}
RH.LETZTE_TASCHE = 0
function RH.AnzahlPlaetze(t) return #taschen end
function RH.PlatzInfo(t, p) local x = taschen[p]; if x then return x.id, x.menge end end
ItemLocation = { CreateFromBagAndSlot = function(self, t, p) return { item = taschen[p] and taschen[p].id, IsValid = function() return true end } end }
AuctionHouseFrame = { shown = true, IsShown = function(self) return self.shown end,
                      SelectBrowseResult = function(self, x) Log("SelectBrowseResult", x.itemKey.itemID) end }

function Lade(...)
  local namen = { ... }
  if #namen == 0 then namen = { "Entpacken.lua", "Regel.lua", "Scan.lua", "AHAktion.lua", "KaufLage.lua" } end
  for _, n in ipairs(namen) do
    assert(loadfile(QUELLE .. "/" .. n))("RobsHandel", RH)
  end
end

-- Ein Scan dieser Sitzung fuer item mit den Stufen zeilen ({p, m, e}).
function Gescannt(item, zeilen, alter)
  RH.scan.ergebnis[item] = { zeit = uhr - (alter or 0), zeilen = zeilen, voll = true, brauchbar = true }
end
"""


def lauf(body, locale="enUS"):
    """Fuehrt PRELUDE + body in Lua 5.1 aus; gibt die Ausgabe 'k=v' als dict zurueck."""
    with tempfile.TemporaryDirectory() as ordner:
        skript = Path(ordner) / "probe.lua"
        skript.write_text(PRELUDE + "\n" + body, encoding="utf8")
        r = subprocess.run([LUA, str(skript), str(QUELLE), locale], capture_output=True, text=True, timeout=60, encoding="utf8")
    if r.returncode != 0:
        raise AssertionError(r.stderr or r.stdout)
    return dict(z.split("=", 1) for z in r.stdout.splitlines() if "=" in z)


# Eine Zeile "einstellen" der Engine, wie Fenster.lua sie bekommt.
ZEILE = r"""
zeile = { id = "V|13510|t", aktion = "einstellen", item = 13510, name = "Flask of the Titans", menge = 5, ab = 300000, hoch = 500000,
          leer = 400000, stunden = 24, haendler = 1000, scan = true }
taschen = { { id = 13510, menge = 3 }, { id = 2589, menge = 20 } }
"""


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Suche(unittest.TestCase):
    def test_suche_mit_wiederholung_und_ohne_ah(self):
        w = lauf(r"""
Lade()
RH.ahOffen = false
local ok, grund = RH.AH.Suche(13510)
P("zu.ok", ok); P("zu.grund", grund)
RH.ahOffen = true
AuctionHouseFrame.shown = false
ok, grund = RH.AH.Suche(13510)
P("ansicht.ok", ok); P("ansicht.grund", grund)
AuctionHouseFrame.shown = true
keyInfo[13510] = false
P("warten.ok", RH.AH.Suche(13510))
P("warten.select", Zahl("SelectBrowseResult"))
Vergehe(0.4)
P("noch.select", Zahl("SelectBrowseResult"))
keyInfo[13510] = nil
Vergehe(0.4)
P("dann.select", Zahl("SelectBrowseResult"))
P("dann.item", Letzter("SelectBrowseResult").args[1])
P("anfragen", Zahl("SendSearchQuery"))
""")
        self.assertEqual(w["zu.ok"], "false")
        self.assertEqual(w["zu.grund"], "The auction house is closed.")
        self.assertEqual(w["ansicht.ok"], "false")
        self.assertIn("Blizzard", w["ansicht.grund"])
        self.assertEqual((w["warten.ok"], w["warten.select"], w["noch.select"]), ("true", "0", "0"))
        self.assertEqual((w["dann.select"], w["dann.item"]), ("1", "13510"))
        self.assertEqual(w["anfragen"], "0")                                  # die Suche zeigt nur, sie fragt nicht selbst


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class ScanUndMitlesen(unittest.TestCase):
    def test_scanne_nutzt_scan_lua_und_meldet_fertig(self):
        w = lauf(r"""
Lade()
ware[13510] = { { unitPrice = 350000, quantity = 2 }, { unitPrice = 360000, quantity = 3, numOwnerItems = 1 }, { unitPrice = 370000, quantity = 4, containsOwnerItem = true } }
local info = nil
local ok, n = RH.AH.Scanne({ 13510, 13510 }, function(i) info = i end)
P("ok", ok); P("n", n); P("anfragen", Zahl("SendSearchQuery"))
local ok2, grund2 = RH.AH.Scanne({ 2589 })
P("zweiter", ok2); P("zweiter.grund", grund2)
Feuer("COMMODITY_SEARCH_RESULTS_UPDATED", 13510)
local s = RH.AH.ScanFuer(13510)
P("quelle", s.quelle); P("stufen", #s.stufen)
P("s1", s.stufen[1].p .. "x" .. s.stufen[1].m); P("s2", s.stufen[2].p .. "x" .. s.stufen[2].m)
P("mitgelesen", RH.AH.mitgelesen[13510] ~= nil)
Vergehe(3)
P("fertig", info and info.fertig); P("gesamt", info and info.gesamt); P("abgebrochen", info and info.abgebrochen)
RH.ahOffen = false
P("zu", select(2, RH.AH.Scanne({ 13510 })))
""")
        self.assertEqual((w["ok"], w["n"], w["anfragen"]), ("true", "1", "1"))
        self.assertEqual((w["zweiter"], w["zweiter.grund"]), ("false", "A scan is already running."))
        self.assertEqual((w["quelle"], w["stufen"], w["s1"], w["s2"]), ("scan", "2", "350000x2", "360000x2"))   # eigene raus
        self.assertEqual(w["mitgelesen"], "false")                                                            # kein Doppel
        self.assertEqual((w["fertig"], w["gesamt"], w["abgebrochen"]), ("1", "1", "false"))
        self.assertEqual(w["zu"], "The auction house is closed.")

    def test_eigene_suche_wird_mitgelesen_ohne_anfrage(self):
        w = lauf(r"""
Lade()
P("vorher", RH.AH.ScanFuer(13510))
ware[13510] = { { unitPrice = 340000, quantity = 1, numOwnerItems = 1 }, { unitPrice = 350000, quantity = 5, numOwnerItems = 2 },
                { unitPrice = 355000, quantity = 9, containsOwnerItem = true }, { unitPrice = 360000, quantity = 7 } }
local gemeldet = 0
RH.AH.Beobachte(function() gemeldet = gemeldet + 1 end)
Feuer("COMMODITY_SEARCH_RESULTS_UPDATED", 13510)
local s = RH.AH.ScanFuer(13510)
P("quelle", s.quelle); P("zeit", s.zeit == uhr); P("stufen", #s.stufen)
P("s1", s.stufen[1].p .. "x" .. s.stufen[1].m); P("s2", s.stufen[2].p .. "x" .. s.stufen[2].m)
P("gemeldet", gemeldet); P("anfragen", Zahl("SendSearchQuery"))
-- Einzelstuecke: eigene Auktion zaehlt nicht
stuecke[2589] = { { buyoutAmount = 500, quantity = 2 }, { buyoutAmount = 400, quantity = 1, containsOwnerItem = true } }
Feuer("ITEM_SEARCH_RESULTS_UPDATED", { itemID = 2589 })
local t = RH.AH.ScanFuer(2589)
P("stueck", #t.stufen .. ":" .. t.stufen[1].p .. "x" .. t.stufen[1].m)
-- ein spaeterer eigener Scan ist frischer und gewinnt
Vergehe(10)
Gescannt(13510, { { p = 330000, m = 1, e = 0 } })
P("danach", RH.AH.ScanFuer(13510).quelle .. ":" .. RH.AH.ScanFuer(13510).stufen[1].p)
""")
        self.assertEqual(w["vorher"], "nil")
        self.assertEqual((w["quelle"], w["zeit"], w["stufen"]), ("suche", "true", "2"))
        self.assertEqual((w["s1"], w["s2"]), ("350000x3", "360000x7"))
        self.assertEqual((w["gemeldet"], w["anfragen"]), ("1", "0"))
        self.assertEqual(w["stueck"], "1:500x2")
        self.assertEqual(w["danach"], "scan:330000")


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Einstellen(unittest.TestCase):
    def test_zwei_klicks_ein_aufruf_und_nachlauf(self):
        w = lauf(ZEILE + r"""
Lade()
Gescannt(13510, { { p = 360000, m = 2, e = 0 }, { p = 355000, m = 1, e = 1 } })
local plan, grund = RH.AH.BereiteEinstellen(zeile)
P("grund", grund)
for _, k in ipairs({ "item", "name", "vorhanden", "eingestellt", "reserviert", "menge", "preis", "summe", "gebuehr", "stunden" }) do P("plan." .. k, plan[k]) end
P("posts.nach.erstem", Zahl("PostCommodity") + Zahl("PostItem"))
P("bestaetigung", RH.AH.Bestaetigung() == plan)
local ok, jetzt = RH.AH.Einstellen(plan)
P("ok", ok); P("posts", Zahl("PostCommodity"))
local a = Letzter("PostCommodity").args
P("args", a[1].item .. "," .. a[2] .. "," .. a[3] .. "," .. a[4])
P("laeuft", RH.AH.Laeuft() ~= nil); P("meldung", RH.AH.Meldung())
P("empf", RH.naechsteEmpfehlung)
Feuer("AUCTION_HOUSE_AUCTION_CREATED", 77)
P("zustand", RobsHandelDB.zustand["V|13510|t"].menge); P("post77", RobsHandelDB.eigenePosts[77].menge)
P("frei", RH.AH.Laeuft() == nil); P("offenePost", RH.offenePost); P("danach", RH.AH.Meldung())
-- zweite Runde: nur noch 2 offen (5 - 3), Taschen leer -> nicht da
taschen = { { id = 2589, menge = 20 } }
P("leer", select(2, RH.AH.BereiteEinstellen(zeile)))
""")
        self.assertEqual(w["grund"], "nil")
        self.assertEqual((w["plan.item"], w["plan.name"], w["plan.vorhanden"], w["plan.eingestellt"], w["plan.reserviert"]),
                         ("13510", "Flask of the Titans", "3", "0", "0"))
        self.assertEqual((w["plan.menge"], w["plan.preis"], w["plan.summe"], w["plan.stunden"]), ("3", "359999", "1079997", "24"))
        self.assertEqual(w["plan.gebuehr"], str(1000 * 3 * 24 * 25 // 1000))
        self.assertEqual((w["posts.nach.erstem"], w["bestaetigung"]), ("0", "true"))
        self.assertEqual((w["ok"], w["posts"], w["args"]), ("true", "1", "13510,3,3,359999"))
        self.assertEqual(w["laeuft"], "true")
        self.assertIn("Sent: 3 × Flask of the Titans", w["meldung"])
        self.assertEqual(w["empf"], "V|13510|t")
        self.assertEqual((w["zustand"], w["post77"], w["frei"], w["offenePost"]), ("3", "3", "true", "nil"))
        self.assertEqual(w["danach"], "Posted: 3 × Flask of the Titans.")
        self.assertEqual(w["leer"], "not in your bags")

    def test_alle_sicherungen(self):
        w = lauf(ZEILE + r"""
Lade()
local function G(z) local p, g = RH.AH.BereiteEinstellen(z); RH.AH.Verwirf(); return p and "PLAN" or g end
local function Mit(k, v) local z = {}; for a, b in pairs(zeile) do z[a] = b end; z[k] = v; return z end
P("erst_scannen", G(zeile))
Gescannt(13510, { { p = 360000, m = 2, e = 0 } }, 301)
P("scan_alt", G(zeile))
Gescannt(13510, { { p = 360000, m = 2, e = 0 } })
P("ok", G(zeile))
RH.ahOffen = false; P("zu", G(zeile)); RH.ahOffen = true
P("variante", G(Mit("scan", false)))
P("anderer", G(Mit("charakter", "Jemand")))
RH.daten.erzeugt = uhr - 121 * 60; P("liste_alt", G(zeile)); RH.daten.erzeugt = uhr
P("grenzen", G(Mit("ab", nil)))
P("hoch_unter_ab", G(Mit("hoch", 100)))
P("halten", G(Mit("ab", 370000)))
P("laufzeit", G(Mit("stunden", 12)))
RobsHandelDB.zustand["V|13510|t"] = { menge = 5 }; P("erledigt", G(zeile)); RobsHandelDB.zustand["V|13510|t"] = nil
P("reserviert", G(Mit("reserviert", 3)))
local z = Mit("reserviert", 1); local p = RH.AH.BereiteEinstellen(z); P("menge_mit_reserve", p.menge); RH.AH.Verwirf()
artVon[13510] = 0; P("art", G(zeile)); artVon[13510] = nil
gebuehrFalsch = true; P("gebuehr", G(zeile)); gebuehrFalsch = false
geld = 10; P("gold", G(zeile)); geld = 10000000
C_AuctionHouse.IsSellItemValid = function() return false end; P("unverkaeuflich", G(zeile)); C_AuctionHouse.IsSellItemValid = function() return true end
RH.offenePost = { id = "alt" }; P("offen", G(zeile)); RH.offenePost = nil
artVon[13510] = Enum.ItemCommodityStatus.Item; local s = RH.AH.BereiteEinstellen(zeile); P("stueck", s.menge .. ":" .. tostring(s.ware))
RH.AH.Einstellen(s); P("postitem", Zahl("PostItem") .. ":" .. Zahl("PostCommodity"))
""")
        self.assertEqual(w["erst_scannen"], "scan first")
        self.assertEqual(w["scan_alt"], "Scan older than 5 minutes: scan again")
        self.assertEqual(w["ok"], "PLAN")
        self.assertEqual(w["zu"], "The auction house is closed.")
        self.assertEqual(w["variante"], "Variant: post it yourself")
        self.assertEqual(w["anderer"], "This row belongs to another character.")
        self.assertEqual(w["liste_alt"], "List too old: sync first (/reload)")
        self.assertEqual(w["grenzen"], "Price limits missing in the list")
        self.assertEqual(w["hoch_unter_ab"], "Price limits missing in the list")
        self.assertEqual(w["halten"], "billigstes unter der Untergrenze: halten")
        self.assertEqual(w["laufzeit"], "unknown duration")
        self.assertEqual(w["erledigt"], "done")
        self.assertEqual(w["reserviert"], "Everything in your bags is reserved.")
        self.assertEqual(w["menge_mit_reserve"], "2")
        self.assertEqual(w["art"], "Item type unknown")
        self.assertIn("Deposit does not match the formula", w["gebuehr"])
        self.assertEqual(w["gold"], "Not enough gold for the deposit")
        self.assertEqual(w["unverkaeuflich"], "in your bags, but the client says it cannot be sold")
        self.assertEqual(w["offen"], "The last auction house action is still running.")
        self.assertEqual(w["stueck"], "1:false")
        self.assertEqual(w["postitem"], "1:0")

    def test_bestaetigung_verfaellt_bei_aenderung_und_zeit(self):
        w = lauf(ZEILE + r"""
Lade()
Gescannt(13510, { { p = 360000, m = 2, e = 0 } })
local plan = RH.AH.BereiteEinstellen(zeile)
Gescannt(13510, { { p = 358000, m = 2, e = 0 } })            -- neuer Scan, anderer Preis
P("preis", select(2, RH.AH.Einstellen(plan)))
P("verbraucht", select(2, RH.AH.Einstellen(plan)))         -- derselbe Plan noch einmal: erst neu ansehen
plan = RH.AH.BereiteEinstellen(zeile)
taschen[1].menge = 2                                       -- Menge aendert sich
P("menge", select(2, RH.AH.Einstellen(plan)))
plan = RH.AH.BereiteEinstellen(zeile)
taschen[1].id = 2589                                       -- Item weg aus dem Platz
P("item", select(2, RH.AH.Einstellen(plan)))
taschen[1].id = 13510
plan = RH.AH.BereiteEinstellen(zeile)
Vergehe(6.5)
P("bestaetigung", RH.AH.Bestaetigung())
P("zeit", select(2, RH.AH.Einstellen(plan)))
local fremd = { item = 13510, menge = 2, preis = 1 }
RH.AH.BereiteEinstellen(zeile)
P("fremder_plan", select(2, RH.AH.Einstellen(fremd)))
P("posts", Zahl("PostCommodity") + Zahl("PostItem"))
""")
        self.assertEqual(w["preis"], "Price, quantity or item changed. Please review again.")
        self.assertEqual(w["verbraucht"], "Review \"Post\" first, then confirm.")
        self.assertEqual(w["menge"], "Price, quantity or item changed. Please review again.")
        self.assertEqual(w["item"], "not in your bags")
        self.assertEqual(w["bestaetigung"], "nil")
        self.assertEqual(w["zeit"], "Review \"Post\" first, then confirm.")
        self.assertEqual(w["fremder_plan"], "Review \"Post\" first, then confirm.")
        self.assertEqual(w["posts"], "0")

    def test_doppelklick_und_verzoegerte_antwort(self):
        w = lauf(ZEILE + r"""
Lade()
Gescannt(13510, { { p = 360000, m = 2, e = 0 } })
local plan = RH.AH.BereiteEinstellen(zeile)
P("eins", RH.AH.Einstellen(plan))
P("zwei", select(2, RH.AH.Einstellen(plan)))
P("neu", select(2, RH.AH.BereiteEinstellen(zeile)))
P("abbruch", select(2, RH.AH.Abbrechen(5)))
P("posts", Zahl("PostCommodity"))
Vergehe(7)
P("noch", RH.AH.Laeuft() ~= nil)
Vergehe(1.5)
P("frei", RH.AH.Laeuft() == nil); P("offenePost", RH.offenePost); P("meldung", RH.AH.Meldung())
Feuer("AUCTION_HOUSE_AUCTION_CREATED", 9)                    -- kommt die Antwort doch noch, zaehlt sie nicht doppelt
P("zustand", RobsHandelDB.zustand["V|13510|t"])
""")
        self.assertEqual(w["eins"], "true")
        self.assertEqual(w["zwei"], "The last auction house action is still running.")
        self.assertEqual(w["neu"], "The last auction house action is still running.")
        self.assertEqual(w["abbruch"], "The last auction house action is still running.")
        self.assertEqual(w["posts"], "1")
        self.assertEqual(w["noch"], "true")
        self.assertEqual((w["frei"], w["offenePost"]), ("true", "nil"))
        self.assertEqual(w["meldung"], "No answer from the auction house. Please check \"My auctions\".")
        self.assertEqual(w["zustand"], "nil")

    def test_ah_schliesst_waehrend_der_aktion_und_fehler(self):
        w = lauf(ZEILE + r"""
Lade()
Gescannt(13510, { { p = 360000, m = 2, e = 0 } })
local plan = RH.AH.BereiteEinstellen(zeile)
RH.AH.Einstellen(plan)
RH.ahOffen = false
Feuer("AUCTION_HOUSE_CLOSED")
P("frei", RH.AH.Laeuft() == nil); P("offenePost", RH.offenePost); P("meldung", RH.AH.Meldung())
P("bereite", select(2, RH.AH.BereiteEinstellen(zeile)))
-- erster Klick, dann schliesst das AH: Bestaetigung weg
RH.ahOffen = true
plan = RH.AH.BereiteEinstellen(zeile)
Feuer("AUCTION_HOUSE_CLOSED")
P("bestaetigung", RH.AH.Bestaetigung())
-- Ablehnung durch das AH
RH.ahOffen = true
plan = RH.AH.BereiteEinstellen(zeile)
RH.AH.Einstellen(plan)
Feuer("AUCTION_HOUSE_POST_ERROR")
P("fehler.frei", RH.AH.Laeuft() == nil); P("fehler.meldung", RH.AH.Meldung()); P("fehler.offen", RH.offenePost)
P("posts", Zahl("PostCommodity"))
""", locale="deDE")
        self.assertEqual((w["frei"], w["offenePost"]), ("true", "nil"))
        self.assertIn("während der Aktion geschlossen", w["meldung"])
        self.assertEqual(w["bereite"], "Das Auktionshaus ist zu.")
        self.assertEqual(w["bestaetigung"], "nil")
        self.assertEqual((w["fehler.frei"], w["fehler.offen"]), ("true", "nil"))
        self.assertEqual(w["fehler.meldung"], "Das Auktionshaus hat die Einstellung abgelehnt.")
        self.assertEqual(w["posts"], "2")

    def test_neben_fenster_lua_zaehlt_einmal(self):
        """Fenster.lua hat dieselben Haken (310-345). Laeuft deren Kopie zuerst, zaehlt die Einstellung trotzdem genau einmal."""
        w = lauf(ZEILE + r"""
Lade("Entpacken.lua", "Regel.lua", "Scan.lua")
RH.Bei("AUCTION_HOUSE_AUCTION_CREATED", function(nummer)
  local offen = RH.offenePost
  if not offen then return end
  RH.offenePost = nil
  if nummer then RobsHandelDB.eigenePosts[nummer] = { id = offen.id, menge = offen.menge, zeit = time() } end
  local z = RobsHandelDB.zustand[offen.id]
  if type(z) ~= "table" then z = { menge = 0 }; RobsHandelDB.zustand[offen.id] = z end
  z.menge = (z.menge or 0) + offen.menge
end)
RH.Bei("AUCTION_CANCELED", function(nummer)
  local post = nummer and RobsHandelDB.eigenePosts[nummer]
  if not post then return end
  RobsHandelDB.eigenePosts[nummer] = nil
  local z = RobsHandelDB.zustand[post.id]
  if type(z) == "table" then z.menge = math.max(0, (z.menge or 0) - (post.menge or 0)) end
end)
Lade("AHAktion.lua")
Gescannt(13510, { { p = 360000, m = 2, e = 0 } })
RH.AH.Einstellen(RH.AH.BereiteEinstellen(zeile))
Feuer("AUCTION_HOUSE_AUCTION_CREATED", 41)
P("zustand", RobsHandelDB.zustand["V|13510|t"].menge); P("frei", RH.AH.Laeuft() == nil)
Feuer("AUCTION_CANCELED", 41)
P("nach_abbruch", RobsHandelDB.zustand["V|13510|t"].menge)
""")
        self.assertEqual((w["zustand"], w["frei"], w["nach_abbruch"]), ("3", "true", "0"))


@unittest.skipUnless(LUA, "kein lua5.1 (Interpreter) gefunden")
class Abbrechen(unittest.TestCase):
    def test_eindeutig_mit_bestaetigung_genau_ein_aufruf(self):
        w = lauf(r"""
Lade()
RH.eigene = { { id = 501, item = 13510, m = 2, p = 700000, status = 0, abbruch = 0 }, { id = 502, item = 2589, m = 20, p = 100, status = 1 },
              { id = 503, item = 2589, m = 5, p = 90, status = 0, abbruch = 1200 } }
P("eigene", #RH.AH.EigeneAuktionen())
P("ohne", select(2, RH.AH.Abbrechen(nil)))
P("verkauft", select(2, RH.AH.Abbrechen(502)))
P("falsches_item", select(2, RH.AH.Abbrechen({ id = 501, item = 2589 })))
local r, text = RH.AH.Abbrechen({ id = 503, item = 2589 })
P("frage", r); P("text", text); P("calls", Zahl("CancelAuction"))
P("andere", RH.AH.Abbrechen(501))                     -- andere Auktion: neue Frage, kein Aufruf
P("calls2", Zahl("CancelAuction"))
P("zweit", RH.AH.Abbrechen(501))
P("calls3", Zahl("CancelAuction")); P("id", Letzter("CancelAuction").args[1])
P("dritt", select(2, RH.AH.Abbrechen(501)))
Vergehe(1.5); P("abfrage", Zahl("QueryOwnedAuctions"))
Feuer("AUCTION_CANCELED", 501)
P("frei", RH.AH.Laeuft() == nil); P("meldung", RH.AH.Meldung())
RH.AH.Abbrechen(503); Vergehe(7)
P("abgelaufen", RH.AH.Abbrechen(503)); P("calls4", Zahl("CancelAuction"))
RH.ahOffen = false
P("zu", select(2, RH.AH.Abbrechen(503)))
""")
        self.assertEqual(w["eigene"], "2")
        self.assertEqual(w["ohne"], "Which auction? Please select one of your auctions.")
        self.assertEqual(w["verkauft"], "This auction is no longer running (or is not yours).")
        self.assertEqual(w["falsches_item"], "This auction is no longer running (or is not yours).")
        self.assertEqual((w["frage"], w["calls"]), ("frage", "0"))
        self.assertIn("(5)? The deposit is lost, cancelling costs 1200c.", w["text"])
        self.assertEqual((w["andere"], w["calls2"]), ("frage", "0"))
        self.assertEqual((w["zweit"], w["calls3"], w["id"]), ("true", "1", "501"))
        self.assertEqual(w["dritt"], "The last auction house action is still running.")
        self.assertEqual(w["abfrage"], "1")
        self.assertEqual((w["frei"], w["meldung"]), ("true", "Auction cancelled."))
        self.assertEqual((w["abgelaufen"], w["calls4"]), ("frage", "1"))
        self.assertEqual(w["zu"], "The auction house is closed.")


class Quelltext(unittest.TestCase):
    def setUp(self):
        self.roh = (QUELLE / "AHAktion.lua").read_text(encoding="utf8")
        self.code = ohne_text(self.roh)

    def test_kein_takt_kein_kauf_eine_stelle_je_aufruf(self):
        self.assertNotRegex(self.code, r'OnUpdate|C_Timer|NewTicker|CreateFrame|hooksecurefunc')
        self.assertNotRegex(self.code, r"\b(?!GetBuybackItem(?:Info|Link)\b)\w*(Buy|Purchase|Bid)\w*\s*\(")
        aufrufe = re.findall(r"C_AuctionHouse\s*\.\s*(\w+)\s*\(", self.code)
        for name in ("PostCommodity", "PostItem", "CancelAuction"):
            self.assertEqual(aufrufe.count(name), 1, name)
        self.assertNotIn("SendSearchQuery", aufrufe)                       # gescannt wird nur ueber Scan.lua
        self.assertIn("RH.StarteScan(items)", self.code)
        self.assertNotIn('RH.Eintrag("kauf_ok"', self.roh)

    def test_texte_de_und_en_gleiche_schluessel(self):
        w = lauf("Lade('AHAktion.lua')\nlocal n = 0\nfor k in pairs(RH.AH.TEXTE.de) do assert(RH.AH.TEXTE.en[k], k); n = n + 1 end\n"
                 "for k in pairs(RH.AH.TEXTE.en) do assert(RH.AH.TEXTE.de[k], k) end\nP('n', n)") if LUA else {"n": "1"}
        self.assertGreater(int(w["n"]), 0)


if __name__ == "__main__":
    unittest.main()
