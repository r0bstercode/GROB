-- RobsHandel, AH-Kern fuer GROB (Ein Fenster, 02.12.2026): alles, was mit dem Auktionshaus spricht, hinter RH.AH.
--
--   RH.AH.Offen()                   -> true, wenn das Auktionshaus offen ist
--   RH.AH.Suche(item)               -> true | false, grund   Blizzards Ansicht zeigt das Item (wie ZeigeImAH in Fenster.lua)
--   RH.AH.Scanne(items, fertig)     -> true, anzahl | false, grund   ruft RH.StarteScan (Scan.lua); fertig(info) am Ende
--   RH.AH.ScanFuer(item)            -> { zeit, stufen = {{p, m}}, quelle = "scan"|"suche", voll } dieser Sitzung oder nil
--   RH.AH.BereiteEinstellen(zeile)  -> plan | nil, grund     erster Klick: rechnet, prueft, zeigt; nichts geht ans AH
--   RH.AH.Einstellen(plan)          -> true, plan | false, grund   zweiter Klick: genau ein Aufruf PostCommodity/PostItem
--   RH.AH.Abbrechen(auktion)        -> "frage", text | true, text | false, grund   zwei Klicks, genau ein CancelAuction
--   RH.AH.EigeneAuktionen()         -> laufende eigene Auktionen (status 0) aus RH.eigene (Messung.lua)
--   dazu: RH.AH.Bestaetigung(), RH.AH.Verwirf(), RH.AH.Laeuft(), RH.AH.Meldung(), RH.AH.Beobachte(f), RH.AH.FrageEigeneAb()
--
-- Sicherungen beim Einstellen (dieselben wie Bereite/StelleEin in Fenster.lua 214-308, im Spiel bestaetigt): AH offen,
-- Zeile nicht scan=false, Paket hoechstens 120 min alt, eigener Scan brauchbar und hoechstens 5 min alt, Grenzen ab/hoch da,
-- Preis aus RH.PreisZumEinstellen und im Rahmen, Laufzeit 2/8/24 h, Item in den Taschen und laut Client verkaufbar, Rest > 0,
-- Art Ware/Stueck bekannt, Gebuehr des Clients = Formel, Gold reicht, keine offene Einstellung, zweiter Klick binnen 6 s
-- mit unveraendertem Item, Preis und Menge. Waehrend eine Aktion laeuft, ist alles gesperrt; die Sperre loest die Antwort
-- des AH, ein Fehler, das Schliessen des AH oder nach 8 s die Zeit (jeweils mit Meldung).
--
-- Mitlesen: Sucht Rob selbst in Blizzards Ansicht, liest diese Datei die angezeigten Preisstufen (nur fremde Angebote) als
-- frische Stufen mit. Keine eigene Anfrage, kein Kauf. Kein OnUpdate: Zeitgeber ueber RH.Spaeter.

local _, RH = ...

RH.AH = RH.AH or {}
local AH = RH.AH

AH.BESTAETIGUNG = 6                 -- Sekunden: so lange gilt der erste Klick (wie SCHARF_SEKUNDEN im alten Fenster)
AH.ANTWORT = 8                      -- Sekunden: so lange wartet eine Aktion auf die Antwort des AH (wie offenePost)
AH.LISTE_HOECHSTENS = 120 * 60
AH.SCAN_HOECHSTENS = 5 * 60
local LAUFZEIT = { [2] = 1, [8] = 2, [24] = 3 }
local MAX_STUFEN = 50

AH.mitgelesen = AH.mitgelesen or {}  -- item -> { zeit, stufen = {{p, m}}, voll }
AH.laeuft = nil                       -- { art = "einstellen"|"abbrechen", ... } solange eine Antwort aussteht
AH.bestaetigung = nil                 -- { plan, um } nach dem ersten Klick "Einstellen"
AH.abbruchFrage = nil                 -- { id, item, um } nach dem ersten Klick "Abbrechen"
AH.meldung = nil
local beobachter = {}
local folge = 0

-- ---------------------------------------------------------------------------
-- Texte (de + en)
-- ---------------------------------------------------------------------------

