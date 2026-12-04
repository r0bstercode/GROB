-- Attrappe der WoW-Schnittstellen fuer Gilden-Addon-Nachrichten (Lua 5.1). Mehrere simulierte Clients in EINEM Lua-Zustand,
-- jeder mit eigenen Globalen (setfenv), gemeinsamer Uhr und Nachrichtenzustellung. Nur fuer Tests, wird nie ausgeliefert.
--
-- Benutzung (Lua-Testskript, gestartet mit lua5.1.exe):
--
--   local A = dofile(pfad .. "/tests/daten/gilde_attrappe.lua")
--   local welt = A.Welt({ realm = "Forever" })          -- Optionen: realm, start (Unix-Zeit), latenz (s), schritt (s), laut
--   local rob = welt:Client({ name = "Rob", gilde = "Die Haendler" })   -- weitere: realm, nachname, rang, sprache, geheim
--   local tom = welt:Client({ name = "Tom", gilde = "Die Haendler" })
--   welt:Gilde("Die Haendler"):Dazu("Uwe")              -- Gildenmitglied OHNE Client/Addon (steht nur in der Gildenliste)
--   rob:Lade(addonOrdner .. "/GildeKern.lua")           -- Datei in robs Umgebung laden: chunk("RobsHandel", rob.RH)
--   rob:Anmelden(); tom:Anmelden()                      -- ADDON_LOADED, PLAYER_LOGIN, PLAYER_ENTERING_WORLD
--   welt:Warte(30)                                      -- Uhr vorstellen: Zeitgeber, OnUpdate, Zustellung laufen
--   rob.env.RobsHandel / rob.RH / rob.env.RobsHandelDB  -- Zustand des Clients
--
-- Welt:
--   welt.uhr (GetTime), welt:Zeit() (time()), welt:Warte(s), welt:Gilde(name) -> gilde, welt:Client(opt) -> client
--   welt.protokoll: Liste aller Sendeversuche { von, prefix, text, kanal, ziel, uhr, ergebnis }
--   welt.instanzSperre = true: Senden in einer Instanz scheitert (Ergebnis GeneralError) - zum Pruefen, dass das Addon wartet
--   welt.absenderForm = "voll" (Vorgabe, "Name-Realm") oder "kurz" ("Name") fuer arg4 von CHAT_MSG_ADDON
--   welt.drossel = { stoss = 10, jeSekunde = 1 }: Drossel je Client und Praefix wie im Spiel (danach AddonMessageThrottle)
--   A.Geheim(wert) -> geheimer Wert (issecretvalue = true; Rechnen/Verketten damit wirft einen Fehler wie im Spiel)
--
-- Gilde: gilde:Dazu(name, {realm, rang, online}) Eintrag in der Gildenliste ohne Client; gilde:Weg(name)
--
-- Client:
--   client.env (Globale), client.RH (Addon-Tabelle; Vorgabe: kleiner Ersatz fuer Kern.lua mit Bei, Spaeter, Fehler, Sicher,
--     Name, Realm, version, GB.Klar, L, LF, Einstellung), client.ausgabe (Liste aller print-Zeilen), client.fehler (RH.Fehler)
--   client:Lade(pfad), client:Anmelden(), client:Abmelden(), client:Neuladen() (/reload: neue Umgebung, RobsHandelDB bleibt,
--     alle mit Lade geladenen Dateien neu, dann Anmelden)
--   client:Feuer(ereignis, ...) Ereignis an RH.Bei-Haken und registrierte Rahmen
--   client:Kampf(true/false) (PLAYER_REGEN_DISABLED/ENABLED), client:Instanz("party"/"raid"/"pvp"/nil)
--   client:TrittBei(gildenname, rang), client:Verlasse() (PLAYER_GUILD_UPDATE beim Client, GUILD_ROSTER_UPDATE bei den anderen)
--   client.geheim = true: CHAT_MSG_ADDON kommt bei diesem Client mit geheimen Argumenten an
--   client.empfangen: Liste { prefix, text, kanal, absender } aller zugestellten Addon-Nachrichten
--   client:Slash(text) ruft SlashCmdList (falls ein geladenes Kern.lua es setzt) - sonst RH.GildeBefehl(text ohne "gilde")
--
-- Nachgebildete API je Client: C_ChatInfo.RegisterAddonMessagePrefix / IsAddonMessagePrefixRegistered / SendAddonMessage
--   (Ergebnis Enum.SendAddonMessageResult; > 255 Bytes, Praefix > 16 Zeichen, "\0" werden abgelehnt), CHAT_MSG_ADDON (prefix, text,
--   kanal, absender, ziel, 0, 0, "", 0), GUILD geht an alle angemeldeten Clients der Gilde MIT dem Absender selbst (wie im Spiel),
--   WHISPER an den genannten Client (auch an sich selbst), IsInGuild, GetGuildInfo("player"), GetNumGuildMembers,
--   GetGuildRosterInfo (erst nach C_GuildInfo.GuildRoster()/GuildRoster() gefuellt, dann GUILD_ROSTER_UPDATE), PLAYER_GUILD_UPDATE,
--   InCombatLockdown, UnitAffectingCombat, IsInInstance, GetInstanceInfo, GetTime, time, date, C_Timer.After/NewTimer/NewTicker,
--   UnitName (mit nachname: zweiter Wert = Nachname wie auf Forever), UnitFullName, UnitGUID, GetRealmName, GetNormalizedRealmName,
--   Ambiguate, GetLocale, issecretvalue, CreateFrame (Ereignisse, OnUpdate; alle anderen Methoden tun nichts), hooksecurefunc,
--   C_AddOns.GetAddOnMetadata, SlashCmdList, print.

