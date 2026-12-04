-- RobsHandel, Bestand: eigene Bestandserfassung (VT7b), damit das Tool ohne Syndicator auskommt.
--
-- Nur Aufzeichnen, nichts ausloesen: Das Addon liest, was der Client ohnehin zeigt, und haelt je Charakter einen Zustand in
-- RobsHandelDB.bestand[<Charaktername>]. Jeder Teil wird ueberschrieben, wenn er neu gelesen wurde, und traegt seine zeit.
-- Ein Teil, der nie gelesen wurde, fehlt ganz (nicht leere Liste): so trennt das Tool "nie gesehen" von "leer".
--
--   realm      RH.Realm() beim letzten Login ("" wenn der Client keinen liefert)
--   ident      zeit, k (Klasse, Kennung des Spiels), r (Rasse, Kennung), f (Fraktion, Kennung), s (Stufe), g (Gilde), gr (Realm der Gilde)
--   gold       zeit, k (Kupfer)
--   taschen    zeit, p (Plaetze)        bei Aenderung, gedrosselt; im Kampf erst danach
--   bank       zeit, p                  nur solange die Bank offen ist
--   post       zeit, n (Briefe sichtbar), ges (Briefe gesamt), b (Briefe mit Anhaengen: a = Ablauf, p = Anhaenge)
--   auktionen  zeit, p                  solange das Auktionshaus offen ist und das Spiel die eigenen Auktionen meldet
--
-- Ein Platz ist ein Text mit Feldern, getrennt durch ";": platz;item;menge;qualitaet;gebunden;ablauf;auktion;itemstring
-- Leere Felder am Ende fallen weg ("0:3;2589;20;1;0"). Der Itemstring steht nur bei Items mit Zufallseigenschaften.
-- platz: Taschen und Bank "Behaelter:Platz" (Nummern des Spiels), Post "Brief:Anhang", Auktionen laufende Nummer.

local NAME, RH = ...

local HOECHSTENS = 800           -- Plaetze je Teil; mehr wird nicht gespeichert
local BRIEFE = 60
local AUKTIONEN = 200
local DROSSEL = 2                -- Sekunden zwischen zwei Lesungen desselben Teils

local bankOffen, postOffen, ahOffen = false, false, false
local geplant = {}
local taschenNachKampf = false

local function Zustand()
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  if type(db.bestand) ~= "table" then
    db.bestand = {}
  end
  local name = RH.Name and RH.Name()
  if type(name) ~= "string" or name == "" then
    return nil
  end
  if type(db.bestand[name]) ~= "table" then
    db.bestand[name] = {}
  end
  return db.bestand[name]
end

-- Itemstring nur, wenn das Item Zufallseigenschaften traegt (Feld 8 des Itemstrings, Suffix, ist nicht 0).
local function Zusatz(link)
  if type(link) ~= "string" then
    return nil
  end
  local s = string.match(link, "|H(item:[^|]+)|h") or string.match(link, "^(item:[%d:%-]+)$")
  if not s then
    return nil
  end
  local teile, i = {}, 0
  for feld in string.gmatch(s .. ":", "([^:]*):") do
    i = i + 1
    teile[i] = feld
  end
  local suffix = tonumber(teile[8] or "") or 0
  if suffix ~= 0 then
    return s
  end
  return nil
end

local function Platz(platz, id, menge, qualitaet, gebunden, ablauf, auktion, link)
  local f = { tostring(platz), tostring(id), tostring(menge or 1), qualitaet and tostring(qualitaet) or "", gebunden and "1" or "0",
              ablauf and tostring(math.floor(ablauf)) or "", auktion and tostring(auktion) or "", Zusatz(link) or "" }
  local n = 8
  while n > 5 and f[n] == "" do
    f[n] = nil
    n = n - 1
  end
  return table.concat(f, ";")
end

