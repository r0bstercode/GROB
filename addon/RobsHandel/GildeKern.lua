-- RobsHandel, GROB Gilde: Kern (GS11, doku\GROB-Eigenstaendig-Plan-2026-12-02.md Abschnitt 7 und E6).
--
-- Gilde ohne Server: nur Addon-Nachrichten im Spiel (C_ChatInfo, Praefix "RobsHandelG"), an die Gilde (GUILD) oder an ein
-- Mitglied (WHISPER). Rechte kommen nur aus dem Spiel: IsInGuild, GetGuildInfo und die Gildenliste. Jede empfangene Nachricht
-- wird gegen die Gildenliste geprueft; Fremde werden verworfen. Beim Austritt aus der Gilde wird alles Empfangene geloescht.
--
-- Schnittstelle (fuer GildeFreigabe.lua, GildeRunden.lua, GildeTeilen.lua, GrobGilde.lua):
--   RH.Gilde.Registriere(modul, def)       def = { empfange = function(absender, typ, daten),
--                                           nachliefern = function(an, seit) (optional) }   (def.stand wird nicht mehr gelesen)
--     nachliefern(an, seit): seit = neuestes t, das "an" von MIR in diesem Modul hat (0 = nichts) - je Paar, vom Kern aus der
--     Ablage des anderen berechnet. Das Modul schickt per RH.Gilde.Sende(modul, typ, daten, an) nur Eintraege mit t > seit,
--     gedeckelt, und ignoriert dabei sein eigenes "schon an die Gilde gesendet"-Gedaechtnis (es geht an genau einen Empfaenger).
--   RH.Gilde.Sende(modul, typ, daten, an)  daten = flache Tabelle (Schluessel kurze Strings [%w_], Werte string/number/boolean)
--                                           oder Liste solcher Tabellen; an = nil (GUILD) oder Charaktername (WHISPER).
--                                           -> true, wenn eingereiht; sonst false, grund
--   RH.Gilde.Aktiv(), RH.Gilde.Name(), RH.Gilde.Mitglied(name)
--   RH.Gilde.Ablage(modul)                 RobsHandelDB.gilde[<gilde>][modul] = { [absender] = { [schluessel] = eintrag } }
--   RH.Gilde.Lege(modul, absender, schluessel, eintrag), RH.Gilde.Entferne(modul, absender, schluessel_oder_nil)
--   RH.Gilde.Mitglieder()                  Liste { name, kurz, version, zuletzt, online, konto? } der Mitglieder mit Addon (ohne mich)
--   RH.Gilde.BeiNeu(fn)                    fn() hoechstens 1x je 2 s, wenn neue Gildendaten ankamen
--   RH.Gilde.Kurz(name)                    Anzeigename: "Name" auf dem eigenen Realm, sonst "Name-Realm"
--   RH.Gilde.Ich(name)                     true, wenn name der eigene Charakter ist
--   RH.Gilde.Konto()                       stabile zufaellige Kennung dieses WoW-Kontos (RobsHandelDB.gildeKonto) oder nil;
--                                           geht im hallo mit, Mitglieder() traegt sie als Feld konto
--   RH.GildeBefehl(args)                   /rh gilde [test]
-- Absender (an empfange, in der Ablage, in Mitglieder) heissen immer "Name-Realm" (Realm ohne Leerzeichen, wie das Spiel sie
-- schreibt); fehlt der Realm in der Nachricht, haengt der Kern den eigenen an.
--
-- Nachrichtenformat 1 (Feld "f" im hallo): jedes Stueck (<= 255 Bytes) beginnt mit "1<id>:<i>:<n>:", dahinter ein Teil von
--   modul ^ typ ^ form ^ inhalt     form "1" = eine Tabelle, "L" = Liste; inhalt = Datensaetze mit ";" getrennt, Felder mit ",",
--   Feld "schluessel=wert", wert mit Art davor: s Text, n Zahl, t/f Wahrheitswert. Die Zeichen % ^ ; , = | und Steuerzeichen
--   stehen als %XX. Eine andere erste Ziffer (spaeteres Format) wird nicht gelesen; der Absender steht dann im Status.
-- Senden: Warteschlange, hoechstens 1 Stueck je Sekunde, nicht im Kampf und nicht in einer Instanz (die Schlange wartet bis
--   danach). Kern-Nachrichten (hallo, stand, widerruf, test) gehen vor und verdraengen notfalls andere. Ein widerruf verwirft
--   alle wartenden Stuecke seines Moduls; vor jedem Datenstueck wird RH.GildeFreigabe.Darf(modul) neu geprueft und vor jedem
--   Fluestern, ob der Empfaenger noch online ist - sonst faellt der Rest der Nachricht weg. Kein OnUpdate: RH.Spaeter.
-- Abgleich je Paar: A schickt hallo (GUILD, Version, konto). B antwortet per WHISPER mit hallo a=true und s_<modul> = neuestes t,
--   das B von A hat. A ruft nachliefern(B, s_<modul>) und schickt B "stand" (WHISPER) mit dem, was A von B hat; B ruft
--   nachliefern(A, ...). Nachliefern laeuft an hoechstens 2 Mitglieder gleichzeitig, je Mitglied hoechstens alle 10 min.
-- Nach jeder vollstaendig gelesenen Gildenliste werden Absender, die nicht mehr in der Gilde sind, aus allen Ablagen geloescht.

local _, RH = ...

local G = RH.Gilde or {}
RH.Gilde = G

local PREFIX = "RobsHandelG"
local FORMAT = "1"
local STUECK_MAX = 255
local STUECKE_MAX = 40            -- groesste Nachricht: 40 Stuecke (~9,5 KB)
local SCHLANGE_MAX = 400          -- Stuecke in der Warteschlange
local TAKT = 1.0                  -- Sekunden zwischen zwei Stuecken
local GEDROSSELT_WARTE = 3        -- nach "AddonMessageThrottle" vom Spiel
local SPERRE_PRUEFEN = 5          -- Kampf/Instanz: so oft nachsehen
local PUFFER_ZEIT = 300           -- unvollstaendige Nachricht verfaellt nach 5 min ohne neues Stueck
local PUFFER_MAX = 60
local GESEHEN_ZEIT = 1800
local WARTEND_ZEIT = 20           -- Nachricht eines (noch) Unbekannten wartet so lange auf die Gildenliste
local WARTEND_MAX = 30
local LISTE_ALT = 30              -- Gildenliste aelter als 30 s: vor dem Verwerfen eines Unbekannten neu anfordern
local LISTE_DROSSEL = 10
local JE_ABSENDER_MINUTE = 120    -- Stuecke je Absender und Minute, mehr wird verworfen
local DATENSAETZE_MAX = 500
local FELDER_MAX = 40
local EINTRAEGE_MAX = 2000        -- je Modul
local ALTER_MAX = 90 * 86400
local ANTWORT_ABSTAND = 600       -- hallo-Antwort und Nachliefern je Mitglied hoechstens alle 10 min
local AUSTRITT_PRUEFEN = 10       -- "keine Gilde" erst nach 10 s bestaetigt loeschen (beim Login ist IsInGuild kurz falsch)
local MELDUNG_ABSTAND = 2
local LIEFERN_GLEICHZEITIG = 2    -- Nachliefern an hoechstens so viele Mitglieder gleichzeitig
local FEHLER_MAX = 10

local ERGEBNIS = Enum and Enum.SendAddonMessageResult or {}
local GEDROSSELT = ERGEBNIS.AddonMessageThrottle or 3

-- ---------------------------------------------------------------------------
-- Texte (de + en)
-- ---------------------------------------------------------------------------