local A = {}

local geheim = setmetatable({}, { __mode = "k" })
local GEHEIM_MT = {
  __concat = function() error("attempt to concatenate a secret value", 2) end,
  __tostring = function() return "<geheim>" end,
  __lt = function() error("attempt to compare a secret value", 2) end,
  __le = function() error("attempt to compare a secret value", 2) end,
  __add = function() error("attempt to perform arithmetic on a secret value", 2) end,
  __len = function() error("attempt to get length of a secret value", 2) end,
}

function A.Geheim(wert)
  local g = setmetatable({ wert = wert }, GEHEIM_MT)
  geheim[g] = true
  return g
end

function A.IstGeheim(v)
  return geheim[v] == true
end

A.Enum = {
  SendAddonMessageResult = { Success = 0, InvalidPrefix = 1, InvalidMessage = 2, AddonMessageThrottle = 3, InvalidChatType = 4,
    NotInGroup = 5, TargetRequired = 6, InvalidChannel = 7, ChannelThrottle = 8, GeneralError = 9, NotInGuild = 10 },
  RegisterAddonMessagePrefixResult = { Success = 0, DuplicatePrefix = 1, InvalidPrefix = 2, MaxPrefixes = 3 },
}

local Welt = {}
Welt.__index = Welt
local Gilde = {}
Gilde.__index = Gilde
local Client = {}
Client.__index = Client

function A.Welt(opt)
  opt = opt or {}
  local w = setmetatable({}, Welt)
  w.realm = opt.realm or "Forever"
  w.start = opt.start or 1796000000
  w.uhr = 1000
  w.latenz = opt.latenz or 0.05
  w.schritt = opt.schritt or 0.1
  w.laut = opt.laut
  w.zeitgeber = {}
  w.zaehler = 0
  w.clients = {}
  w.gilden = {}
  w.protokoll = {}
  w.absenderForm = "voll"
  w.drossel = { stoss = 10, jeSekunde = 1 }
  return w
end

function Welt:Zeit()
  return self.start + math.floor(self.uhr)
end

-- Zeitgeber der Welt: { um, nr, f, client, abgebrochen }
function Welt:Plane(sekunden, f, client)
  self.zaehler = self.zaehler + 1
  local z = { um = self.uhr + math.max(0, tonumber(sekunden) or 0), nr = self.zaehler, f = f, client = client }
  table.insert(self.zeitgeber, z)
  return z
end

