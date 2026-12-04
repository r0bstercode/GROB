-- RobsHandel, Buch: eigene Buchhaltung aus Ereignissen des Clients (Plan VT7c, Verteilung-Plan Abschnitt 10).
--
-- Nur aufzeichnen, nichts ausloesen. Die Haken (hooksecurefunc) laufen nach Robs eigenem Aufruf und aendern nichts.
-- Post: Auktionsbriefe erkennt das Addon an der Abrechnung (GetInboxInvoiceInfo) und an den Betreff-Vorlagen des Clients
-- (AUCTION_EXPIRED_MAIL_SUBJECT, AUCTION_REMOVED_MAIL_SUBJECT, AUCTION_OUTBID_MAIL_SUBJECT); so klappt es in jeder Sprache.
-- Haendler: Der Client meldet Kauf, Verkauf und Rueckkauf beim Haendler nicht als Ereignis; deshalb haengt sich das Addon an
-- UseContainerItem, BuyMerchantItem und BuybackItem. Eine Reparatur meldet er auch nicht; sie zeigt sich als Goldverlust kurz
-- vor UPDATE_INVENTORY_DURABILITY bei offenem Haendler. Ein Haendlervorgang wird erst geschrieben, wenn das Gold sich
-- passend aendert (PLAYER_MONEY); ein abgelehnter Verkauf zaehlt so nicht.
--
-- Eintraege (RH.Eintrag; zeit = Zeit des Eintrags, char = Charakter):
--   haendler_verkauf  item, menge, kupfer (je Stueck), gesamt
--   haendler_kauf     item, menge, kupfer (je Stueck), gesamt, rueck = 1 bei Rueckkauf
--   reparatur         kupfer
--   post_verkauf      Abrechnung "verkauft": name, item (wenn bekannt), menge, gebot, provision, einstell, kaeufer, tage, k, n
--   post_kauf         Abrechnung "gekauft": name, item, menge, gebot, verkaeufer, tage, k, n
--   post_abgelaufen   Auktion abgelaufen, Ware zurueck: item, menge, tage, k, n
--   post_abgebrochen  Auktion abgebrochen, Ware zurueck: item, menge, tage, k, n
--   post_geld         Brief mit Gold (keine Auktion, keine Nachnahme): von, kupfer, tage, k, n
--   post_versand      eigener Brief verschickt: an, geld (mitgeschickt), porto
--   ah_abbruch        Abbruch im AH, vom Client bestaetigt: id, item, menge, preis, kosten
--   goldstand         kupfer, anlass ("login" oder "logout")
-- Briefe: tage = Resttage beim Lesen; Ereigniszeit = zeit + (tage - 30) * 86400 (ein Auktionsbrief bleibt 30 Tage liegen). k ist die Kennung des Briefs,
-- n zaehlt gleiche Briefe im selben Briefkasten. Jeder Brief zaehlt einmal (RobsHandelDB.gesehen, wie Messung.lua).

local _, RH = ...

local HALTEN = 10            -- Sekunden: so lange wartet ein Haendlervorgang auf die passende Goldaenderung
local ABBRUCH_WARTEN = 30    -- Sekunden: so lange wartet ein Abbruch auf die Bestaetigung des Clients
local REPARATUR_NAH = 3      -- Sekunden zwischen Goldverlust und Haltbarkeitsmeldung

local buch = {
  haendler = false,          -- Haendlerfenster offen
  geld = nil,                -- letzter bekannter Goldstand
  verkauf = {},              -- Haendlerverkaeufe, die auf das Gold warten
  kauf = {},                 -- Haendlerkaeufe, die auf das Gold warten
  minus = nil,               -- Goldverlust am Haendler ohne Kauf: vielleicht Reparatur
  haltbarUm = nil,           -- letzte Haltbarkeitsmeldung am Haendler
  abbruch = {},              -- Abbrueche, die auf AUCTION_CANCELED warten
  versand = nil,             -- verschickter Brief, der auf MAIL_SEND_SUCCESS wartet
}
RH.buch = buch

local function Geld()
  if GetMoney then
    return GetMoney() or 0
  end
  return 0
end

local function ItemVonLink(link)
  if type(link) ~= "string" then
    return nil
  end
  return tonumber(string.match(link, "item:(%d+)"))
end

-- Haendlerpreis eines Items (wie Messung.lua: GetItemInfo liegt in diesem Client unter C_Item).
local function Verkaufspreis(id)
  local f = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if not f or not id then
    return nil
  end
  local ok, _, _, _, _, _, _, _, _, _, _, preis = pcall(f, id)
  if ok then
    return preis
  end
  return nil
