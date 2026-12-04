-- RobsHandel, Leiste: ein Knopf fuer die Titan-Leiste (oder jede andere Anzeige fuer LibDataBroker) und ein kleines Menue.
--
-- Der Knopf zeigt, wie viel es einzustellen und zu pruefen gibt und wie alt die Liste des Tools ist. Draufzeigen nennt kurz
-- Vorrat, Einkauf und den naechsten Schritt (0.24.0); Datenstand, Runden und Zaehler stehen im Status (/rh status, Zahnrad).
-- Linksklick oeffnet den Einkauf (Reiter Kaufen), Rechtsklick das Menue mit den Befehlen als Knoepfen. Dasselbe Menue
-- oeffnet /rh menu, auch ohne Titan.
--
-- Hier wird nur angezeigt. Das Addon bringt keine Bibliothek mit (VT7a, Titan ist freiwillig):
--  - Gibt es LibDataBroker (Titan oder ein anderes Addon), meldet sich der Knopf dort an und steht z. B. in der Titan-Leiste.
--  - Minimap-Knopf: Gibt es LibDBIcon (bringen viele Addons mit), nimmt er dieses; sonst baut das Addon einen eigenen
--    Knopf an der Minimap (RobsHandelMinimapButton). Nie beide zugleich. Der Knopf ist ab Werk an und im Menue auszuschalten,
--    die Lage am Rand steht in RobsHandelDB.minimap (minimapPos in Grad, hide).

local NAME, RH = ...

local ALT_AB = 120 * 60            -- wie Fenster.lua: Eine aeltere Liste gilt nicht mehr fuer das Einstellen
local TAKT = 30                    -- Sekunden zwischen zwei Aktualisierungen des Textes
local GRUEN, GELB, ROT, GRAU, GOLD = "5cc46b", "e3b341", "ee6a5f", "9aa3ad", "c9a65a"   -- wie GB.* (GOLD: D-G1)
local ICON = "Interface\\Icons\\INV_Misc_Coin_02"
local KNOPFNAME = "RobsHandelMinimapButton"   -- globaler Name: MinimapButtonButton sammelt Kinder der Minimap mit "MinimapButton" im Namen ein
local RAND = 2                     -- eigener Knopf: seine Mitte liegt so viele Punkte ausserhalb des Minimap-Rands (er deckt den Rand halb)

local broker, minimap, menue, eigenerKnopf = nil, nil, nil, nil

local function Farbig(farbe, text)
  return "|cff" .. farbe .. tostring(text) .. "|r"
end

-- Hex als r, g, b fuer Tooltipzeilen
local function RGB(hex)
  return tonumber(string.sub(hex, 1, 2), 16) / 255, tonumber(string.sub(hex, 3, 4), 16) / 255, tonumber(string.sub(hex, 5, 6), 16) / 255
end

-- Was die Liste des Tools fuer diesen Charakter enthaelt.
local function Lage()
  local ich = RH.Name()
  local einstellen, andere, pruefen = {}, 0, {}
  local liste = RH.daten and RH.daten.empfehlungen or {}
  for i = 1, #liste do
    local e = liste[i]
    if type(e) == "table" then
      if e.aktion == "einstellen" then
        if e.charakter == nil or e.charakter == ich then
          table.insert(einstellen, e)
        else
          andere = andere + 1
        end
      elseif e.aktion == "pruefen" then
        table.insert(pruefen, e)
      end
    end
  end
  local erzeugt = tonumber(RH.daten and RH.daten.erzeugt) or 0
  local alter = nil
  if erzeugt > 0 then
    alter = math.max(0, time() - erzeugt)
  end
  return einstellen, andere, pruefen, alter
end

local function AlterText(alter)
  if not alter then
    return Farbig(ROT, "keine Daten")
  end
  local minuten = math.floor(alter / 60)
  local text
  if minuten < 60 then
    text = minuten .. " Min."
  else
    text = math.floor(minuten / 60) .. " Std. " .. (minuten - math.floor(minuten / 60) * 60) .. " Min."
  end
  if alter > ALT_AB then
    return Farbig(ROT, text)
  elseif alter > ALT_AB / 2 then
    return Farbig(GELB, text)
  end
  return Farbig(GRUEN, text)
end

local ART = { angeln = "Angeln", bergbau = "Bergbau", dungeon = "Dungeon" }

local function Minuten(sekunden)
  local m = math.floor((sekunden or 0) / 60)
  if m < 60 then
    return m .. " Min."
  end
  return math.floor(m / 60) .. " Std. " .. (m - math.floor(m / 60) * 60) .. " Min."
end

-- Die laufende oder zuletzt beendete Runde als Zahlen fuer Knopf und Tooltip. nil, wenn es keine gibt.
local function Runde()
  local r = RH.runde
  if type(r) ~= "table" or not RH.RundeDauer then
    return nil
  end
  local wert, ohne = RH.RundeWert(r)
  local dauer = RH.RundeDauer(r)
  local summe = wert + (r.kupfer or 0)
  local jeStunde = nil
  if dauer >= 300 then
    jeStunde = math.floor(summe * 3600 / dauer)
  end
  return { r = r, laeuft = RH.RundeLaeuft(r), dauer = dauer, wert = wert, ohne = ohne, summe = summe, jeStunde = jeStunde }
end

