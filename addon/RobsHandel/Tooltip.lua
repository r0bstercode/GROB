-- RobsHandel, Tooltip: das Urteil des Handelsassistenten fuer ein Item, auf einen Blick (Plan 10.7 und 12, "Item-Urteil im Tooltip").
--
-- Kurzer Tooltip: eine Zeile "Empfehlung: Haendler" (AH, Lagern, Behalten ...), bei AH mit dem Preis je Stueck.
-- Darunter, nur wenn es zutrifft: "Zeitpunkt" (echtes Tageszeitmuster) und "Unter Einstand" (die Empfehlung deckt nicht,
-- was du bezahlt hast).
-- Langer Tooltip (Alt gedrueckt): dazu Einstand, der Grund mit Uhrzeit der Liste und die Zeile "ueblich / nicht unter".
-- Die Empfehlung kommt fertig aus Daten.lua (Felder u, z, w je Item); hier wird nichts gerechnet.
-- Nur Anzeige.

local _, RH = ...

local VERALTET = 24 * 3600

-- Geld im Tooltip: die Geldregel (Kern.lua RH.Geld, D-G3) mit Muenzbildern wie die Preise, die der Client selbst im Tooltip zeigt.
-- Genau (bis aufs Kupfer) nur, wonach Rob am AH einstellt: der Preis der Empfehlung, "nicht unter", der Einstand je Stueck und
-- "null ab" (Verkaufspreis ohne Gewinn und Verlust). Verlust/Gewinn ("Unter Einstand", "so +") und "ueblich" nach der Regel.
local function Geld(kupfer)
  return RH.Geld(kupfer, "regel", true)
end

local function GeldGenau(kupfer)
  return RH.Geld(kupfer, "genau", true)
end

-- Schluessel aus Daten.lua -> Text und Farbe. Die Reihenfolge, wenn mehreres zutrifft, legt das Tool fest.
-- "schmieden" steht fuer Herstellen in jedem Beruf (der Schluessel bleibt fuer aeltere Addons); den Beruf nennt das Feld b
-- (ab Addon 0.26.1, etwa "Herstellen (Alchemie)"). Fehlt b (aeltere Daten), heisst es neutral "Herstellen".
local URTEIL = {
  raid      = { "Behalten (Raid)", 0.78, 0.55, 1.00 },
  behalten  = { "Behalten", 0.78, 0.55, 1.00 },
  zutat     = { "Behalten (Zutat)", 0.40, 0.70, 1.00 },
  schmieden = { "Herstellen", 0.40, 0.70, 1.00 },
  verkaufen = { "AH", 0.36, 0.77, 0.42 },
  pruefen   = { "AH, erst Preis prüfen", 0.62, 0.80, 0.62 },
  lagern    = { "Lagern", 0.89, 0.70, 0.25 },
  sammeln   = { "Sammeln", 0.60, 0.64, 0.68 },
  haendler  = { "Händler", 1.00, 1.00, 1.00 },
}

-- Tageszeit: nur fuer Items, bei denen das Tool ein echtes Muster gefunden hat (Feld zeit: Fenster von je vier Stunden mit
-- der Abweichung vom Tagesmedian in Prozent). Gibt den Text fuer jetzt zurueck, oder nil, wenn die Uhrzeit nichts sagt.
local function Zeitpunkt(fenster)
  if type(fenster) ~= "table" then
    return nil
  end
  local stunde = tonumber(date("%H")) or 0
  local jetzt, bestes = nil, nil
  for i = 1, #fenster do
    local f = fenster[i]
    if type(f) == "table" and tonumber(f.von) and tonumber(f.pz) then
      if stunde >= f.von and stunde < f.von + 4 then
        jetzt = f
      end
      if f.pz > 0 and (not bestes or f.pz > bestes.pz) then
        bestes = f
      end
    end
  end
  if jetzt and jetzt.pz > 0 then
    return "Zeitpunkt: jetzt gut (etwa +" .. jetzt.pz .. " %)", 0.36, 0.77, 0.42
  end
  if bestes then
    return string.format("Zeitpunkt: besser %02d-%02d Uhr (etwa +%d %%)", bestes.von, bestes.von + 4, bestes.pz), 0.89, 0.70, 0.25
  end
  if jetzt then
    return "Zeitpunkt: gerade schwach (etwa " .. jetzt.pz .. " %)", 0.89, 0.70, 0.25
  end
  return nil