local DE = {
  ah_zu = "Das Auktionshaus ist zu.",
  ansicht_fehlt = "Dafür Blizzards Ansicht öffnen (Reiter Kaufen).",
  item_fehlt = "Kein Item gewählt.",
  laeuft = "Die letzte Aktion am Auktionshaus läuft noch.",
  scan_laeuft = "Ein Scan läuft schon.",
  scan_leer = "Nichts zu scannen: die Liste ist leer.",
  scan_kann_nicht = "Der Scan konnte nicht starten.",
  variante = "Variante: selbst einstellen",
  anderer_char = "Diese Zeile gehört zu einem anderen Charakter.",
  liste_alt = "Liste zu alt: erst abgleichen (/reload)",
  erst_scannen = "erst scannen",
  scan_alt = "Scan älter als 5 Minuten: neu scannen",
  grenzen = "Grenzen fehlen in der Liste",
  preis_rahmen = "Preis außerhalb der Grenzen",
  laufzeit = "unbekannte Laufzeit",
  nicht_verkaufbar = "in den Taschen, aber laut Client nicht verkaufbar",
  nicht_da = "nicht in den Taschen",
  erledigt = "erledigt",
  reserviert = "Alles in den Taschen ist reserviert.",
  art = "Art des Items unbekannt",
  gebuehr = "Gebühr passt nicht zur Formel (%s statt %s)",
  gold = "Gold reicht nicht für die Gebühr",
  erst_bereiten = "Erst „Einstellen“ ansehen, dann bestätigen.",
  abgelaufen = "Bestätigung abgelaufen. Bitte neu ansehen.",
  geaendert = "Preis, Menge oder Item hat sich geändert. Bitte neu ansehen.",
  gesendet = "Gesendet: %d × %s zu %s. Warte auf das Auktionshaus …",
  eingestellt = "Eingestellt: %d × %s.",
  abgelehnt = "Das Auktionshaus hat die Einstellung abgelehnt.",
  keine_antwort = "Keine Antwort vom Auktionshaus. Bitte unter „Meine Auktionen“ nachsehen.",
  zu_waehrend = "Das Auktionshaus wurde während der Aktion geschlossen. Ergebnis unklar: beim nächsten Besuch unter „Meine Auktionen“ nachsehen.",
  abbruch_unklar = "Welche Auktion? Bitte eine eigene Auktion wählen.",
  abbruch_weg = "Diese Auktion läuft nicht mehr (oder ist nicht deine).",
  abbruch_frage = "%s (%d Stück) abbrechen? Die Einstellgebühr ist verloren%s. Zum Bestätigen noch einmal klicken.",
  abbruch_kosten = ", Abbruch kostet %s",
  abbruch_gesendet = "Abbruch gesendet. Warte auf das Auktionshaus …",
  abgebrochen = "Auktion abgebrochen.",
}

local EN = {
  ah_zu = "The auction house is closed.",
  ansicht_fehlt = "Open Blizzard's auction view first (Buy tab).",
  item_fehlt = "No item selected.",
  laeuft = "The last auction house action is still running.",
  scan_laeuft = "A scan is already running.",
  scan_leer = "Nothing to scan: the list is empty.",
  scan_kann_nicht = "The scan could not start.",
  variante = "Variant: post it yourself",
  anderer_char = "This row belongs to another character.",
  liste_alt = "List too old: sync first (/reload)",
  erst_scannen = "scan first",
  scan_alt = "Scan older than 5 minutes: scan again",
  grenzen = "Price limits missing in the list",
  preis_rahmen = "Price outside the limits",
  laufzeit = "unknown duration",
  nicht_verkaufbar = "in your bags, but the client says it cannot be sold",
  nicht_da = "not in your bags",
  erledigt = "done",
  reserviert = "Everything in your bags is reserved.",
  art = "Item type unknown",
  gebuehr = "Deposit does not match the formula (%s instead of %s)",
  gold = "Not enough gold for the deposit",
  erst_bereiten = "Review \"Post\" first, then confirm.",
  abgelaufen = "Confirmation expired. Please review again.",
  geaendert = "Price, quantity or item changed. Please review again.",
  gesendet = "Sent: %d × %s at %s. Waiting for the auction house …",
  eingestellt = "Posted: %d × %s.",
  abgelehnt = "The auction house rejected the posting.",
  keine_antwort = "No answer from the auction house. Please check \"My auctions\".",
  zu_waehrend = "The auction house was closed during the action. Result unknown: check \"My auctions\" on your next visit.",
  abbruch_unklar = "Which auction? Please select one of your auctions.",
  abbruch_weg = "This auction is no longer running (or is not yours).",
  abbruch_frage = "Cancel %s (%d)? The deposit is lost%s. Click again to confirm.",
  abbruch_kosten = ", cancelling costs %s",
  abbruch_gesendet = "Cancel sent. Waiting for the auction house …",
  abgebrochen = "Auction cancelled.",
}

