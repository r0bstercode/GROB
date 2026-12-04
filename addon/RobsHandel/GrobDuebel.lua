-- GROB, Duebel-Zaehler (S14, doku\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitt 6j; Entscheidungen O8 und O9).
--
-- Ein kleines Symbol mit einer Zahl in der Titelleiste des Fensters (rechts, links neben dem X; Platz RH.Grob.TitelZusatz), in allen
-- Bereichen; am AH nur, wenn der Titel daneben Platz laesst.
-- Ein Klick zaehlt eins hoch, hoechstens einmal je Duebellaenge (SPERRE, 7 Minuten, O8). Kein Text, keine Chatmeldung, keine
-- Animation ausser einem kurzen Aufleuchten beim Klick; waehrend der Sperre ist das Symbol blass. Der Tooltip erklaert den Zaehler.
--
-- Sperre je Konto (RobsHandelDB ist kontoweit, nicht je Charakter): RobsHandelDB.duebel = { n = eigener Stand, z = Zeitpunkt des
--   letzten Klicks, t = letzte Aenderung } in Serverzeit (GetServerTime, sonst time()); uebersteht /reload und Logout.
-- Gilde ohne Server, ueber GildeKern.lua (Modul "duebel", Nachricht "zahl" = { n, t, kt }): jeder sendet seinen EIGENEN STAND als Zahl,
--   nach einem eigenen Klick einmal an die Gilde (nicht im Kampf, nicht in einer Instanz: dann erst danach, nur der letzte Stand),
--   beim Login ueber den Abgleich des Kerns (nachliefern, nur an Mitglieder, denen der neueste Stand fehlt) und beim Einschalten der
--   Freigabe. Nur mit Freigabe (RH.GildeFreigabe.Darf("duebel"), eigene Angabe, ab Werk aus, E6).
-- Empfang: je Absender ein Eintrag in der Ablage des Kerns (Schluessel "s"). Von einem Absender wird hoechstens ein Schritt je SPERRE
--   angenommen (Guthaben-Uhr u: jeder angenommene Schritt verbraucht SPERRE Sekunden; SPIELRAUM fuer Laufzeiten); ein schneller
--   wachsender Stand wird gekappt (der Rest kommt beim naechsten Abgleich). Der erste Stand eines Absenders hoechstens so gross, wie seit
--   START moeglich war. Ein Stand sinkt nie (hoechster bekannter Stand). Wer die Gilde verlaesst, faellt mit der Ablage des Kerns weg.
-- Summe: eigener Stand + je fremdem Konto (kt, sonst Absender) der hoechste Stand. Ohne Gilde oder ohne Freigabe: nur der eigene Stand.
--   Einzelstaende anderer werden nirgends angezeigt (O9: keine Namen, keine Rangliste); der eigene steht nur im eigenen Tooltip.
--
-- Schnittstelle: RH.GrobDuebel.Stand(), .Rest() (Sekunden bis zum naechsten Klick, 0 = jetzt), .Summe() -> zahl, geteilt,
--   .Klick() -> true | false, grund ("kampf", "ablage", "sperre"). Bauregeln wie Grob.lua: CreateFrame nur in Baue..., im Kampf wird
--   nichts gebaut und nichts gezeichnet, kein OnUpdate (RH.Spaeter).

local _, RH = ...

local D = {}
RH.GrobDuebel = D

local SPERRE = 7 * 60               -- Duebellaenge (O8)
local MODUL = "duebel"
local TYP = "zahl"
local SCHLUESSEL = "s"
local START = 1796256000            -- 03.12.2026 00:00 UTC: frueher konnte niemand zaehlen
local SPIELRAUM = 180               -- Laufzeit einer Nachricht (Warteschlange, Drossel)
local STAND_MAX = 10000000
local SENDEN_WARTEN = 3
local NACHFRISCHEN = 30 * 86400     -- Abgleich schickt den Stand auch ohne Aenderung, wenn der andere ihn so lange nicht bekam
local LEUCHTEN = 0.35
local BREITE = 56                   -- wie der Platz in der Titelleiste (Grob.lua TITEL_ZUSATZ_BREITE)
local SYMBOL = 16
local SYMBOL_BEGRIFF = "taetigkeit_duebel"                       -- Eintrag im Symbolsatz (symbole.toml)
local SYMBOL_ERSATZ = "Interface\\Icons\\INV_Misc_Herb_10"   -- bis der Eintrag dort steht
local RAND = 0.0781                 -- Spiel-Icon mit Rahmen: beschneiden wie GrobSymbole.lua