local function Naechster(w, ende)
  local beste
  for i, z in ipairs(w.zeitgeber) do
    if z.um <= ende and (not beste or z.um < w.zeitgeber[beste].um
        or (z.um == w.zeitgeber[beste].um and z.nr < w.zeitgeber[beste].nr)) then
      beste = i
    end
  end
  return beste
end

local function OnUpdate(w, verstrichen)
  for _, c in ipairs(w.clients) do
    for _, r in ipairs(c.rahmen) do
      local s = r._skripte.OnUpdate
      if s and r._sichtbar then
        local ok, err = pcall(s, r, verstrichen)
        if not ok then
          error("OnUpdate bei " .. c.name .. ": " .. tostring(err), 0)
        end
      end
    end
  end
end

-- Uhr um s Sekunden vorstellen. Zeitgeber laufen in Reihenfolge, OnUpdate je schritt.
function Welt:Warte(s)
  local ende = self.uhr + (s or 0)
  while true do
    local ziel = math.min(ende, self.uhr + self.schritt)
    while true do
      local i = Naechster(self, ziel)
      if not i then
        break
      end
      local z = table.remove(self.zeitgeber, i)
      if z.um > self.uhr then
        self.uhr = z.um
      end
      if not z.abgebrochen then
        z.f()
      end
    end
    local vorher = self.uhr
    self.uhr = ziel
    OnUpdate(self, math.max(0, ziel - vorher))
    if self.uhr >= ende then
      break
    end
  end
end

function Welt:Gilde(name)
  local g = self.gilden[name]
  if not g then
    g = setmetatable({ name = name, welt = self, liste = {} }, Gilde)
    self.gilden[name] = g
  end
  return g
end

-- Eintrag in der Gildenliste (Spieler ohne Client in dieser Welt, oder Client ohne Addon).
function Gilde:Dazu(name, opt)
  opt = opt or {}
  local realm = opt.realm or self.welt.realm
  local voll = name .. "-" .. realm
  for _, e in ipairs(self.liste) do
    if e.voll == voll then
      return e
    end
  end
  local e = { voll = voll, rang = opt.rang or "Member", rangNr = opt.rangNr or 3, online = opt.online and true or false,
              client = opt.client }
  table.insert(self.liste, e)
  return e
end

function Gilde:Weg(voll)
  for i, e in ipairs(self.liste) do
    if e.voll == voll then
      table.remove(self.liste, i)
      return
    end
  end
end

function Gilde:Mitglieder()
  return self.liste
end

local function Online(e)
  if e.client then
    return e.client.online
  end
  return e.online
end

-- Alle angemeldeten Clients der Gilde ein Ereignis feuern lassen.
function Gilde:FeuerAlle(ausser, ereignis, ...)
  for _, e in ipairs(self.liste) do
    if e.client and e.client ~= ausser and e.client.online then
      e.client:Feuer(ereignis, ...)
    end
  end
end

-- ---------------------------------------------------------------------------
-- Client
-- ---------------------------------------------------------------------------

function Welt:Client(opt)
  opt = opt or {}
  local c = setmetatable({}, Client)
  c.welt = self
  c.name = assert(opt.name, "name fehlt")
  c.realm = opt.realm or self.realm
  c.voll = c.name .. "-" .. c.realm
  c.nachname = opt.nachname
  c.sprache = opt.sprache or "enUS"
  c.geheim = opt.geheim
  c.online = false
  c.kampf = false
  c.instanz = nil
  c.dateien = {}
  c.empfangen = {}
  c.ausgabe = {}
  c.fehler = {}
  c.db = opt.db or {}
  table.insert(self.clients, c)
  if opt.gilde then
    c:TrittBei(opt.gilde, opt.rang, true)
  end
  c:NeueUmgebung()
  return c
end

function Welt:Finde(name)
  if type(name) ~= "string" then
    return nil
  end
  for _, c in ipairs(self.clients) do
    if c.voll == name or c.name == name or string.lower(c.voll) == string.lower(name) then
      return c
    end
  end
  return nil
end