local texte = DE
local okOrt, ort = pcall(GetLocale)
if not (okOrt and ort == "deDE") then
  texte = EN
end
AH.TEXTE = { de = DE, en = EN }

local function T(schluessel)
  local t = texte[schluessel]
  if t == nil then
    t = DE[schluessel]
  end
  if t == nil then
    t = tostring(schluessel)
  end
  return t
end

local function TF(schluessel, ...)
  local ok, s = pcall(string.format, T(schluessel), ...)
  if ok then
    return s
  end
  return T(schluessel)
end

-- Gebuehr, Einstellpreis und Abbruchkosten: bis aufs Kupfer, mit Muenzbildern (Geldregel D-G3, Kern.lua RH.Geld "genau").
local function Gold(k)
  if RH.Geld then
    return RH.Geld(k, "genau", true)
  end
  return tostring(k)
end

local function Jetzt()
  return GetTime()
end

-- ---------------------------------------------------------------------------
-- Beobachter: GROB zeichnet neu, wenn sich hier etwas aendert (Meldung, Sperre, mitgelesene Stufen)
-- ---------------------------------------------------------------------------

function AH.Beobachte(f)
  if type(f) == "function" then
    table.insert(beobachter, f)
  end
end

local function Melde(text)
  if text ~= nil then
    AH.meldung = text
  end
  for i = 1, #beobachter do
    local ok, fehler = pcall(beobachter[i])
    if not ok and RH.Fehler then
      RH.Fehler("AH-Beobachter", fehler)
    end
  end
end

function AH.Meldung()
  return AH.meldung
end

function AH.LoescheMeldung()
  AH.meldung = nil
end

function AH.Laeuft()
  return AH.laeuft
end

function AH.Offen()
  return RH.ahOffen == true
end

local function ItemName(item, zeile)
  if type(zeile) == "table" and type(zeile.name) == "string" and zeile.name ~= "" then
    return zeile.name
  end
  local f = (C_Item and C_Item.GetItemNameByID) or nil
  if f then
    local ok, name = pcall(f, item)
    if ok and type(name) == "string" and name ~= "" then
      return name
    end
  end
  return "Item " .. tostring(item)
end

-- ---------------------------------------------------------------------------
-- Suche in Blizzards Ansicht (Fenster.lua ZeigeImAH 359-377, im Spiel bestaetigt)
-- ---------------------------------------------------------------------------

local function ZeigeImAH(item, versuch)
  local F = AuctionHouseFrame
  if not (F and F.IsShown and F:IsShown() and F.SelectBrowseResult) then
    return false, T("ansicht_fehlt")
  end
  local schluessel = C_AuctionHouse.MakeItemKey(item)
  if C_AuctionHouse.GetItemKeyInfo and not C_AuctionHouse.GetItemKeyInfo(schluessel) then
    -- Die Itemdaten laedt der Client nach; kurz warten und noch einmal (hoechstens fuenfmal).
    if (versuch or 1) < 5 then
      RH.Spaeter(0.4, function()
        if AH.Offen() then
          ZeigeImAH(item, (versuch or 1) + 1)
        end
      end)
    end
    return true
  end
  F:SelectBrowseResult({ itemKey = schluessel, minPrice = 0, totalQuantity = 0 })
  return true
end

function AH.Suche(item)
  item = tonumber(item)
  if not item or item <= 0 then
    return false, T("item_fehlt")
  end
  if not AH.Offen() then
    return false, T("ah_zu")
  end
  if not (C_AuctionHouse and C_AuctionHouse.MakeItemKey) then
    return false, T("ansicht_fehlt")
  end
  return ZeigeImAH(item, 1)
end