local DE = {
  kopf = "GROB Gilde:",
  keine_gilde = "Du bist in keiner Gilde. Gildenfunktionen sind aus.",
  gilde = "Gilde: %s",
  gilde_unbekannt = "Gilde: (Name noch nicht geladen)",
  praefix_fehler = "Addon-Praefix nicht angemeldet (Ergebnis %s) - Gildennachrichten gehen nicht.",
  mitglieder = "Mitglieder mit GROB: %d (online %d)",
  niemand = "Noch niemand in deiner Gilde nutzt GROB (oder hat sich noch nicht gemeldet).",
  mitglied = "  %s  %s  %s",
  online = "online",
  offline = "offline",
  neueres = "neueres Format",
  schlange = "Warteschlange: %d Stueck(e)",
  gehalten_kampf = " - wartet bis nach dem Kampf",
  gehalten_instanz = " - wartet bis nach der Instanz",
  zahlen = "Gesendet %d, empfangen %d; verworfen: fremd %d, geheim %d, doppelt %d, defekt %d, neueres Format %d",
  freigabe = "Freigegeben: %s",
  freigabe_nichts = "Freigegeben: nichts (Einstellung im Reiter Freigabe)",
  module = "Module: %s",
  fehler = "Letzte Fehler:",
  test_start = "Test: schicke mir selbst %d Nachricht(en) (Fluestern%s). Ergebnis in etwa 15 s.",
  test_gilde = " und Gilde",
  test_ok = "Test %s: angekommen (%.1f s, Absender \"%s\").",
  test_ziel = "Fluesterziel \"%s\" (eigener Name in der Gildenliste: \"%s\")",
  test_unbekannt = "  Das Spiel kennt dieses Fluesterziel nicht (\"No player named ...\").",
  test_liste = "  Absender in der Gildenliste gefunden: %s (RH.Name() = \"%s\", UnitName = \"%s\")",
  ja = "ja",
  nein = "NEIN",
  keine_liste = "keine Gildenliste (nicht in einer Gilde oder nicht geladen)",
  test_fehlt = "Test %s: NICHT angekommen.",
  test_ergebnis = "Test %s: Senden ergab %s.",
  test_wartet = "Test: Warteschlange haelt (Kampf oder Instanz) - Ergebnis kommt danach.",
  test_fertig = "Test fertig: Addon-Nachrichten funktionieren.",
  test_kaputt = "Test fertig: Addon-Nachrichten funktionieren hier NICHT (oder nicht vollstaendig).",
  hilfe = "/rh gilde (Status), /rh gilde test (Nachricht an dich selbst)",
}

local EN = {
  kopf = "GROB guild:",
  keine_gilde = "You are not in a guild. Guild features are off.",
  gilde = "Guild: %s",
  gilde_unbekannt = "Guild: (name not loaded yet)",
  praefix_fehler = "Addon prefix not registered (result %s) - guild messages will not work.",
  mitglieder = "Members using GROB: %d (online %d)",
  niemand = "Nobody in your guild uses GROB yet (or has not checked in yet).",
  mitglied = "  %s  %s  %s",
  online = "online",
  offline = "offline",
  neueres = "newer format",
  schlange = "Queue: %d chunk(s)",
  gehalten_kampf = " - waiting until combat ends",
  gehalten_instanz = " - waiting until you leave the instance",
  zahlen = "Sent %d, received %d; dropped: stranger %d, secret %d, duplicate %d, broken %d, newer format %d",
  freigabe = "Shared: %s",
  freigabe_nichts = "Shared: nothing (set it in the Sharing tab)",
  module = "Modules: %s",
  fehler = "Recent errors:",
  test_start = "Test: sending %d message(s) to myself (whisper%s). Result in about 15 s.",
  test_gilde = " and guild",
  test_ok = "Test %s: arrived (%.1f s, sender \"%s\").",
  test_ziel = "Whisper target \"%s\" (own name in guild roster: \"%s\")",
  test_unbekannt = "  The game does not know this whisper target (\"No player named ...\").",
  test_liste = "  Sender found in guild roster: %s (RH.Name() = \"%s\", UnitName = \"%s\")",
  ja = "yes",
  nein = "NO",
  keine_liste = "no guild roster (not in a guild or not loaded)",
  test_fehlt = "Test %s: did NOT arrive.",
  test_ergebnis = "Test %s: send returned %s.",
  test_wartet = "Test: queue is on hold (combat or instance) - result follows afterwards.",
  test_fertig = "Test done: addon messages work.",
  test_kaputt = "Test done: addon messages do NOT work here (or not completely).",
  hilfe = "/rh gilde (status), /rh gilde test (message to yourself)",
}

local T = DE
if not (GetLocale and GetLocale() == "deDE") then
  T = EN
end
for k, v in pairs(DE) do
  if T[k] == nil then
    T[k] = v
  end
end

local function Sag(schluessel, ...)
  local muster = T[schluessel] or schluessel
  local ok, text = pcall(string.format, muster, ...)
  print(ok and text or muster)
end

-- ---------------------------------------------------------------------------
-- Zustand (nur im Speicher; gespeichert wird nur RobsHandelDB.gilde)
-- ---------------------------------------------------------------------------

local module = {}           -- [modul] = def
local schlange = {}         -- Stuecke { text, kanal, ziel, dringend, id, modul, widerruf, test }
local pumpeGeplant = false
local naechsterSend = 0
local gehalten = nil        -- "kampf" | "instanz" | nil
local puffer = {}           -- [absender \1 id] = { n, teile, zahl, um }
local pufferZahl = 0
local gesehen = {}          -- [absender \1 id] = Zeit
local gesehenZahl = 0
local wartend = {}          -- { text, kanal, absender, um }
local jeAbsender = {}       -- [absender] = { um, n }
local antwortUm = {}        -- [absender] = GetTime() der letzten Antwort auf ein hallo
local geliefertUm = {}      -- [mitglied] = GetTime() des letzten Nachlieferns
local liefernWarte = {}     -- { an, d } wartende Nachlieferungen
local liefernAktiv = {}     -- [mitglied] = true, solange Nachgeliefertes an ihn in der Schlange steht
local zaehler = {}          -- [modul] = Zahl der Eintraege (nil = neu zaehlen)
local beiNeu = {}
local meldungGeplant = false
local letzteMeldung = -100
local aktiveGilde = nil
local austrittGeplant = false
local halloGeplant = false
local liste = { geladen = false, um = -1000, angefordert = -1000, voll = {}, kurz = {} }
local test = nil
local nr = 0
local sitzung = ""
local prefixErgebnis = nil
local stat = { gesendet = 0, empfangen = 0, fremd = 0, geheim = 0, doppelt = 0, kaputt = 0, neuer = 0 }
local letzteFehler = {}
local aufgeraeumt = -100
G.stat = stat

-- ---------------------------------------------------------------------------
-- Hilfen
-- ---------------------------------------------------------------------------

local function Geheim(v)
  if v ~= nil and issecretvalue then
    local ok, g = pcall(issecretvalue, v)
    return ok and g and true or false
  end
  return false
end

local function Klar(v)
  if Geheim(v) then
    return nil
  end
  return v
end

-- Wahrheitswert vom Client; ein geheimer Wert zaehlt als "ja" (sicherer Fall fuer Kampf/Instanz).
local function Ja(v)
  if v == nil then
    return false
  end
  if Geheim(v) then
    return true
  end
  return v and true or false
end

local function Jetzt()
  return GetTime and GetTime() or 0
end

local fluesterZuletzt = {}     -- [ziel klein] = Zeit des letzten Fluester-Stuecks
local test_ziel               -- { ziel, liste } des letzten Selbsttests (Anzeige)

local function Notiere(text)
  table.insert(letzteFehler, { t = time(), text = tostring(text) })
  while #letzteFehler > FEHLER_MAX do
    table.remove(letzteFehler, 1)
  end
end

local function GueltigerName(s)
  return type(s) == "string" and string.len(s) <= 24 and string.find(s, "^%a[%w_]*$") ~= nil
end

local ZIFFERN = "0123456789abcdefghijklmnopqrstuvwxyz"
local function Basis36(n)
  n = math.floor(n)
  local s = ""
  repeat
    local r = n % 36
    s = string.sub(ZIFFERN, r + 1, r + 1) .. s
    n = math.floor(n / 36)
  until n == 0
  return s
end

local function NeueId()
  if sitzung == "" then
    sitzung = Basis36(math.random(36 * 36, 36 * 36 * 36 - 1))
  end
  nr = nr + 1
  return sitzung .. Basis36(nr)
end

local function EigenerRealm()
  local r = GetNormalizedRealmName and Klar(GetNormalizedRealmName())
  if type(r) ~= "string" or r == "" then
    r = GetRealmName and Klar(GetRealmName())
    if type(r) == "string" then
      r = string.gsub(r, "[%s%-]", "")
    end
  end
  if type(r) == "string" and r ~= "" then
    return r
  end
  return nil
end