function Client:Feuer(ereignis, ...)
  local liste = self.RH.ereignisse and self.RH.ereignisse[ereignis]
  if liste and self.RH.Bei == self.RH._attrappeBei then
    for _, f in ipairs(liste) do
      local ok, err = pcall(f, ...)
      if not ok then
        error(self.name .. " " .. ereignis .. ": " .. tostring(err), 0)
      end
    end
  end
  for _, r in ipairs(self.rahmen) do
    if r._ereignisse[ereignis] and r._skripte.OnEvent then
      local ok, err = pcall(r._skripte.OnEvent, r, ereignis, ...)
      if not ok then
        error(self.name .. " " .. ereignis .. " (Rahmen): " .. tostring(err), 0)
      end
    end
  end
end

local function NeuerRahmen(c, art, name)
  local r = { _ereignisse = {}, _skripte = {}, _sichtbar = true, _art = art, _name = name }
  local methoden = {}
  function methoden.RegisterEvent(self, e) self._ereignisse[e] = true end
  function methoden.UnregisterEvent(self, e) self._ereignisse[e] = nil end
  function methoden.UnregisterAllEvents(self) self._ereignisse = {} end
  function methoden.IsEventRegistered(self, e) return self._ereignisse[e] == true end
  function methoden.SetScript(self, s, f) self._skripte[s] = f end
  function methoden.GetScript(self, s) return self._skripte[s] end
  function methoden.HookScript(self, s, f)
    local alt = self._skripte[s]
    self._skripte[s] = function(...) if alt then alt(...) end f(...) end
  end
  function methoden.Show(self) self._sichtbar = true end
  function methoden.Hide(self) self._sichtbar = false end
  function methoden.IsShown(self) return self._sichtbar end
  function methoden.IsVisible(self) return self._sichtbar end
  function methoden.GetName(self) return self._name end
  local nichts = function() end
  setmetatable(r, { __index = function(_, k) return methoden[k] or nichts end })
  table.insert(c.rahmen, r)
  if name then
    c.env[name] = r
  end
  return r
end

local function Wahr(v)
  return v and true or false
end