-- ---------------------------------------------------------------------------
-- Liste scannen: nur ueber Scan.lua (RH.StarteScan), kein eigener Scanner
-- ---------------------------------------------------------------------------

function AH.Scanne(items, fertig)
  if not AH.Offen() then
    return false, T("ah_zu")
  end
  if RH.scan and RH.scan.laeuft then
    return false, T("scan_laeuft")
  end
  if type(items) ~= "table" or #items == 0 then
    return false, T("scan_leer")
  end
  if not (RH.StarteScan and RH.HatAH and RH.HatAH()) then
    return false, T("scan_kann_nicht")
  end
  if not RH.StarteScan(items) then
    return false, T("scan_kann_nicht")
  end
  local S = RH.scan
  if type(fertig) == "function" then
    local function Warte()
      if S.laeuft then
        RH.Spaeter(1, Warte)
        return
      end
      local ok, fehler = pcall(fertig, { fertig = S.fertig or 0, gesamt = S.gesamt or 0, abgebrochen = (S.abgebrochen or not AH.Offen()) and true or false })
      if not ok and RH.Fehler then
        RH.Fehler("Scan fertig", fehler)
      end
      Melde()
    end
    RH.Spaeter(1, Warte)
  end
  return true, S.gesamt or #items
end

-- Fremde Stufen { p, m } nach Preis, gleiche Preise zusammengefasst. e = 1 (eigen) und e = 2 (unklar) zaehlen nicht.
local function Fremde(zeilen)
  local je, aus = {}, {}
  for i = 1, #zeilen do
    local z = zeilen[i]
    local p, m = type(z) == "table" and tonumber(z.p), type(z) == "table" and tonumber(z.m)
    if p and m and p > 0 and m > 0 and (z.e or 0) == 0 then
      if je[p] then
        je[p].m = je[p].m + m
      else
        je[p] = { p = p, m = m }
        table.insert(aus, je[p])
      end
    end
  end
  table.sort(aus, function(a, b)
    return a.p < b.p
  end)
  return aus
end
AH.Fremde = Fremde

function AH.ScanFuer(item)
  item = tonumber(item)
  if not item then
    return nil
  end
  local aus = nil
  local s = RH.scan and RH.scan.ergebnis and RH.scan.ergebnis[item]
  if type(s) == "table" and s.brauchbar and type(s.zeilen) == "table" then
    aus = { zeit = tonumber(s.zeit) or 0, stufen = Fremde(s.zeilen), quelle = "scan", voll = s.voll and true or false }
  end
  local m = AH.mitgelesen[item]
  if type(m) == "table" and (not aus or (m.zeit or 0) > aus.zeit) then
    aus = { zeit = m.zeit or 0, stufen = Fremde(m.stufen or {}), quelle = "suche", voll = m.voll and true or false }
  end
  return aus
end

-- ---------------------------------------------------------------------------
-- Mitlesen der Suchen, die Rob selbst in Blizzards Ansicht macht (nur lesen; eigene Angebote zaehlen nicht)
-- ---------------------------------------------------------------------------

-- Antworten auf Anfragen von Scan.lua liest Scan.lua selbst (auch wenn sein Haken zuerst lief und schon fertig ist).
local function EigenerScanFuer(item)
  local S = RH.scan
  if type(S) ~= "table" then
    return false
  end
  if S.aktuell and S.aktuell.item == item then
    return true
  end
  local e = type(S.ergebnis) == "table" and S.ergebnis[item]
  return type(e) == "table" and (tonumber(e.zeit) or 0) >= time()
end

local function LiesWareMit(item)
  local n = C_AuctionHouse.GetNumCommoditySearchResults(item) or 0
  local stufen = {}
  for i = 1, math.min(n, MAX_STUFEN) do
    local info = C_AuctionHouse.GetCommoditySearchResultInfo(item, i)
    if info and info.unitPrice and info.quantity then
      local eigene = math.min(info.numOwnerItems or 0, info.quantity)
      if eigene > 0 then
        if info.quantity - eigene > 0 then
          table.insert(stufen, { p = info.unitPrice, m = info.quantity - eigene })
        end
      elseif not info.containsOwnerItem then
        table.insert(stufen, { p = info.unitPrice, m = info.quantity })
      end
    end
  end
  local voll = true
  if C_AuctionHouse.HasFullCommoditySearchResults then
    voll = C_AuctionHouse.HasFullCommoditySearchResults(item) and true or false
  end
  return stufen, voll
