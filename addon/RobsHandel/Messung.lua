-- RobsHandel, Messung: Gebuehren, Abrechnungen der Verkaufspost, eigene Auktionen, Besuchszeiten, Erkundung (Plan 3 Weg B, 10.6).
-- Alles hier liest nur. Die Haken an PostItem, CancelAuction und den Kauf-Funktionen beobachten, was Rob tut, in
-- Blizzards oder TSMs Oberflaeche oder ueber die Knoepfe in Fenster.lua; sie loesen nichts aus.

local _, RH = ...

local LAUFZEITEN = { 1, 2, 3 }     -- Kennzahlen der drei Laufzeiten; gemessen sind 2, 8 und 24 Stunden

local AH_FUNKTIONEN = {
  "SendSearchQuery", "SendBrowseQuery", "MakeItemKey", "GetItemSearchResultInfo", "GetCommoditySearchResultInfo",
  "GetNumItemSearchResults", "GetNumCommoditySearchResults", "HasFullItemSearchResults", "HasFullCommoditySearchResults",
  "RequestMoreItemSearchResults", "RequestMoreCommoditySearchResults", "QueryOwnedAuctions", "GetNumOwnedAuctions",
  "GetOwnedAuctionInfo", "PlaceBid", "StartCommoditiesPurchase", "ConfirmCommoditiesPurchase", "PostItem", "PostCommodity",
  "CancelAuction", "GetCancelCost", "CalculateItemDeposit", "CalculateCommodityDeposit", "GetItemCommodityStatus",
  "IsSellItemValid", "IsThrottledMessageSystemReady", "ReplicateItems", "GetItemKeyInfo",
}

-- ---------------------------------------------------------------------------
-- Taschen
-- ---------------------------------------------------------------------------

local function AnzahlPlaetze(tasche)
  if C_Container and C_Container.GetContainerNumSlots then
    return C_Container.GetContainerNumSlots(tasche) or 0
  elseif GetContainerNumSlots then
    return GetContainerNumSlots(tasche) or 0
  end
  return 0
end

local function PlatzInfo(tasche, platz)
  if C_Container and C_Container.GetContainerItemInfo then
    local info = C_Container.GetContainerItemInfo(tasche, platz)
    if info then
      return info.itemID, info.stackCount or 1, info.isBound      -- gebunden: nur fuer "neu in den Taschen" (Fenster.lua)
    end
    return nil
  elseif GetContainerItemInfo then
    local _, menge, _, _, _, _, _, _, _, id = GetContainerItemInfo(tasche, platz)
    return id, menge or 1
  end
  return nil
end

-- Haendlerpreis eines Items. GetItemInfo liegt in diesem Client unter C_Item.
local function Haendlerpreis(id)
  local f = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if not f then
    return nil
  end
  local ok, _, _, _, _, _, _, _, _, _, _, preis = pcall(f, id)
  if ok then
    return preis
  end
  return nil
end

RH.AnzahlPlaetze = AnzahlPlaetze
RH.PlatzInfo = PlatzInfo

-- Die Taschen des Charakters: Rucksack 0, Taschen 1 bis 4 und, wo es sie gibt, die Materialtasche (5).
RH.LETZTE_TASCHE = 4
if Enum and Enum.BagIndex and Enum.BagIndex.ReagentBag then
  RH.LETZTE_TASCHE = math.max(4, Enum.BagIndex.ReagentBag)
end

-- Berechnete Einstellgebuehr fuer jedes verkaufbare Item in den Taschen, je Laufzeit. Nur lesend.
function RH.MisstGebuehren()
  if not (C_AuctionHouse and C_AuctionHouse.GetItemCommodityStatus and ItemLocation and ItemLocation.CreateFromBagAndSlot) then
    return 0
  end
  local schon, zahl = {}, 0
  for tasche = 0, RH.LETZTE_TASCHE do
    for platz = 1, AnzahlPlaetze(tasche) do
      local id, menge = PlatzInfo(tasche, platz)
      if id and not schon[id] and zahl < 80 then
        local ort = ItemLocation:CreateFromBagAndSlot(tasche, platz)
        local gueltig = ort and ort.IsValid and ort:IsValid()
        if gueltig and C_AuctionHouse.IsSellItemValid and not C_AuctionHouse.IsSellItemValid(ort, false) then
          gueltig = false
        end
        if gueltig then
          schon[id] = true
          local art = C_AuctionHouse.GetItemCommodityStatus(ort)
          local haendler = Haendlerpreis(id)
          local werte = {}
          for i = 1, #LAUFZEITEN do
            local ok, wert
            if Enum and Enum.ItemCommodityStatus and art == Enum.ItemCommodityStatus.Commodity then
              ok, wert = pcall(C_AuctionHouse.CalculateCommodityDeposit, id, LAUFZEITEN[i], menge)
            else
              ok, wert = pcall(C_AuctionHouse.CalculateItemDeposit, ort, LAUFZEITEN[i], menge)
            end
            werte[i] = ok and wert or -1
          end
          RH.Eintrag("gebuehr", { item = id, menge = menge, haendler = haendler or -1, ware = art, d1 = werte[1], d2 = werte[2], d3 = werte[3] })
          zahl = zahl + 1
        end
      end
    end
  end
  return zahl