end

-- Item-ID zu einem Namen, wenn der Client das Item kennt (sonst klaert das Tool den Namen auf).
local function ItemVonName(name)
  if type(name) ~= "string" or name == "" then
    return nil
  end
  local f = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if not f then
    return nil
  end
  local ok, _, link = pcall(f, name)
  if ok then
    return ItemVonLink(link)
  end
  return nil
end

-- ---------------------------------------------------------------------------
-- Haendler
-- ---------------------------------------------------------------------------

local function HaendlerOffen()
  if buch.haendler then
    return true
  end
  local frage = C_PlayerInteractionManager and C_PlayerInteractionManager.IsInteractingWithNpcOfType
  if frage and Enum and Enum.PlayerInteractionType and Enum.PlayerInteractionType.Merchant then
    local ok, ja = pcall(frage, Enum.PlayerInteractionType.Merchant)
    return ok and ja and true or false
  end
  return false
end

local function HaendlerAuf()
  buch.haendler = true
  buch.geld = Geld()
  -- Eine Reparatur ist nur moeglich, wenn beim Oeffnen etwas zu reparieren war. Kennt der Client die Abfrage nicht, gilt ja.
  buch.reparierbar = true
  if GetRepairAllCost then
    local ok, kosten = pcall(GetRepairAllCost)
    if ok then
      buch.reparierbar = (tonumber(kosten) or 0) > 0
    end
  end
end

local function HaendlerZu()
  buch.haendler = false
  buch.minus = nil
  buch.haltbarUm = nil
end

RH.Bei("MERCHANT_SHOW", HaendlerAuf)
RH.Bei("MERCHANT_CLOSED", HaendlerZu)

local function IstHaendler(art)
  return Enum and Enum.PlayerInteractionType and art ~= nil and art == Enum.PlayerInteractionType.Merchant
end

RH.Bei("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", function(art)
  if IstHaendler(art) then
    HaendlerAuf()
  end
end)

RH.Bei("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", function(art)
  if IstHaendler(art) then
    HaendlerZu()
  end
end)

local function Aufraeumen(liste, sekunden)
  local jetzt = GetTime()
  for i = #liste, 1, -1 do
    if jetzt - liste[i].um > sekunden then
      table.remove(liste, i)
    end
  end
end

local function Merke(liste, v)
  Aufraeumen(liste, HALTEN)
  if #liste < 200 then
    v.um = GetTime()
    table.insert(liste, v)
  end
end

local function Schreibe(art, v)
  local t = { item = v.item, menge = v.menge, kupfer = v.kupfer, gesamt = v.gesamt }
  if v.rueck then
    t.rueck = 1
  end
  RH.Eintrag(art, t)
end

-- Ordnet eine Goldaenderung den wartenden Vorgaengen zu: zuerst ein einzelner mit genau diesem Betrag, sonst die aeltesten,
-- deren Summe genau stimmt (der Client meldet mehrere schnelle Verkaeufe mitunter in einer Aenderung). Sonst nichts.
local function Verbuche(liste, betrag, art)
  Aufraeumen(liste, HALTEN)
  for i = 1, #liste do
    if liste[i].gesamt == betrag then
      Schreibe(art, table.remove(liste, i))
      return true
    end
  end
  local summe, bis = 0, 0
  for i = 1, #liste do
    summe = summe + liste[i].gesamt
    if summe == betrag then
      bis = i
      break
    end
    if summe > betrag then
      break
    end
  end
  if bis == 0 then
    return false
  end
  for _ = 1, bis do
    Schreibe(art, table.remove(liste, 1))
  end
  return true
end

local function PruefeReparatur()
  local m = buch.minus
  if not m or not buch.haltbarUm then
    return
  end
  if math.abs(m.um - buch.haltbarUm) <= REPARATUR_NAH then
    buch.minus = nil
    buch.haltbarUm = nil
    RH.Eintrag("reparatur", { kupfer = m.betrag })
  end
end

-- Verkauf an den Haendler: Rechtsklick auf ein Item in der Tasche bei offenem Haendler. Dafuer gibt es kein Ereignis, daher der Haken an UseContainerItem.
local function NachBenutzen(tasche, platz, aufSich)
  if aufSich or not HaendlerOffen() or not RH.PlatzInfo then
    return
  end
  local id, menge = RH.PlatzInfo(tasche, platz)
  if not id then
    return
  end
  local preis = Verkaufspreis(id)
  if not preis or preis <= 0 then
    return
  end
  menge = menge or 1
  Merke(buch.verkauf, { item = id, menge = menge, kupfer = preis, gesamt = preis * menge })