end

local function LiesStueckeMit(schluessel)
  local n = C_AuctionHouse.GetNumItemSearchResults(schluessel) or 0
  local stufen = {}
  for i = 1, math.min(n, MAX_STUFEN) do
    local info = C_AuctionHouse.GetItemSearchResultInfo(schluessel, i)
    if info and info.buyoutAmount and info.buyoutAmount > 0 and not info.containsOwnerItem then
      table.insert(stufen, { p = info.buyoutAmount, m = math.max(1, info.quantity or 1) })
    end
  end
  local voll = true
  if C_AuctionHouse.HasFullItemSearchResults then
    voll = C_AuctionHouse.HasFullItemSearchResults(schluessel) and true or false
  end
  return stufen, voll
end

local function Merke(item, stufen, voll)
  AH.mitgelesen[item] = { zeit = time(), stufen = stufen, voll = voll }
  Melde()
end

local function BeiWare(item)
  item = tonumber(item)
  if not item or EigenerScanFuer(item) or not (C_AuctionHouse and C_AuctionHouse.GetNumCommoditySearchResults) then
    return
  end
  local stufen, voll = LiesWareMit(item)
  Merke(item, stufen, voll)
end

local function BeiStueck(schluessel)
  local item = type(schluessel) == "table" and tonumber(schluessel.itemID)
  if not item or EigenerScanFuer(item) or not (C_AuctionHouse and C_AuctionHouse.GetNumItemSearchResults) then
    return
  end
  local stufen, voll = LiesStueckeMit(schluessel)
  Merke(item, stufen, voll)
end

RH.Bei("COMMODITY_SEARCH_RESULTS_UPDATED", BeiWare)
RH.Bei("COMMODITY_SEARCH_RESULTS_ADDED", BeiWare)
RH.Bei("ITEM_SEARCH_RESULTS_UPDATED", BeiStueck)
RH.Bei("ITEM_SEARCH_RESULTS_ADDED", BeiStueck)

-- ---------------------------------------------------------------------------
-- Einstellen (Fenster.lua Bereite 214-281, StelleEin 284-308, Nachlauf 310-353; im Spiel bestaetigt)
-- ---------------------------------------------------------------------------

local function SchonEingestellt(e)
  local db = RobsHandelDB
  local z = type(db) == "table" and type(db.zustand) == "table" and db.zustand[e.id]
  if type(z) == "table" then
    return z.menge or 0
  end
  return 0
end

local function BilligstesFremdes(zeilen)
  local billigstes = nil
  for i = 1, #zeilen do
    local z = zeilen[i]
    if (z.e or 0) == 0 and (z.p or 0) > 0 and (not billigstes or z.p < billigstes) then
      billigstes = z.p
    end
  end
  return billigstes
end

local function FindeInTaschen(item)
  local fund, summe = nil, 0
  for tasche = 0, RH.LETZTE_TASCHE or 4 do
    for platz = 1, RH.AnzahlPlaetze(tasche) do
      local id, menge = RH.PlatzInfo(tasche, platz)
      if id == item then
        summe = summe + (menge or 1)
        if not fund then
          local kandidat = ItemLocation:CreateFromBagAndSlot(tasche, platz)
          if kandidat and kandidat:IsValid() and C_AuctionHouse.IsSellItemValid(kandidat, false) then
            fund = kandidat
          end
        end
      end
    end
  end
  return fund, summe
end