end

-- ---------------------------------------------------------------------------
-- Eigene Auktionen
-- ---------------------------------------------------------------------------

local function LiesEigene()
  if not (C_AuctionHouse and C_AuctionHouse.GetNumOwnedAuctions and C_AuctionHouse.GetOwnedAuctionInfo) then
    return
  end
  local n = C_AuctionHouse.GetNumOwnedAuctions() or 0
  local liste = {}
  for i = 1, math.min(n, 100) do
    local info = C_AuctionHouse.GetOwnedAuctionInfo(i)
    if info and info.itemKey then
      local abbruch = -1
      if C_AuctionHouse.GetCancelCost and info.auctionID and info.status == 0 then
        local ok, wert = pcall(C_AuctionHouse.GetCancelCost, info.auctionID)
        if ok and wert then
          abbruch = wert
        end
      end
      table.insert(liste, { id = info.auctionID, item = info.itemKey.itemID, m = info.quantity or 1, p = info.buyoutAmount or 0,
                            rest = info.timeLeftSeconds or -1, status = info.status or -1, abbruch = abbruch })
    end
  end
  RH.eigene = liste
  local jetzt = GetTime()
  if not RH.eigeneNotiert or jetzt - RH.eigeneNotiert > 60 then
    RH.eigeneNotiert = jetzt
    RH.Eintrag("auktionen", { anzahl = n, liste = liste })
  end
end

RH.Bei("OWNED_AUCTIONS_UPDATED", function()
  LiesEigene()
  if RH.Zeichne then
    RH.Zeichne()
  end
end)

-- ---------------------------------------------------------------------------
-- Besuchszeiten
-- ---------------------------------------------------------------------------

-- Ein Fenster (doku\GROB-Ein-Fenster-Plan-2026-12-02.md, Paket 5): Am AH und am Briefkasten oeffnet sich GROB selbst (Grob.lua).
-- Hier wird nur noch gemessen.

RH.Bei("AUCTION_HOUSE_SHOW", function()
  RH.ahOffen = true
  RH.ahSeit = GetTime()
  RH.goldBeimOeffnen = GetMoney()
  -- Eigene Auktionen einmal je Besuch abfragen (frueher im alten Fenster), damit Journal und Bestand "im AH" frisch sind.
  RH.Spaeter(1, function()
    if RH.ahOffen and C_AuctionHouse and C_AuctionHouse.QueryOwnedAuctions then
      pcall(C_AuctionHouse.QueryOwnedAuctions, {})
    end
  end)
end)

RH.Bei("AUCTION_HOUSE_CLOSED", function()
  if RH.ahOffen and RH.ahSeit then
    RH.Eintrag("besuch", { ort = "ah", sekunden = math.floor(GetTime() - RH.ahSeit), gold = GetMoney(), goldVorher = RH.goldBeimOeffnen })
  end
  RH.ahOffen = false
  RH.ahSeit = nil
end)

RH.Bei("MAIL_SHOW", function()
  RH.postSeit = GetTime()
  RH.postOffen = true
end)

RH.Bei("MAIL_CLOSED", function()
  if RH.postSeit then
    RH.Eintrag("besuch", { ort = "post", sekunden = math.floor(GetTime() - RH.postSeit), abrechnungen = RH.abrechnungenGelesen or 0 })
    RH.postSeit = nil
  end
  RH.postOffen = false
end)

