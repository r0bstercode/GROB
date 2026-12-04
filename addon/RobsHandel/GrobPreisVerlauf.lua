-- RobsHandel, GROB-Preisverlauf (S3 Teil 2): liest den Abschnitt preisVerlauf aus Daten.lua (handel\grobexport\verlauf.py,
-- doku\Preisverlauf-Daten-2026-12-03.md) und gibt je Item die Tageswerte fuer den kleinen Preisgraphen (GB.BaueSparkline).
-- Name RH.GrobPreisVerlauf (RH.GrobVerlauf in Grob.lua ist der Stapel fuer "Zurueck").
--
-- Schnittstelle (andere Module pruefen RH.GrobPreisVerlauf und die Funktion vor jedem Gebrauch; GB.Verlauf tut das):
--   V.Da() -> bool            gibt es den Abschnitt (alte Daten.lua oder ohne Companion: false)
--   V.Item(item) -> d | nil   d = { werte = { Kupfer oder false ... } (die letzten 14 Tage, aeltester zuerst), lage = "g"|"n"|"t"|nil,
--                             zahl = Tage mit Wert, tipp = "14 Tage: von X bis Y, heute Z (guenstig)" }
--   V.Lies(e, n) -> t | nil   eine Zeichenkette des Abschnitts lesen (Felder wie in der Doku; kaputt: nil)
-- Gelesen wird beim ersten Gebrauch je Item und gemerkt, bis eine neue Daten.lua kommt (der Abschnitt ist dann eine andere Tabelle).
-- Hier wird nichts gezeichnet und nichts gebaut.

local _, RH = ...

local GB = RH.GB
local L = RH.L

local V = {}
RH.GrobPreisVerlauf = V

local Z = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
local STUFE = {}
for i = 1, string.len(Z) do
  STUFE[string.sub(Z, i, i)] = i - 1
end
local STUFEN = 61                  -- Wert = lo + k * (hi - lo) / 61
local TAGE = 14                    -- so viele Tage zeigt der kleine Graph (GB.SPARK_TAGE)
local LAGEN = { g = true, n = true, t = true }

local merk = { pv = false, items = {} }

local function Abschnitt()
  local pv = GB.Daten("preisVerlauf")
  if type(pv) ~= "table" or type(pv.items) ~= "table" then
    pv = nil
  end
  if pv ~= merk.pv then
    merk.pv = pv
    merk.items = {}
  end
  return pv
end

function V.Da()
  return Abschnitt() ~= nil
end

local function Reihe(s, lo, hi, n)
  local werte = {}
  if type(s) ~= "string" then
    s = ""
  end
  for i = 1, n do
    local k = STUFE[string.sub(s, i, i)]
    if k then
      werte[i] = lo + k * (hi - lo) / STUFEN
    else
      werte[i] = false             -- "." oder fehlt: Luecke
    end
  end
  return werte
end

function V.Lies(e, n)
  if type(e) ~= "string" then
    return nil
  end
  n = math.floor(tonumber(n) or TAGE)
  if n < 1 or n > 60 then
    return nil
  end
  local f, i = {}, 0
  for teil in string.gmatch(e .. ",", "([^,]*),") do
    i = i + 1
    f[i] = teil
  end
  if i < 6 then
    return nil
  end
  local lo, hi = tonumber(f[4], 36), tonumber(f[5], 36)
  if not lo or not hi or hi < lo then
    return nil
  end
  local lage = f[1]
  if not LAGEN[lage] then
    lage = nil
  end
  return { lage = lage, gegen = tonumber(f[2]), preis = tonumber(f[3], 36), lo = lo, hi = hi,
           normal = Reihe(f[6], lo, hi, n), mindest = Reihe(f[7], lo, hi, n) }
end

-- Der Text der Seite (bausteine.sparkline): von/bis = kleinster und groesster Wert, heute = Preis jetzt (sonst der letzte Wert),
-- die Lage nur bei guenstig/teuer. Betraege nach der Geldregel (GB.Geld rundet selbst; eine Uebersicht, kein Handelspreis).
-- Genauigkeit (doku\Preisverlauf-Daten-2026-12-03.md: "die Tageswerte sind auf 1/61 der Spanne gerundet, fuer Texte nicht verwenden"):
--   von/bis  kleinster/groesster gezeigter Normalpreis; liegt er auf Stufe 0 bzw. 61, ist er genau lo bzw. hi der Zeichenkette und
--            steht mit diesem genauen Betrag (Review 03.12.2026). lo/hi selbst sind die Spanne BEIDER Reihen: liegt der kleinste Wert
--            in der Mindestpreis-Reihe, haette "von" sonst einen Preis, den die gezeigte Linie nie erreicht (wie die Seite: nur Normalpreis).
--            Liegt ein Wert zwischen den Enden, ist die Stufe das Genaueste, was die Daten tragen (hoechstens 1/122 der Spanne daneben).
--   heute    marktSuche.items[id].p (billigstes Angebot, genau), sonst Feld 3 (auf 3 Stellen gerundet), sonst der letzte Tageswert.
local function Tipp(werte, lage, preis, lo, hi)
  local klein, gross, letzt, zahl = nil, nil, nil, 0
  for i = 1, #werte do
    local w = werte[i]
    if type(w) == "number" then
      klein = (klein and math.min(klein, w)) or w
      gross = (gross and math.max(gross, w)) or w
      letzt = w
      zahl = zahl + 1
    end
  end
  if zahl < 2 then
    return RH.LF("spark_leer", #werte), zahl
  end
  local halb = (hi - lo) / STUFEN / 2
  if math.abs(klein - lo) < halb or klein < lo then
    klein = lo
  end
  if math.abs(gross - hi) < halb or gross > hi then
    gross = hi
  end
  local heute = preis
  if not heute or heute <= 0 then
    heute = letzt
  end
  local text = RH.LF("spark_text", #werte, GB.Geld(klein), GB.Geld(gross), GB.Geld(heute))
  if lage == "g" then
    text = text .. L["spark_guenstig"]
  elseif lage == "t" then
    text = text .. L["spark_teuer"]
  end
  return text, zahl
end

-- Der genaueste Preis jetzt: das billigste Angebot aus marktSuche (genau), sonst Feld 3 des Verlaufs (3 gueltige Stellen).
local function PreisJetzt(item, feld3)
  local ms = GB.Daten("marktSuche")
  local e = type(ms) == "table" and type(ms.items) == "table" and ms.items[item]
  local p = type(e) == "table" and tonumber(e.p)
  if p and p > 0 then
    return p
  end
  return feld3
end

local function Bereite(pv, item)
  local t = V.Lies(pv.items[item], pv.n)
  if not t then
    return false
  end
  local werte = t.normal
  if #werte > TAGE then
    local kurz = {}
    for i = #werte - TAGE + 1, #werte do
      kurz[#kurz + 1] = werte[i]
    end
    werte = kurz
  end
  local tipp, zahl = Tipp(werte, t.lage, PreisJetzt(item, t.preis), t.lo, t.hi)
  return { werte = werte, lage = t.lage, zahl = zahl, tipp = tipp }
end

function V.Item(item)
  item = tonumber(item)
  if not item then
    return nil
  end
  local pv = Abschnitt()
  if not pv then
    return nil
  end
  local d = merk.items[item]
  if d == nil then
    d = Bereite(pv, item)
    merk.items[item] = d
  end
  return d or nil
end