-- "Name" oder "Name-Realm" -> "Name-Realm" (eigener Realm, wenn keiner dabei ist).
local function Normal(name)
  name = Klar(name)
  if type(name) ~= "string" then
    return nil
  end
  name = string.match(name, "^%s*(.-)%s*$")
  if name == "" then
    return nil
  end
  if not string.find(name, "-", 1, true) then
    local r = EigenerRealm()
    if r then
      name = name .. "-" .. r
    end
  end
  return name
end

local function Teile2(name)
  local n, r = string.match(name, "^(.-)%-([^%-]+)$")
  return n, r
end

function G.Kurz(name)
  if type(name) ~= "string" then
    return name
  end
  local n, r = Teile2(name)
  if n and n ~= "" and r == EigenerRealm() then
    return n
  end
  return name
end

local function OhneRealm(r)
  return string.lower((string.gsub(r, "[%s%-]", "")))
end

-- "Bin ich das?" Volle Form gegen UnitFullName; der Name ohne Realm (UnitName, RH.Name() und dessen erstes Wort - Forever
-- haengt mitunter einen Nachnamen an) zaehlt nur, wenn der Name keinen oder den eigenen Realm traegt.
function G.Ich(name)
  name = Klar(name)
  if type(name) ~= "string" then
    return false
  end
  name = string.match(name, "^%s*(.-)%s*$")
  if name == "" then
    return false
  end
  local n, r = Teile2(name)
  if not n or n == "" then
    n, r = name, nil
  end
  n = string.lower(n)
  if UnitFullName then
    local fn, fr = UnitFullName("player")
    fn, fr = Klar(fn), Klar(fr)
    if type(fn) == "string" and type(fr) == "string" and fr ~= "" and r
        and string.lower(fn) == n and OhneRealm(fr) == OhneRealm(r) then
      return true
    end
  end
  local eigen = EigenerRealm()
  if r and not (eigen and OhneRealm(r) == OhneRealm(eigen)) then
    return false
  end
  local kandidaten = {}
  if UnitName then
    table.insert(kandidaten, Klar((UnitName("player"))))
  end
  if RH.Name then
    local ok, rn = pcall(RH.Name)
    rn = ok and Klar(rn) or nil
    if type(rn) == "string" then
      table.insert(kandidaten, rn)
      table.insert(kandidaten, (string.match(rn, "^(%S+)")))
    end
  end
  for _, k in ipairs(kandidaten) do
    if type(k) == "string" and k ~= "" and string.lower(k) == n then
      return true
    end
  end
  return false
end

-- Stabile zufaellige Kennung dieses Kontos (RobsHandelDB ist kontoweit), einmal erzeugt. Ohne RobsHandelDB nil.
function G.Konto()
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  local k = db.gildeKonto
  if type(k) ~= "string" or not string.find(k, "^[%w]+$") or string.len(k) < 6 or string.len(k) > 24 then
    k = Basis36(math.random(36 ^ 4, 36 ^ 5 - 1)) .. Basis36(math.random(36 ^ 4, 36 ^ 5 - 1)) .. Basis36((time() or 0) % (36 ^ 3))
    db.gildeKonto = k
  end
  return k
end

local function MeinName()
  local n = UnitName and Klar((UnitName("player")))
  return Normal(n)
end

-- ---------------------------------------------------------------------------
-- Gildenliste
-- ---------------------------------------------------------------------------

local function ListeAnfordern(sofort)
  local jetzt = Jetzt()
  if not sofort and jetzt - liste.angefordert < LISTE_DROSSEL then
    return
  end
  liste.angefordert = jetzt
  if C_GuildInfo and C_GuildInfo.GuildRoster then
    pcall(C_GuildInfo.GuildRoster)
  elseif GuildRoster then
    pcall(GuildRoster)
  end
end

-- -> true, wenn die Liste vollstaendig gelesen wurde (jeder Platz 1..Zahl mit lesbarem Namen).
local function LeseListe()
  if not (GetNumGuildMembers and GetGuildRosterInfo) then
    return false
  end
  local zahl = Klar(GetNumGuildMembers())
  zahl = tonumber(zahl) or 0
  if zahl <= 0 then
    return false
  end
  local voll, kurz = {}, {}
  local gelesen = 0
  for i = 1, zahl do
    local name, _, _, _, _, _, _, _, online = GetGuildRosterInfo(i)
    local roh = Klar(name)
    name = Normal(name)
    if name then
      gelesen = gelesen + 1
      local s = string.lower(name)
      -- roh: der Name genau so, wie das Spiel ihn liefert; nur der taugt als Fluesterziel (Forever: Nachnamen)
      voll[s] = { name = name, roh = type(roh) == "string" and roh or name, online = Ja(online) }
      local n = Teile2(s) or s
      if kurz[n] == nil then
        kurz[n] = s
      else
        kurz[n] = false      -- mehrdeutig (gleicher Name auf zwei Realms)
      end
    end
  end
  liste.voll, liste.kurz = voll, kurz
  liste.geladen = true
  liste.um = Jetzt()
  return gelesen == zahl
end

local function ListenEintrag(name)
  name = Normal(name)
  if not name then
    return nil
  end
  local s = string.lower(name)
  local e = liste.voll[s]
  if e then
    return e
  end
  -- Realm fehlt in der Liste oder in der Nachricht (Forever liefert den Realm mitunter nicht): nur ueber den Kurznamen, wenn
  -- der Realm der eigene ist und der Name eindeutig.
  local n, r = Teile2(s)
  local eigen = EigenerRealm()
  if n and (eigen == nil or r == string.lower(eigen)) then
    local k = liste.kurz[n]
    if k then
      return liste.voll[k]
    end
  end
  return nil
end

-- ---------------------------------------------------------------------------
-- Gilde und Ablage
-- ---------------------------------------------------------------------------

local function GildenName()
  if not GetGuildInfo then
    return nil
  end
  local name = Klar(GetGuildInfo("player"))
  if type(name) == "string" and name ~= "" then
    return name
  end
  return nil
end

function G.Name()
  local drin = IsInGuild and IsInGuild()
  if Geheim(drin) or not drin then
    return nil
  end
  return GildenName() or aktiveGilde
end

function G.Aktiv()
  return aktiveGilde ~= nil and G.Name() ~= nil
end

function G.Mitglied(name)
  if not G.Aktiv() then
    return false
  end
  return ListenEintrag(name) ~= nil
end

local function Speicher(anlegen)
  local db = RobsHandelDB
  if type(db) ~= "table" or not aktiveGilde then
    return nil
  end
  if type(db.gilde) ~= "table" then
    if not anlegen then
      return nil
    end
    db.gilde = {}
  end
  local g = db.gilde[aktiveGilde]
  if type(g) ~= "table" then
    if not anlegen then
      return nil
    end
    g = {}
    db.gilde[aktiveGilde] = g
  end
  return g
end

local function KernAblage()
  local g = Speicher(true)
  if not g then
    return nil
  end
  if type(g._kern) ~= "table" then
    g._kern = {}
  end
  if type(g._kern.mitglieder) ~= "table" then
    g._kern.mitglieder = {}
  end
  return g._kern
end

function G.Ablage(modul)
  if not GueltigerName(modul) then
    return {}
  end
  local g = Speicher(true)
  if not g then
    return {}
  end
  if type(g[modul]) ~= "table" then
    g[modul] = {}
  end
  return g[modul]
end

local function Zaehle(modul)
  local n = 0
  local a = G.Ablage(modul)
  for _, je in pairs(a) do
    if type(je) == "table" then
      for _ in pairs(je) do
        n = n + 1
      end
    end
  end
  zaehler[modul] = n
  return n
end

