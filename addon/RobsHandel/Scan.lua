-- RobsHandel, Scan: liest nach einem Klick von Rob die Orderbuecher der Items auf der Liste (Plan 10.3).
-- Es wird nur gesucht und gelesen. Abstand zwischen zwei Anfragen 0,8 s, Abbruch je Anfrage nach 5 s.

local _, RH = ...

local ABSTAND = 0.8
local WARTEZEIT = 5
local MAX_ZEILEN = 50

RH.scan = { laeuft = false, schlange = {}, fertig = 0, gesamt = 0, ergebnis = {}, gedrosselt = 0 }
local S = RH.scan

local function HatAH()
  return type(C_AuctionHouse) == "table" and type(C_AuctionHouse.SendSearchQuery) == "function" and type(C_AuctionHouse.MakeItemKey) == "function"
end
RH.HatAH = HatAH

local function LiesWare(item)
  local zeilen = {}
  local n = C_AuctionHouse.GetNumCommoditySearchResults(item) or 0
  for i = 1, math.min(n, MAX_ZEILEN) do
    local info = C_AuctionHouse.GetCommoditySearchResultInfo(item, i)
    if info and info.unitPrice and info.quantity then
      -- Eine Preisstufe kann eigene und fremde Stueck mischen. Nennt der Client die eigene Menge, wird nur sie herausgerechnet.
      -- Sagt er nur "enthaelt eigene", ist der Anteil unklar (e = 2): nicht kaufbar, aber Konkurrenz beim Einstellen.
      local eigene = info.numOwnerItems or 0
      if eigene > info.quantity then
        eigene = info.quantity
      end
      if eigene > 0 then
        if info.quantity - eigene > 0 then
          table.insert(zeilen, { p = info.unitPrice, m = info.quantity - eigene, e = 0 })
        end
        table.insert(zeilen, { p = info.unitPrice, m = eigene, e = 1 })
      elseif info.containsOwnerItem then
        table.insert(zeilen, { p = info.unitPrice, m = info.quantity, e = 2 })
      else
        table.insert(zeilen, { p = info.unitPrice, m = info.quantity, e = 0 })
      end
    end
  end
  local voll = true
  if C_AuctionHouse.HasFullCommoditySearchResults then
    voll = C_AuctionHouse.HasFullCommoditySearchResults(item) and true or false
  end
  -- Gespeichert werden hoechstens MAX_ZEILEN Stufen. Stapelware kommt nach Preis sortiert: Sind es mehr, kennt der Scan
  -- die billigsten Stufen (teil), aber nicht das ganze Orderbuch.
  local teil = voll and n > MAX_ZEILEN
  return zeilen, n, voll and not teil, teil
end

local function LiesStuecke(schluessel)
  local zeilen = {}
  local n = C_AuctionHouse.GetNumItemSearchResults(schluessel) or 0
  for i = 1, math.min(n, MAX_ZEILEN) do
    local info = C_AuctionHouse.GetItemSearchResultInfo(schluessel, i)
    if info and info.buyoutAmount and info.buyoutAmount > 0 then
      local menge = info.quantity or 1
      if menge < 1 then
        menge = 1
      end
      local eigene = 0
      if info.containsOwnerItem then
        eigene = 1
      end
      -- Bei Einzelstuecken fasst der Client gleiche Auktionen zusammen: buyoutAmount gilt je Stueck, quantity ist ihre Anzahl.
      table.insert(zeilen, { p = info.buyoutAmount, m = menge, e = eigene, id = info.auctionID, rest = info.timeLeft })
    end
  end
  local voll = true
  if C_AuctionHouse.HasFullItemSearchResults then
    voll = C_AuctionHouse.HasFullItemSearchResults(schluessel) and true or false
  end
  -- Bei Einzelstuecken ist die Reihenfolge nicht gesichert: Mehr Stufen als gespeichert heisst unvollstaendig.
  return zeilen, n, voll and n <= MAX_ZEILEN
end

local function ImCache(item)
  if C_Item and C_Item.IsItemDataCachedByID then
    return C_Item.IsItemDataCachedByID(item) and 1 or 0
  end
  return -1
end