-- Prueft alle Sicherungen und rechnet den Plan. Aendert nichts und ruft nichts am AH auf, was etwas veraendert.
local function Bereite(e)
  if type(e) ~= "table" or not tonumber(e.item) then
    return nil, T("item_fehlt")
  end
  local daten = RH.daten or {}
  if not AH.Offen() then
    return nil, T("ah_zu")
  end
  if e.scan == false then
    return nil, T("variante")
  end
  if e.charakter ~= nil and RH.Name and e.charakter ~= RH.Name() then
    return nil, T("anderer_char")
  end
  if (tonumber(daten.erzeugt) or 0) == 0 or time() - daten.erzeugt > AH.LISTE_HOECHSTENS then
    return nil, T("liste_alt")
  end
  local item = tonumber(e.item)
  local scan = RH.scan and RH.scan.ergebnis and RH.scan.ergebnis[item]
  if not scan or not scan.brauchbar then
    return nil, T("erst_scannen")
  end
  if time() - (scan.zeit or 0) > AH.SCAN_HOECHSTENS then
    return nil, T("scan_alt")
  end
  if type(e.ab) ~= "number" or type(e.hoch) ~= "number" or e.ab <= 0 or e.hoch < e.ab then
    return nil, T("grenzen")
  end
  local preis, grund = RH.PreisZumEinstellen(scan.zeilen, e.ab, e.hoch, e.leer)
  if not preis then
    return nil, grund
  end
  if preis < e.ab or preis > e.hoch or preis < 1 then
    return nil, T("preis_rahmen")
  end
  local code = LAUFZEIT[e.stunden or 0]
  if not code then
    return nil, T("laufzeit")
  end
  local fund, vorhanden = FindeInTaschen(item)
  if not fund then
    if vorhanden > 0 then
      return nil, T("nicht_verkaufbar")
    end
    return nil, T("nicht_da")
  end
  local eingestellt = SchonEingestellt(e)
  local rest = (e.menge or 0) - eingestellt
  if rest <= 0 then
    return nil, T("erledigt")
  end
  -- Reserviert (freiwilliges Feld der Zeile): so viel bleibt in den Taschen.
  local reserviert = math.max(0, math.floor(tonumber(e.reserviert) or 0))
  local frei = vorhanden - reserviert
  if frei <= 0 then
    return nil, T("reserviert")
  end
  local art = C_AuctionHouse.GetItemCommodityStatus(fund)
  local ware = Enum.ItemCommodityStatus and art == Enum.ItemCommodityStatus.Commodity
  local stueck = Enum.ItemCommodityStatus and art == Enum.ItemCommodityStatus.Item
  if not ware and not stueck then
    return nil, T("art")
  end
  local menge = math.min(rest, frei)
  if stueck then
    menge = 1
  end
  local gebuehr
  if ware then
    gebuehr = C_AuctionHouse.CalculateCommodityDeposit(item, code, menge)
  else
    gebuehr = C_AuctionHouse.CalculateItemDeposit(fund, code, menge)
  end
  local soll = math.max(1, math.floor((e.haendler or 0) * menge * e.stunden * 25 / 1000))
  if gebuehr ~= soll then
    return nil, TF("gebuehr", Gold(gebuehr), Gold(soll))
  end
  if GetMoney() < gebuehr then
    return nil, T("gold")
  end
  return { zeile = e, kennung = e.id, item = item, name = ItemName(item, e), ort = fund, ware = ware and true or false,
           vorhanden = vorhanden, reserviert = reserviert, eingestellt = eingestellt, menge = menge, preis = preis,
           summe = preis * menge, gebuehr = gebuehr, stunden = e.stunden, code = code, fremd = BilligstesFremdes(scan.zeilen),
           scanZeit = scan.zeit }
end

-- Erster Klick: Plan zeigen. Die Bestaetigung gilt AH.BESTAETIGUNG Sekunden und nur fuer genau diesen Plan.
function AH.BereiteEinstellen(zeile)
  if AH.laeuft or RH.offenePost then
    return nil, T("laeuft")
  end
  local plan, grund = Bereite(zeile)
  if not plan then
    AH.bestaetigung = nil
    return nil, grund
  end
  AH.bestaetigung = { plan = plan, um = Jetzt() }
  AH.abbruchFrage = nil
  local kennung = plan
  RH.Spaeter(AH.BESTAETIGUNG + 0.2, function()
    if AH.bestaetigung and AH.bestaetigung.plan == kennung and Jetzt() - AH.bestaetigung.um > AH.BESTAETIGUNG then
      AH.bestaetigung = nil
      Melde()
    end
  end)
  return plan
end

-- Der gueltige Plan des ersten Klicks oder nil (abgelaufen, verbraucht, verworfen).
function AH.Bestaetigung()
  local b = AH.bestaetigung
  if b and Jetzt() - b.um <= AH.BESTAETIGUNG then
    return b.plan
  end
  return nil