-- Baut die Globalen dieses Clients (bei Neuladen frisch, RobsHandelDB bleibt).
function Client:NeueUmgebung()
  local c, w = self, self.welt
  local E = A.Enum
  c.rahmen = {}
  c.prefixe = {}
  c.drossel = {}
  c.listeGeladen = false
  local env = setmetatable({}, { __index = _G })
  c.env = env
  env._G = env
  env.Enum = E
  env.RobsHandelDB = c.db
  env.SlashCmdList = {}
  env.print = function(...)
    local t = {}
    for i = 1, select("#", ...) do
      t[i] = tostring((select(i, ...)))
    end
    local zeile = table.concat(t, " ")
    table.insert(c.ausgabe, zeile)
    if w.laut then
      print("[" .. c.name .. "] " .. zeile)
    end
  end
  env.issecretvalue = function(v) return geheim[v] == true end
  env.GetTime = function() return w.uhr end
  env.time = function(t) if t then return os.time(t) end return w:Zeit() end
  env.date = function(f, t) return os.date(f, t or w:Zeit()) end
  env.GetLocale = function() return c.sprache end
  env.UnitName = function(u)
    if u == "player" then
      return c.name, c.nachname
    end
    return nil
  end
  env.UnitFullName = function(u)
    if u == "player" then
      return c.name, c.realm
    end
  end
  env.UnitGUID = function(u)
    if u == "player" then
      return "Player-1-" .. c.name
    end
  end
  env.GetRealmName = function() return c.realm end
  env.GetNormalizedRealmName = function() return (string.gsub(c.realm, "[%s%-]", "")) end
  env.Ambiguate = function(name, art)
    if type(name) ~= "string" then
      return name
    end
    local n, r = string.match(name, "^(.-)%-(.+)$")
    if not n then
      return name
    end
    if art == "short" or r == env.GetNormalizedRealmName() then
      return n
    end
    return name
  end
  env.InCombatLockdown = function() return c.kampf end
  env.UnitAffectingCombat = function(u) if u == "player" then return c.kampf end return false end
  env.IsInInstance = function()
    if c.instanz then
      return true, c.instanz
    end
    return false, "none"
  end
  env.GetInstanceInfo = function()
    if c.instanz then
      return "Instanz", c.instanz, 1, "Normal", 5, 0, false, 33
    end
    return c.realm, "none", 0, "", 0, 0, false, 0
  end
  env.IsInGuild = function() return c.gilde ~= nil end
  env.GetGuildInfo = function(u)
    if u ~= "player" or not c.gilde then
      return nil
    end
    local e = c:GildenEintrag()
    return c.gilde, e and e.rang or "Member", e and e.rangNr or 3, nil
  end
  local function Liste()
    local g = c.gilde and w.gilden[c.gilde]
    if not g or not c.listeGeladen then
      return {}
    end
    return g.liste
  end
  env.GetNumGuildMembers = function()
    local l = Liste()
    local on = 0
    for _, e in ipairs(l) do
      if Online(e) then
        on = on + 1
      end
    end
    return #l, on, on
  end
  -- name, rankName, rankIndex, level, class, zone, note, officernote, online, status, classFileName, achievementPoints,
  -- achievementRank, isMobile, canSoR, repStanding, guid
  env.GetGuildRosterInfo = function(i)
    local e = Liste()[i]
    if not e then
      return nil
    end
    return e.voll, e.rang, e.rangNr, 60, "Warrior", "Orgrimmar", "", "", Online(e), 0, "WARRIOR", 0, 0, false, false, 4,
      "Player-1-" .. e.voll
  end
  local function Roster()
    if not c.gilde then
      return
    end
    w:Plane(0.5, function()
      if c.gilde and c.online then
        c.listeGeladen = true
        c:Feuer("GUILD_ROSTER_UPDATE", false)
      end
    end, c)
  end
  env.GuildRoster = Roster
  env.C_GuildInfo = { GuildRoster = Roster }
  env.C_Timer = {
    After = function(s, f) w:Plane(s, f, c) end,
    NewTimer = function(s, f)
      local t = {}
      local z = w:Plane(s, function() f(t) end, c)
      function t.Cancel() z.abgebrochen = true end
      function t.IsCancelled() return z.abgebrochen == true end
      return t
    end,
    NewTicker = function(s, f, n)
      local t = { rest = n }
      local z
      local function Lauf()
        if t.weg then
          return
        end
        f(t)
        if t.rest then
          t.rest = t.rest - 1
          if t.rest <= 0 then
            return
          end
        end
        z = w:Plane(s, Lauf, c)
      end
      z = w:Plane(s, Lauf, c)
      function t.Cancel() t.weg = true; z.abgebrochen = true end
      function t.IsCancelled() return t.weg == true end
      return t
    end,
  }
  env.CreateFrame = function(art, name) return NeuerRahmen(c, art, name) end
  env.hooksecurefunc = function(a, b, f)
    if type(a) == "string" then
      local alt = env[a]
      env[a] = function(...) local r = { alt(...) } b(...) return unpack(r) end
    else
      local alt = a[b]
      a[b] = function(...) local r = { alt(...) } f(...) return unpack(r) end
    end
  end
  env.C_AddOns = { GetAddOnMetadata = function(_, feld) if feld == "Version" then return c.RH and c.RH.version end end }
  env.GetAddOnMetadata = env.C_AddOns.GetAddOnMetadata
  env.C_ChatInfo = {
    RegisterAddonMessagePrefix = function(p)
      if type(p) ~= "string" or p == "" or string.len(p) > 16 then
        return E.RegisterAddonMessagePrefixResult.InvalidPrefix
      end
      if c.prefixe[p] then
        return E.RegisterAddonMessagePrefixResult.DuplicatePrefix
      end
      c.prefixe[p] = true
      return E.RegisterAddonMessagePrefixResult.Success
    end,
    IsAddonMessagePrefixRegistered = function(p) return c.prefixe[p] == true end,
    SendAddonMessage = function(prefix, text, kanal, ziel) return c:SendeAddon(prefix, text, kanal, ziel) end,
  }
  env.C_ChatInfo.SendAddonMessageLogged = env.C_ChatInfo.SendAddonMessage
  c.RH = c:ErsatzKern()
  return env