-- "Abgleichen" laedt neu, waehrend Auktionshaus oder Briefkasten noch offen sind. Dann kaeme kein CLOSED-Ereignis mehr:
-- Die laufende Besuchszeit wird deshalb beim Abmelden und Neuladen festgehalten.
RH.Bei("PLAYER_LOGOUT", function()
  if RH.ahOffen and RH.ahSeit then
    RH.Eintrag("besuch", { ort = "ah", sekunden = math.floor(GetTime() - RH.ahSeit), gold = GetMoney(), goldVorher = RH.goldBeimOeffnen, offen = 1 })
    RH.ahSeit = nil
  end
  if RH.postSeit then
    RH.Eintrag("besuch", { ort = "post", sekunden = math.floor(GetTime() - RH.postSeit), abrechnungen = RH.abrechnungenGelesen or 0, offen = 1 })
    RH.postSeit = nil
  end
end)

-- ---------------------------------------------------------------------------
-- Abrechnungen der Verkaufspost: Gebot, Sofortkauf, Einstellgebuehr, Provision
-- ---------------------------------------------------------------------------

-- Abgelaufene und abgebrochene Auktionen kommen ohne Abrechnung zurueck; erkennbar am Betreff ("Auction expired: ...").
local function Vorsatz(muster)
  if type(muster) ~= "string" then
    return nil
  end
  local ende = string.find(muster, "%s", 1, true)
  if ende and ende > 1 then
    return string.sub(muster, 1, ende - 1)
  end
  return nil
end

local function IstRuecklaeufer(i)
  local _, _, _, betreff = GetInboxHeaderInfo(i)
  if type(betreff) ~= "string" then
    return false
  end
  local vorsaetze = { Vorsatz(AUCTION_EXPIRED_MAIL_SUBJECT), Vorsatz(AUCTION_REMOVED_MAIL_SUBJECT) }
  for n = 1, 2 do
    local v = vorsaetze[n]
    if v and string.sub(betreff, 1, string.len(v)) == v then
      return true
    end
  end
  return false
end

RH.Bei("MAIL_INBOX_UPDATE", function()
  if not (GetInboxNumItems and GetInboxInvoiceInfo and GetInboxHeaderInfo) then
    return
  end
  local db = RobsHandelDB
  local zaehler = { zeit = time(), verkauft = 0, gekauft = 0, zurueck = 0 }
  for i = 1, (GetInboxNumItems() or 0) do
    local art, name, kaeufer, gebot, sofort, einstell, provision = GetInboxInvoiceInfo(i)
    if art == "seller" then
      zaehler.verkauft = zaehler.verkauft + 1
    elseif art == "buyer" then
      zaehler.gekauft = zaehler.gekauft + 1
    elseif IstRuecklaeufer(i) then
      zaehler.zurueck = zaehler.zurueck + 1
    end
    if art == "seller" or art == "buyer" then
      local _, _, _, betreff, geld, _, tage = GetInboxHeaderInfo(i)
      -- Der Ablaufzeitpunkt der Post bleibt gleich, die Resttage nicht: auf zehn Minuten gerundet dient er als Kennzeichen.
      local ablauf = math.floor((time() + (tage or 0) * 86400) / 600 + 0.5)
      local schluessel = table.concat({ tostring(art), tostring(name), tostring(gebot), tostring(einstell), tostring(provision), tostring(ablauf) }, "|")
      if not db.gesehen[schluessel] then
        db.gesehen[schluessel] = time()
        RH.abrechnungenGelesen = (RH.abrechnungenGelesen or 0) + 1
        RH.Eintrag("rechnung", { rolle = art, name = name, gebot = gebot or 0, sofort = sofort or 0, einstell = einstell or 0, provision = provision or 0,
                                 geld = geld or 0, tage = tage or 0, ablauf = ablauf * 600, betreff = betreff })
      end
    end
  end
  db.post[RH.Name() or "?"] = zaehler
  if RH.Zeichne then
    RH.Zeichne()
  end
end)

-- ---------------------------------------------------------------------------
-- Beobachten, was Rob selbst tut. Diese Haken laufen nach dem Aufruf und aendern nichts.
-- ---------------------------------------------------------------------------

local function ItemAusOrt(ort)
  if C_Item and C_Item.GetItemID and ort then
    local ok, id = pcall(C_Item.GetItemID, ort)
    if ok then
      return id
    end
  end
  return nil
end