-- Liest Behaelter (Taschen oder Bank) in die Liste p. Gibt false zurueck, wenn die Leseschnittstelle fehlt, sonst true und die
-- Zahl der Plaetze. Null Plaetze heisst: der Client gibt gerade nichts her (beim Abmelden gesehen, 1.12.2026: Taschen leer,
-- Gold 0). Ein solcher Stand wird nicht festgehalten, sonst gaelten volle Taschen als leer.
local function LiesBehaelter(ids, p)
  if not (C_Container and C_Container.GetContainerNumSlots and C_Container.GetContainerItemInfo) then
    return false
  end
  local gesamt = 0
  for _, beh in ipairs(ids) do
    local ok, zahl = pcall(C_Container.GetContainerNumSlots, beh)
    gesamt = gesamt + (ok and tonumber(zahl) or 0)
    for platz = 1, (ok and tonumber(zahl) or 0) do
      if #p >= HOECHSTENS then
        return true, gesamt
      end
      local ok2, info = pcall(C_Container.GetContainerItemInfo, beh, platz)
      if ok2 and type(info) == "table" and info.itemID then
        table.insert(p, Platz(beh .. ":" .. platz, info.itemID, info.stackCount, info.quality, info.isBound, nil, nil, info.hyperlink))
      end
    end
  end
  return true, gesamt
end

local function TaschenIds()
  local letzte = RH.LETZTE_TASCHE or 4
  local ids = {}
  for t = 0, letzte do
    table.insert(ids, t)
  end
  return ids
end

-- Bank: auf diesem Client die gekauften Faecher (C_Bank), sonst die Fachnummern aus Enum.BagIndex, sonst die alte Bank.
local function BankIds()
  if C_Bank and C_Bank.FetchPurchasedBankTabIDs and Enum and Enum.BankType and Enum.BankType.Character then
    local ok, ids = pcall(C_Bank.FetchPurchasedBankTabIDs, Enum.BankType.Character)
    if ok and type(ids) == "table" then
      return ids
    end
  end
  local ids = {}
  if Enum and Enum.BagIndex and Enum.BagIndex.CharacterBankTab_1 then
    for i = 1, 6 do
      local fach = Enum.BagIndex["CharacterBankTab_" .. i]
      if fach then
        table.insert(ids, fach)
      end
    end
    return ids
  end
  if BANK_CONTAINER then
    table.insert(ids, BANK_CONTAINER)
    local erste = (NUM_BAG_SLOTS or 4) + 1
    for i = erste, erste + (NUM_BANKBAGSLOTS or 7) - 1 do
      table.insert(ids, i)
    end
  end
  return ids
end

local function LiesTaschen()
  if InCombatLockdown and InCombatLockdown() then
    taschenNachKampf = true
    return
  end
  local z = Zustand()
  if not z then
    return
  end
  local p = {}
  local ok, plaetze = LiesBehaelter(TaschenIds(), p)
  if ok and (plaetze or 0) > 0 then
    z.taschen = { zeit = time(), p = p }
  end
end

local function LiesBank()
  if not bankOffen then
    return
  end
  local z = Zustand()
  if not z then
    return
  end
  local ids = BankIds()
  if #ids == 0 then
    return          -- der Client nennt (noch) kein Bankfach: nichts festhalten, sonst gaelte die Bank als gesehen und leer
  end
  local p = {}
  local ok, plaetze = LiesBehaelter(ids, p)
  if ok and (plaetze or 0) > 0 then
    z.bank = { zeit = time(), p = p }
  end
end