-- ---------------------------------------------------------------------------
-- Texte (de + en), Muster wie GildeFreigabe.lua
-- ---------------------------------------------------------------------------

local DE = {
  titel = "Dübel-Counter",
  regel = "Ein Klick je Dübel, höchstens alle %d Minuten.",
  gilde = "Gilde gesamt: %s",
  nur_du = "Zählt nur für dich (keine Gilde oder nicht freigegeben: Gilde › Freigabe).",
  du = "Du: %s (sieht nur du)",
  wieder = "Wieder möglich in %d min",
  jetzt = "Jetzt möglich: ein Klick zählt eins hoch.",
}

local EN = {
  titel = "Dübel Counter",
  regel = "One click per Dübel, at most every %d minutes.",
  gilde = "Guild total: %s",
  nur_du = "Counts only for you (no guild or not shared: Guild › Sharing).",
  du = "You: %s (only you see this)",
  wieder = "Possible again in %d min",
  jetzt = "Possible now: one click adds one.",
}

local texte = DE
local okOrt, ort = pcall(GetLocale)
if not (okOrt and ort == "deDE") then
  texte = EN
end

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
  local muster = T(schluessel)
  local ok, s = pcall(string.format, muster, ...)
  if ok then
    return s
  end
  return muster
end

-- ---------------------------------------------------------------------------
-- Hilfen
-- ---------------------------------------------------------------------------

local function Klar(v)
  if v ~= nil and issecretvalue then
    local ok, geheim = pcall(issecretvalue, v)
    if not ok or geheim then
      return nil
    end
  end
  return v
end

-- Serverzeit: fuer alle Mitglieder gleich und nicht ueber die Uhr des Rechners zu verstellen.
local function Jetzt()
  if GetServerTime then
    local ok, t = pcall(GetServerTime)
    t = ok and tonumber(Klar(t)) or nil
    if t and t > 0 then
      return t
    end
  end
  local ok, t = pcall(time)
  return ok and tonumber(t) or 0
end

-- Ganze Zahl 0 .. STAND_MAX, sonst nil.
local function Zahl(v)
  v = tonumber(v)
  if not v or v ~= v or v < 0 or v > STAND_MAX then
    return nil
  end
  return math.floor(v)
end

local function Kampf()
  local GB = RH.GB
  if type(GB) == "table" and type(GB.Kampf) == "function" then
    local ok, ja = pcall(GB.Kampf)
    if ok and ja then
      return true
    end
  end
  if InCombatLockdown then
    local ok, ja = pcall(InCombatLockdown)
    if ok and Klar(ja) then
      return true
    end
  end
  return false
end

-- Senden wartet wie die Warteschlange des Kerns: im Kampf und in einer Instanz nicht.
local function SendenGesperrt()
  if Kampf() then
    return true
  end
  if IsInInstance then
    local ok, drin, art = pcall(IsInInstance)
    if ok and Klar(drin) and Klar(art) ~= "none" then
      return true
    end
  end
  return false
end

local function Ablage(anlegen)
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  if type(db.duebel) ~= "table" then
    if not anlegen then
      return nil
    end
    db.duebel = {}
  end
  return db.duebel
end

-- RH.Gilde, wenn eine Gilde aktiv ist; sonst nil.
local function Gilde()
  local G = RH.Gilde
  if type(G) ~= "table" or type(G.Aktiv) ~= "function" then
    return nil
  end
  local ok, aktiv = pcall(G.Aktiv)
  if ok and aktiv == true then
    return G
  end
  return nil
end

-- RH.Gilde, wenn eine Gilde aktiv ist UND der Zaehler dort freigegeben ist.
local function Geteilt()
  local G = Gilde()
  local F = RH.GildeFreigabe
  if not G or type(F) ~= "table" or type(F.Darf) ~= "function" then
    return nil
  end
  local ok, darf = pcall(F.Darf, MODUL)
  if ok and darf == true then
    return G
  end
  return nil
end

local function Konto(G)
  if type(G.Konto) ~= "function" then
    return nil
  end
  local ok, k = pcall(G.Konto)
  if ok and type(k) == "string" and string.find(k, "^[%w]+$") and string.len(k) <= 24 then
    return k
  end
  return nil
end

local function Ich(G, name)
  if type(G.Ich) ~= "function" then
    return false
  end
  local ok, ja = pcall(G.Ich, name)
  return ok and ja == true
end

-- ---------------------------------------------------------------------------
-- Eigener Stand, Sperre, Summe
-- ---------------------------------------------------------------------------

function D.Stand()
  local d = Ablage(false)
  return d and Zahl(d.n) or 0
end

