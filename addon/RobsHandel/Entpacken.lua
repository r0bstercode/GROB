-- RobsHandel, Entpacken: liest gepackte Abschnitte von Daten.lua (Schema 3, Format RH1; GS3).
-- Dasselbe Format beschreibt und schreibt handel\addon_export.py (packe_abschnitt); die Python-Referenz heisst dort entpacke.
-- Beide laufen gegen dieselben Faelle: tests\daten\entpacken_faelle.lua mit tests\daten\pruefe_entpacken.lua.
-- Hier wird nur gelesen und zerlegt, nichts gezeichnet, keine Ereignisse.
--
--   RH1,<art>,<feld>,<feld>...|<satz>|<satz>...
--   art  "m=z" Tabelle mit Zahlschluesseln, "m=s" mit Textschluesseln (erste Zelle = Schluessel), "l" Liste
--   feld "name=z" Zahl, "name=s" Text, "name=b" Wahrheitswert (1/0), "name=[u=z:u=s...]" Liste flacher Untersaetze
--   Zellen mit "," getrennt; leer = nil; Text "~" = leerer Text, sonst %XX fuer % | , ; : ~;
--   Unterliste "~" = leere Liste, sonst Untersaetze mit ";" und deren Zellen mit ":".

local _, RH = ...

local KENNUNG = "RH1"

-- Zerlegt s an einem Trennzeichen (eines von | , ; :), leere Teile bleiben erhalten. Gibt Liste und Anzahl zurueck.
local MUSTER = { ["|"] = "([^|]*)|", [","] = "([^,]*),", [";"] = "([^;]*);", [":"] = "([^:]*):" }
local function Teile(s, trenner)
  local t, n = {}, 0
  for teil in string.gmatch(s .. trenner, MUSTER[trenner]) do
    n = n + 1
    t[n] = teil
  end
  return t, n
end

local function HexZeichen(h)
  return string.char(tonumber(h, 16))
end

local function Wert(zelle, typ)
  if zelle == nil or zelle == "" then
    return nil
  end
  if typ == "z" then
    return tonumber(zelle)
  elseif typ == "b" then
    return zelle == "1"
  end
  if zelle == "~" then
    return ""
  end
  if string.find(zelle, "%", 1, true) then
    return (string.gsub(zelle, "%%(%x%x)", HexZeichen))
  end
  return zelle
end

-- Kopfzeile -> art ("m=z" | "m=s" | "l"), felder { { name, typ } oder { name, unter = { { name, typ } } } } oder nil, Grund.
local function LiesKopf(kopf)
  local zellen, n = Teile(kopf, ",")
  if zellen[1] ~= KENNUNG then
    return nil, nil, "kein RH1-Abschnitt"
  end
  local art = zellen[2]
  if art ~= "m=z" and art ~= "m=s" and art ~= "l" then
    return nil, nil, "unbekannte Art " .. tostring(art)
  end
  local felder = {}
  for i = 3, n do
    local name, typ = string.match(zellen[i], "^([%w_]+)=(.*)$")
    if not name then
      return nil, nil, "Feld unlesbar: " .. tostring(zellen[i])
    end
    local innen = string.match(typ, "^%[(.*)%]$")
    if innen then
      local unter = {}
      for un, ut in string.gmatch(innen, "([%w_]+)=(%a)") do
        unter[#unter + 1] = { un, ut }
      end
      felder[#felder + 1] = { name, unter = unter }
    elseif typ == "z" or typ == "s" or typ == "b" then
      felder[#felder + 1] = { name, typ }
    else
      return nil, nil, "Typ unbekannt: " .. tostring(typ)
    end
  end
  return art, felder
end

local function Unterliste(zelle, unter)
  if zelle == "~" then
    return {}
  end
  local liste = {}
  local saetze, n = Teile(zelle, ";")
  for i = 1, n do
    local x = {}
    local zellen = Teile(saetze[i], ":")
    for j = 1, #unter do
      x[unter[j][1]] = Wert(zellen[j], unter[j][2])
    end
    liste[i] = x
  end
  return liste
end

-- Reine Funktion: RH1-Text -> Tabelle, oder nil und ein Grund. Aendert nichts ausserhalb.
function RH.Entpacke(text)
  if type(text) ~= "string" then
    return nil, "kein Text"
  end
  local zeilen, n = Teile(text, "|")
  local art, felder, grund = LiesKopf(zeilen[1])
  if not art then
    return nil, grund
  end
  local karte = art ~= "l"
  local schluesselTyp = karte and string.sub(art, 3, 3) or nil
  local aus = {}
  for i = 2, n do
    local zellen = Teile(zeilen[i], ",")
    local satz = {}
    local versatz = karte and 1 or 0
    for j = 1, #felder do
      local f = felder[j]
      local zelle = zellen[j + versatz]
      if f.unter then
        if zelle ~= nil and zelle ~= "" then
          satz[f[1]] = Unterliste(zelle, f.unter)
        end
      else
        satz[f[1]] = Wert(zelle, f[2])
      end
    end
    if karte then
      local k = Wert(zellen[1], schluesselTyp)
      if k ~= nil then
        aus[k] = satz
      end
    else
      aus[i - 1] = satz
    end
  end
  return aus
end

function RH.IstGepackt(wert)
  return type(wert) == "string" and string.sub(wert, 1, 4) == KENNUNG .. ","
end

-- Lesezugriff auf einen Abschnitt von RH.daten: gepackte Abschnitte werden beim ersten Gebrauch entpackt und gemerkt, solange
-- RH.daten dasselbe Paket ist. Ungepackte Abschnitte (Schema 2) kommen unveraendert zurueck. Ein kaputter Abschnitt wird eine
-- leere Tabelle (und ein Eintrag in den Fehlern), nie ein Lua-Fehler.
local gemerkt, gemerktVon = {}, nil

function RH.Abschnitt(name)
  local d = RH.daten
  if type(d) ~= "table" then
    return nil
  end
  if gemerktVon ~= d then
    gemerkt, gemerktVon = {}, d
  end
  local wert = d[name]
  if not RH.IstGepackt(wert) then
    return wert
  end
  if gemerkt[name] == nil then
    local ok, t, grund = pcall(RH.Entpacke, wert)
    if not ok or type(t) ~= "table" then
      if type(RH.Fehler) == "function" then
        RH.Fehler("entpacken", tostring(name) .. ": " .. tostring(ok and grund or t))
      end
      t = {}
    end
    gemerkt[name] = t
  end
  return gemerkt[name]
end