local function LiesPost()
  if not (postOffen and GetInboxNumItems and GetInboxHeaderInfo and GetInboxItem) then
    return
  end
  local z = Zustand()
  if not z then
    return
  end
  local sichtbar, gesamt = GetInboxNumItems()
  sichtbar = tonumber(sichtbar) or 0
  local anhaenge = ATTACHMENTS_MAX_RECEIVE or 16
  local briefe = {}
  for i = 1, math.min(sichtbar, BRIEFE) do
    local _, _, _, _, _, _, tage, hatItem = GetInboxHeaderInfo(i)
    if hatItem ~= false and hatItem ~= 0 then    -- nil heisst hier nur: der Client sagt es nicht; dann werden die Anhaenge gelesen
      local p = {}
      for a = 1, anhaenge do
        local _, id, _, menge, qualitaet = GetInboxItem(i, a)
        local link = GetInboxItemLink and GetInboxItemLink(i, a)
        if type(id) ~= "number" and type(link) == "string" then
          id = tonumber(string.match(link, "item:(%d+)"))
        end
        if type(id) == "number" then
          table.insert(p, Platz(i .. ":" .. a, id, menge, qualitaet, false, nil, nil, link))
        end
      end
      if #p > 0 then
        table.insert(briefe, { a = math.floor(time() + (tonumber(tage) or 0) * 86400), p = p })
      end
    end
  end
  z.post = { zeit = time(), n = sichtbar, ges = tonumber(gesamt) or sichtbar, b = briefe }
end