end

-- Kauf beim Haendler: Preis gilt fuer einen Stapel der angebotenen Groesse.
local function AngebotDesHaendlers(nummer)
  if C_MerchantFrame and C_MerchantFrame.GetItemInfo then
    local ok, info = pcall(C_MerchantFrame.GetItemInfo, nummer)
    if ok and type(info) == "table" then
      return info.price, info.stackCount
    end
  end
  if GetMerchantItemInfo then
    local ok, _, _, preis, stapel = pcall(GetMerchantItemInfo, nummer)
    if ok then
      return preis, stapel
    end
  end
  return nil, nil
end

local function NachKauf(nummer, menge)
  local preis, stapel = AngebotDesHaendlers(nummer)
  local id = GetMerchantItemLink and ItemVonLink(GetMerchantItemLink(nummer))
  if not id or not preis or preis <= 0 then
    return
  end
  stapel = (stapel and stapel > 0) and stapel or 1
  menge = tonumber(menge) or stapel
  Merke(buch.kauf, { item = id, menge = menge, kupfer = math.floor(preis / stapel + 0.5), gesamt = math.floor(preis * menge / stapel + 0.5) })
end

local function NachRueckkauf(nummer)
  if not GetBuybackItemInfo then
    return
  end
  local _, _, preis, menge = GetBuybackItemInfo(nummer)
  local id = GetBuybackItemLink and ItemVonLink(GetBuybackItemLink(nummer))
  if not id or not preis or preis <= 0 then
    return
  end
  menge = (menge and menge > 0) and menge or 1
  Merke(buch.kauf, { item = id, menge = menge, kupfer = math.floor(preis / menge + 0.5), gesamt = preis, rueck = true })
end

RH.Bei("PLAYER_MONEY", function()
  local jetzt = Geld()
  local vorher = buch.geld
  buch.geld = jetzt
  if not vorher or jetzt == vorher then
    return
  end
  local d = jetzt - vorher
  if d > 0 then
    Verbuche(buch.verkauf, d, "haendler_verkauf")
    return
  end
  if Verbuche(buch.kauf, -d, "haendler_kauf") then
    return
  end
  if HaendlerOffen() then
    buch.minus = { betrag = -d, um = GetTime() }
    PruefeReparatur()
  end
end)

RH.Bei("UPDATE_INVENTORY_DURABILITY", function()
  if not HaendlerOffen() then
    return
  end
  if CanMerchantRepair and not CanMerchantRepair() then
    return
  end
  if buch.reparierbar == false then
    return
  end
  buch.haltbarUm = GetTime()
  PruefeReparatur()
  -- Kommt die Goldaenderung erst danach, prueft PLAYER_MONEY; zur Sicherheit noch einmal nach kurzer Zeit.
  RH.Spaeter(REPARATUR_NAH, PruefeReparatur)
end)

-- ---------------------------------------------------------------------------
-- Post
-- ---------------------------------------------------------------------------

-- Fester Teil einer Betreff-Vorlage: "Auction expired: %s" wird "Auction expired: "; diesen Teil sucht das Addon im Betreff.
local function Fest(vorlage)
  if type(vorlage) ~= "string" or vorlage == "" then
    return nil
  end
  local fest = string.gsub(vorlage, "%%%d*%$?s", "")
  if fest == "" then
    return nil
  end
  return fest
end

local function Enthaelt(betreff, fest)
  return fest ~= nil and type(betreff) == "string" and string.find(betreff, fest, 1, true) ~= nil
end

local function Anhaenge(i)
  local item, menge = nil, 0
  local n = ATTACHMENTS_MAX_RECEIVE or 16
  if not GetInboxItem then
    return nil, 0
  end
  for j = 1, n do
    local _, id, _, zahl = GetInboxItem(i, j)
    if id or zahl then
      menge = menge + (tonumber(zahl) or 0)
      if not item then
        item = tonumber(id)
        if not item and GetInboxItemLink then
          item = ItemVonLink(GetInboxItemLink(i, j))
        end
      end
    end
  end
  return item, menge
end