-- Deckel je Modul: aelter als 90 Tage weg, dann die aeltesten, bis hoechstens 2000 bleiben.
local function Deckel(modul)
  local a = G.Ablage(modul)
  local grenze = time() - ALTER_MAX
  local alle = {}
  for absender, je in pairs(a) do
    if type(je) ~= "table" then
      a[absender] = nil
    else
      for k, e in pairs(je) do
        local t = type(e) == "table" and tonumber(e.t) or 0
        if t < grenze then
          je[k] = nil
        else
          table.insert(alle, { absender, k, t })
        end
      end
      if next(je) == nil then
        a[absender] = nil
      end
    end
  end
  if #alle > EINTRAEGE_MAX then
    table.sort(alle, function(x, y) return x[3] < y[3] end)
    for i = 1, #alle - EINTRAEGE_MAX do
      local je = a[alle[i][1]]
      if je then
        je[alle[i][2]] = nil
        if next(je) == nil then
          a[alle[i][1]] = nil
        end
      end
    end
  end
  zaehler[modul] = math.min(#alle, EINTRAEGE_MAX)
end

function G.Lege(modul, absender, schluessel, eintrag)
  if not G.Aktiv() or not GueltigerName(modul) or type(eintrag) ~= "table" then
    return false
  end
  absender = Normal(absender)
  if not absender or schluessel == nil or Geheim(schluessel) then
    return false
  end
  local jetzt = time()
  local t = tonumber(eintrag.t)
  if not t or t > jetzt + 86400 then
    t = jetzt
  end
  eintrag.t = t
  local a = G.Ablage(modul)
  if type(a[absender]) ~= "table" then
    a[absender] = {}
  end
  local neu = a[absender][schluessel] == nil
  a[absender][schluessel] = eintrag
  if neu then
    local n = zaehler[modul] or Zaehle(modul) - 1
    zaehler[modul] = n + 1
    if n + 1 > EINTRAEGE_MAX then
      Deckel(modul)
    end
  end
  return true
end

function G.Entferne(modul, absender, schluessel)
  if not GueltigerName(modul) then
    return 0
  end
  local g = Speicher(false)
  local a = g and g[modul]
  absender = Normal(absender)
  if type(a) ~= "table" or not absender or type(a[absender]) ~= "table" then
    return 0
  end
  local weg = 0
  if schluessel == nil then
    for _ in pairs(a[absender]) do
      weg = weg + 1
    end
    a[absender] = nil
  elseif a[absender][schluessel] ~= nil then
    a[absender][schluessel] = nil
    weg = 1
    if next(a[absender]) == nil then
      a[absender] = nil
    end
  end
  if zaehler[modul] then
    zaehler[modul] = math.max(0, zaehler[modul] - weg)
  end
  return weg
end

-- Nach vollstaendiger Gildenliste: Absender, die nicht mehr in der Gilde sind, ueberall loeschen.
local function Bereinige()
  if not aktiveGilde or GildenName() ~= aktiveGilde then
    return 0
  end
  local g = Speicher(false)
  if not g then
    return 0
  end
  local weg = 0
  for modul, a in pairs(g) do
    local tab = a
    if modul == "_kern" then
      tab = type(a) == "table" and a.mitglieder
    end
    if type(tab) == "table" then
      for absender in pairs(tab) do
        if type(absender) ~= "string" or not ListenEintrag(absender) then
          tab[absender] = nil
          weg = weg + 1
        end
      end
    end
  end
  if weg > 0 then
    zaehler = {}
  end
  return weg
end

-- ---------------------------------------------------------------------------
-- Meldung an die Anzeige (gedrosselt)
-- ---------------------------------------------------------------------------

function G.BeiNeu(fn)
  if type(fn) == "function" then
    table.insert(beiNeu, fn)
  end
end

local function Melde()
  if meldungGeplant then
    return
  end
  meldungGeplant = true
  RH.Spaeter(math.max(0, letzteMeldung + MELDUNG_ABSTAND - Jetzt()), function()
    meldungGeplant = false
    letzteMeldung = Jetzt()
    for _, fn in ipairs(beiNeu) do
      local ok, err = pcall(fn)
      if not ok then
        Notiere("BeiNeu: " .. tostring(err))
      end
    end
  end)
end

-- ---------------------------------------------------------------------------
-- Format: Kodieren und Lesen
-- ---------------------------------------------------------------------------

local function Esc(s)
  return (string.gsub(s, "[%%%^;,=|%c]", function(z) return string.format("%%%02X", string.byte(z)) end))
end

local function Unesc(s)
  return (string.gsub(s, "%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end))
end

local function Wert(v)
  local art = type(v)
  if Geheim(v) then
    return nil, "geheimer Wert"
  end
  if art == "string" then
    return "s" .. Esc(v)
  elseif art == "number" then
    if v ~= v or v == math.huge or v == -math.huge then
      return nil, "Zahl ungueltig"
    end
    if v == math.floor(v) and math.abs(v) < 2 ^ 53 then
      return "n" .. string.format("%.0f", v)
    end
    return "n" .. string.format("%.10g", v)
  elseif art == "boolean" then
    return v and "t" or "f"
  end
  return nil, "Wert vom Typ " .. art
end

local function Datensatz(t)
  if type(t) ~= "table" then
    return nil, "Datensatz ist keine Tabelle"
  end
  local schluessel = {}
  for k in pairs(t) do
    if type(k) ~= "string" or not string.find(k, "^[%w_]+$") or string.len(k) > 24 then
      return nil, "Schluessel " .. tostring(k)
    end
    table.insert(schluessel, k)
  end
  if #schluessel > FELDER_MAX then
    return nil, "zu viele Felder"
  end
  table.sort(schluessel)
  local felder = {}
  for _, k in ipairs(schluessel) do
    local w, err = Wert(t[k])
    if not w then
      return nil, k .. ": " .. err
    end
    table.insert(felder, k .. "=" .. w)
  end
  return table.concat(felder, ",")
end

local function Kodiere(modul, typ, daten)
  local form, inhalt = "1", ""
  if daten == nil then
    daten = {}
  end
  if type(daten) ~= "table" then
    return nil, "daten ist keine Tabelle"
  end
  if daten[1] ~= nil then
    form = "L"
    if #daten > DATENSAETZE_MAX then
      return nil, "zu viele Datensaetze"
    end
    local saetze = {}
    for i = 1, #daten do
      local s, err = Datensatz(daten[i])
      if not s then
        return nil, err
      end
      saetze[i] = s
    end
    inhalt = table.concat(saetze, ";")
  else
    local s, err = Datensatz(daten)
    if not s then
      return nil, err
    end
    inhalt = s
  end
  return modul .. "^" .. typ .. "^" .. form .. "^" .. inhalt
end

local function LiesWert(w)
  local art, rest = string.sub(w, 1, 1), string.sub(w, 2)
  if art == "s" then
    return Unesc(rest)
  elseif art == "n" then
    return tonumber(rest)
  elseif art == "t" then
    return true
  elseif art == "f" then
    return false
  end
  return nil
end

local function LiesDatensatz(s)
  local t, n = {}, 0
  if s == "" then
    return t
  end
  for feld in string.gmatch(s, "[^,]+") do
    n = n + 1
    if n > FELDER_MAX then
      return nil
    end
    local k, w = string.match(feld, "^([%w_]+)=(.*)$")
    if not k then
      return nil
    end
    local v = LiesWert(w)
    if v == nil then
      return nil
    end
    t[k] = v
  end
  return t
end

local function Lies(text)
  local modul, typ, form, inhalt = string.match(text, "^([^%^]+)%^([^%^]+)%^([1L])%^([^%^]*)$")
  if not modul or not GueltigerName(modul) or not GueltigerName(typ) then
    return nil
  end
  if form == "1" then
    local t = LiesDatensatz(inhalt)
    if not t then
      return nil
    end
    return modul, typ, t
  end
  local liste_ = {}
  if inhalt ~= "" then
    for s in string.gmatch(inhalt .. ";", "([^;]*);") do
      if #liste_ >= DATENSAETZE_MAX then
        return nil
      end
      local t = LiesDatensatz(s)
      if not t then
        return nil
      end
      table.insert(liste_, t)
    end
  end
  return modul, typ, liste_
end

-- In Stuecke teilen. Nie mitten in einem UTF-8-Zeichen schneiden (das Spiel koennte ein halbes Zeichen ablehnen).
local function Zerteile(text)
  local id = NeueId()
  local stuecke = {}
  local pos, laenge = 1, string.len(text)
  -- Kopf hoechstens "1" + id + ":40:40:" -> Platz dafuer lassen
  local platz = STUECK_MAX - (string.len(FORMAT) + string.len(id) + 7)
  while pos <= laenge or #stuecke == 0 do
    local ende = math.min(laenge, pos + platz - 1)
    if ende < laenge then
      while ende > pos do
        local b = string.byte(text, ende + 1)
        if b and b >= 128 and b < 192 then
          ende = ende - 1
        else
          break
        end
      end
    end
    table.insert(stuecke, string.sub(text, pos, ende))
    pos = ende + 1
    if #stuecke > STUECKE_MAX then
      return nil, id
    end
  end
  local n = #stuecke
  for i = 1, n do
    stuecke[i] = FORMAT .. id .. ":" .. i .. ":" .. n .. ":" .. stuecke[i]
  end
  return stuecke, id
end

-- ---------------------------------------------------------------------------
-- Senden: Warteschlange
-- ---------------------------------------------------------------------------

local function Gesperrt()
  if InCombatLockdown and Ja(InCombatLockdown()) then
    return "kampf"
  end
  if UnitAffectingCombat and Ja(UnitAffectingCombat("player")) then
    return "kampf"
  end
  if IsInInstance then
    local drin, art = IsInInstance()
    if Ja(drin) and Klar(art) ~= "none" then
      return "instanz"
    end
  end
  return nil
end

local function Erfolg(r)
  return r == nil or r == true or r == 0 or (ERGEBNIS.Success ~= nil and r == ERGEBNIS.Success)
end

local function ErgebnisName(r)
  for k, v in pairs(ERGEBNIS) do
    if v == r then
      return k
    end
  end
  return tostring(r)
end

local Schritt
local LieferNaechste

local function Pumpe(warte)
  if pumpeGeplant or #schlange == 0 then
    return
  end
  pumpeGeplant = true
  RH.Spaeter(warte or math.max(0, naechsterSend - Jetzt()), Schritt)
end

-- Alle wartenden Stuecke, fuer die bedingung(stueck) gilt, verwerfen (ganze Nachrichten: der Rest ist ohne ein Stueck wertlos).
local function Verwirf(bedingung)
  local ids = {}
  for _, st in ipairs(schlange) do
    if bedingung(st) then
      ids[st.id] = true
    end
  end
  local weg = 0
  for i = #schlange, 1, -1 do
    if ids[schlange[i].id] then
      table.remove(schlange, i)
      weg = weg + 1
    end
  end
  return weg
end

local function VerwirfId(id)
  return Verwirf(function(st) return st.id == id end)
end

-- Darf dieses (nicht dringende) Modul-Stueck jetzt noch raus? Freigabe kann seit dem Einreihen abgeschaltet worden sein.
local function NochFreigegeben(st)
  if st.dringend or not st.modul or st.modul == "kern" then
    return true
  end
  local F = RH.GildeFreigabe
  if not (F and type(F.Darf) == "function") then
    return false
  end
  local ok, darf = pcall(F.Darf, st.modul)
  return ok and darf and true or false
end

-- Fluestern nur an jemanden, der laut Gildenliste noch online ist (an mich selbst: Test, immer).
local function ZielErreichbar(st)
  if st.kanal ~= "WHISPER" or st.test or G.Ich(st.ziel) then
    return true
  end
  local e = ListenEintrag(st.ziel)
  return e ~= nil and e.online
end

function Schritt()
  pumpeGeplant = false
  if #schlange == 0 then
    gehalten = nil
    return
  end
  local sperre = Gesperrt()
  if sperre then
    gehalten = sperre
    Pumpe(SPERRE_PRUEFEN)
    return
  end
  gehalten = nil
  local st = schlange[1]
  if not NochFreigegeben(st) or not ZielErreichbar(st) then
    VerwirfId(st.id)
    LieferNaechste()
    Pumpe()
    return
  end
  table.remove(schlange, 1)
  if st.kanal == "WHISPER" and type(st.ziel) == "string" then
    fluesterZuletzt[string.lower(st.ziel)] = Jetzt()
  end
  local ok, r = pcall(C_ChatInfo.SendAddonMessage, PREFIX, st.text, st.kanal, st.ziel)
  naechsterSend = Jetzt() + TAKT
  if st.test then
    st.test.ergebnis[st.kanal] = ok and r or ("Fehler " .. tostring(r))
  end
  if ok and Erfolg(r) then
    stat.gesendet = stat.gesendet + 1
  elseif ok and r == GEDROSSELT then
    table.insert(schlange, 1, st)
    naechsterSend = Jetzt() + GEDROSSELT_WARTE
  else
    Notiere("Senden (" .. tostring(st.kanal) .. "): " .. (ok and ErgebnisName(r) or tostring(r)))
    VerwirfId(st.id)
  end
  LieferNaechste()
  Pumpe()
end

-- Stuecke einreihen. Dringende (Kern-Nachrichten, Widerruf) vor alle nicht dringenden; ist die Schlange voll, verdraengen sie
-- nicht dringende Nachrichten (die juengsten zuerst).
-- Fluestern an ein Ziel, das das Spiel nicht kennt, erzeugt je Stueck die Systemmeldung "No player named ... is currently
-- playing". Die blenden wir fuer unsere eigenen Ziele (letzte 10 s) aus, notieren sie und verwerfen den Rest an dieses Ziel.
local function fluesterUnbekannt(name)
  name = string.lower(name)
  local jetzt = Jetzt()
  local treffer
  for z, t in pairs(fluesterZuletzt) do
    if jetzt - t > 10 then
      fluesterZuletzt[z] = nil
    elseif z == name or (Teile2(z) or z) == name or string.sub(z, 1, string.len(name) + 1) == name .. "-" then
      treffer = z
    end
  end
  if not treffer then
    return false
  end
  local i = 1
  while i <= #schlange do
    local st = schlange[i]
    if st.kanal == "WHISPER" and type(st.ziel) == "string" and string.lower(st.ziel) == treffer then
      VerwirfId(st.id)
      i = 1
    else
      i = i + 1
    end
  end
  if test_ziel then
    test_ziel.unbekannt = true
  end
  Notiere("Fluesterziel unbekannt: " .. name)
  return true
end

local function Reihe(stuecke, id, kanal, ziel, dringend, testInfo, modul, typ)
  if #schlange + #stuecke > SCHLANGE_MAX and dringend then
    local i = #schlange
    while #schlange + #stuecke > SCHLANGE_MAX and i >= 1 do
      if not schlange[i].dringend then
        VerwirfId(schlange[i].id)
        Notiere("Warteschlange voll: Nachricht verdraengt")
      end
      i = math.min(i - 1, #schlange)
    end
  end
  if #schlange + #stuecke > SCHLANGE_MAX then
    Notiere("Warteschlange voll")
    return false, "voll"
  end
  local pos = #schlange + 1
  if dringend then
    pos = 1
    while pos <= #schlange and schlange[pos].dringend do
      pos = pos + 1
    end
  end
  for i, text in ipairs(stuecke) do
    table.insert(schlange, pos + i - 1, { text = text, kanal = kanal, ziel = ziel, dringend = dringend, id = id, test = testInfo,
                                          modul = modul, widerruf = typ == "widerruf" })
  end
  Pumpe()
  return true
end

local KERN_TYPEN = { hallo = true, stand = true, test = true }

function G.Sende(modul, typ, daten, an)
  if not GueltigerName(modul) or not GueltigerName(typ) then
    return false, "name"
  end
  if not G.Aktiv() then
    return false, "keine_gilde"
  end
  if modul == "kern" and not KERN_TYPEN[typ] then
    return false, "name"
  end
  if modul ~= "kern" and typ ~= "widerruf" then
    local F = RH.GildeFreigabe
    local ok, darf = false, false
    if F and type(F.Darf) == "function" then
      ok, darf = pcall(F.Darf, modul)
    end
    if not (ok and darf) then
      return false, "nicht_freigegeben"
    end
  end
  local kanal, ziel = "GUILD", nil
  if an ~= nil then
    ziel = Normal(an)
    if not ziel then
      return false, "ziel"
    end
    local e = ListenEintrag(ziel)
    if not e and not G.Ich(ziel) then
      return false, "kein_mitglied"
    end
    if e and not e.online then
      return false, "offline"
    end
    if e and e.roh then
      ziel = e.roh
    end
    kanal = "WHISPER"
  end
  if type(daten) == "table" and typ == "widerruf" and type(daten.k) == "number" then
    local kopie = {}
    for k, v in pairs(daten) do
      kopie[k] = v
    end
    kopie.k = tostring(daten.k)
    daten = kopie
  end
  local text, err = Kodiere(modul, typ, daten)
  if not text then
    Notiere(modul .. "/" .. typ .. ": " .. tostring(err))
    return false, "daten"
  end
  local stuecke, id = Zerteile(text)
  if not stuecke then
    Notiere(modul .. "/" .. typ .. ": zu gross")
    return false, "zu_gross"
  end
  if typ == "widerruf" and modul ~= "kern" then
    -- Was von diesem Modul noch wartet, darf nach dem Widerruf nicht mehr ankommen.
    Verwirf(function(st) return st.modul == modul and not st.widerruf end)
  end
  return Reihe(stuecke, id, kanal, ziel, modul == "kern" or typ == "widerruf", nil, modul, typ)
end

-- ---------------------------------------------------------------------------
-- Module
-- ---------------------------------------------------------------------------

function G.Registriere(modul, def)
  if not GueltigerName(modul) or modul == "kern" or type(def) ~= "table" then
    return false
  end
  module[modul] = def
  return true
end

local function Rufe(modul, feld, ...)
  local def = module[modul]
  local f = def and def[feld]
  if type(f) ~= "function" then
    return nil
  end
  local ok, a = pcall(f, ...)
  if not ok then
    Notiere(modul .. "." .. feld .. ": " .. tostring(a))
    if RH.Fehler then
      RH.Fehler("Gilde " .. modul .. "." .. feld, a)
    end
    return nil
  end
  return a
end

-- Neuestes t, das ich von diesem Mitglied in diesem Modul habe (0 = nichts).
local function Seit(absender, modul)
  local g = Speicher(false)
  local je = g and type(g[modul]) == "table" and g[modul][absender]
  local neu = 0
  if type(je) == "table" then
    for _, e in pairs(je) do
      local t = type(e) == "table" and tonumber(e.t)
      if t and t > neu then
        neu = t
      end
    end
  end
  return neu
end

-- Meine Staende von diesem Mitglied je Modul (s_<modul>) in d eintragen.
local function Staende(d, von)
  for modul in pairs(module) do
    local s = Seit(von, modul)
    if s > 0 then
      d["s_" .. modul] = s
    end
  end
  return d
end

local function SendeHallo(an)
  local d = { v = tostring(RH.version or "?"), f = tonumber(FORMAT) }
  local konto = G.Konto()
  if konto then
    d.konto = konto
  end
  if an then
    d.a = true
    Staende(d, an)
  end
  return G.Sende("kern", "hallo", d, an)
end

-- Gibt es noch Nachgeliefertes an dieses Mitglied in der Schlange?
local function HatStuecke(an)
  for _, st in ipairs(schlange) do
    if st.ziel == an and not st.dringend then
      return true
    end
  end
  return false
end

function LieferNaechste()
  local aktiv = 0
  for an in pairs(liefernAktiv) do
    if HatStuecke(an) then
      aktiv = aktiv + 1
    else
      liefernAktiv[an] = nil
    end
  end
  while aktiv < LIEFERN_GLEICHZEITIG and #liefernWarte > 0 do
    local job = table.remove(liefernWarte, 1)
    local e = G.Aktiv() and ListenEintrag(job.an)
    if e and e.online then
      liefernAktiv[job.an] = true
      for modul in pairs(module) do
        local seit = tonumber(job.d["s_" .. modul]) or 0
        Rufe(modul, "nachliefern", job.an, seit)
      end
      if HatStuecke(job.an) then
        aktiv = aktiv + 1
      else
        liefernAktiv[job.an] = nil
      end
    end
  end
end

-- Nachliefern an "an" einplanen (d: s_<modul> = was "an" von mir hat). Je Mitglied hoechstens alle 10 min.
local function Liefere(an, d)
  local jetzt = Jetzt()
  if geliefertUm[an] and jetzt - geliefertUm[an] < ANTWORT_ABSTAND then
    return false
  end
  geliefertUm[an] = jetzt
  for _, job in ipairs(liefernWarte) do
    if job.an == an then
      job.d = d
      return true
    end
  end
  table.insert(liefernWarte, { an = an, d = d })
  LieferNaechste()
  return true
end

local function PlaneHallo()
  if halloGeplant then
    return
  end
  halloGeplant = true
  RH.Spaeter(10 + math.random() * 30, function()
    halloGeplant = false
    if G.Aktiv() then
      SendeHallo(nil)
    end
  end)
end

-- ---------------------------------------------------------------------------
-- Empfangen
-- ---------------------------------------------------------------------------

local function MerkeMitglied(absender, hallo)
  local k = KernAblage()
  if not k then
    return
  end
  local m = k.mitglieder[absender]
  local neu = m == nil
  if neu then
    m = {}
    k.mitglieder[absender] = m
  end
  m.z = time()
  if hallo then
    if type(hallo.v) == "string" then
      m.v = string.sub(hallo.v, 1, 16)
    end
    m.f = tonumber(hallo.f) or m.f
    if type(hallo.konto) == "string" and string.find(hallo.konto, "^[%w]+$") and string.len(hallo.konto) <= 24 then
      m.k = hallo.konto
    end
  end
  if neu then
    Melde()
  end
end

local function BeiHallo(absender, d)
  MerkeMitglied(absender, d)
  if d.a then
    -- Antwort auf mein hallo: d sagt, was der andere von mir hat. Nachliefern und ihm sagen, was ich von ihm habe.
    Liefere(absender, d)
    G.Sende("kern", "stand", Staende({}, absender), absender)
    return
  end
  local jetzt = Jetzt()
  if antwortUm[absender] and jetzt - antwortUm[absender] < ANTWORT_ABSTAND then
    return
  end
  antwortUm[absender] = jetzt
  -- Zufaellig verzoegert, damit nach einem Login nicht alle gleichzeitig antworten.
  RH.Spaeter(2 + math.random() * 13, function()
    if G.Aktiv() then
      SendeHallo(absender)
    end
  end)
end

local function BeiTest(d, absenderRoh, kanal)
  if not test or d.k ~= test.k then
    return
  end
  if test.angekommen[kanal] == nil then
    -- Die eigentliche Forever-Frage: findet der Kern den rohen Absender in der Gildenliste?
    local inListe = nil
    if G.Aktiv() and liste.geladen then
      inListe = ListenEintrag(absenderRoh) ~= nil
    end
    test.angekommen[kanal] = { dauer = Jetzt() - test.start, absender = tostring(absenderRoh), inListe = inListe }
  end
end

local function Verarbeite(modul, typ, daten, absender)
  stat.empfangen = stat.empfangen + 1
  if modul == "kern" then
    if typ == "hallo" and daten[1] == nil then
      BeiHallo(absender, daten)
    elseif typ == "stand" and daten[1] == nil then
      MerkeMitglied(absender)
      Liefere(absender, daten)
    else
      MerkeMitglied(absender)
    end
    return
  end
  MerkeMitglied(absender)
  if typ == "widerruf" and daten[1] == nil then
    local k = daten.k
    if k == "*" or k == nil then
      G.Entferne(modul, absender, nil)
    else
      -- Schluessel kommt als Text; in der Ablage kann er Zahl oder Text sein.
      local weg = G.Entferne(modul, absender, tostring(k))
      local zahl = tonumber(k)
      if weg == 0 and zahl then
        G.Entferne(modul, absender, zahl)
      end
    end
  end
  if module[modul] then
    Rufe(modul, "empfange", absender, typ, daten)
  end
  Melde()
end

local function Aufraeumen()
  local jetzt = Jetzt()
  for k, p in pairs(puffer) do
    if jetzt - p.um > PUFFER_ZEIT then
      puffer[k] = nil
      pufferZahl = pufferZahl - 1
      stat.kaputt = stat.kaputt + 1
    end
  end
  if gesehenZahl > 1000 then
    gesehenZahl = 0
    for k, t in pairs(gesehen) do
      if jetzt - t > GESEHEN_ZEIT then
        gesehen[k] = nil
      else
        gesehenZahl = gesehenZahl + 1
      end
    end
  end
end

local function Zusammensetzen(absender, id, i, n, teil)
  local schl = absender .. "\1" .. id
  if gesehen[schl] then
    stat.doppelt = stat.doppelt + 1
    return nil
  end
  if n == 1 then
    gesehen[schl] = Jetzt()
    gesehenZahl = gesehenZahl + 1
    return teil
  end
  local p = puffer[schl]
  if not p then
    if pufferZahl >= PUFFER_MAX then
      Aufraeumen()
      if pufferZahl >= PUFFER_MAX then
        stat.kaputt = stat.kaputt + 1
        return nil
      end
    end
    p = { n = n, teile = {}, zahl = 0, um = Jetzt() }
    puffer[schl] = p
    pufferZahl = pufferZahl + 1
  end
  if p.n ~= n then
    stat.kaputt = stat.kaputt + 1
    return nil
  end
  p.um = Jetzt()
  if p.teile[i] == nil then
    p.teile[i] = teil
    p.zahl = p.zahl + 1
  end
  if p.zahl < n then
    return nil
  end
  puffer[schl] = nil
  pufferZahl = pufferZahl - 1
  gesehen[schl] = Jetzt()
  gesehenZahl = gesehenZahl + 1
  return table.concat(p.teile, "", 1, n)
end

local function Stueck(text, kanal, absenderRoh, absender, ich)
  local v = string.sub(text, 1, 1)
  if v ~= FORMAT then
    if string.find(v, "^%d$") and tonumber(v) > tonumber(FORMAT) then
      stat.neuer = stat.neuer + 1
      if not ich then
        local k = KernAblage()
        if k then
          local m = k.mitglieder[absender] or {}
          k.mitglieder[absender] = m
          m.z = time()
          m.f = tonumber(v)
        end
      end
    else
      stat.kaputt = stat.kaputt + 1
    end
    return
  end
  local id, i, n, teil = string.match(text, "^%d([%w]+):(%d+):(%d+):(.*)$")
  i, n = tonumber(i), tonumber(n)
  if not id or not i or not n or n < 1 or n > STUECKE_MAX or i < 1 or i > n then
    stat.kaputt = stat.kaputt + 1
    return
  end
  local ganz = Zusammensetzen(absender, id, i, n, teil)
  if not ganz then
    return
  end
  local modul, typ, daten = Lies(ganz)
  if not modul then
    stat.kaputt = stat.kaputt + 1
    return
  end
  if ich then
    if modul == "kern" and typ == "test" and daten[1] == nil then
      BeiTest(daten, absenderRoh, kanal)
    end
    return
  end
  Verarbeite(modul, typ, daten, absender)
end

local function PruefeWartende()
  local jetzt = Jetzt()
  local alt = wartend
  wartend = {}
  for _, w in ipairs(alt) do
    if ListenEintrag(w.absender) then
      Stueck(w.text, w.kanal, w.roh, w.absender, false)
    elseif jetzt - w.um < WARTEND_ZEIT and not (liste.geladen and liste.um > w.um) then
      table.insert(wartend, w)
    else
      stat.fremd = stat.fremd + 1
    end
  end
end

local function Empfange(text, kanal, absenderRoh)
  if kanal ~= "GUILD" and kanal ~= "WHISPER" then
    return
  end
  if type(text) ~= "string" or string.len(text) > STUECK_MAX then
    stat.kaputt = stat.kaputt + 1
    return
  end
  local absender = Normal(absenderRoh)
  if not absender then
    return
  end
  if G.Ich(absender) then
    Stueck(text, kanal, absenderRoh, absender, true)
    return
  end
  if not G.Aktiv() then
    return
  end
  -- Drossel je Absender
  local jetzt = Jetzt()
  local j = jeAbsender[absender]
  if not j or jetzt - j.um > 60 then
    j = { um = jetzt, n = 0 }
    jeAbsender[absender] = j
  end
  j.n = j.n + 1
  if j.n > JE_ABSENDER_MINUTE then
    return
  end
  if not ListenEintrag(absender) then
    -- Unbekannt: Liste vielleicht veraltet (neues Mitglied). Kurz warten und neu laden, sonst verwerfen.
    if (not liste.geladen or jetzt - liste.um > LISTE_ALT) and #wartend < WARTEND_MAX then
      table.insert(wartend, { text = text, kanal = kanal, roh = absenderRoh, absender = absender, um = jetzt })
      ListeAnfordern(false)
      RH.Spaeter(WARTEND_ZEIT + 1, PruefeWartende)
    else
      stat.fremd = stat.fremd + 1
    end
    return
  end
  Stueck(text, kanal, absenderRoh, absender, false)
  if jetzt - aufgeraeumt > 30 then
    aufgeraeumt = jetzt
    Aufraeumen()
  end
end

-- ---------------------------------------------------------------------------
-- Mitglieder
-- ---------------------------------------------------------------------------

function G.Mitglieder()
  local aus = {}
  if not G.Aktiv() then
    return aus
  end
  local k = KernAblage()
  for name, m in pairs(k and k.mitglieder or {}) do
    local e = ListenEintrag(name)
    if type(m) == "table" and (e or not liste.geladen) and not G.Ich(name) then
      table.insert(aus, { name = name, kurz = G.Kurz(name), version = m.v, format = m.f, zuletzt = m.z,
                          online = e and e.online or false, konto = m.k })
    end
  end
  table.sort(aus, function(a, b)
    if a.online ~= b.online then
      return a.online
    end
    return (a.zuletzt or 0) > (b.zuletzt or 0)
  end)
  return aus
end

-- ---------------------------------------------------------------------------
-- Eintritt, Austritt
-- ---------------------------------------------------------------------------

local function Austritt()
  local db = RobsHandelDB
  if type(db) == "table" then
    db.gilde = nil
  end
  aktiveGilde = nil
  schlange = {}
  puffer, pufferZahl = {}, 0
  wartend = {}
  antwortUm = {}
  geliefertUm = {}
  liefernWarte = {}
  liefernAktiv = {}
  zaehler = {}
  liste = { geladen = false, um = -1000, angefordert = -1000, voll = {}, kurz = {} }
  gehalten = nil
  Melde()
end

local function Eintritt(name)
  aktiveGilde = name
  zaehler = {}
  local db = RobsHandelDB
  -- Daten anderer Gilden (Austritt im Offline-Zustand, Wechsel) gehoeren nicht mehr hierher.
  if type(db) == "table" and type(db.gilde) == "table" then
    for g in pairs(db.gilde) do
      if g ~= name then
        db.gilde[g] = nil
      end
    end
  end
  local g = Speicher(false)
  if g then
    for modul, a in pairs(g) do
      if modul ~= "_kern" and type(a) == "table" and GueltigerName(modul) then
        Deckel(modul)
      end
    end
  end
  ListeAnfordern(false)
  PlaneHallo()
  Melde()
end

local PruefeGilde

function PruefeGilde()
  local drin = IsInGuild and IsInGuild()
  if Geheim(drin) then
    return
  end
  if drin then
    local name = GildenName()
    if name then
      if aktiveGilde ~= name then
        if aktiveGilde then
          Austritt()
        end
        Eintritt(name)
      end
    else
      ListeAnfordern(false)
      RH.Spaeter(5, PruefeGilde)
    end
    return
  end
  -- Keine Gilde: erst nach einer Weile bestaetigt loeschen.
  if austrittGeplant then
    return
  end
  austrittGeplant = true
  RH.Spaeter(AUSTRITT_PRUEFEN, function()
    austrittGeplant = false
    local nochDrin = IsInGuild and IsInGuild()
    if Geheim(nochDrin) or nochDrin then
      PruefeGilde()
      return
    end
    local db = RobsHandelDB
    if aktiveGilde or (type(db) == "table" and db.gilde ~= nil) then
      Austritt()
    end
  end)
end

-- ---------------------------------------------------------------------------
-- Ereignisse
-- ---------------------------------------------------------------------------

if ChatFrame_AddMessageEventFilter and type(ERR_CHAT_PLAYER_NOT_FOUND_S) == "string" then
  local muster = "^" .. string.gsub(string.gsub(ERR_CHAT_PLAYER_NOT_FOUND_S, "([%^%$%(%)%.%[%]%*%+%-%?])", "%%%1"), "%%s", "(.+)") .. "$"
  ChatFrame_AddMessageEventFilter("CHAT_MSG_SYSTEM", function(_, _, msg)
    msg = Klar(msg)
    if type(msg) ~= "string" or not next(fluesterZuletzt) then
      return false
    end
    local name = string.match(msg, muster)
    if name and fluesterUnbekannt(name) then
      return true
    end
    return false
  end)
end

if C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix then
  local ok, r = pcall(C_ChatInfo.RegisterAddonMessagePrefix, PREFIX)
  prefixErgebnis = ok and r or ("Fehler " .. tostring(r))
end

local function PrefixOk()
  local r = prefixErgebnis
  local P = Enum and Enum.RegisterAddonMessagePrefixResult or {}
  return r == nil or r == true or r == 0 or r == P.Success or r == P.DuplicatePrefix
end

RH.Bei("CHAT_MSG_ADDON", function(prefix, text, kanal, absender)
  if Geheim(prefix) then
    return
  end
  if prefix ~= PREFIX then
    return
  end
  if Geheim(text) or Geheim(kanal) or Geheim(absender) then
    stat.geheim = stat.geheim + 1
    return
  end
  Empfange(text, kanal, absender)
end)

RH.Bei("PLAYER_LOGIN", function()
  ListeAnfordern(true)
  PruefeGilde()
end)

RH.Bei("PLAYER_GUILD_UPDATE", function(einheit)
  -- geheime Einheit: sicherheitshalber pruefen (PruefeGilde ist billig)
  if not Geheim(einheit) and einheit ~= nil and einheit ~= "player" then
    return
  end
  RH.Spaeter(2, PruefeGilde)
end)

RH.Bei("GUILD_ROSTER_UPDATE", function()
  local vollstaendig = LeseListe()
  if not aktiveGilde then
    PruefeGilde()
  elseif vollstaendig and Bereinige() > 0 then
    Melde()
  end
  if #wartend > 0 then
    PruefeWartende()
  end
end)

-- ---------------------------------------------------------------------------
-- /rh gilde, /rh gilde test
-- ---------------------------------------------------------------------------

local TEST_TEXT_LAENGE = 600     -- drei Stuecke: prueft auch das Zusammensetzen

local function TestAuswertung()
  local t = test
  if not t or t.fertig then
    return
  end
  if #schlange > 0 and gehalten then
    t.start = Jetzt()          -- die Frist laeuft erst ab dem Ende der Sperre
    if not t.gewarnt then
      t.gewarnt = true
      Sag("test_wartet")
    end
    RH.Spaeter(SPERRE_PRUEFEN, TestAuswertung)
    return
  end
  local alle = true
  for _, kanal in ipairs(t.kanaele) do
    if not t.angekommen[kanal] and Jetzt() - t.start < t.frist then
      RH.Spaeter(1, TestAuswertung)
      return
    end
  end
  t.fertig = true
  if test_ziel then
    Sag("test_ziel", tostring(test_ziel.ziel), tostring(test_ziel.liste or "-"))
    if test_ziel.unbekannt then
      Sag("test_unbekannt")
    end
  end
  for _, kanal in ipairs(t.kanaele) do
    local a = t.angekommen[kanal]
    if a then
      Sag("test_ok", kanal, a.dauer, a.absender)
      local rn = "?"
      if RH.Name then
        local ok, n = pcall(RH.Name)
        rn = ok and tostring(Klar(n)) or "?"
      end
      local un = UnitName and tostring(Klar((UnitName("player")))) or "?"
      local gefunden = T.keine_liste
      if a.inListe ~= nil then
        gefunden = a.inListe and T.ja or T.nein
      end
      Sag("test_liste", gefunden, rn, un)
    else
      alle = false
      Sag("test_fehlt", kanal)
      if t.ergebnis[kanal] ~= nil and not Erfolg(t.ergebnis[kanal]) then
        Sag("test_ergebnis", kanal, ErgebnisName(t.ergebnis[kanal]))
      end
    end
  end
  Sag(alle and "test_fertig" or "test_kaputt")
end

-- Fluesterziel fuer mich selbst: der eigene Eintrag der Gildenliste (genau wie das Spiel ihn schreibt), sonst RH.Name()
-- (mit Nachname auf Forever), sonst UnitName.
local function FluesterIch()
  local roh
  for _, e in pairs(liste.voll or {}) do
    if e.roh and G.Ich(e.name) then
      roh = e.roh
      break
    end
  end
  if roh then
    return roh, roh
  end
  if RH.Name then
    local ok, n = pcall(RH.Name)
    n = ok and Klar(n) or nil
    if type(n) == "string" and n ~= "" then
      return n, nil
    end
  end
  return MeinName(), nil
end

local function Selbsttest()
  if not PrefixOk() then
    Sag("praefix_fehler", tostring(prefixErgebnis))
  end
  local ich, rohListe = FluesterIch()
  test_ziel = { ziel = ich, liste = rohListe }
  local k = Basis36(math.random(36 ^ 4, 36 ^ 5 - 1))
  test = { k = k, start = Jetzt(), angekommen = {}, ergebnis = {}, kanaele = {}, frist = 15 }
  local fueller = "GROB-Test "
  local lang = string.rep(fueller, math.ceil(TEST_TEXT_LAENGE / #fueller))
  local text = Kodiere("kern", "test", { k = k, x = lang })
  local stuecke, id = Zerteile(text)
  local n = 0
  if ich then
    table.insert(test.kanaele, "WHISPER")
    Reihe(stuecke, id, "WHISPER", ich, true, test)
    n = n + 1
  end
  local gilde = IsInGuild and Ja(IsInGuild())
  if gilde then
    table.insert(test.kanaele, "GUILD")
    local kurz = Kodiere("kern", "test", { k = k })
    local st2, id2 = Zerteile(kurz)
    Reihe(st2, id2, "GUILD", nil, true, test)
    n = n + 1
  end
  test.frist = 15 + #schlange * TAKT
  Sag("test_start", n, gilde and T.test_gilde or "")
  RH.Spaeter(2, TestAuswertung)
end

local function Status()
  print(T.kopf)
  if not PrefixOk() then
    Sag("praefix_fehler", tostring(prefixErgebnis))
  end
  if not G.Aktiv() then
    if IsInGuild and Ja(IsInGuild()) then
      Sag("gilde_unbekannt")
    else
      Sag("keine_gilde")
    end
  else
    Sag("gilde", G.Name())
    local m = G.Mitglieder()
    local on = 0
    for _, x in ipairs(m) do
      if x.online then
        on = on + 1
      end
    end
    if #m == 0 then
      Sag("niemand")
    else
      Sag("mitglieder", #m, on)
      for i = 1, math.min(10, #m) do
        local x = m[i]
        local v = tostring(x.version or "?")
        if x.format and x.format > tonumber(FORMAT) then
          v = v .. " (" .. T.neueres .. ")"
        end
        Sag("mitglied", tostring(x.kurz), v, x.online and T.online or T.offline)
      end
    end
  end
  local s = T.schlange
  local zeile = string.format(s, #schlange)
  if gehalten == "kampf" then
    zeile = zeile .. T.gehalten_kampf
  elseif gehalten == "instanz" then
    zeile = zeile .. T.gehalten_instanz
  end
  print(zeile)
  Sag("zahlen", stat.gesendet, stat.empfangen, stat.fremd, stat.geheim, stat.doppelt, stat.kaputt, stat.neuer)
  local namen = {}
  for modul in pairs(module) do
    table.insert(namen, modul)
  end
  table.sort(namen)
  if #namen > 0 then
    Sag("module", table.concat(namen, ", "))
  end
  local F = RH.GildeFreigabe
  if F and type(F.Darf) == "function" then
    local an = {}
    local liste_ = type(F.MODULE) == "table" and F.MODULE or namen
    for _, modul in ipairs(liste_) do
      local ok, darf = pcall(F.Darf, modul)
      if ok and darf then
        table.insert(an, modul)
      end
    end
    if #an > 0 then
      Sag("freigabe", table.concat(an, ", "))
    else
      Sag("freigabe_nichts")
    end
  end
  if #letzteFehler > 0 then
    print(T.fehler)
    for i = math.max(1, #letzteFehler - 4), #letzteFehler do
      local f = letzteFehler[i]
      print("  " .. (date and date("%H:%M", f.t) or "") .. " " .. f.text)
    end
  end
end

function RH.GildeBefehl(args)
  args = string.lower(string.match(tostring(args or ""), "^%s*(.-)%s*$"))
  if args == "" or args == "status" then
    Status()
  elseif args == "test" then
    Selbsttest()
  else
    print(T.hilfe)
  end
end

-- Fuer Tests und den Status anderer Teile (nur lesen).
function G.Zustand()
  local aktiv = {}
  for an in pairs(liefernAktiv) do
    table.insert(aktiv, an)
  end
  return { schlange = #schlange, gehalten = gehalten, puffer = pufferZahl, wartend = #wartend, prefix = prefixErgebnis,
           liste = liste.geladen, gilde = aktiveGilde, fehler = letzteFehler, test = test, liefernWarte = #liefernWarte,
           liefernAktiv = aktiv }
end

G.PREFIX = PREFIX
G.FORMAT = FORMAT
G._Kodiere = Kodiere
G._Lies = Lies
G._Zerteile = Zerteile