local function Haken()
  if not (C_AuctionHouse and hooksecurefunc) then
    return
  end
  local function Hake(name, f)
    if type(C_AuctionHouse[name]) == "function" then
      hooksecurefunc(C_AuctionHouse, name, function(...)
        RH.Sicher("Haken " .. name, f, ...)
      end)
    end
  end
  Hake("PostItem", function(ort, laufzeit, menge, gebot, sofort)
    RH.letzteEinstellung = RH.Eintrag("einstellung", { item = ItemAusOrt(ort), laufzeit = laufzeit, menge = menge, gebot = gebot or 0, sofort = sofort or 0, goldVorher = GetMoney(),
                                                       empf = RH.naechsteEmpfehlung })
    RH.naechsteEmpfehlung = nil
  end)
  Hake("PostCommodity", function(ort, laufzeit, menge, stueckpreis)
    RH.letzteEinstellung = RH.Eintrag("einstellung", { item = ItemAusOrt(ort), laufzeit = laufzeit, menge = menge, sofort = (stueckpreis or 0) * (menge or 0), stueck = stueckpreis or 0,
                                                       ware = 1, goldVorher = GetMoney(), empf = RH.naechsteEmpfehlung })
    RH.naechsteEmpfehlung = nil
  end)
  Hake("CancelAuction", function(nummer)
    RH.Eintrag("abbruch", { id = nummer, goldVorher = GetMoney() })
  end)
  Hake("PlaceBid", function(nummer, betrag)
    RH.Eintrag("kauf", { id = nummer, betrag = betrag or 0, goldVorher = GetMoney() })
    RH.MerkeKaufaufruf(false, RH.ItemDerAuktion(nummer), 1, betrag, nummer)
  end)
  -- Der Preis einer Ware kommt nach dem Start (COMMODITY_PRICE_UPDATED); gemerkt wird nur, welches Item gestartet wurde.
  Hake("StartCommoditiesPurchase", function(item, menge)
    RH.wareStart = { item = tonumber(item), menge = tonumber(menge), um = GetTime() }
  end)
  Hake("ConfirmCommoditiesPurchase", function(item, menge)
    RH.Eintrag("kauf", { item = item, menge = menge, ware = 1, goldVorher = GetMoney() })
    local kupfer = nil
    local start = RH.wareStart
    if start and start.item == tonumber(item) and start.gesamt and GetTime() - start.um < 120 then
      kupfer = start.gesamt
    end
    RH.MerkeKaufaufruf(true, item, menge, kupfer)
  end)
end

RH.Bei("PLAYER_LOGIN", function()
  RH.Sicher("Haken", Haken)
end)

-- ---------------------------------------------------------------------------
-- Kaufbeleg (Austauschformat: art "kauf_ok"). Geschrieben wird nur, wenn das Spiel einen gelungenen Kauf meldet:
-- COMMODITY_PURCHASE_SUCCEEDED, die Gewonnen-Hinweise des Auktionshauses oder die Systemmeldung ERR_AUCTION_WON_S /
-- ERR_AUCTION_COMMODITY_WON_S. Nie aus einer Bestandsaenderung. Mehrere Meldungen zu einem Kauf zaehlen einmal.
-- Jedes Ereignis wird nur angemeldet, wenn der Client es kennt (RH.Bei prueft das), jede Konstante vor Gebrauch geprueft.
-- ---------------------------------------------------------------------------

local KAUF_WARTEN = 120            -- Sekunden: so lange wartet ein Kaufaufruf auf seine Bestaetigung
local KAUF_EINS = 20               -- Sekunden: Meldungen derselben Menge desselben Items aus verschiedenen Quellen sind ein Kauf

RH.kaufWartet = {}                 -- Aufrufe ohne Bestaetigung: { ware, item, menge, kupfer, auktion, um }
RH.kaufBelegt = {}                 -- eben geschriebene Belege: { item, menge, um, quellen, eintrag }

local function Aufraeumen()
  local jetzt = GetTime()
  for i = #RH.kaufWartet, 1, -1 do
    if jetzt - RH.kaufWartet[i].um > KAUF_WARTEN then
      table.remove(RH.kaufWartet, i)
    end
  end
  for i = #RH.kaufBelegt, 1, -1 do
    if jetzt - RH.kaufBelegt[i].um > KAUF_EINS then
      table.remove(RH.kaufBelegt, i)
    end
  end
