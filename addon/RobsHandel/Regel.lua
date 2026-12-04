-- RobsHandel, Pruefregel: wendet die Grenzen des Tools auf ein frisches Orderbuch an (Plan 10.3).
-- Dieselbe Regel steht in Python in handel\auswertung\pruefregel.py. Beide laufen gegen dieselben Faelle (Testfaelle.lua).
-- Hier wird nur gerechnet.

local _, RH = ...

-- zeilen: Liste von { p = Stueckpreis in Kupfer, m = Menge, e = 0 fremd, 1 eigen, 2 unklar }
-- Unklare Zeilen zaehlen beim Kaufen nicht als verfuegbar und beim Einstellen als Konkurrenz.
local function FremdeSortiert(zeilen, unklarZaehlt)
  local fremde = {}
  for i = 1, #zeilen do
    local z = zeilen[i]
    local art = z and (z.e or 0)
    if z and (art == 0 or (art == 2 and unklarZaehlt)) and (z.p or 0) > 0 and (z.m or 0) > 0 then
      table.insert(fremde, z)
    end
  end
  table.sort(fremde, function(a, b)
    if a.p ~= b.p then
      return a.p < b.p
    end
    return a.m < b.m
  end)
  return fremde
end

-- Wie viel waere bis zur Kaufgrenze zu haben? Gibt ok, menge, summe, grund zurueck.
-- Das Addon kauft nichts; das Ergebnis geht als Pruefung ans Tool.
function RH.PruefeKauf(zeilen, kaufBis, maxMenge, kasse, normal, signal)
  local fremde = FremdeSortiert(zeilen)
  local menge, summe = 0, 0
  local naechster = nil
  for i = 1, #fremde do
    local z = fremde[i]
    if z.p > kaufBis then
      naechster = z.p
      break
    end
    local nimm = math.min(z.m, maxMenge - menge, math.floor((kasse - summe) / z.p))
    if nimm < 0 then
      nimm = 0
    end
    menge = menge + nimm
    summe = summe + nimm * z.p
    if nimm < z.m then
      naechster = z.p
      break
    end
  end
  if menge == 0 then
    if #fremde == 0 then
      return false, 0, 0, "kein fremdes Angebot"
    end
    if fremde[1].p > kaufBis then
      return false, 0, 0, "billigstes ueber der Kaufgrenze"
    end
    return false, 0, 0, "Kasse oder Menge reicht nicht"
  end
  if signal == "S3b" and naechster and naechster * 10 < normal * 9 then
    return false, menge, summe, "naechster Preis unter 90 % des Normalpreises"
  end
  return true, menge, summe, "bestaetigt"
end

-- Preis zum Einstellen: ein Kupfer unter dem billigsten fremden Angebot, hoechstens hoch, nie unter ab.
-- Steht kein fremdes Angebot im AH, gilt leer (sonst hoch). Gibt preis (oder nil) und grund zurueck.
function RH.PreisZumEinstellen(zeilen, ab, hoch, leer)
  local fremde = FremdeSortiert(zeilen, true)
  if #fremde == 0 then
    return leer or hoch, "kein fremdes Angebot"
  end
  local preis = math.min(fremde[1].p - 1, hoch)
  if preis < ab then
    return nil, "billigstes unter der Untergrenze: halten"
  end
  return preis, "ein Kupfer unter dem billigsten"
end

-- /rh test: laesst die gemeinsamen Faelle laufen und schreibt das Ergebnis in den Abgleich.
function RH.Selbstpruefung()
  local faelle = RH.testfaelle or {}
  local gut, schlecht = 0, {}
  for i = 1, #faelle do
    local f = faelle[i]
    local passt
    if f.art == "kauf" then
      local ok, menge, summe = RH.PruefeKauf(f.zeilen, f.kaufBis, f.maxMenge, f.kasse, f.normal, f.signal)
      passt = (ok == f.soll.ok) and (menge == f.soll.menge) and (summe == f.soll.summe)
    else
      local preis = RH.PreisZumEinstellen(f.zeilen, f.ab, f.hoch, f.leer)
      passt = (preis or 0) == (f.soll.preis or 0)
    end
    if passt then
      gut = gut + 1
    else
      table.insert(schlecht, f.name)
    end
  end
  RH.Eintrag("regeltest", { gut = gut, schlecht = schlecht, faelle = #faelle })
  print("GROB: Regeltest " .. gut .. " von " .. #faelle .. " in Ordnung.")
  return gut, schlecht
end