end

function Client:GildenEintrag()
  local g = self.gilde and self.welt.gilden[self.gilde]
  if not g then
    return nil
  end
  for _, e in ipairs(g.liste) do
    if e.client == self then
      return e
    end
  end
  return nil
end

-- Kleiner Ersatz fuer Kern.lua (wie in tests\test_journal_lua.py), damit einzelne Dateien ohne Kern.lua laufen.
function Client:ErsatzKern()
  local c, w = self, self.welt
  local RH = { _attrappe = true, version = "9.9.9", ereignisse = {}, zeitgeber = {} }
  function RH.Bei(e, f)
    RH.ereignisse[e] = RH.ereignisse[e] or {}
    table.insert(RH.ereignisse[e], f)
  end
  RH._attrappeBei = RH.Bei
  function RH.Spaeter(s, f) w:Plane(s, f, c) end
  function RH.Fehler(was, text)
    table.insert(c.fehler, tostring(was) .. ": " .. tostring(text))
    if w.laut then
      print("[" .. c.name .. "] FEHLER " .. tostring(was) .. ": " .. tostring(text))
    end
  end
  function RH.Sicher(was, f, ...)
    local ok, a, b, d, e = pcall(f, ...)
    if not ok then
      RH.Fehler(was, a)
      return nil
    end
    return a, b, d, e
  end
  function RH.Name()
    if c.nachname then
      return c.name .. " " .. c.nachname
    end
    return c.name
  end
  function RH.Realm() return c.realm end
  function RH.Einstellung() return nil end
  RH.GB = {}
  function RH.GB.Klar(v)
    if geheim[v] then
      return nil
    end
    return v
  end
  RH.L = setmetatable({}, { __index = function(_, k) return tostring(k) end })
  function RH.LF(k, ...)
    local ok, t = pcall(string.format, RH.L[k], ...)
    return ok and t or RH.L[k]
  end
  c.env.RobsHandel = RH
  return RH
end

function Client:Lade(pfad)
  local f = assert(loadfile(pfad))
  setfenv(f, self.env)
  table.insert(self.dateien, pfad)
  f("RobsHandel", self.RH)
  return self
end

function Client:Anmelden()
  self.online = true
  self:Feuer("ADDON_LOADED", "RobsHandel")
  self:Feuer("PLAYER_LOGIN")
  self:Feuer("PLAYER_ENTERING_WORLD", true, false)
  local g = self.gilde and self.welt.gilden[self.gilde]
  if g then
    g:FeuerAlle(self, "GUILD_ROSTER_UPDATE", false)
  end
end

function Client:Abmelden()
  self.online = false
  self.listeGeladen = false
  local g = self.gilde and self.welt.gilden[self.gilde]
  if g then
    g:FeuerAlle(self, "GUILD_ROSTER_UPDATE", false)
  end
end

function Client:Neuladen()
  local dateien = self.dateien
  self.dateien = {}
  self.online = false
  self.db = self.env.RobsHandelDB or self.db
  self:NeueUmgebung()
  for _, p in ipairs(dateien) do
    self:Lade(p)
  end
  self:Anmelden()
end

function Client:Kampf(an)
  self.kampf = an and true or false
  self:Feuer(an and "PLAYER_REGEN_DISABLED" or "PLAYER_REGEN_ENABLED")
end

function Client:Instanz(art)
  self.instanz = art
  self:Feuer("PLAYER_ENTERING_WORLD", false, false)
  self:Feuer("ZONE_CHANGED_NEW_AREA")
end

function Client:TrittBei(name, rang, still)
  local g = self.welt:Gilde(name)
  self.gilde = name
  local e = g:Dazu(self.name, { realm = self.realm, rang = rang, client = self })
  e.client = self
  if not still then
    self.listeGeladen = false
    self:Feuer("PLAYER_GUILD_UPDATE", "player")
    g:FeuerAlle(self, "GUILD_ROSTER_UPDATE", true)
  end