end

-- Welches Item gehoert zu einer Auktionsnummer? Nur aus eigenen Scans dieser Sitzung (Scan.lua merkt sich die Nummer).
function RH.ItemDerAuktion(nummer)
  local ergebnis = RH.scan and RH.scan.ergebnis
  if not nummer or type(ergebnis) ~= "table" then
    return nil
  end
  for item, scan in pairs(ergebnis) do
    if type(scan) == "table" and type(scan.zeilen) == "table" then
      for i = 1, #scan.zeilen do
        if scan.zeilen[i].id == nummer then
          return item
        end
      end
    end
  end
  return nil
end

function RH.MerkeKaufaufruf(ware, item, menge, kupfer, auktion)
  Aufraeumen()
  table.insert(RH.kaufWartet, { ware = ware and true or false, item = tonumber(item), menge = tonumber(menge) or 1, kupfer = tonumber(kupfer),
                                auktion = auktion, um = GetTime() })
end

-- Der aelteste wartende Aufruf der Art (Ware oder Einzelstueck), der zum Item passt (item nil: irgendeiner).
-- nehmen: aus der Warteliste entfernen. Nur die Erfolgs- und Fehlerereignisse nehmen; die anderen Meldungen lesen nur.
local function Wartend(ware, item, nehmen)
  Aufraeumen()
  for i = 1, #RH.kaufWartet do
    local w = RH.kaufWartet[i]
    if w.ware == ware and (item == nil or w.item == nil or w.item == item) then
      if nehmen then
        table.remove(RH.kaufWartet, i)
      end
      return w
    end
  end
  return nil
end

local function NimmWartend(ware, item)
  return Wartend(ware, item, true)
end

-- Schreibt einen Beleg, wenn dieser Kauf noch keinen hat. quelle: woher die Meldung kommt.
local function Belege(quelle, item, menge, kupfer)
  item = tonumber(item)
  menge = math.floor(tonumber(menge) or 1)
  if not item or item <= 0 or menge <= 0 then
    return
  end
  Aufraeumen()
  for i = 1, #RH.kaufBelegt do
    local b = RH.kaufBelegt[i]
    if b.item == item and b.menge == menge and not b.quellen[quelle] then
      b.quellen[quelle] = true
      if b.eintrag and (b.eintrag.kupfer or 0) == 0 and (tonumber(kupfer) or 0) > 0 then
        b.eintrag.kupfer = math.floor(tonumber(kupfer))
      end
      return
    end
  end
  local e = RH.Eintrag("kauf_ok", { item = item, menge = menge, kupfer = math.max(0, math.floor(tonumber(kupfer) or 0)) })
  table.insert(RH.kaufBelegt, { item = item, menge = menge, um = GetTime(), quellen = { [quelle] = true }, eintrag = e })
  RH.sicht = nil
  if RH.Zeichne then
    RH.Sicher("Zeichne", RH.Zeichne)
  end
end

-- Item-ID aus einem Text der Meldung: ein Link (item:123) oder ein Name.
local function ItemAusText(text)
  if type(text) ~= "string" or text == "" then
    return nil
  end
  local id = tonumber(string.match(text, "item:(%d+)"))
  if id then
    return id
  end
  local name = string.gsub(text, "|c%x%x%x%x%x%x%x%x", "")
  name = string.gsub(name, "|r", "")
  name = string.gsub(name, "|H.-|h", "")
  name = string.gsub(name, "|h", "")
  name = string.gsub(name, "^%[", "")
  name = string.gsub(name, "%]$", "")
  local nameVon = C_Item and C_Item.GetItemNameByID
  if type(nameVon) == "function" then
    for i = 1, #RH.kaufWartet do
      local w = RH.kaufWartet[i]
      if w.item and nameVon(w.item) == name then
        return w.item
      end
    end
    local sicht = RH.ListenSicht and RH.ListenSicht()
    if type(sicht) == "table" then
      for i = 1, #sicht.zeilen do
        local z = sicht.zeilen[i]
        if nameVon(z.item) == name then
          return z.item
        end
      end
    end
  end
  local info = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if type(info) == "function" then
    local ok, _, link = pcall(info, name)
    if ok and type(link) == "string" then
      return tonumber(string.match(link, "item:(%d+)"))
    end
  end
  return nil
end