-- Eigene Auktionen wie in Messung.lua (LiesEigene). Verkaufte (status 1) zaehlen nicht mehr zum Bestand.
local function LiesAuktionen()
  if not (ahOffen and C_AuctionHouse and C_AuctionHouse.GetNumOwnedAuctions and C_AuctionHouse.GetOwnedAuctionInfo) then
    return
  end
  local z = Zustand()
  if not z then
    return
  end
  local n = C_AuctionHouse.GetNumOwnedAuctions() or 0
  local p, jetzt = {}, time()
  for i = 1, math.min(n, AUKTIONEN) do
    local info = C_AuctionHouse.GetOwnedAuctionInfo(i)
    if info and info.itemKey and info.itemKey.itemID and info.status ~= 1 then
      local ablauf = nil
      if tonumber(info.timeLeftSeconds) then
        ablauf = jetzt + info.timeLeftSeconds
      end
      table.insert(p, Platz(#p + 1, info.itemKey.itemID, info.quantity, info.quality, false, ablauf, info.auctionID, info.itemLink))
    end
  end
  z.auktionen = { zeit = jetzt, p = p }
end

local function LiesGold()
  local z = Zustand()
  if z and GetMoney then
    local k = GetMoney()
    -- 0 ueberschreibt einen bekannten Betrag nicht: beim Abmelden meldet der Client 0.
    if type(k) == "number" and (k > 0 or type(z.gold) ~= "table") then
      z.gold = { zeit = time(), k = k }
    end
  end
end

local function LiesIdent()
  local z = Zustand()
  if not z then
    return
  end
  local alt = type(z.ident) == "table" and z.ident or {}
  local _, klasse = UnitClass("player")
  local _, rasse = UnitRace("player")
  local fraktion = UnitFactionGroup and UnitFactionGroup("player")
  local stufe = UnitLevel and UnitLevel("player")
  local gilde, gildenRealm = alt.g, alt.gr
  if IsInGuild and not IsInGuild() then
    gilde, gildenRealm = nil, nil
  elseif GetGuildInfo then
    local g, _, _, gr = GetGuildInfo("player")
    if type(g) == "string" and g ~= "" then
      gilde, gildenRealm = g, gr
    end
  end
  z.ident = { zeit = time(), k = klasse, r = rasse, f = fraktion, s = stufe, g = gilde, gr = gildenRealm }
  local realm = RH.Realm and RH.Realm()
  if type(realm) == "string" and (realm ~= "" or z.realm == nil) then
    z.realm = realm
  end
end

local LESER = { taschen = LiesTaschen, bank = LiesBank, post = LiesPost, auktionen = LiesAuktionen }

-- Hoechstens eine Lesung je Teil in DROSSEL Sekunden; weitere Meldungen in dieser Zeit fallen in dieselbe Lesung.
local function Plane(teil, sekunden)
  if geplant[teil] then
    return
  end
  geplant[teil] = true
  RH.Spaeter(sekunden or DROSSEL, function()
    geplant[teil] = nil
    RH.Sicher("Bestand " .. teil, LESER[teil])
  end)
end

RH.Bei("PLAYER_LOGIN", function()
  RH.Sicher("Bestand Ident", LiesIdent)
  RH.Sicher("Bestand Gold", LiesGold)
  Plane("taschen", 3)
end)

RH.Bei("PLAYER_GUILD_UPDATE", function()
  RH.Sicher("Bestand Ident", LiesIdent)
end)

RH.Bei("PLAYER_LEVEL_UP", function()
  RH.Spaeter(1, function()
    RH.Sicher("Bestand Ident", LiesIdent)
  end)
end)

RH.Bei("PLAYER_MONEY", function()
  RH.Sicher("Bestand Gold", LiesGold)
end)

local function BehaelterGeaendert()
  Plane("taschen")
  if bankOffen then
    Plane("bank", 1)
  end
end

RH.Bei("BAG_UPDATE", BehaelterGeaendert)
RH.Bei("BAG_UPDATE_DELAYED", BehaelterGeaendert)

RH.Bei("PLAYER_REGEN_ENABLED", function()
  if taschenNachKampf then
    taschenNachKampf = false
    Plane("taschen", 1)
  end
end)

-- Die Bank kann gleich nach dem Oeffnen noch leer lesen: einmal kurz danach und einmal spaeter.
RH.Bei("BANKFRAME_OPENED", function()
  bankOffen = true
  Plane("bank", 0.5)
  RH.Spaeter(3, function()
    RH.Sicher("Bestand bank", LiesBank)
  end)
end)

RH.Bei("PLAYERBANKSLOTS_CHANGED", function()
  if bankOffen then
    Plane("bank", 1)
  end
end)

RH.Bei("BANKFRAME_CLOSED", function()
  bankOffen = false
end)

RH.Bei("MAIL_SHOW", function()
  postOffen = true
end)

RH.Bei("MAIL_INBOX_UPDATE", function()
  if postOffen then
    Plane("post", 1)
  end
end)

RH.Bei("MAIL_CLOSED", function()
  postOffen = false
end)

RH.Bei("AUCTION_HOUSE_SHOW", function()
  ahOffen = true
end)

RH.Bei("OWNED_AUCTIONS_UPDATED", function()
  if ahOffen then
    Plane("auktionen", 1)
  end
end)

RH.Bei("AUCTION_HOUSE_CLOSED", function()
  ahOffen = false
end)

-- Beim Abmelden wird nichts gelesen: Der Client liefert dann leere Taschen und 0 Gold (im Spiel gesehen, 1.12.2026). Der Stand
-- ist durch BAG_UPDATE und PLAYER_MONEY ohnehin aktuell.

-- Fuer den Status (Leiste.lua, Datenstand im Spiel): welche Teile fuer den eingeloggten Charakter schon gelesen wurden.
-- Gibt je Teil (taschen, bank, post, auktionen) die Zeit der letzten Lesung zurueck, nil heisst nie gelesen. Nur Lesen: legt
-- nichts an (anders als Zustand()), aendert nichts am Aufzeichnen.
RH.BESTAND_TEILE = { "taschen", "bank", "post", "auktionen" }

function RH.BestandGesehen()
  local aus = {}
  local db = RobsHandelDB
  local name = RH.Name and RH.Name()
  if type(db) ~= "table" or type(db.bestand) ~= "table" or type(name) ~= "string" then
    return aus
  end
  local z = db.bestand[name]
  if type(z) ~= "table" then
    return aus
  end
  for _, teil in ipairs(RH.BESTAND_TEILE) do
    local t = z[teil]
    if type(t) == "table" and tonumber(t.zeit) then
      aus[teil] = tonumber(t.zeit)
    end
  end
  return aus
end