function D.Rest()
  local d = Ablage(false)
  local z = d and tonumber(d.z)
  if not z then
    return 0
  end
  local rest = z + SPERRE - Jetzt()
  if rest <= 0 then
    return 0
  end
  return math.min(rest, SPERRE)          -- ein Klick "in der Zukunft" (falscher Wert) sperrt hoechstens eine Duebellaenge
end

-- Summe des jeweils hoechsten Standes je Konto. Zweiter Wert: true, wenn die Gilde mitzaehlt.
function D.Summe()
  local eigen = D.Stand()
  local G = Geteilt()
  if not G or type(G.Ablage) ~= "function" then
    return eigen, false
  end
  local ich = Konto(G)
  local je = {}
  local ok, a = pcall(G.Ablage, MODUL)
  if ok and type(a) == "table" then
    for absender, eintraege in pairs(a) do
      local e = type(eintraege) == "table" and eintraege[SCHLUESSEL] or nil
      local n = type(e) == "table" and Zahl(e.n) or nil
      if n and n > 0 and not Ich(G, absender) and not (ich and e.kt == ich) then
        local gruppe = "a" .. tostring(absender)
        if type(e.kt) == "string" and e.kt ~= "" then
          gruppe = "k" .. e.kt
        end
        if not je[gruppe] or n > je[gruppe] then
          je[gruppe] = n
        end
      end
    end
  end
  local summe = eigen
  for _, n in pairs(je) do
    summe = summe + n
  end
  return summe, true
end

-- ---------------------------------------------------------------------------
-- Neu zeichnen (nur, wenn der Zaehler zu sehen ist und kein Kampf laeuft)
-- ---------------------------------------------------------------------------

local rahmen = nil                  -- der Platz in der Titelleiste, sobald einmal gezeichnet

local function Neu()
  if not rahmen or Kampf() then
    return
  end
  local ok, sichtbar = pcall(rahmen.IsVisible, rahmen)
  if ok and sichtbar and RH.Grob and type(RH.Grob.Plane) == "function" then
    RH.Grob.Plane()
  end
end

-- ---------------------------------------------------------------------------
-- Senden
-- ---------------------------------------------------------------------------

local sendenGeplant = false
local offen = false                 -- ein Stand wartet auf das Ende von Kampf oder Instanz

local function Daten(G, d)
  local daten = { n = Zahl(d.n) or 0, t = tonumber(d.t) or Jetzt() }
  local kt = Konto(G)
  if kt then
    daten.kt = kt
  end
  return daten
end

-- An die Gilde (an = nil) oder an ein Mitglied. true, wenn der Kern die Nachricht eingereiht hat.
local function SendeJetzt(an)
  local G = Geteilt()
  local d = Ablage(false)
  if not G or type(G.Sende) ~= "function" or not d or (Zahl(d.n) or 0) <= 0 then
    if an == nil then
      offen = false
    end
    return false
  end
  if an == nil then
    if SendenGesperrt() then
      offen = true
      return false
    end
    offen = false
  end
  local ok, ja = pcall(G.Sende, MODUL, TYP, Daten(G, d), an)
  return ok and ja == true
end

local function PlaneSenden()
  if sendenGeplant or not RH.Spaeter then
    return
  end
  sendenGeplant = true
  RH.Spaeter(SENDEN_WARTEN, function()
    sendenGeplant = false
    SendeJetzt(nil)
  end)
end

local function SendeOffenes()
  if offen then
    PlaneSenden()
  end
end

-- Abgleich des Kerns: seit = neuestes t, das "an" von mir hat.
local function Nachliefern(an, seit)
  local d = Ablage(false)
  if not d or not Geteilt() then
    return
  end
  seit = tonumber(seit) or 0
  local t = tonumber(d.t) or 0
  if seit >= t and seit >= Jetzt() - NACHFRISCHEN then
    return
  end
  SendeJetzt(an)
end

-- ---------------------------------------------------------------------------
-- Empfangen
-- ---------------------------------------------------------------------------