-- Muster aus einer Formatvorlage des Clients ("You won an auction for %s"): %s wird (.+), %d wird (%d+).
-- Gibt { muster, arten } zurueck oder nil, wenn es die Vorlage nicht gibt.
local function Muster(vorlage)
  if type(vorlage) ~= "string" or vorlage == "" then
    return nil
  end
  local teile, arten, pos = {}, {}, 1
  while true do
    local a, b, _, art = string.find(vorlage, "%%(%d*)%$?([sd])", pos)
    if not a then
      break
    end
    table.insert(teile, (string.gsub(string.sub(vorlage, pos, a - 1), "[%^%$%(%)%%%.%[%]%*%+%-%?]", "%%%0")))
    table.insert(arten, art)
    if art == "d" then
      table.insert(teile, "(%d+)")
    else
      table.insert(teile, "(.+)")
    end
    pos = b + 1
  end
  if #arten == 0 then
    return nil
  end
  table.insert(teile, (string.gsub(string.sub(vorlage, pos), "[%^%$%(%)%%%.%[%]%*%+%-%?]", "%%%0")))
  return { muster = "^" .. table.concat(teile) .. "$", arten = arten }
end

-- Liest Name und Menge aus einer Meldung, wenn sie zur Vorlage passt.
local function Lies(m, text)
  if not m then
    return nil
  end
  local treffer = { string.match(text, m.muster) }
  if #treffer == 0 then
    return nil
  end
  local name, menge = nil, nil
  for i = 1, #m.arten do
    if m.arten[i] == "d" and not menge then
      menge = tonumber(treffer[i])
    elseif m.arten[i] == "s" and not name then
      name = treffer[i]
    end
  end
  return name, menge
end

local musterWare, musterStueck = nil, nil

RH.Bei("PLAYER_LOGIN", function()
  musterWare = Muster(_G.ERR_AUCTION_COMMODITY_WON_S)
  musterStueck = Muster(_G.ERR_AUCTION_WON_S)
end)

-- Ware: Preis des gestarteten Kaufs merken (wird beim Bestaetigen mitgenommen).
RH.Bei("COMMODITY_PRICE_UPDATED", function(stueckpreis, gesamt)
  if RH.wareStart and tonumber(gesamt) then
    RH.wareStart.gesamt = tonumber(gesamt)
  end
end)

RH.Bei("COMMODITY_PURCHASE_SUCCEEDED", function()
  local w = NimmWartend(true, nil)
  if w and w.item then
    Belege("erfolg", w.item, w.menge, w.kupfer)
  end
end)

RH.Bei("COMMODITY_PURCHASE_FAILED", function()
  NimmWartend(true, nil)
end)

-- Gewonnen-Hinweis fuer Ware: je nach Client Item-ID oder Name, dazu die Menge.
RH.Bei("AUCTION_HOUSE_SHOW_COMMODITY_WON_NOTIFICATION", function(was, menge)
  local item = tonumber(was) or ItemAusText(was)
  if not item then
    return
  end
  local w = Wartend(true, item, false)
  if w and w.item ~= item then
    w = nil
  end
  Belege("gewonnen", item, tonumber(menge) or (w and w.menge) or 1, w and w.kupfer)
end)

-- Gewonnen-Hinweis fuer ein Einzelstueck: traegt kein Item; es kommt aus dem wartenden Aufruf (Gebot mit Sofortkauf).
local function StueckGewonnen(art, auktion)
  local gewonnen = Enum and Enum.AuctionHouseNotification and Enum.AuctionHouseNotification.AuctionWon
  if gewonnen == nil or art ~= gewonnen then
    return
  end
  Aufraeumen()
  local w, offen = nil, {}
  for i = 1, #RH.kaufWartet do
    local x = RH.kaufWartet[i]
    if not x.ware then
      table.insert(offen, i)
      if auktion and x.auktion == auktion then
        w = table.remove(RH.kaufWartet, i)
        break
      end
    end
  end
  -- Ohne Auktionsnummer nur, wenn genau ein Gebot wartet; sonst waere unklar, welches gewonnen hat (dann gilt die Systemmeldung).
  if not w and not auktion and #offen == 1 then
    w = table.remove(RH.kaufWartet, offen[1])
  end
  if w and w.item then
    Belege("hinweis", w.item, w.menge, w.kupfer)
  elseif w then
    RH.stueckOhneItem = w                  -- das Item nennt vielleicht gleich die Systemmeldung
  end