-- Ein Brief zaehlt einmal: Kennung plus Ablauf (auf zehn Minuten; die Nachbarstufen gelten mit) plus Nummer unter gleichen.
local function Neu(basis, ablauf, n)
  local db = RobsHandelDB
  if type(db) ~= "table" or type(db.gesehen) ~= "table" then
    return false
  end
  local stufe = math.floor(ablauf / 600 + 0.5)
  for d = -1, 1 do
    if db.gesehen[basis .. "|" .. (stufe + d) .. "#" .. n] then
      return false
    end
  end
  db.gesehen[basis .. "|" .. stufe .. "#" .. n] = time()
  return true
end

local function LiesPost()
  if not (GetInboxNumItems and GetInboxHeaderInfo and GetInboxInvoiceInfo) then
    return
  end
  local abgelaufen = Fest(AUCTION_EXPIRED_MAIL_SUBJECT)
  local abgebrochen = Fest(AUCTION_REMOVED_MAIL_SUBJECT)
  local ueberboten = Fest(AUCTION_OUTBID_MAIL_SUBJECT)
  local gleiche = {}
  local jetzt = time()
  for i = 1, math.min(GetInboxNumItems() or 0, 100) do
    local _, _, absender, betreff, geld, nachnahme, tage, anzahl, _, _, _, _, gm = GetInboxHeaderInfo(i)
    local rolle, name, partner, gebot, _, einstell, provision, _, _, _, zahl = GetInboxInvoiceInfo(i)
    tage = tonumber(tage) or 0
    geld = tonumber(geld) or 0
    local art, t = nil, nil
    if rolle == "seller" then
      art = "post_verkauf"
      t = { name = name, item = ItemVonName(name), menge = tonumber(zahl), gebot = gebot or 0, provision = provision or 0, einstell = einstell or 0,
            kaeufer = partner or "" }
    elseif rolle == "buyer" then
      local item, menge = Anhaenge(i)
      art = "post_kauf"
      t = { name = name, item = item or ItemVonName(name), menge = (menge > 0 and menge) or tonumber(zahl), gebot = gebot or 0, verkaeufer = partner or "" }
    elseif rolle == nil and not gm and (tonumber(nachnahme) or 0) == 0 then
      if Enthaelt(betreff, abgebrochen) then
        if geld == 0 then
          local item, menge = Anhaenge(i)
          if item and menge > 0 then
            art = "post_abgebrochen"
            t = { item = item, menge = menge }
          end
        end
      elseif Enthaelt(betreff, abgelaufen) then
        local item, menge = Anhaenge(i)
        if item and menge > 0 then
          art = "post_abgelaufen"
          t = { item = item, menge = menge }
        end
      elseif Enthaelt(betreff, ueberboten) then
        art = nil
      elseif geld > 0 then
        art = "post_geld"
        t = { von = absender or "?", kupfer = geld }
      end
    end
    if art then
      -- Nur Werte, die sich zwischen zwei Lesungen nicht aendern: bei Abrechnungen der Name statt der Item-ID (die kennt der
      -- Client mitunter erst beim zweiten Mal).
      -- Nicht das Gold und nicht die Zahl der Anhaenge des Briefs: beides sinkt, waehrend Rob den Brief leert, und der Brief
      -- zaehlte sonst ein zweites Mal. Bei post_geld steht der Betrag in t.kupfer; gleiche Briefe trennt der Zaehler.
      local basis = table.concat({ "B", art, tostring(absender), tostring(betreff), tostring(t.kupfer), tostring(name or t.item), tostring(t.menge), tostring(t.gebot) }, "|")
      gleiche[basis] = (gleiche[basis] or 0) + 1
      if Neu(basis, jetzt + tage * 86400, gleiche[basis]) then
        t.tage = tage
        t.k = basis
        t.n = gleiche[basis]
        RH.Eintrag(art, t)
      end
    end
  end
end

RH.Bei("MAIL_INBOX_UPDATE", function()
  RH.Sicher("Buch Post", LiesPost)
end)

-- Eigener Brief: Porto und mitgeschicktes Gold. Gezaehlt erst, wenn der Client den Versand bestaetigt.
local function NachVersand(empfaenger)
  local geld = GetSendMailMoney and tonumber(GetSendMailMoney()) or 0
  local preis = GetSendMailPrice and tonumber(GetSendMailPrice()) or 0
  buch.versand = { an = tostring(empfaenger or "?"), geld = geld, porto = math.max(0, preis - geld), um = GetTime() }
end