end

local VERKAUF = { verkaufen = true, pruefen = true, lagern = true, sammeln = true }

local function Zeile(tooltip, id)
  if not id or not RH.daten or not RH.daten.tooltip then
    return
  end
  local t = RH.daten.tooltip[id]
  if type(t) ~= "table" then
    return
  end
  local erzeugt = tonumber(RH.daten.erzeugt) or 0
  local lang = IsAltKeyDown and IsAltKeyDown()
  local u = t.u and URTEIL[t.u]
  if u then
    if erzeugt > 0 and time() - erzeugt > VERALTET then
      tooltip:AddLine("Empfehlung veraltet. Programm starten, dann /reload.", 0.60, 0.64, 0.68)
    else
      -- Kurz: nur die Empfehlung. Die Zahl steht dabei, ausser beim Haendler: Dessen Preis zeigt das Spiel selbst.
      local rechts = ""
      if tonumber(t.z) and (t.u ~= "haendler" or lang) then
        rechts = GeldGenau(tonumber(t.z))
      end
      local wort = u[1]
      if t.u == "schmieden" and type(t.b) == "string" and t.b ~= "" then
        wort = t.b
      end
      tooltip:AddDoubleLine("Empfehlung: " .. wort, rechts, u[2], u[3], u[4], 1, 1, 1)
      -- Wann verkaufen? Nur bei einer Empfehlung, die ans AH fuehrt, und nur, wenn die Tageszeit bei diesem Item etwas ausmacht.
      if VERKAUF[t.u] then
        local text, r, g, b = Zeitpunkt(t.zeit)
        if text then
          tooltip:AddLine(text, r, g, b)
        end
      end
      -- Einstand: Deckt die Empfehlung nicht, was du bezahlt hast, steht das im kurzen Tooltip. Alles Weitere mit Alt.
      if tonumber(t.v) and tonumber(t.v) < 0 then
        local text = "Unter Einstand: " .. Geld(tonumber(t.v))
        if tonumber(t.nb) and VERKAUF[t.u] then
          text = text .. " (null ab " .. GeldGenau(tonumber(t.nb)) .. ")"
        end
        tooltip:AddLine(text, 0.93, 0.42, 0.37)
      end
      if lang and tonumber(t.e) then
        local text = "Einstand " .. GeldGenau(tonumber(t.e)) .. " je Stueck"
        if tonumber(t.nb) then
          text = text .. ", roh null ab " .. GeldGenau(tonumber(t.nb))
        end
        if tonumber(t.v) and tonumber(t.v) >= 0 then
          text = text .. ", so +" .. Geld(tonumber(t.v))
        end
        tooltip:AddLine(text, 0.60, 0.64, 0.68, true)
      end
      if lang and type(t.w) == "string" and t.w ~= "" then
        tooltip:AddLine(t.w .. " (Stand " .. RH.Uhr(erzeugt) .. ")", 0.60, 0.64, 0.68, true)
      end
    end
  end
  -- Grund, ueblicher Preis und Untergrenze gehoeren in den langen Tooltip: nur mit Alt.
  if lang then
    local teile = {}
    if t.n then
      table.insert(teile, "ueblich " .. Geld(t.n))
    end
    if t.ab then
      table.insert(teile, "nicht unter " .. GeldGenau(t.ab))
    end
    if #teile > 0 then
      tooltip:AddLine("Handel: " .. table.concat(teile, " - ") .. " (Stand " .. RH.Uhr(erzeugt) .. ")", 0.48, 0.70, 1.0)
    end
  end
end

local function Alt(tooltip)
  if not tooltip.GetItem then
    return
  end
  local _, link = tooltip:GetItem()
  if link then
    Zeile(tooltip, tonumber(string.match(link, "item:(%d+)")))
  end
end

RH.Bei("PLAYER_LOGIN", function()
  if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType and Enum.TooltipDataType.Item then
    TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, function(tooltip, daten)
      if tooltip == GameTooltip and type(daten) == "table" then
        RH.Sicher("Tooltip", Zeile, tooltip, daten.id)
      end
    end)
  elseif GameTooltip and GameTooltip.HookScript then
    pcall(GameTooltip.HookScript, GameTooltip, "OnTooltipSetItem", function(tooltip)
      RH.Sicher("Tooltip", Alt, tooltip)
    end)
  end
end)