end

RH.Bei("AUCTION_HOUSE_SHOW_NOTIFICATION", function(art)
  StueckGewonnen(art, nil)
end)

RH.Bei("AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION", function(art, _, auktion)
  StueckGewonnen(art, auktion)
end)

-- Systemmeldung: "Ihr habt ... gewonnen". Bei TSM bleibt das Ereignis da, auch wenn TSM die Zeile im Chat ausblendet.
RH.Bei("CHAT_MSG_SYSTEM", function(text)
  -- Der Forever-Client liefert manche Systemmeldungen als geschuetzten Wert ("secret string", etwa im Kampf oder in Instanzen).
  -- Jede Textoperation darauf wirft einen Fehler; solche Meldungen werden uebergangen (wie in Journal.lua, Klar).
  if issecretvalue then
    local ok, geheim = pcall(issecretvalue, text)
    if not ok or geheim then
      return
    end
  end
  if type(text) ~= "string" then
    return
  end
  local name, menge = Lies(musterWare, text)
  if name then
    local item = ItemAusText(name)
    if item then
      local w = Wartend(true, item, false)
      if w and w.item ~= item then
        w = nil
      end
      Belege("chat", item, menge or (w and w.menge) or 1, w and w.kupfer)
    end
    return
  end
  name = Lies(musterStueck, text)
  if name then
    local item = ItemAusText(name)
    if item then
      local w = nil
      for i = 1, #RH.kaufWartet do
        local x = RH.kaufWartet[i]
        if not x.ware and x.item == item then
          w = table.remove(RH.kaufWartet, i)
          break
        end
      end
      if not w and RH.stueckOhneItem then
        w = RH.stueckOhneItem
      end
      RH.stueckOhneItem = nil
      Belege("chat", item, (w and w.menge) or 1, w and w.kupfer)
    end
  end
end)

-- Nach einer Einstellung: abgebuchte Gebuehr aus dem Goldstand davor und danach.
RH.Bei("AUCTION_HOUSE_AUCTION_CREATED", function(nummer)
  local e = RH.letzteEinstellung
  if e and not e.id then
    e.id = nummer
  end
  -- Die Liste der eigenen Auktionen kurz danach neu lesen.
  RH.Spaeter(1.5, function()
    if RH.ahOffen and C_AuctionHouse and C_AuctionHouse.QueryOwnedAuctions then
      pcall(C_AuctionHouse.QueryOwnedAuctions, {})
    end
  end)
end)

RH.Bei("PLAYER_MONEY", function()
  local e = RH.letzteEinstellung
  if e and not e.abgebucht and e.goldVorher and GetMoney() < e.goldVorher then
    e.abgebucht = e.goldVorher - GetMoney()
  end
end)

-- ---------------------------------------------------------------------------
-- Erkundung (Weg B): haelt fest, was der Client kann. Nur lesend. Gestartet durch einen Klick.
-- ---------------------------------------------------------------------------

function RH.Erkundung()
  local test = { version = RH.version, funktionen = {}, fehlend = {}, ereignisseUnbekannt = {} }
  local v, build, datum, toc = GetBuildInfo()
  test.client = tostring(v) .. " " .. tostring(build) .. " " .. tostring(datum) .. " " .. tostring(toc)
  test.projekt = WOW_PROJECT_ID or -1
  for i = 1, #AH_FUNKTIONEN do
    local name = AH_FUNKTIONEN[i]
    if C_AuctionHouse and type(C_AuctionHouse[name]) == "function" then
      table.insert(test.funktionen, name)
    else
      table.insert(test.fehlend, name)
    end
  end
  for name in pairs(RH.unbekannteEreignisse) do
    table.insert(test.ereignisseUnbekannt, name)
  end
  test.tooltipModern = (TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and 1) or 0
  test.cTimer = (C_Timer and 1) or 0
  test.cContainer = (C_Container and 1) or 0
  test.gebuehren = RH.Sicher("Gebuehren", RH.MisstGebuehren) or 0
  test.gold = GetMoney()
  RH.Eintrag("selbsttest", test)
  if C_AuctionHouse and C_AuctionHouse.QueryOwnedAuctions then
    pcall(C_AuctionHouse.QueryOwnedAuctions, {})
  end
  RH.erkundet = true
  return test
end