local function Knopftext()
  local einstellen, _, pruefen, alter = Lage()
  local teile = {}
  local lauf = Runde()
  if lauf and lauf.laeuft then
    local text = (ART[lauf.r.art] or "Runde") .. " " .. Minuten(lauf.dauer)
    if lauf.summe > 0 then
      text = text .. " ~" .. RH.Gold(lauf.summe)
    end
    table.insert(teile, Farbig(GOLD, text))
  end
  if #einstellen > 0 then
    table.insert(teile, Farbig(GRUEN, #einstellen) .. " einstellen")
  end
  if #pruefen > 0 then
    table.insert(teile, Farbig(GOLD, #pruefen) .. " pruefen")
  end
  if #teile == 0 then
    table.insert(teile, Farbig(GRAU, "nichts zu tun"))
  end
  table.insert(teile, AlterText(alter))
  return table.concat(teile, " | ")
end

-- ---------------------------------------------------------------------------
-- Letzte Runden, wie das Tool sie gerechnet hat (Daten.lua: runden, rundenSchnitt). Fehlen die Felder, erscheint nichts.
-- ---------------------------------------------------------------------------

local function ToolRunden()
  local liste = RH.daten and RH.daten.runden
  local aus = {}
  if type(liste) ~= "table" then
    return aus
  end
  for i = 1, #liste do
    if type(liste[i]) == "table" then
      table.insert(aus, liste[i])
    end
  end
  return aus
end

-- Die Runden ohne die ausgeblendeten Kurzrunden (S22, Journal.lua: RH.SichtbareRunden) und deren Zahl. Nur Anzeige.
local function SichtbareToolRunden()
  local alle = ToolRunden()
  if type(RH.SichtbareRunden) ~= "function" then
    return alle, 0
  end
  return RH.SichtbareRunden(alle)
end

-- Eine Runde als zwei Texte: links Taetigkeit und Zone, rechts Dauer, Gold (Schaetzwert der Beute plus Muenzen) und Gold je Stunde.
local function RundenZeile(x)
  local links = ART[x.art] or tostring(x.art)
  if type(x.zone) == "string" and x.zone ~= "" then
    links = links .. ", " .. x.zone
  end
  local rechts = Minuten(tonumber(x.dauer) or 0) .. ", " .. RH.Gold((tonumber(x.wert) or 0) + (tonumber(x.muenzen) or 0))
  if tonumber(x.jeStunde) then
    rechts = rechts .. " (" .. RH.Gold(tonumber(x.jeStunde)) .. "/Std.)"
  end
  return links, rechts
end

-- Der Schnitt je Taetigkeit ueber sieben Tage als ein Text, oder nil.
local function SchnittText()
  local s = RH.daten and RH.daten.rundenSchnitt
  if type(s) ~= "table" then
    return nil
  end
  local arten = { "angeln", "bergbau", "dungeon" }
  local teile = {}
  for i = 1, #arten do
    local d = s[arten[i]]
    if type(d) == "table" and tonumber(d.jeStunde) then
      table.insert(teile, ART[arten[i]] .. " " .. RH.Gold(tonumber(d.jeStunde)) .. " (" .. tostring(d.runden or 0) .. ")")
    end
  end
  if #teile == 0 then
    return nil
  end
  return table.concat(teile, ", ")
end

-- /rh runden und der Knopf im Menue: die letzten Runden in den Chat. Nur Anzeige.
function RH.DruckeRunden()
  local liste = ToolRunden()
  if #liste == 0 then
    print("GROB: Das Programm hat noch keine abgeschlossene Runde geliefert. Nach einer Runde: Programm laufen lassen, dann /reload.")
    return
  end
  print("GROB: letzte Runden, vom Programm gerechnet (Schaetzwert der Beute plus Muenzen)")
  local weg
  liste, weg = SichtbareToolRunden()
  for i = 1, math.min(#liste, 5) do
    local links, rechts = RundenZeile(liste[i])
    local wann = "-"
    if tonumber(liste[i].beginn) then
      wann = date("%d.%m. %H:%M", tonumber(liste[i].beginn))
    end
    print("  " .. wann .. "  " .. links .. ": " .. rechts)
  end
  if weg > 0 then
    print("  " .. weg .. " Kurzrunden ausgeblendet (unter 60 s, bis 2 g); alle anzeigen: GROB > Aktivitaeten, Klick auf die Titelzeile der Runden")
  end
  local schnitt = SchnittText()
  if schnitt then
    print("  Geschaetzt je Stunde, 7 Tage (Zahl der Runden): " .. schnitt)
  end
end

-- ---------------------------------------------------------------------------
-- Datenstand im Spiel (VT7f, Plan Abschnitt 10: "Datenstand je Funktion statt pauschalem Hinweis"). Drei Zustaende wie auf der
-- Seite Datenstand: voll, eingeschraenkt, noch nicht. Quelle: Daten.lua (RH.daten.datenstand = { satz, tipp, bereiche =
-- { {n, z, g} } }) und der Kern (RH.datenLage "ok" | "zu_alt" | "zu_neu" | "fehlt", RH.datenLageText). Fehlt etwas (altes Paket,
-- alter Kern), erscheint dazu nichts und es gibt keinen Fehler. Dazu, ohne Tool: was das Addon fuer diesen Charakter schon
-- selbst gelesen hat (RH.BestandGesehen in Bestand.lua, RH.BerufeGesehen in Berufe.lua). Nur Anzeige.
-- ---------------------------------------------------------------------------

local DS_TEXT = { voll = "voll", eingeschraenkt = "eingeschränkt", noch_nicht = "noch nicht" }
local DS_FARBE = { voll = GRUEN, eingeschraenkt = GELB, noch_nicht = GRAU }
local DS_HOECHSTENS = 10           -- Bereiche; mehr schickt das Tool nicht
local LAGE_TEXT = {                -- nur, wenn der Kern keinen Text mitgibt
  zu_alt = "Die Daten des Programms sind älter als zwei Stunden. Programm laufen lassen, dann /reload.",
  zu_neu = "Die Daten des Programms sind für eine neuere Fassung von GROB. Addon aktualisieren.",
  fehlt = "Keine Daten vom Programm. Programm starten, dann /reload.",
}

-- Text zur Lage des Pakets, oder nil, wenn sie "ok" ist oder der Kern sie nicht kennt. "zu_alt" haengt an der Uhr: Gibt es
-- RH.PruefeDatenLage (Kern), wird die Lage vorher neu bestimmt (rechnet nur, liest nichts nach).
local function DatenLageText()
  if RH.PruefeDatenLage then
    pcall(RH.PruefeDatenLage)
  end
  local lage = RH.datenLage
  if type(lage) ~= "string" or lage == "" or lage == "ok" then
    return nil
  end
  if type(RH.datenLageText) == "string" and RH.datenLageText ~= "" then
    return RH.datenLageText
  end
  return LAGE_TEXT[lage] or ("Daten des Programms: " .. lage)
end

-- Der Datenstand aus Daten.lua: die Tabelle und die Liste der Bereiche mit bekanntem Zustand. nil, wenn das Paket keinen hat.
local function Datenstand()
  local d = RH.daten and RH.daten.datenstand
  if type(d) ~= "table" then
    return nil, nil
  end
  local bereiche = {}
  if type(d.bereiche) == "table" then
    for i = 1, math.min(#d.bereiche, DS_HOECHSTENS) do
      local b = d.bereiche[i]
      if type(b) == "table" and type(b.n) == "string" and DS_TEXT[b.z] then
        table.insert(bereiche, b)
      end
    end
  end
  return d, bereiche
end

local function Text(v)
  if type(v) == "string" and v ~= "" then
    return v
  end
  return nil
end

-- Der Block "Datenstand" fuer den Status: der Satz, der eine Tipp und nur die Bereiche, die nicht voll sind, je mit Grund.
-- Ist alles voll, ist es eine Zeile. Ohne Datenstand im Paket: keine Zeile.
local function DatenstandZeilen()
  local z = {}
  local d, bereiche = Datenstand()
  if not d then
    return z
  end
  local nichtVoll = {}
  for i = 1, #bereiche do
    if bereiche[i].z ~= "voll" then
      table.insert(nichtVoll, bereiche[i])
    end
  end
  local satz = Text(d.satz)
  if #nichtVoll == 0 then
    table.insert(z, Farbig(GOLD, "Datenstand: ") .. Farbig(GRUEN, DS_TEXT.voll) .. (satz and (" - " .. satz) or ""))
    return z
  end
  table.insert(z, Farbig(GOLD, "Datenstand: ") .. (satz or ((#nichtVoll == 1 and "1 Bereich" or (#nichtVoll .. " Bereiche")) .. " nicht voll")))
  local tipp = Text(d.tipp)
  if tipp then
    table.insert(z, "  Tipp: " .. tipp)
  end
  for i = 1, #nichtVoll do
    local b = nichtVoll[i]
    local t = "  " .. b.n .. ": " .. Farbig(DS_FARBE[b.z], DS_TEXT[b.z])
    if Text(b.g) then
      t = t .. Farbig(GRAU, " - " .. b.g)
    end
    table.insert(z, t)
  end
  return z
end

-- Hoechstens eine Zeile fuer den Tooltip der Leiste und des Minimap-Knopfs: die Lage des Pakets, wenn sie nicht ok ist, sonst
-- wie viele Bereiche nicht voll sind. Gibt Text und Farbe (r, g, b) zurueck, oder nil, wenn alles voll ist oder nichts bekannt.
local function DatenstandKurz()
  local lage = DatenLageText()
  if lage then
    return lage, 0.93, 0.42, 0.37, true
  end
  local d, bereiche = Datenstand()
  if not d then
    return nil
  end
  local ein, noch = 0, 0
  for i = 1, #bereiche do
    if bereiche[i].z == "eingeschraenkt" then
      ein = ein + 1
    elseif bereiche[i].z == "noch_nicht" then
      noch = noch + 1
    end
  end
  if ein + noch == 0 then
    return nil
  end
  local teile = {}
  if ein > 0 then
    table.insert(teile, ein .. (ein == 1 and " Bereich " or " Bereiche ") .. DS_TEXT.eingeschraenkt)
  end
  if noch > 0 then
    table.insert(teile, noch .. (noch == 1 and " Bereich " or " Bereiche ") .. DS_TEXT.noch_nicht)
  end
  return "Datenstand: " .. table.concat(teile, ", ") .. " - /rh status", 0.89, 0.70, 0.25
end

-- Wann zuletzt gelesen: heute als Uhrzeit, sonst als Datum.
local function Wann(t)
  if date("%d.%m.%Y", t) == date("%d.%m.%Y") then
    return date("%H:%M", t)
  end
  return date("%d.%m.", t)
end

local ERFASSUNG = {                -- Teil, Wort, was Rob tun muss, damit der Teil gelesen wird
  { "taschen", "Taschen", "einmal /reload" },
  { "bank", "Bank", "Bank einmal öffnen" },
  { "post", "Post", "Briefkasten einmal öffnen" },
  { "auktionen", "Auktionen", "Auktionshaus einmal öffnen" },
}

-- Was das Addon fuer den eingeloggten Charakter schon selbst gelesen hat (ohne Tool): je Teil eine kurze Zeile, dazu die
-- Berufsfenster. Fehlen die Lesefunktionen (Datei nicht geladen), steht hier nichts.
local function ErfassungZeilen()
  local z = {}
  if not (RH.BestandGesehen or RH.BerufeGesehen) then
    return z
  end
  table.insert(z, Farbig(GOLD, "Im Spiel gelesen (" .. tostring(RH.Name()) .. "):"))
  if RH.BestandGesehen then
    local gesehen = RH.BestandGesehen() or {}
    for i = 1, #ERFASSUNG do
      local teil, wort, tun = ERFASSUNG[i][1], ERFASSUNG[i][2], ERFASSUNG[i][3]
      if tonumber(gesehen[teil]) then
        table.insert(z, "  " .. wort .. ": " .. Farbig(GRUEN, "gelesen " .. Wann(tonumber(gesehen[teil]))))
      else
        table.insert(z, "  " .. wort .. ": " .. Farbig(GRAU, "noch offen - " .. tun))
      end
    end
  end
  if RH.BerufeGesehen then
    local berufe, bekannt = RH.BerufeGesehen()
    if type(berufe) ~= "table" or #berufe == 0 then
      if bekannt then
        table.insert(z, "  Berufsfenster: " .. Farbig(GRAU, "kein Herstellberuf"))
      else
        table.insert(z, "  Berufsfenster: " .. Farbig(GRAU, "noch offen - jedes Berufsfenster einmal öffnen"))
      end
    else
      local teile, offen, teilweise = {}, 0, 0
      for i = 1, #berufe do
        local b = berufe[i]
        if type(b) == "table" and type(b.name) == "string" then
          if not tonumber(b.zeit) then
            offen = offen + 1
            table.insert(teile, b.name .. " " .. Farbig(GRAU, "offen"))
          elseif b.voll then
            table.insert(teile, b.name .. " " .. Farbig(GRUEN, Wann(tonumber(b.zeit))))
          else
            teilweise = teilweise + 1
            table.insert(teile, b.name .. " " .. Farbig(GELB, "unvollständig"))
          end
        end
      end
      local t = "  Berufsfenster: " .. table.concat(teile, ", ")
      if offen > 0 then
        t = t .. Farbig(GRAU, " - offene einmal öffnen")
      elseif teilweise > 0 then
        t = t .. Farbig(GRAU, " - ohne Filter und aufgeklappt neu öffnen")
      end
      table.insert(z, t)
    end
  end
  return z
end

-- ---------------------------------------------------------------------------
-- Status (0.24.0, Gesamtreview B11): alles, was nicht in den kurzen Tooltip gehoert. /rh status druckt es in den Chat, das
-- Zahnrad im Fenster zeigt es unter den Einstellungen. Nur Anzeige.
-- ---------------------------------------------------------------------------

function RH.StatusZeilen()
  local z = {}
  local _, _, _, alter = Lage()
  local erzeugt = tonumber(RH.daten and RH.daten.erzeugt) or 0
  table.insert(z, Farbig(GOLD, "GROB " .. tostring(RH.version)))
  -- Passt das Paket des Tools nicht zu diesem Addon (Kern: RH.datenLage), steht das deutlich oben.
  local lage = DatenLageText()
  if lage then
    table.insert(z, Farbig(ROT, lage))
  end
  if erzeugt > 0 then
    table.insert(z, "Letzter Export des Programms: " .. date("%d.%m. %H:%M", erzeugt) .. " Uhr, Alter " .. AlterText(alter))
  else
    table.insert(z, "Letzter Export des Programms: " .. Farbig(ROT, "keiner") .. " - Programm starten, dann /reload.")
  end
  if alter and alter > ALT_AB and not lage then  -- steht die Lage oben, nicht noch einmal
    table.insert(z, Farbig(ROT, "Die Liste ist aelter als zwei Stunden. Programm laufen lassen, dann /reload."))
  end
  if RH.exportPasst == false then
    table.insert(z, "Generation: " .. Farbig(ROT, "passt nicht") .. " - Daten.lua gehoert zu einer anderen Datenablage, Listen bleiben aus.")
  elseif RH.exportPasst == true then
    table.insert(z, "Generation: " .. Farbig(GRUEN, "passt"))
  else
    table.insert(z, "Generation: " .. Farbig(GRAU, "unbekannt"))
  end
  local wartet = 0
  if RH.ListenSicht then
    wartet = RH.ListenSicht().wartet or 0
  end
  table.insert(z, "Wartende Aenderungen: " .. (wartet > 0 and Farbig(GELB, wartet) or "0"))
  table.insert(z, "Änderungen abgleichen: /reload")
  -- Datenstand des Tools und die eigene Erfassung im Spiel. Ein Fehler darin laesst den Rest des Status stehen.
  for _, teil in ipairs({ DatenstandZeilen, ErfassungZeilen }) do
    local ok, zeilen = pcall(teil)
    if ok and type(zeilen) == "table" then
      for i = 1, #zeilen do
        table.insert(z, zeilen[i])
      end
    elseif not ok then
      RH.Fehler("Status Datenstand", zeilen)
    end
  end
  local lauf = Runde()
  if lauf then
    local r = lauf.r
    local kopf = (lauf.laeuft and "Laufende Runde: " or "Letzte Runde: ") .. (ART[r.art] or tostring(r.art))
    if r.art == "dungeon" and r.name then
      kopf = kopf .. ", " .. tostring(r.name)
    elseif RH.RundeZone then
      local zone, zweite, anteil = RH.RundeZone(r)          -- Ort der Taetigkeit, wie das Tool ihn rechnet (Journal.lua)
      if zone then
        kopf = kopf .. ", " .. tostring(zone)
        if zweite then
          kopf = kopf .. " (" .. tostring(anteil) .. " % in " .. tostring(zweite) .. ")"
        end
      end
    end
    if lauf.laeuft and r.draussen then
      kopf = kopf .. " (draussen)"
    end
    local was = {}
    if (r.wurf or 0) > 0 then
      table.insert(was, r.wurf .. " Auswuerfe")
    end
    if (r.abbau or 0) > 0 then
      table.insert(was, (r.vorkommen or r.abbau) .. " Vorkommen")
    end
    table.insert(was, (r.stueck or 0) .. " Stueck Beute")
    if (r.kupfer or 0) > 0 then
      table.insert(was, RH.Gold(r.kupfer) .. " Muenzen")
    end
    table.insert(z, kopf .. ", " .. RH.Uhr(r.beginn) .. " Uhr, " .. Minuten(lauf.dauer) .. ": " .. table.concat(was, ", "))
    if lauf.wert > 0 or lauf.ohne > 0 then
      local t = "Schaetzwert der Beute " .. RH.Gold(lauf.wert)
      if lauf.ohne > 0 then
        t = t .. " (" .. lauf.ohne .. " Stueck ohne Preis)"
      end
      if lauf.jeStunde and lauf.summe > 0 then
        t = t .. ", je Stunde ~" .. RH.Gold(lauf.jeStunde)
      end
      table.insert(z, t)
    end
    table.insert(z, Farbig(GRAU, "Geschaetzt zum Normalpreis, vor Provision, ohne Abzug von Pausen. Genau rechnet das Programm nach dem naechsten /reload."))
  end
  local fertige, kurzWeg = SichtbareToolRunden()
  for i = 1, math.min(#fertige, 3) do
    local links, rechts = RundenZeile(fertige[i])
    table.insert(z, "Runde: " .. links .. ": " .. rechts)
  end
  if kurzWeg > 0 then
    table.insert(z, Farbig(GRAU, kurzWeg .. " Kurzrunden ausgeblendet"))
  end
  local schnitt = SchnittText()
  if schnitt then
    table.insert(z, "Je Stunde, 7 Tage: " .. schnitt)
  end
  local zz = RH.zaehler
  if zz then
    local teile = {}
    if zz.wurf > 0 then
      table.insert(teile, zz.wurf .. " Auswuerfe")
    end
    if zz.abbau > 0 then
      table.insert(teile, (zz.vorkommen or zz.abbau) .. " Vorkommen")
    end
    if zz.stueck > 0 then
      table.insert(teile, zz.stueck .. " Stueck Beute")
    end
    if zz.kupfer > 0 then
      table.insert(teile, RH.Gold(zz.kupfer) .. " Muenzen")
    end
    if #teile == 0 then
      table.insert(teile, "noch nichts")
    end
    table.insert(z, "Seit " .. RH.Uhr(zz.seit) .. " aufgezeichnet: " .. table.concat(teile, ", "))
  end
  return z
end

function RH.StatusText()
  return table.concat(RH.StatusZeilen(), "\n")
end

-- /rh status: dieselben Zeilen in den Chat.
function RH.DruckeStatus()
  local z = RH.StatusZeilen()
  for i = 1, #z do
    print((i == 1 and "" or "  ") .. z[i])
  end
end

-- Kurzer Tooltip (B11): was ansteht und der naechste Schritt. Statistik und Hinweise stehen im Status (/rh status, Zahnrad).
local function Tooltip(tt)
  if not tt or not tt.AddLine then
    return
  end
  local einstellen, andere, pruefen, alter = Lage()
  tt:AddLine("GROB " .. tostring(RH.version))
  local okLage, lage = false, nil
  if RH.ListenLage then
    okLage, lage = pcall(RH.ListenLage)
  end
  if not okLage or type(lage) ~= "table" then
    lage = nil
  end
  if lage then
    if lage.vorratName then
      if lage.fehlen > 0 then
        tt:AddLine(tostring(lage.vorratName) .. " · " .. lage.fehlen .. " Posten fehlen", RGB(GOLD))
      else
        tt:AddLine(tostring(lage.vorratName) .. " · alles da", 0.36, 0.77, 0.42)
      end
    elseif not lage.profil then
      tt:AddLine("Keine Versorgung: GROB > Listen > Profile", 0.6, 0.64, 0.68, true)
    end
    if lage.kaufenOffen > 0 then
      local t = "Kaufen: " .. lage.kaufenOffen .. " offen, " .. lage.kaufbereit .. " kaufbereit"
      if lage.zurueck > 0 then
        t = t .. ", " .. lage.zurueck .. " zurückgestellt"
      end
      tt:AddLine(t, 1, 1, 1)
    end
  end
  local naechster = nil
  if #einstellen > 0 then
    naechster = "Einstellen: " .. tostring(einstellen[1].name) .. " x" .. tostring(einstellen[1].menge or 1)
  elseif #pruefen > 0 then
    naechster = "Pruefen: " .. tostring(pruefen[1].name) .. " x" .. tostring(pruefen[1].menge or 1)
  end
  if naechster then
    local mehr = #einstellen + #pruefen - 1
    if mehr > 0 then
      naechster = naechster .. " (und " .. mehr .. " weitere)"
    end
    tt:AddLine("Naechster Schritt: " .. naechster, 0.36, 0.77, 0.42)
  elseif andere > 0 then
    tt:AddLine(andere .. " Posten warten auf anderen Charakteren.", 0.6, 0.64, 0.68)
  end
  if RH.daten and type(RH.daten.einkauf) == "table" and #RH.daten.einkauf > 0 then
    tt:AddLine("Einkauf fuer den Vorrat: " .. #RH.daten.einkauf .. " Posten, in GROB > Am AH", RGB(GOLD))
  end
  -- Datenstand (VT7f): hoechstens eine Zeile, nur wenn etwas eingeschraenkt ist oder das Paket nicht passt.
  local okDs, dsText, dsR, dsG, dsB, dsLage = pcall(DatenstandKurz)
  if okDs and dsText then
    tt:AddLine(dsText, dsR, dsG, dsB, true)
  end
  if (not alter or alter > ALT_AB) and not (okDs and dsLage) then   -- die Lage des Pakets sagt es schon
    tt:AddLine("Daten veraltet - /rh status", 0.93, 0.42, 0.37)
  end
  tt:AddLine("Linksklick öffnet den Einkauf · Rechtsklick: Menü", 0.6, 0.64, 0.68)
end

-- Klick auf einen der Knoepfe (Leiste, LibDBIcon oder eigener Minimap-Knopf): links der Einkauf, rechts das Menue.
local function Klick(rahmen, taste)
  if taste == "RightButton" then
    RH.Sicher("Menue", RH.ZeigeMenue, rahmen)
  else
    -- Linksklick oeffnet den Einkauf: GROB, Am AH › Kaufen (B11; seit Paket 5 die eine Kaufliste).
    RH.Sicher("GROB", RH.ZeigeFenster, "am_ah", "kaufen")
  end
end

-- ---------------------------------------------------------------------------
-- Eigener Minimap-Knopf ohne Bibliothek (VT7a): nur, wenn kein anderes Addon einen Knopf-Dienst mitbringt.
-- ---------------------------------------------------------------------------

-- RobsHandelDB.minimap; legt den Teil an, wenn er fehlt. nil, solange die Datenablage nicht da ist.
local function MinimapAblage()
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  if type(db.minimap) ~= "table" then
    db.minimap = {}
  end
  return db.minimap
end

-- Aufbau (eigener Entwurf, 04.12.2026): drei runde Scheiben uebereinander, je eine Textur mit Kreismaske. Unten eine goldene
-- (der Ring), darauf eine dunkle, obenauf das Symbol der Leiste (ICON). Beim Draufzeigen hellt eine weisse Scheibe auf. Gibt es
-- SetMask nicht, bleiben es Quadrate in derselben Schichtung.
-- Lage: ein Winkel in Grad, 0 = rechts, gegen den Uhrzeiger (90 = oben). Die Mitte des Knopfs liegt auf einem Kreis um die
-- Mitte der Minimap mit Radius halbe Minimap-Breite + RAND. Eckige Minimaps behandelt der Knopf nicht eigens (er steht dann
-- auf demselben Kreis, an den Ecken etwas innerhalb des Rands).
-- Ziehen: kein eigenes OnUpdate. Waehrend die linke Taste gezogen wird, setzt ein Schritt ueber RH.Spaeter den Knopf alle
-- ZIEH_SCHRITT Sekunden neu; er endet mit OnDragStop, wenn die Taste nicht mehr gedrueckt ist, oder spaetestens nach ZIEH_HOECHSTENS.
local KNOPF_GROESSE = 30           -- Punkte, ganzer Knopf mit Ring
local KNOPF_RING = 2               -- Breite des goldenen Rings
local KNOPF_SYMBOL = 22            -- Punkte, das Symbol in der Mitte
local KNOPF_VORGABE = 225          -- Grad: unten links, frei von Uhr, Post- und Kalendersymbol am oberen Rand
local KNOPF_MASKE = "Interface\\CharacterFrame\\TempPortraitAlphaMask"   -- runde Maske der Blizzard-Oberflaeche (Portraits)
local ZIEH_SCHRITT = 0.02          -- Sekunden zwischen zwei Schritten beim Ziehen
local ZIEH_HOECHSTENS = 30         -- Sekunden; danach endet ein Ziehen auch ohne OnDragStop

local ziehen = nil                 -- { bis = GetTime() + ZIEH_HOECHSTENS } waehrend eines Ziehens, sonst nil

-- Der gespeicherte Winkel in Grad (0 bis unter 360), sonst die Vorgabe.
local function KnopfWinkel()
  local m = MinimapAblage()
  local w = m and tonumber(m.minimapPos)
  if not w or w ~= w then          -- w ~= w: keine Zahl (NaN)
    return KNOPF_VORGABE
  end
  return w % 360
end

local function SetzeEigenenKnopf(knopf)
  if not knopf or not Minimap or not Minimap.GetWidth then
    return
  end
  local r = (Minimap:GetWidth() or 140) / 2 + RAND
  local bogen = math.rad(KnopfWinkel())
  knopf:ClearAllPoints()
  knopf:SetPoint("CENTER", Minimap, "CENTER", math.cos(bogen) * r, math.sin(bogen) * r)
end

-- Winkel vom Mittelpunkt der Minimap zum Mauszeiger, in Grad. GetCursorPosition liefert Bildschirmpunkte ohne UI-Skalierung;
-- geteilt durch die effektive Skalierung der Minimap sind es dieselben Einheiten wie Minimap:GetCenter(). nil, wenn etwas fehlt.
local function WinkelZurMaus()
  if not (Minimap and Minimap.GetCenter and GetCursorPosition) then
    return nil
  end
  local mx, my = Minimap:GetCenter()
  local x, y = GetCursorPosition()
  if not (mx and my and x and y) then
    return nil
  end
  local s = Minimap:GetEffectiveScale() or 1
  if s <= 0 then
    s = 1
  end
  local dx, dy = x / s - mx, y / s - my
  if dx == 0 and dy == 0 then
    return nil                     -- genau in der Mitte gibt es keine Richtung
  end
  return math.deg(math.atan2(dy, dx)) % 360
end

-- Den Knopf an die Maus setzen und den Winkel (auf ein Zehntel Grad) speichern.
local function FolgeMaus(knopf)
  local w = WinkelZurMaus()
  local m = MinimapAblage()
  if not w or not m then
    return
  end
  m.minimapPos = math.floor(w * 10 + 0.5) / 10 % 360
  SetzeEigenenKnopf(knopf)
end

local function ZiehenEnde(knopf)
  if not ziehen then
    return
  end
  ziehen = nil
  FolgeMaus(knopf)
end

local function ZiehSchritt(knopf)
  if not ziehen then
    return
  end
  local losgelassen = IsMouseButtonDown and not IsMouseButtonDown("LeftButton")
  if GetTime() > ziehen.bis or losgelassen then
    ZiehenEnde(knopf)
    return
  end
  FolgeMaus(knopf)
  RH.Spaeter(ZIEH_SCHRITT, function()
    RH.Sicher("Minimap-Knopf ziehen", ZiehSchritt, knopf)
  end)
end

local function ZiehenBeginn(knopf)
  if ziehen or (InCombatLockdown and InCombatLockdown()) then   -- Kampfregel: im Kampf bleibt der Knopf, wo er ist
    return
  end
  if GameTooltip and GameTooltip.Hide then
    GameTooltip:Hide()
  end
  ziehen = { bis = GetTime() + ZIEH_HOECHSTENS }
  ZiehSchritt(knopf)
end

-- Eine runde Scheibe auf dem Knopf: Groesse, Schicht und Farbe (r, g, b, a) oder eine Datei.
local function Scheibe(knopf, groesse, schicht, unterstufe, r, g, b, a)
  local t = knopf:CreateTexture(nil, schicht, nil, unterstufe)
  t:SetSize(groesse, groesse)
  t:SetPoint("CENTER", knopf, "CENTER", 0, 0)
  if type(r) == "string" then
    t:SetTexture(r)
  elseif t.SetColorTexture then
    t:SetColorTexture(r, g, b, a)
  else
    t:SetTexture(r, g, b, a)
  end
  if t.SetMask then
    pcall(t.SetMask, t, KNOPF_MASKE)
  end
  return t
end

local function BaueEigenenKnopf()
  if eigenerKnopf then
    return eigenerKnopf
  end
  if not Minimap or not CreateFrame then
    return nil
  end
  local k = CreateFrame("Button", KNOPFNAME, Minimap)
  k:SetSize(KNOPF_GROESSE, KNOPF_GROESSE)
  k:SetFrameStrata("MEDIUM")
  if Minimap.GetFrameLevel and k.SetFrameLevel then
    k:SetFrameLevel((Minimap:GetFrameLevel() or 0) + 5)
  end
  local gr, gg, gb = RGB(GOLD)
  Scheibe(k, KNOPF_GROESSE, "BACKGROUND", 0, gr, gg, gb, 1)                       -- Ring
  Scheibe(k, KNOPF_GROESSE - 2 * KNOPF_RING, "BACKGROUND", 1, 0.06, 0.07, 0.09, 1)   -- Grund
  local symbol = Scheibe(k, KNOPF_SYMBOL, "ARTWORK", 0, ICON)
  symbol:SetTexCoord(0.07, 0.93, 0.07, 0.93)                                       -- den Rahmen des Symbols abschneiden
  local hell = Scheibe(k, KNOPF_GROESSE - 2 * KNOPF_RING, "HIGHLIGHT", 0, 1, 1, 1, 0.25)
  hell:SetBlendMode("ADD")
  k.symbol = symbol
  k:EnableMouse(true)
  k:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  k:RegisterForDrag("LeftButton")
  k:SetScript("OnClick", function(rahmen, taste)
    Klick(rahmen, taste)
  end)
  k:SetScript("OnEnter", function(rahmen)
    if ziehen or not GameTooltip then
      return
    end
    GameTooltip:SetOwner(rahmen, "ANCHOR_LEFT")
    RH.Sicher("Tooltip des Minimap-Knopfs", Tooltip, GameTooltip)
    GameTooltip:Show()
  end)
  k:SetScript("OnLeave", function()
    if GameTooltip then
      GameTooltip:Hide()
    end
  end)
  k:SetScript("OnDragStart", function(rahmen)
    RH.Sicher("Minimap-Knopf ziehen", ZiehenBeginn, rahmen)
  end)
  k:SetScript("OnDragStop", function(rahmen)
    RH.Sicher("Minimap-Knopf ziehen", ZiehenEnde, rahmen)
  end)
  eigenerKnopf = k
  return k
end

-- ---------------------------------------------------------------------------
-- Menue: die Befehle als Knoepfe. Ein eigener kleiner Rahmen, damit nichts von einer bestimmten Menue-Fassung des Clients abhaengt.
-- ---------------------------------------------------------------------------

local function Befehl(text)
  local f = SlashCmdList and SlashCmdList["ROBSHANDEL"]
  if f then
    f(text)
  end
end

local function MinimapSchalten()
  local m = MinimapAblage()
  if not m or not (minimap or eigenerKnopf) then
    return
  end
  m.hide = not m.hide
  if minimap then
    if m.hide then
      minimap:Hide(NAME)
    else
      minimap:Show(NAME)
    end
  elseif m.hide then
    eigenerKnopf:Hide()
  else
    eigenerKnopf:Show()
    SetzeEigenenKnopf(eigenerKnopf)
  end
end

local function BaueMenue()
  local eintraege = {
    { "GROB öffnen (/rh, /grob)", function() if RH.GrobUmschalten then RH.GrobUmschalten() end end },
    { "Regeltest (/rh test)", function() Befehl("test") end },
    { "Fehler zeigen (/rh fehler)", function() Befehl("fehler") end },
    { "Erkundung (/rh erkundung)", function() Befehl("erkundung") end },
    { "Letzte Runden (/rh runden)", function() Befehl("runden") end },
    { "Status (/rh status)", function() Befehl("status") end },
    { "Daten abgleichen (/reload)", function() RH.Abgleichen() end },
  }
  if minimap or eigenerKnopf then
    table.insert(eintraege, { "Minimap-Knopf an/aus", MinimapSchalten })
  end
  local f = CreateFrame("Frame", "RobsHandelMenue", UIParent)
  f:SetSize(232, 44 + #eintraege * 24)
  f:SetFrameStrata("DIALOG")
  f:SetClampedToScreen(true)
  f:EnableMouse(true)
  local grund = f:CreateTexture(nil, "BACKGROUND")
  grund:SetAllPoints(f)
  if grund.SetColorTexture then
    grund:SetColorTexture(0.06, 0.07, 0.09, 0.95)
  else
    grund:SetTexture(0.06, 0.07, 0.09, 0.95)
  end
  local titel = f:CreateFontString(nil, "OVERLAY", "GameFontNormal")
  titel:SetPoint("TOPLEFT", f, "TOPLEFT", 10, -8)
  titel:SetText("GROB " .. tostring(RH.version))
  local zu = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  zu:SetPoint("TOPRIGHT", f, "TOPRIGHT", 2, 2)
  for i = 1, #eintraege do
    local eintrag = eintraege[i]
    local k = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
    k:SetSize(212, 22)
    k:SetPoint("TOPLEFT", f, "TOPLEFT", 10, -32 - (i - 1) * 24)
    k:SetText(eintrag[1])
    k:SetScript("OnClick", function()
      f:Hide()
      RH.Sicher("Menue " .. eintrag[1], eintrag[2])
    end)
  end
  if UISpecialFrames then
    table.insert(UISpecialFrames, "RobsHandelMenue")      -- Escape schliesst das Menue
  end
  f:Hide()
  return f
end

function RH.ZeigeMenue(anker)
  if not RH.bereit then
    return
  end
  menue = menue or BaueMenue()
  if menue:IsShown() then
    menue:Hide()
    return
  end
  menue:ClearAllPoints()
  if anker and anker.GetCenter and anker:GetCenter() then
    local _, y = anker:GetCenter()
    local oben = y * (anker:GetEffectiveScale() or 1) > (UIParent:GetHeight() * UIParent:GetEffectiveScale()) / 2
    if oben then
      menue:SetPoint("TOP", anker, "BOTTOM", 0, -4)
    else
      menue:SetPoint("BOTTOM", anker, "TOP", 0, 4)
    end
  else
    menue:SetPoint("CENTER", UIParent, "CENTER", 0, 120)
  end
  menue:Show()
end

-- ---------------------------------------------------------------------------
-- Anmelden: bei LibDataBroker, wenn vorhanden (Leiste), und genau ein Minimap-Knopf (LibDBIcon oder der eigene)
-- ---------------------------------------------------------------------------

local function Bibliothek(name)
  if not LibStub then
    return nil
  end
  local ok, lib = pcall(LibStub, name, true)
  if ok then
    return lib
  end
  return nil
end

function RH.AktualisiereLeiste()
  if broker then
    broker.text = Knopftext()
  end
end

-- Der Text der Leiste wird alle TAKT Sekunden neu gesetzt. Ohne Broker gibt es keinen Text, dann laeuft der Takt nicht.
local function Takt()
  if not broker then
    return
  end
  RH.AktualisiereLeiste()
  RH.Spaeter(TAKT, function()
    RH.Sicher("Leiste", Takt)
  end)
end

local function MeldeAn()
  if broker or not RH.bereit then
    return
  end
  local lib = Bibliothek("LibDataBroker-1.1")
  if not lib then
    return
  end
  broker = lib:NewDataObject(NAME, {
    type = "data source",
    label = "GROB",                -- unter diesem Namen fuehrt Titan das Plugin in seinem Menue (der Objektname NAME bleibt RobsHandel)
    category = "Information",      -- Titan: Rechtsklick auf die Leiste, Plugins, Information
    text = "",
    icon = ICON,
    OnClick = function(rahmen, taste)
      Klick(rahmen, taste)
    end,
    OnTooltipShow = function(tt)
      RH.Sicher("Tooltip der Leiste", Tooltip, tt)
    end,
  })
  if not broker then
    return
  end
  Takt()
end

-- Genau ein Minimap-Knopf, einmal beim Login (dann sind alle Addons geladen und es steht fest, ob es LibDBIcon gibt).
local function MinimapKnopf()
  if minimap or eigenerKnopf or not RH.bereit then
    return
  end
  local m = MinimapAblage()
  if not m then
    return
  end
  if not RobsHandelDB.minimapAbWerk then
    RobsHandelDB.minimapAbWerk = 1  -- einmal: Der Knopf ist ab Werk an (0.13.0 hatte ihn kurz ab Werk aus). Danach gilt Robs Wahl im Menue.
    m.hide = false
  end
  local lib = broker and Bibliothek("LibDBIcon-1.0")
  if lib then
    local ok = pcall(lib.Register, lib, NAME, broker, m)
    if ok or (lib.GetMinimapButton and lib:GetMinimapButton(NAME)) then
      minimap = lib                -- auch nach einem Fehler, wenn der Knopf doch entstanden ist: sonst gaebe es zwei
      return
    end
  end
  local k = BaueEigenenKnopf()
  if not k then
    return
  end
  SetzeEigenenKnopf(k)
  if m.hide then
    k:Hide()
  else
    k:Show()
  end
end

-- Titan steht in den OptionalDeps und ist dann schon geladen. Kommt die Bibliothek aus einem spaeter geladenen Addon,
-- gelingt die Anmeldung beim Login. Der Minimap-Knopf entsteht immer erst beim Login.
RH.Bei("ADDON_LOADED", function(name)
  if name == NAME then
    RH.Sicher("Leiste anmelden", MeldeAn)
  end
end)

RH.Bei("PLAYER_LOGIN", function()
  RH.Sicher("Leiste anmelden", MeldeAn)
  RH.Sicher("Minimap-Knopf", MinimapKnopf)
end)