local function Schliesse(zeilen, anzahl, voll, ware, grund, teil)
  local akt = S.aktuell
  if not akt then
    return
  end
  S.aktuell = nil
  local eintrag = { item = akt.item, ware = ware and 1 or 0, voll = voll and 1 or 0, zeilen = zeilen or {}, anzahl = anzahl or 0,
                    dauer = math.floor((GetTime() - akt.start) * 1000), grund = grund, versuch = akt.versuch or 1, cache = akt.cache, pv = 2,
                    weg = akt.weg, ereignisse = akt.ereignisse, teil = teil and 1 or 0, tiefe = zeilen and #zeilen or 0 }
  RH.Eintrag("scan", eintrag)
  -- brauchbar: reicht fuer den Einstellpreis. voll: das ganze Orderbuch ist gespeichert.
  S.ergebnis[akt.item] = { zeit = time(), zeilen = zeilen or {}, voll = voll, teil = teil, brauchbar = (voll or teil) and true or false, grund = grund }
  S.fertig = S.fertig + 1
  if grund then
    S.ausfaelle = (S.ausfaelle or 0) + 1
  else
    S.ausfaelle = 0
  end
  if S.ausfaelle >= 3 then
    S.schlange = {}
    S.abgebrochen = true
    print("GROB: Drei Suchanfragen in Folge ohne Antwort. Der Scan ist beendet. Bitte 'Abgleichen' klicken.")
  end
  if RH.Zeichne then
    RH.Sicher("Zeichne", RH.Zeichne)
  end
  RH.Spaeter(ABSTAND, RH.ScanWeiter)
end

function RH.ScanWeiter()
  if not S.laeuft or S.aktuell then
    return
  end
  if not RH.ahOffen then
    S.laeuft = false
    S.schlange = {}
    if RH.Zeichne then
      RH.Zeichne()
    end
    return
  end
  local item = table.remove(S.schlange, 1)
  if not item then
    S.laeuft = false
    RH.Eintrag("scanlauf", { items = S.gesamt, fertig = S.fertig, dauer = math.floor(GetTime() - (S.start or GetTime())), gedrosselt = S.gedrosselt,
                             abgebrochen = S.abgebrochen and 1 or 0 })
    if RH.Zeichne then
      RH.Zeichne()
    end
    return
  end
  if C_AuctionHouse.IsThrottledMessageSystemReady and not C_AuctionHouse.IsThrottledMessageSystemReady() then
    table.insert(S.schlange, 1, item)
    S.gedrosselt = S.gedrosselt + 1
    RH.Spaeter(1, RH.ScanWeiter)
    return
  end
  -- Itemdaten muessen im Client liegen, sonst bleibt die Suche ohne Antwort. Einmal anfordern und kurz warten.
  S.warten = S.warten or {}
  if ImCache(item) == 0 and (S.warten[item] or 0) < 3 then
    S.warten[item] = (S.warten[item] or 0) + 1
    if C_Item.RequestLoadItemDataByID then
      pcall(C_Item.RequestLoadItemDataByID, item)
    end
    table.insert(S.schlange, 1, item)
    RH.Spaeter(0.7, RH.ScanWeiter)
    return
  end
  local schluessel = C_AuctionHouse.MakeItemKey(item)
  local kennung = (S.kennung or 0) + 1
  S.kennung = kennung
  S.versuche = S.versuche or {}
  S.versuche[item] = (S.versuche[item] or 0) + 1
  S.aktuell = { item = item, schluessel = schluessel, start = GetTime(), kennung = kennung, versuch = S.versuche[item], cache = ImCache(item), ereignisse = "" }
  local ok, err = pcall(C_AuctionHouse.SendSearchQuery, schluessel, {}, true)
  if not ok then
    RH.Fehler("SendSearchQuery", err)
    Schliesse({}, 0, false, false, "Anfrage abgelehnt")
    return
  end
  RH.Spaeter(WARTEZEIT, function()
    local akt = S.aktuell
    if not akt or akt.kennung ~= kennung then
      return
    end
    -- Kein Ereignis gekommen: nachsehen, ob der Client trotzdem Ergebnisse hat.
    local nWare = C_AuctionHouse.GetNumCommoditySearchResults(akt.item) or 0
    if nWare > 0 then
      akt.weg = "ohne Ereignis"
      local zeilen, n, voll, teil = LiesWare(akt.item)
      Schliesse(zeilen, n, voll, true, nil, teil)
      return
    end
    local okStueck, nStueck = pcall(C_AuctionHouse.GetNumItemSearchResults, akt.schluessel)
    if okStueck and (nStueck or 0) > 0 then
      akt.weg = "ohne Ereignis"
      local zeilen, n, voll = LiesStuecke(akt.schluessel)
      Schliesse(zeilen, n, voll, false)
      return
    end
    if akt.versuch < 2 then
      -- Ein zweiter Versuch am Ende der Schlange.
      S.aktuell = nil
      table.insert(S.schlange, akt.item)
      RH.Spaeter(ABSTAND, RH.ScanWeiter)
      return
    end
    Schliesse({}, 0, false, false, "keine Antwort in 5 s")
  end)
end

RH.Bei("COMMODITY_SEARCH_RESULTS_UPDATED", function(item)
  local akt = S.aktuell
  if not akt or akt.item ~= item then
    return
  end
  local zeilen, n, voll, teil = LiesWare(item)
  Schliesse(zeilen, n, voll, true, nil, teil)
end)

RH.Bei("ITEM_SEARCH_RESULTS_UPDATED", function(schluessel)
  local akt = S.aktuell
  if not akt or type(schluessel) ~= "table" or schluessel.itemID ~= akt.item then
    return
  end
  local zeilen, n, voll = LiesStuecke(schluessel)
  Schliesse(zeilen, n, voll, false)
end)

RH.Bei("AUCTION_HOUSE_THROTTLED_MESSAGE_DROPPED", function()
  S.gedrosselt = S.gedrosselt + 1
end)

-- Welche Ereignisse waehrend einer Anfrage ankommen, steht im Scan-Eintrag. Das hilft, wenn eine Antwort ausbleibt.
local function Merke(kuerzel)
  return function()
    if S.aktuell then
      S.aktuell.ereignisse = S.aktuell.ereignisse .. kuerzel
    end
  end
end
RH.Bei("COMMODITY_SEARCH_RESULTS_UPDATED", Merke("W"))
RH.Bei("ITEM_SEARCH_RESULTS_UPDATED", Merke("S"))
RH.Bei("COMMODITY_SEARCH_RESULTS_ADDED", Merke("w"))
RH.Bei("ITEM_SEARCH_RESULTS_ADDED", Merke("s"))
RH.Bei("AUCTION_HOUSE_BROWSE_FAILURE", Merke("F"))
RH.Bei("AUCTION_HOUSE_THROTTLED_MESSAGE_QUEUED", Merke("q"))
RH.Bei("AUCTION_HOUSE_THROTTLED_MESSAGE_SENT", Merke("g"))
RH.Bei("AUCTION_HOUSE_THROTTLED_MESSAGE_RESPONSE_RECEIVED", Merke("a"))
RH.Bei("AUCTION_HOUSE_THROTTLED_MESSAGE_DROPPED", Merke("d"))

-- Stuecke kommen manchmal nur als "ADDED": dann dort lesen.
RH.Bei("ITEM_SEARCH_RESULTS_ADDED", function(schluessel)
  local akt = S.aktuell
  if not akt or type(schluessel) ~= "table" or schluessel.itemID ~= akt.item then
    return
  end
  akt.weg = "ADDED"
  local zeilen, n, voll = LiesStuecke(schluessel)
  Schliesse(zeilen, n, voll, false)
end)

-- Startet den Scan. Aufgerufen aus dem Klick auf "Scannen".
function RH.StarteScan(items)
  if S.laeuft or not HatAH() or not RH.ahOffen then
    return false
  end
  S.schlange = {}
  local schon = {}
  for i = 1, #items do
    local id = tonumber(items[i])
    if id and not schon[id] and #S.schlange < 40 then
      schon[id] = true
      table.insert(S.schlange, id)
    end
  end
  S.gesamt = #S.schlange
  S.fertig = 0
  S.gedrosselt = 0
  S.ausfaelle = 0
  S.abgebrochen = false
  S.versuche = {}
  S.warten = {}
  S.start = GetTime()
  S.laeuft = S.gesamt > 0
  RH.ScanWeiter()
  return S.laeuft
end