local function Empfange(absender, typ, daten)
  if typ ~= TYP or type(daten) ~= "table" or daten[1] ~= nil or type(absender) ~= "string" or absender == "" then
    return
  end
  local G = Gilde()
  if not G or type(G.Ablage) ~= "function" or type(G.Lege) ~= "function" or Ich(G, absender) then
    return
  end
  local n = Zahl(daten.n)
  if not n then
    return
  end
  local jetzt = Jetzt()
  local a = G.Ablage(MODUL)
  local alt = type(a) == "table" and type(a[absender]) == "table" and a[absender][SCHLUESSEL] or nil
  local altN = type(alt) == "table" and Zahl(alt.n) or nil
  local neu, u
  if altN then
    local basis = tonumber(alt.u) or jetzt
    if basis > jetzt + SPERRE then
      basis = jetzt
    end
    local schritte = math.max(0, math.floor((jetzt - basis + SPIELRAUM) / SPERRE))
    neu = math.max(altN, math.min(n, altN + schritte))
    u = basis + (neu - altN) * SPERRE
  else
    neu = math.min(n, math.max(0, math.floor((jetzt - START) / SPERRE)) + 1)
    -- ein Schritt Guthaben: ein Klick gleich nach dem ersten Stand (n+1) wird angenommen, erst der zweite (n+2) wartet
    u = jetzt - SPERRE
  end
  local t = jetzt
  if neu < n then
    -- gekappt: der Absender gilt als "noch nicht ganz da", damit der naechste Abgleich den Stand erneut schickt
    t = math.min(tonumber(daten.t) or jetzt, jetzt) - 1
  end
  local kt = daten.kt
  if type(kt) ~= "string" or not string.find(kt, "^[%w]+$") or string.len(kt) > 24 then
    kt = nil
  end
  G.Lege(MODUL, absender, SCHLUESSEL, { n = neu, u = u, t = t, kt = kt })
  if neu ~= altN then
    Neu()
  end
end

-- ---------------------------------------------------------------------------
-- Klick
-- ---------------------------------------------------------------------------

function D.Klick()
  if Kampf() then
    return false, "kampf"
  end
  if type(RobsHandelDB) ~= "table" then
    return false, "ablage"
  end
  if D.Rest() > 0 then
    return false, "sperre"
  end
  local d = Ablage(true)
  local jetzt = Jetzt()
  d.n = math.min(STAND_MAX, D.Stand() + 1)
  d.z = jetzt
  d.t = jetzt
  PlaneSenden()
  if RH.Spaeter then
    RH.Spaeter(SPERRE + 1, Neu)          -- einmal: nach der Sperre nicht mehr blass
  end
  return true
end

-- ---------------------------------------------------------------------------
-- Anzeige in der Titelleiste des Fensters
-- ---------------------------------------------------------------------------

local function ZeigeTipp(k)
  local GB = RH.GB
  if not GameTooltip or type(GB) ~= "table" or type(GB.TippZeile) ~= "function" then
    return
  end
  GameTooltip:SetOwner(k, "ANCHOR_BOTTOM")
  GB.TippText(T("titel"), GB.GOLD)
  GB.TippZeile(TF("regel", math.floor(SPERRE / 60)), GB.WEISS, true)
  local summe, geteilt = D.Summe()
  if geteilt then
    GB.TippZeile(TF("gilde", GB.Zahl(summe)), GB.WEISS)
  else
    GB.TippZeile(T("nur_du"), GB.GRAU, true)
  end
  GB.TippZeile(TF("du", GB.Zahl(D.Stand())), GB.WEISS)
  local rest = D.Rest()
  if rest > 0 then
    GB.TippZeile(TF("wieder", math.ceil(rest / 60)), GB.GELB)
  else
    GB.TippZeile(T("jetzt"), GB.GRUEN, true)
  end
  GameTooltip:Show()
end

local function VersteckeTipp()
  if GameTooltip then
    GameTooltip:Hide()
  end
end

local Zeichne

local function Geklickt(k)
  if not D.Klick() then
    return
  end
  if k.leuchten then
    k.leuchten:Show()
    if RH.Spaeter then
      RH.Spaeter(LEUCHTEN, function()
        k.leuchten:Hide()
      end)
    end
  end
  if rahmen then
    Zeichne(rahmen)
  end
  if GameTooltip and GameTooltip.IsOwned and GameTooltip:IsOwned(k) then
    ZeigeTipp(k)
  end
end