end

function AH.Verwirf()
  AH.bestaetigung = nil
  AH.abbruchFrage = nil
end

local function Gib(nr)
  if AH.laeuft and (nr == nil or AH.laeuft.nr == nil or AH.laeuft.nr == nr) then
    AH.laeuft = nil
  end
end

-- Zweiter Klick: genau ein Aufruf an das Auktionshaus.
function AH.Einstellen(plan)
  if AH.laeuft or RH.offenePost then
    return false, T("laeuft")
  end
  local b = AH.bestaetigung
  if type(plan) ~= "table" or not b or b.plan ~= plan then
    return false, T("erst_bereiten")
  end
  AH.bestaetigung = nil                      -- verbraucht: ein weiterer Klick braucht einen neuen ersten Klick
  if Jetzt() - b.um > AH.BESTAETIGUNG then
    return false, T("abgelaufen")
  end
  local jetzt, grund = Bereite(plan.zeile)
  if not jetzt then
    return false, grund
  end
  if jetzt.item ~= plan.item or jetzt.preis ~= plan.preis or jetzt.menge ~= plan.menge then
    return false, T("geaendert")
  end
  folge = folge + 1
  local nr = folge
  AH.laeuft = { art = "einstellen", nr = nr, kennung = jetzt.kennung, item = jetzt.item, name = jetzt.name, menge = jetzt.menge, um = Jetzt() }
  RH.naechsteEmpfehlung = jetzt.kennung
  RH.offenePost = { id = jetzt.kennung, menge = jetzt.menge, um = Jetzt(), von = "AH", nr = nr }
  if jetzt.ware then
    C_AuctionHouse.PostCommodity(jetzt.ort, jetzt.code, jetzt.menge, jetzt.preis)
  else
    C_AuctionHouse.PostItem(jetzt.ort, jetzt.code, 1, nil, jetzt.preis)
  end
  AH.meldung = TF("gesendet", jetzt.menge, jetzt.name, Gold(jetzt.preis))
  RH.Spaeter(AH.ANTWORT, function()
    if AH.laeuft and AH.laeuft.nr == nr then
      Gib(nr)
      if RH.offenePost and RH.offenePost.nr == nr then
        RH.offenePost = nil
      end
      Melde(T("keine_antwort"))
    end
  end)
  Melde()
  return true, jetzt
end

-- Nachlauf (seit Paket 5 die einzige Stelle; Fenster.lua ist weg). Was erledigt ist (RH.offenePost / eigenePosts geleert), zaehlt
-- nicht noch einmal. So zaehlt eine Einstellung genau einmal, egal in welcher Reihenfolge die Dateien laden.
RH.Bei("AUCTION_HOUSE_AUCTION_CREATED", function(nummer)
  local offen = RH.offenePost
  if offen and offen.von == "AH" then
    RH.offenePost = nil
    local db = RobsHandelDB
    if type(db) == "table" then
      db.eigenePosts = db.eigenePosts or {}
      db.zustand = db.zustand or {}
      if nummer then
        db.eigenePosts[nummer] = { id = offen.id, menge = offen.menge, zeit = time() }
      end
      local z = db.zustand[offen.id]
      if type(z) ~= "table" then
        z = { menge = 0 }
        db.zustand[offen.id] = z
      end
      z.menge = (z.menge or 0) + offen.menge
      z.zeit = time()
    end
  end
  local l = AH.laeuft
  if l and l.art == "einstellen" then
    Gib(l.nr)
    Melde(TF("eingestellt", l.menge or 0, l.name or ""))
  end
end)

RH.Bei("AUCTION_HOUSE_POST_ERROR", function()
  if RH.offenePost and RH.offenePost.von == "AH" then
    RH.offenePost = nil
  end
  local l = AH.laeuft
  if l and l.art == "einstellen" then
    Gib(l.nr)
    Melde(T("abgelehnt"))
  end
end)