RH.Bei("MAIL_SEND_SUCCESS", function()
  local v = buch.versand
  buch.versand = nil
  if v and GetTime() - v.um < 60 and (v.geld > 0 or v.porto > 0) then
    RH.Eintrag("post_versand", { an = v.an, geld = v.geld, porto = v.porto })
  end
end)

RH.Bei("MAIL_FAILED", function()
  buch.versand = nil
end)

-- ---------------------------------------------------------------------------
-- Abbruch im Auktionshaus: der Klick (Haken) plus die Bestaetigung des Clients (AUCTION_CANCELED)
-- ---------------------------------------------------------------------------

local function EigeneAuktion(nummer)
  local liste = RH.eigene
  if type(liste) ~= "table" then
    return nil
  end
  for i = 1, #liste do
    if liste[i].id == nummer then
      return liste[i]
    end
  end
  return nil
end

local function NachAbbruch(nummer)
  Aufraeumen(buch.abbruch, ABBRUCH_WARTEN)
  local a = EigeneAuktion(nummer)
  table.insert(buch.abbruch, { id = nummer, item = a and a.item, menge = a and a.m, preis = a and a.p, kosten = a and a.abbruch, um = GetTime() })
end

-- AUCTION_CANCELED liefert je nach Client die Nummer 0 oder die Auktionsnummer (Fenster.lua erwartet sie). Beides gilt.
RH.Bei("AUCTION_CANCELED", function(nummer)
  Aufraeumen(buch.abbruch, ABBRUCH_WARTEN)
  for i = 1, #buch.abbruch do
    local a = buch.abbruch[i]
    if nummer == nil or nummer == 0 or nummer == a.id then
      table.remove(buch.abbruch, i)
      RH.Eintrag("ah_abbruch", { id = a.id, item = a.item, menge = a.menge, preis = a.preis, kosten = a.kosten })
      return
    end
  end
end)

-- ---------------------------------------------------------------------------
-- Goldstand bei Login und Logout
-- ---------------------------------------------------------------------------

RH.Bei("PLAYER_ENTERING_WORLD", function(erstesLogin, neuLaden)
  buch.geld = Geld()
  local neu = false
  pcall(function()
    neu = (erstesLogin == true) or (neuLaden == true)
  end)
  if neu then
    -- GetMoney liefert direkt beim Betreten mitunter noch 0: kurz warten.
    RH.Spaeter(3, function()
      local g = Geld()
      buch.geld = g
      RH.Eintrag("goldstand", { kupfer = g, anlass = "login" })
    end)
  end
end)

RH.Bei("PLAYER_LOGOUT", function()
  -- Nicht GetMoney: beim Abmelden liefert der Client 0 (im Spiel gesehen, 1.12.2026). buch.geld ist der letzte bekannte Stand.
  local g = buch.geld
  if type(g) == "number" and g > 0 then
    RH.Eintrag("goldstand", { kupfer = g, anlass = "logout" })
  end
end)

-- ---------------------------------------------------------------------------
-- Haken (nach dem Login; nur beobachten)
-- ---------------------------------------------------------------------------

local function Haken()
  if not hooksecurefunc then
    return
  end
  if C_Container and type(C_Container.UseContainerItem) == "function" then
    hooksecurefunc(C_Container, "UseContainerItem", function(...)
      RH.Sicher("Buch Verkauf", NachBenutzen, ...)
    end)
  elseif type(_G.UseContainerItem) == "function" then
    hooksecurefunc("UseContainerItem", function(...)
      RH.Sicher("Buch Verkauf", NachBenutzen, ...)
    end)
  end
  if type(_G.BuyMerchantItem) == "function" then
    hooksecurefunc("BuyMerchantItem", function(...)
      RH.Sicher("Buch Kauf", NachKauf, ...)
    end)
  end
  if type(_G.BuybackItem) == "function" then
    hooksecurefunc("BuybackItem", function(...)
      RH.Sicher("Buch Rueckkauf", NachRueckkauf, ...)
    end)
  end
  if type(_G.SendMail) == "function" then
    hooksecurefunc("SendMail", function(...)
      RH.Sicher("Buch Versand", NachVersand, ...)
    end)
  end
  if C_AuctionHouse and type(C_AuctionHouse.CancelAuction) == "function" then
    hooksecurefunc(C_AuctionHouse, "CancelAuction", function(...)
      RH.Sicher("Buch Abbruch", NachAbbruch, ...)
    end)
  end
end

RH.Bei("PLAYER_LOGIN", function()
  buch.geld = Geld()
  RH.Sicher("Buch Haken", Haken)
end)