local function BaueDuebel(z)
  local GB = RH.GB
  local k = CreateFrame("Button", nil, z)
  k:SetAllPoints(z)
  -- klein in einer Zeile: Symbol links, die Zahl rechts daneben
  k.bild = k:CreateTexture(nil, "ARTWORK")
  k.bild:SetSize(SYMBOL, SYMBOL)
  k.bild:SetPoint("LEFT", k, "LEFT", 2, 0)
  local pfad = type(GB.SymPfad) == "function" and GB.SymPfad(SYMBOL_BEGRIFF) or nil
  if pfad then
    k.bild:SetTexture(pfad)
    k.bild:SetTexCoord(GB.SymKoord(SYMBOL_BEGRIFF))
  else
    k.bild:SetTexture(SYMBOL_ERSATZ)
    k.bild:SetTexCoord(RAND, 1 - RAND, RAND, 1 - RAND)
  end
  k.leuchten = k:CreateTexture(nil, "OVERLAY")
  k.leuchten:SetPoint("TOPLEFT", k.bild, "TOPLEFT", -2, 2)
  k.leuchten:SetPoint("BOTTOMRIGHT", k.bild, "BOTTOMRIGHT", 2, -2)
  GB.Faerbe(k.leuchten, GB.RGBA(GB.GOLD, 0.5))
  if k.leuchten.SetBlendMode then
    k.leuchten:SetBlendMode("ADD")
  end
  k.leuchten:Hide()
  k.zahl = GB.BaueText(k, "GameFontHighlightSmall")
  k.zahl:SetPoint("LEFT", k.bild, "RIGHT", 4, 0)
  k.zahl:SetWidth(BREITE - SYMBOL - 8)
  k.zahl:SetJustifyH("LEFT")
  if k.zahl.SetWordWrap then
    k.zahl:SetWordWrap(false)
  end
  k:SetScript("OnClick", function(self)
    RH.Sicher("GROB Duebel", Geklickt, self)
  end)
  k:SetScript("OnEnter", ZeigeTipp)
  k:SetScript("OnLeave", VersteckeTipp)
  z.duebel = k
  return k
end

-- Zeichnet den Platz in der Titelleiste (Grob.lua ruft es bei jedem Zeichnen des Fensters, in pcall).
function Zeichne(z)
  if type(z) ~= "table" or Kampf() then
    return false
  end
  local GB = RH.GB
  rahmen = z
  local k = z.duebel or BaueDuebel(z)
  local summe = D.Summe()
  k.zahl:SetText(GB.Zahl(summe))
  local rest = D.Rest()
  if rest > 0 then
    k.bild:SetDesaturated(true)
    k.bild:SetAlpha(0.4)
    GB.SetzeFarbe(k.zahl, GB.GRAU)
    -- kein OnUpdate: nach der Sperre einmal neu zeichnen, sonst bliebe das Symbol blass, bis zufaellig neu gezeichnet wird
    if not z.nachSperre and RH.Spaeter then
      z.nachSperre = true
      RH.Spaeter(rest + 1, function()
        z.nachSperre = nil
        Neu()
      end)
    end
  else
    k.bild:SetDesaturated(false)
    k.bild:SetAlpha(1)
    GB.SetzeFarbe(k.zahl, GB.WEISS)
  end
  z:Show()
  return true
end

-- Anmelden beim Fenster: RH.Grob.TitelZusatz (Grob.lua laedt nach dieser Datei, daher auch bei PLAYER_LOGIN).
local function HaengeAn()
  local G = RH.Grob
  if type(G) == "table" and type(G.TitelZusatz) == "function" then
    pcall(G.TitelZusatz, Zeichne)
  end
end

-- ---------------------------------------------------------------------------
-- Anmelden beim Kern und bei der Freigabe
-- ---------------------------------------------------------------------------

local registriert = false

local function Registriere()
  local G = RH.Gilde
  if registriert or type(G) ~= "table" or type(G.Registriere) ~= "function" then
    return registriert
  end
  local ok, ja = pcall(G.Registriere, MODUL, {
    empfange = function(absender, typ, daten)
      RH.Sicher("GROB Duebel empfange", Empfange, absender, typ, daten)
    end,
    nachliefern = function(an, seit)
      RH.Sicher("GROB Duebel nachliefern", Nachliefern, an, seit)
    end,
  })
  registriert = ok and ja ~= false
  return registriert
end

local beobachtet = false

local function BeobachteFreigabe()
  local F = RH.GildeFreigabe
  if beobachtet or type(F) ~= "table" or type(F.BeiAenderung) ~= "function" then
    return
  end
  beobachtet = true
  pcall(F.BeiAenderung, function(art, modul, _, an)
    if art == "modul" and modul == MODUL then
      if an then
        PlaneSenden()
      end
      Neu()
    end
  end)
end

D._intern = { Empfange = Empfange, Nachliefern = Nachliefern, Zeichne = Zeichne, SendeJetzt = SendeJetzt, SPERRE = SPERRE, START = START }

Registriere()
BeobachteFreigabe()
HaengeAn()

if RH.Bei then
  RH.Bei("PLAYER_LOGIN", function()
    Registriere()
    BeobachteFreigabe()
    HaengeAn()
  end)
  RH.Bei("PLAYER_REGEN_ENABLED", SendeOffenes)
  RH.Bei("PLAYER_ENTERING_WORLD", SendeOffenes)
  RH.Bei("ZONE_CHANGED_NEW_AREA", SendeOffenes)
end