RH.Bei("AUCTION_CANCELED", function(nummer)
  local db = RobsHandelDB
  local post = nummer and type(db) == "table" and type(db.eigenePosts) == "table" and db.eigenePosts[nummer]
  if post then
    db.eigenePosts[nummer] = nil
    local z = type(db.zustand) == "table" and db.zustand[post.id]
    if type(z) == "table" then
      z.menge = math.max(0, (z.menge or 0) - (post.menge or 0))
    end
  end
  local l = AH.laeuft
  if l and l.art == "abbrechen" and (nummer == nil or nummer == l.id) then
    Gib(l.nr)
    Melde(T("abgebrochen"))
  end
end)

-- Das AH schliesst waehrend einer Aktion: Sperre loesen, erste Klicks verwerfen, klar sagen, dass das Ergebnis offen ist.
RH.Bei("AUCTION_HOUSE_CLOSED", function()
  AH.bestaetigung = nil
  AH.abbruchFrage = nil
  if AH.laeuft then
    AH.laeuft = nil
    if RH.offenePost and RH.offenePost.von == "AH" then
      RH.offenePost = nil
    end
    Melde(T("zu_waehrend"))
  end
end)

-- ---------------------------------------------------------------------------
-- Eigene Auktionen und Abbrechen (Fenster.lua LaufendeAuktionen 168, Knopf 4210-4226, FrageEigeneAb 4270)
-- ---------------------------------------------------------------------------

function AH.EigeneAuktionen()
  local aus = {}
  local eigene = type(RH.eigene) == "table" and RH.eigene or {}
  for i = 1, #eigene do
    local a = eigene[i]
    if type(a) == "table" and a.status == 0 and a.id then
      table.insert(aus, a)
    end
  end
  return aus
end

function AH.FrageEigeneAb()
  if AH.Offen() and C_AuctionHouse and C_AuctionHouse.QueryOwnedAuctions then
    pcall(C_AuctionHouse.QueryOwnedAuctions, {})
  end
end

local function FindeEigene(id)
  local liste = AH.EigeneAuktionen()
  for i = 1, #liste do
    if liste[i].id == id then
      return liste[i]
    end
  end
  return nil
end

-- auktion: Tabelle aus AH.EigeneAuktionen() (id, item) oder die auctionID. Erster Aufruf fragt, zweiter (binnen
-- AH.BESTAETIGUNG Sekunden, dieselbe Auktion) ruft genau einmal CancelAuction.
function AH.Abbrechen(auktion)
  local id = tonumber(type(auktion) == "table" and auktion.id or auktion)
  if not id then
    return false, T("abbruch_unklar")
  end
  if not AH.Offen() then
    return false, T("ah_zu")
  end
  if AH.laeuft or RH.offenePost then
    return false, T("laeuft")
  end
  local a = FindeEigene(id)
  if not a or (type(auktion) == "table" and auktion.item ~= nil and tonumber(auktion.item) ~= a.item) then
    AH.abbruchFrage = nil
    return false, T("abbruch_weg")
  end
  local f = AH.abbruchFrage
  if f and f.id == id and f.item == a.item and Jetzt() - f.um <= AH.BESTAETIGUNG then
    AH.abbruchFrage = nil
    folge = folge + 1
    local nr = folge
    AH.laeuft = { art = "abbrechen", nr = nr, id = id, item = a.item, um = Jetzt() }
    C_AuctionHouse.CancelAuction(id)
    RH.Spaeter(1.5, AH.FrageEigeneAb)
    RH.Spaeter(AH.ANTWORT, function()
      if AH.laeuft and AH.laeuft.nr == nr then
        Gib(nr)
        Melde(T("keine_antwort"))
      end
    end)
    Melde(T("abbruch_gesendet"))
    return true, T("abbruch_gesendet")
  end
  AH.abbruchFrage = { id = id, item = a.item, um = Jetzt() }
  AH.bestaetigung = nil
  local kosten = ""
  if (tonumber(a.abbruch) or 0) > 0 then
    kosten = TF("abbruch_kosten", Gold(a.abbruch))
  end
  local text = TF("abbruch_frage", ItemName(a.item), a.m or 1, kosten)
  RH.Spaeter(AH.BESTAETIGUNG + 0.2, function()
    if AH.abbruchFrage and AH.abbruchFrage.id == id and Jetzt() - AH.abbruchFrage.um > AH.BESTAETIGUNG then
      AH.abbruchFrage = nil
      Melde()
    end
  end)
  return "frage", text
end