end

function Client:Verlasse()
  local g = self.gilde and self.welt.gilden[self.gilde]
  self.gilde = nil
  self.listeGeladen = false
  if g then
    g:Weg(self.voll)
    g:FeuerAlle(self, "GUILD_ROSTER_UPDATE", true)
  end
  self:Feuer("PLAYER_GUILD_UPDATE", "player")
end

function Client:Slash(text)
  local f = self.env.SlashCmdList and self.env.SlashCmdList.ROBSHANDEL
  if f then
    return f(text)
  end
  if self.RH.GildeBefehl then
    return self.RH.GildeBefehl((string.gsub(text or "", "^%s*[Gg]ilde%s*", "")))
  end
end

-- Drossel wie im Spiel: Stoss von 10, dann 1 je Sekunde (je Praefix).
local function Drossel(c, prefix)
  local w = c.welt
  local d = c.drossel[prefix]
  if not d then
    d = { vorrat = w.drossel.stoss, uhr = w.uhr }
    c.drossel[prefix] = d
  end
  d.vorrat = math.min(w.drossel.stoss, d.vorrat + (w.uhr - d.uhr) * w.drossel.jeSekunde)
  d.uhr = w.uhr
  if d.vorrat < 1 then
    return false
  end
  d.vorrat = d.vorrat - 1
  return true
end

function Client:SendeAddon(prefix, text, kanal, ziel)
  local w, E = self.welt, A.Enum.SendAddonMessageResult
  local eintrag = { von = self.voll, prefix = prefix, text = text, kanal = kanal, ziel = ziel, uhr = w.uhr }
  table.insert(w.protokoll, eintrag)
  local function Ende(r)
    eintrag.ergebnis = r
    return r
  end
  if type(prefix) ~= "string" or prefix == "" or string.len(prefix) > 16 then
    return Ende(E.InvalidPrefix)
  end
  if type(text) ~= "string" or string.len(text) > 255 or string.find(text, "\0", 1, true) then
    return Ende(E.InvalidMessage)
  end
  if self.instanz and w.instanzSperre then
    return Ende(E.GeneralError)
  end
  local empfaenger = {}
  if kanal == "GUILD" or kanal == "OFFICER" then
    local g = self.gilde and w.gilden[self.gilde]
    if not g then
      return Ende(E.NotInGuild)
    end
    for _, e in ipairs(g.liste) do
      if e.client and e.client.online then
        table.insert(empfaenger, e.client)
      end
    end
  elseif kanal == "WHISPER" then
    if type(ziel) ~= "string" or ziel == "" then
      return Ende(E.TargetRequired)
    end
    local c = w:Finde(ziel)
    if c and c.online then
      table.insert(empfaenger, c)
    end
  else
    return Ende(E.InvalidChatType)
  end
  if not Drossel(self, prefix) then
    return Ende(E.AddonMessageThrottle)
  end
  local absender = w.absenderForm == "kurz" and self.name or self.voll
  for _, c in ipairs(empfaenger) do
    w:Plane(w.latenz, function()
      if not c.online or not c.prefixe[prefix] then
        return
      end
      table.insert(c.empfangen, { prefix = prefix, text = text, kanal = kanal, absender = absender })
      local p, t, k, a = prefix, text, kanal, absender
      if c.geheim then
        p, t, k, a = A.Geheim(prefix), A.Geheim(text), A.Geheim(kanal), A.Geheim(absender)
      end
      c:Feuer("CHAT_MSG_ADDON", p, t, k, a, ziel or "", 0, 0, "", 0)
    end, c)
  end
  return Ende(E.Success)
end

-- Zahl der Sendeversuche eines Clients (optional nur ein Kanal / nur erfolgreiche).
function Welt:Gesendet(client, kanal, nurOk)
  local n = 0
  for _, e in ipairs(self.protokoll) do
    if e.von == client.voll and (not kanal or e.kanal == kanal) and (not nurOk or e.ergebnis == 0) then
      n = n + 1
    end
  end
  return n
end

return A
