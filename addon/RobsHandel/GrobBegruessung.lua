-- GROB, Begruessung beim ersten Oeffnen (IN3 und IN4, doku\Installation-fuer-Laien-Plan-2026-12-03.md Abschnitte 0, 4 Weg B und 5).
--
-- Vier kurze Seiten in einem eigenen kleinen Fenster ueber dem GROB-Fenster; jede laesst sich mit "Später" ueberspringen, alles ist
-- spaeter mit "/grob hallo" (englisch "/grob welcome") wieder aufrufbar und aenderbar:
--   1. Was GROB ist (zwei Saetze) und ein Satz zur Gilde (geteilt wird nichts, bis man es unter Gilde › Freigabe einschaltet).
--   2. Wofuer: Ordnung (Standard) oder Ordnung und Handels-Empfehlungen.
--   3. Eiserne Reserve in Gold, "0 = keine" (Begriff wie handel\auswertung\reserve.py und KaufLage.lua).
--   4. GROB-Programm dazu? Vorteile mit und ohne Programm (ehrlich), die Adresse zum Kopieren (ein Addon kann nichts herunterladen)
--      und der Status "verbunden" / "nicht verbunden". Verbunden heisst: frische Daten vom Programm, dieselbe Quelle wie die
--      Statuszeile im Kopf (GB.CompanionLage, GrobKopf.lua): ein Paket, juenger als GB.ALT_AB.
--
-- Antworten: RobsHandelDB.begruessung (kontoweit) = { v = 1, stand, zeit, gezeigt, zweck = "ordnung"|"handel", zweckZeit,
--   reserve = Kupfer, reserveZeit, programm = "ja"|"nein", programmZeit }. Je Antwort ein Zeitstempel (time()). Das Programm liest sie
--   (handel\begruessung.py) und nimmt sie als Vorbelegung seiner Einrichtung; eine vorhandene einstellungen.toml gewinnt immer.
-- stand: "neu" (beim ersten Laden ohne fruehere Daten angelegt; die Begruessung kommt beim naechsten Oeffnen des Fensters),
--   "bestand" (beim ersten Laden dieser Fassung gab es schon Daten: wer GROB schon benutzt, bekommt sie nicht ungefragt),
--   "gezeigt" (einmal erschienen; kommt nie wieder von selbst), "fertig" (bis zur letzten Seite durchgeklickt).
--   Erkannt wird beim ADDON_LOADED dieses Addons, nach Kern.lua: RH.geladenVorher (es gab ein voriges Laden), RH.nrBeimLaden > 0
--   (Eintraege) oder RobsHandelDB.grob mit gemerktem Bereich oder Lage (das GROB-Fenster war schon offen).
--
-- Regeln: Gestartet wird nur ausserhalb des AH (RH.Grob.Modus() == "normal"); am AH (schmale Flaeche) einfach nicht. Kampfregel: im
--   Kampf wird nichts gebaut und nichts gezeigt; geht der Kampf los, verschwindet das Fenster und kommt danach wieder (ebenso, wenn
--   das AH aufgeht). CreateFrame nur in Baue...; beim Zeichnen nur Texte, Lage und Sichtbarkeit. Kein OnUpdate. Nichts hier kauft.
-- Schnittstelle: RH.GrobBegruessung.BeimOeffnen() (Grob.lua, RH.GrobZeige), .Zeige(seite), .ZeigeAdresse() (die Seite mit dem
--   Kopierfeld), .Schliesse(), .Verbunden(), .Erkenne(db, vorher, nr), .ADRESSE. Der Befehl "/grob hallo" haengt sich an den Befehl /grob aus Grob.lua (diese Datei laedt
--   danach) und gibt alles andere unveraendert an ihn weiter.

local NAME, RH = ...
local GB = RH.GB
local L = RH.L

local B = {}
RH.GrobBegruessung = B

-- Die Adresse des Programms zum Herunterladen (Abschnitt 0, IN7): die Seite der neuesten Fassung auf GitHub, dort liegt
-- GROB-Setup.exe. Kurz, damit sie im Kopierfeld ganz sichtbar ist; der Browser ergaenzt https:// selbst.
local PROGRAMM_ADRESSE = "github.com/r0bstercode/GROB/releases/latest"
B.ADRESSE = PROGRAMM_ADRESSE

local FASSUNG = 1
local SEITEN = 4
local BREITE, HOEHE = 540, 400
local INNEN = 16
local TEXT_BREITE = BREITE - 2 * INNEN
local KNOPF_BREITE, KNOPF_HOCH = 104, 22
local WAHL_HOCH = 22
local FELD_BREITE = 140
local RESERVE_MAX = 10000000000      -- 1.000.000 Gold, wie handel\geld.py BIS und Liste.GELD_BIS
local BEFEHLE = { hallo = true, welcome = true, begruessung = true }
local ZWECK = { "ordnung", "handel" }
local PROGRAMM = { "ja", "nein" }

-- ---------------------------------------------------------------------------
-- Texte (de + en), Muster wie GrobDuebel.lua
-- ---------------------------------------------------------------------------

local DE = {
  titel_1 = "Willkommen bei GROB",
  titel_2 = "Wofür nutzt du GROB?",
  titel_3 = "Eiserne Reserve",
  titel_4 = "GROB-Programm dazu?",
  seite = "%d/%d",
  text_1 = "GROB hält Ordnung in deinem Handel: was du hast, was dir für den Raid fehlt und was du am AH tun kannst. Es kauft und verkauft nie selbst; jeder Klick am AH bleibt deiner.\n\nDrei kurze Fragen. Jede kannst du überspringen und später ändern: %s",
  gilde = "Gilde: Geteilt wird nichts, bis du es unter %s › %s einschaltest.",
  text_2 = "Das kannst du jederzeit umstellen.",
  zweck_ordnung = "Ordnung (Standard)",
  zweck_ordnung_klein = "AH-Besuch, Raidkorb, Einkaufspreise.",
  zweck_handel = "Ordnung und Handels-Empfehlungen",
  zweck_handel_klein = "Dazu Empfehlungen, was sich zu kaufen, herzustellen oder zu verkaufen lohnt (braucht das GROB-Programm).",
  text_3 = "Gold aller Charaktere zusammen, unter das GROB keinen Kauf empfiehlt. 0 = keine.",
  reserve_feld = "Gold:",
  reserve_hinweis = "Zum Beispiel 500 oder 500g. Leer lassen: später entscheiden.",
  reserve_zu_hoch = "Höchstens 1.000.000 Gold.",
  text_4 = "Mit Programm: Preisverlauf auch für Zeiten, in denen du nicht am AH stehst; Marktdaten aus der öffentlichen Quelle; große Übersicht auf dem zweiten Bildschirm; Auswertungen über Wochen; Sicherung deiner Daten.\n\nOhne Programm: alles, was das Spiel selbst weiß (Bestand, Runden, eigene Käufe und Verkäufe, Listen, AH-Ansicht mit eigenen Scans). Preise nur aus deinen AH-Besuchen.\n\nDas Programm läuft unter Windows im Hintergrund, liest nur die Addon-Dateien und öffentliche Marktdaten und automatisiert nichts im Spiel.",
  verbunden = "Status: verbunden (%s)",
  nicht_verbunden = "Status: nicht verbunden",
  nicht_verbunden_alt = "Status: nicht verbunden (letzte %s)",
  adresse = "Herunterladen: Adresse kopieren (Strg+C), im Browser einfügen und dort GROB-Setup.exe laden.",
  programm_ja = "Ja, ich hole mir das Programm",
  programm_nein = "Nein, nur das Addon",
  zurueck = "‹ Zurück",
  spaeter = "Später",
  weiter = "Weiter ›",
  fertig = "Fertig",
  wieder = "GROB: Die Begrüßung kannst du jederzeit wieder öffnen: %s",
  kampf = "GROB: Die Begrüßung kommt nach dem Kampf.",
  befehl = "/grob hallo",
}

local EN = {
  titel_1 = "Welcome to GROB",
  titel_2 = "What do you use GROB for?",
  titel_3 = "Iron reserve",
  titel_4 = "Add the GROB program?",
  seite = "%d/%d",
  text_1 = "GROB keeps your trading in order: what you own, what you still need for the raid and what to do at the AH. It never buys or sells on its own; every click at the AH stays yours.\n\nThree short questions. You can skip each one and change it later: %s",
  gilde = "Guild: nothing is shared until you turn it on under %s › %s.",
  text_2 = "You can change this at any time.",
  zweck_ordnung = "Order (default)",
  zweck_ordnung_klein = "AH visit, raid basket, purchase prices.",
  zweck_handel = "Order and trade recommendations",
  zweck_handel_klein = "Also recommendations on what is worth buying, crafting or selling (needs the GROB program).",
  text_3 = "Gold of all characters together that GROB never recommends buying below. 0 = none.",
  reserve_feld = "Gold:",
  reserve_hinweis = "For example 500 or 500g. Leave empty: decide later.",
  reserve_zu_hoch = "At most 1.000.000 gold.",
  text_4 = "With the program: price history also for times you are not at the AH; market data from the public source; large overview on a second screen; reports over weeks; backup of your data.\n\nWithout the program: everything the game itself knows (stock, runs, your own purchases and sales, lists, AH view with your own scans). Prices only from your own AH visits.\n\nThe program runs in the background on Windows, reads only the addon files and public market data and automates nothing in the game.",
  verbunden = "Status: connected (%s)",
  nicht_verbunden = "Status: not connected",
  nicht_verbunden_alt = "Status: not connected (last %s)",
  adresse = "Download: copy the address (Ctrl+C), paste it into your browser and get GROB-Setup.exe there.",
  programm_ja = "Yes, I will get the program",
  programm_nein = "No, just the addon",
  zurueck = "‹ Back",
  spaeter = "Later",
  weiter = "Next ›",
  fertig = "Done",
  wieder = "GROB: You can open the welcome again at any time: %s",
  kampf = "GROB: The welcome will show after combat.",
  befehl = "/grob welcome",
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
-- Ablage und Erkennung
-- ---------------------------------------------------------------------------

local fenster = nil
local seite = 1
local wartetKampf = nil             -- Seite, die nach dem Kampf wieder erscheint
local wartetAH = nil                -- Seite, die nach dem AH wieder erscheint
local fehlerText = nil              -- Satz unter dem Reservefeld (falsche Eingabe)

local function Jetzt()
  local ok, t = pcall(time)
  return ok and tonumber(t) or 0
end

local function Ablage()
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  if type(db.begruessung) ~= "table" then
    db.begruessung = {}
  end
  return db.begruessung
end

local function Merke(feld, wert)
  local a = Ablage()
  if not a then
    return
  end
  local t = Jetzt()
  a.v = FASSUNG
  a[feld] = wert
  a[feld .. "Zeit"] = t
  a.zeit = t
end

local function SetzeStand(stand)
  local a = Ablage()
  if not a then
    return
  end
  a.v = FASSUNG
  a.stand = stand
  a.zeit = Jetzt()
end

-- Neu oder schon in Gebrauch? db: RobsHandelDB nach Kern.lua, vorher: RH.geladenVorher, nr: RH.nrBeimLaden. Gibt "neu" oder
-- "bestand" zurueck; steht schon ein Stand in der Ablage, bleibt er (die Erkennung laeuft nur einmal je Konto).
function B.Erkenne(db, vorher, nr)
  if type(db) ~= "table" then
    return nil
  end
  local a = db.begruessung
  if type(a) == "table" and type(a.stand) == "string" then
    return a.stand
  end
  local g = db.grob
  local fensterSchonOffen = type(g) == "table" and (g.bereich ~= nil or g.punkt ~= nil)
  if tonumber(vorher) or (tonumber(nr) or 0) > 0 or fensterSchonOffen then
    return "bestand"
  end
  return "neu"
end

local function Kampf()
  if type(GB) == "table" and type(GB.Kampf) == "function" then
    local ok, ja = pcall(GB.Kampf)
    if ok and ja then
      return true
    end
  end
  return false
end

local function AmAH()
  local g = RH.Grob
  if type(g) == "table" and type(g.Modus) == "function" then
    local ok, modus = pcall(g.Modus)
    return ok and modus ~= nil and modus ~= "normal"
  end
  return false
end

-- Verbunden heisst: frische Daten vom Programm (dieselbe Quelle wie der Kopf, GB.CompanionLage). Gibt verbunden und den Zeitpunkt
-- des Pakets (0: keins) zurueck.
function B.Verbunden()
  local ok, lage = pcall(GB.CompanionLage)
  if not ok or type(lage) ~= "table" then
    return false, 0
  end
  local erzeugt = tonumber(lage.erzeugt) or 0
  return erzeugt > 0 and not lage.alt, erzeugt
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal)
-- ---------------------------------------------------------------------------

local Zeichne                       -- unten definiert; Knoepfe rufen es erst nach dem Bauen
local Weiter, Spaeter, Zurueck, Waehle

local function BaueFlaechenKnopf(eltern, breite, hoehe, klick)
  local k = GB.BaueKnopf(eltern, breite, hoehe, klick)
  local grund = k:CreateTexture(nil, "BACKGROUND", nil, -1)
  grund:SetAllPoints(k)
  GB.Faerbe(grund, GB.FarbeRGB(GB.KARTE))
  k.grund = grund
  return k
end

-- Eine Wahl: Knopf mit dem Wort, darunter leise die Erklaerung.
local function BaueWahl(f, nr)
  local k = BaueFlaechenKnopf(f, TEXT_BREITE, WAHL_HOCH, function()
    Waehle(nr)
  end)
  k.nr = nr
  k.klein = GB.BaueText(f, "GameFontHighlightSmall")
  GB.SetzeFarbe(k.klein, GB.GRAU)
  k.klein:SetWidth(TEXT_BREITE - 8)
  return k
end

local function BaueFeld(eltern, breite)
  local feld = CreateFrame("EditBox", nil, eltern, "InputBoxTemplate")
  feld:SetSize(breite, 20)
  feld:SetAutoFocus(false)
  feld:SetScript("OnEscapePressed", function(self)
    self:ClearFocus()
  end)
  -- Versteckt (Kampf, Seitenwechsel): Fokus abgeben, sonst blockiert das Feld die Bewegungstasten.
  feld:HookScript("OnHide", function(self)
    self:ClearFocus()
  end)
  return feld
end

local function BaueFenster()
  local f = CreateFrame("Frame", nil, UIParent)
  f:Hide()
  f:SetSize(BREITE, HOEHE)
  f:SetFrameStrata("DIALOG")
  if f.SetToplevel then
    f:SetToplevel(true)
  end
  f:SetClampedToScreen(true)
  f:SetMovable(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", f.StopMovingOrSizing)
  f:SetPoint("CENTER", UIParent, "CENTER", 0, 40)
  local rand = f:CreateTexture(nil, "BACKGROUND")
  rand:SetAllPoints(f)
  GB.Faerbe(rand, GB.FarbeRGB(GB.RAND))
  local grund = f:CreateTexture(nil, "BORDER")
  grund:SetPoint("TOPLEFT", f, "TOPLEFT", 1, -1)
  grund:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -1, 1)
  GB.Faerbe(grund, GB.RGBA(GB.HINTERGRUND, 0.98))

  f.titel = GB.BaueText(f, "GameFontHighlight")              -- s4, Farbe text
  f.titel:SetPoint("TOPLEFT", f, "TOPLEFT", INNEN, -14)
  f.nummer = GB.BaueText(f, "GameFontHighlightSmall")
  GB.SetzeFarbe(f.nummer, GB.GRAU)
  f.nummer:SetPoint("TOPRIGHT", f, "TOPRIGHT", -36, -16)
  f.nummer:SetJustifyH("RIGHT")
  local zu = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  zu:SetPoint("TOPRIGHT", f, "TOPRIGHT", 2, 2)
  zu:SetScript("OnClick", function()
    RH.Sicher("GROB Begruessung", B.Schliesse)
  end)
  local linie = f:CreateTexture(nil, "ARTWORK")
  linie:SetHeight(1)
  linie:SetPoint("TOPLEFT", f, "TOPLEFT", 8, -36)
  linie:SetPoint("TOPRIGHT", f, "TOPRIGHT", -8, -36)
  GB.Faerbe(linie, GB.RGBA(GB.GOLD, 0.25))

  f.text = GB.BaueText(f, "GameFontHighlightSmall")          -- s3
  f.text:SetPoint("TOPLEFT", f, "TOPLEFT", INNEN, -48)
  f.text:SetWidth(TEXT_BREITE)
  f.klein = GB.BaueText(f, "GameFontHighlightSmall")         -- s2 leise (Gilde, Hinweise)
  GB.SetzeFarbe(f.klein, GB.GRAU)
  f.klein:SetWidth(TEXT_BREITE)

  f.wahl = { BaueWahl(f, 1), BaueWahl(f, 2) }

  f.feldText = GB.BaueText(f, "GameFontHighlightSmall")
  f.feld = BaueFeld(f, FELD_BREITE)
  f.feld:SetScript("OnEnterPressed", function()
    RH.Sicher("GROB Begruessung", Weiter)
  end)
  f.fehler = GB.BaueText(f, "GameFontHighlightSmall")
  GB.SetzeFarbe(f.fehler, GB.GELB)
  f.fehler:SetWidth(TEXT_BREITE)

  f.status = GB.BaueText(f, "GameFontHighlightSmall")
  f.status:SetWidth(TEXT_BREITE)
  f.adresseText = GB.BaueText(f, "GameFontHighlightSmall")
  f.adresseText:SetWidth(TEXT_BREITE)
  -- Adresse zum Kopieren: schon markiert; Tippen aendert sie nicht (sie kommt sofort zurueck).
  f.adresse = BaueFeld(f, TEXT_BREITE - 6)
  f.adresse:SetScript("OnEditFocusGained", function(self)
    self:HighlightText()
  end)
  f.adresse:SetScript("OnTextChanged", function(self, vomNutzer)
    if vomNutzer then
      self:SetText(PROGRAMM_ADRESSE)
      self:HighlightText()
    end
  end)
  f.adresse:SetScript("OnMouseUp", function(self)
    self:HighlightText()
  end)
  -- Nach Strg+C den Fokus abgeben: wer danach losläuft, tippt nicht ins Feld. Enter und Esc geben ihn ebenso ab.
  f.adresse:SetScript("OnKeyDown", function(self, taste)
    if (taste == "C" or taste == "c") and IsControlKeyDown and IsControlKeyDown() then
      self.kopiert = true
    end
  end)
  f.adresse:SetScript("OnKeyUp", function(self, taste)
    if self.kopiert or ((taste == "C" or taste == "c") and IsControlKeyDown and IsControlKeyDown()) then
      self.kopiert = nil
      self:ClearFocus()
    end
  end)
  f.adresse:SetScript("OnEnterPressed", function(self)
    self:ClearFocus()
  end)
  f.adresse:SetScript("OnEditFocusLost", function(self)
    self.kopiert = nil
    self:HighlightText(0, 0)
  end)

  f.zurueck = BaueFlaechenKnopf(f, KNOPF_BREITE, KNOPF_HOCH, function()
    Zurueck()
  end)
  f.zurueck:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", INNEN, 14)
  f.weiter = BaueFlaechenKnopf(f, KNOPF_BREITE, KNOPF_HOCH, function()
    Weiter()
  end)
  f.weiter:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -INNEN, 14)
  f.spaeter = BaueFlaechenKnopf(f, KNOPF_BREITE, KNOPF_HOCH, function()
    Spaeter()
  end)
  f.spaeter:SetPoint("RIGHT", f.weiter, "LEFT", -8, 0)
  for _, k in ipairs({ f.zurueck, f.weiter, f.spaeter }) do
    k.text:ClearAllPoints()
    k.text:SetPoint("CENTER", k, "CENTER", 0, 0)
    k.text:SetJustifyH("CENTER")
  end
  return f
end

-- ---------------------------------------------------------------------------
-- Zeichnen (nur Texte, Lage, Sichtbarkeit)
-- ---------------------------------------------------------------------------

local function Unter(element, bezug, abstand, x)
  element:ClearAllPoints()
  element:SetPoint("TOPLEFT", bezug, "BOTTOMLEFT", x or 0, -(abstand or 8))
end

local function ZeichneWahl(f, bezug, woerter, gewaehlt)
  local letzter = bezug
  for i = 1, 2 do
    local k = f.wahl[i]
    local w = woerter[i]
    if w then
      Unter(k, letzter, i == 1 and 12 or 8)
      k.text:SetText(T(w))
      GB.WaehleKnopf(k, gewaehlt == i)
      k:Show()
      letzter = k
      local klein = woerter[i + 2]
      if klein then
        Unter(k.klein, k, 3, 8)
        k.klein:SetText(T(klein))
        k.klein:Show()
        letzter = k.klein
      else
        k.klein:Hide()
      end
    else
      k:Hide()
      k.klein:Hide()
    end
  end
  return letzter
end

local function Stelle(liste, wert)
  for i = 1, #liste do
    if liste[i] == wert then
      return i
    end
  end
  return nil
end

local function GeldText(kupfer)
  if RH.Geld then
    return RH.Geld(kupfer, "genau", false)            -- Eingabefeld: Buchstaben, keine Bilder
  end
  return tostring(math.floor((tonumber(kupfer) or 0) / 10000)) .. "g"
end

Zeichne = function()
  local f = fenster
  if not f or Kampf() then
    return false
  end
  local a = Ablage() or {}
  f.titel:SetText(T("titel_" .. seite))
  f.nummer:SetText(TF("seite", seite, SEITEN))
  for _, x in ipairs({ f.klein, f.feldText, f.feld, f.fehler, f.status, f.adresseText, f.adresse,
                       f.wahl[1], f.wahl[2], f.wahl[1].klein, f.wahl[2].klein }) do
    x:Hide()
  end
  if seite == 1 then
    f.text:SetText(TF("text_1", T("befehl")))
    Unter(f.klein, f.text, 12)
    f.klein:SetText(TF("gilde", L["bereich_gilde"], L["reiter_g_freigabe"]))
    f.klein:Show()
  elseif seite == 2 then
    f.text:SetText(T("text_2"))
    ZeichneWahl(f, f.text, { "zweck_ordnung", "zweck_handel", "zweck_ordnung_klein", "zweck_handel_klein" }, Stelle(ZWECK, a.zweck))
  elseif seite == 3 then
    f.text:SetText(T("text_3"))
    Unter(f.feldText, f.text, 16)
    f.feldText:SetText(T("reserve_feld"))
    f.feldText:Show()
    f.feld:ClearAllPoints()
    f.feld:SetPoint("LEFT", f.feldText, "RIGHT", 12, 0)
    if not f.feld:HasFocus() and fehlerText == nil then
      local r = tonumber(a.reserve)
      f.feld:SetText(r and GeldText(r) or "")
    end
    f.feld:Show()
    Unter(f.klein, f.feldText, 12)
    f.klein:SetText(T("reserve_hinweis"))
    f.klein:Show()
    if fehlerText then
      Unter(f.fehler, f.klein, 6)
      f.fehler:SetText(fehlerText)
      f.fehler:Show()
    end
  else
    f.text:SetText(T("text_4"))
    local verbunden, erzeugt = B.Verbunden()
    Unter(f.status, f.text, 10)
    if verbunden then
      f.status:SetText(GB.Farbig(GB.GRUEN, TF("verbunden", RH.LF("kopf_daten_von", GB.Wann(erzeugt)))))
    elseif erzeugt > 0 then
      f.status:SetText(GB.Farbig(GB.GELB, TF("nicht_verbunden_alt", RH.LF("kopf_daten_von", GB.Wann(erzeugt)))))
    else
      f.status:SetText(GB.Farbig(GB.GRAU, T("nicht_verbunden")))
    end
    f.status:Show()
    Unter(f.adresseText, f.status, 8)
    f.adresseText:SetText(T("adresse"))
    f.adresseText:Show()
    Unter(f.adresse, f.adresseText, 4, 6)
    if not f.adresse:HasFocus() then
      f.adresse:SetText(PROGRAMM_ADRESSE)
    end
    f.adresse:Show()
    ZeichneWahl(f, f.adresse, { "programm_ja", "programm_nein" }, Stelle(PROGRAMM, a.programm))
  end
  f.zurueck.text:SetText(T("zurueck"))
  if seite > 1 then
    f.zurueck:Show()
  else
    f.zurueck:Hide()
  end
  f.spaeter.text:SetText(T("spaeter"))
  f.weiter.text:SetText(seite < SEITEN and T("weiter") or T("fertig"))
  GB.WaehleKnopf(f.weiter, true)
  GB.WaehleKnopf(f.spaeter, false)
  GB.WaehleKnopf(f.zurueck, false)
  return true
end

-- ---------------------------------------------------------------------------
-- Bedienung
-- ---------------------------------------------------------------------------

local function Ausblenden()
  if fenster then
    fenster:Hide()
  end
end

-- Schliessen (X, "Später" auf der ersten Seite): das Fenster geht zu; ein Satz sagt einmal, wie es wiederkommt.
function B.Schliesse()
  wartetKampf, wartetAH, fehlerText = nil, nil, nil
  Ausblenden()
  local a = Ablage()
  if a and a.stand ~= "fertig" and not a.wiederGesagt then
    a.wiederGesagt = true
    print(TF("wieder", T("befehl")))
  end
end

local function Ende()
  local a = Ablage()
  if a and a.stand ~= "bestand" then
    SetzeStand("fertig")
  end
  wartetKampf, wartetAH, fehlerText = nil, nil, nil
  Ausblenden()
end

local function Gehe(nr)
  fehlerText = nil
  seite = math.max(1, math.min(SEITEN, nr))
  Zeichne()
end

Waehle = function(nr)
  if seite == 2 and ZWECK[nr] then
    Merke("zweck", ZWECK[nr])
  elseif seite == 4 and PROGRAMM[nr] then
    Merke("programm", PROGRAMM[nr])
  end
  Zeichne()
end

-- Die Reserve aus dem Feld: true, wenn weiter geht (gemerkt oder leer), sonst steht der Fehler unter dem Feld.
local function NimmReserve()
  local roh = fenster.feld:GetText() or ""
  roh = string.gsub(roh, "^%s+", "")
  roh = string.gsub(roh, "%s+$", "")
  if roh == "" then
    return true
  end
  local kupfer, grund
  local liste = RH.Liste
  if type(liste) == "table" and type(liste.LiesGeld) == "function" then
    kupfer, grund = liste.LiesGeld(roh)
  else
    local g = tonumber((string.gsub(roh, ",", ".")))
    if g then
      kupfer = math.floor(g * 10000 + 0.5)
    end
  end
  kupfer = tonumber(kupfer)
  if not kupfer or kupfer < 0 then
    fehlerText = grund or T("reserve_hinweis")
    return false
  end
  if kupfer > RESERVE_MAX then
    fehlerText = T("reserve_zu_hoch")
    return false
  end
  Merke("reserve", math.floor(kupfer))
  fenster.feld:ClearFocus()
  return true
end

Weiter = function()
  if not fenster then
    return
  end
  if seite == 3 and not NimmReserve() then
    Zeichne()
    return
  end
  if seite >= SEITEN then
    Ende()
    return
  end
  Gehe(seite + 1)
end

Spaeter = function()
  if seite == 1 then
    B.Schliesse()
    return
  end
  if seite >= SEITEN then
    Ende()
    return
  end
  if fenster then
    fenster.feld:ClearFocus()
  end
  Gehe(seite + 1)
end

Zurueck = function()
  Gehe(seite - 1)
end

-- Zeigt die Begruessung (Befehl, erstes Oeffnen). Im Kampf nicht: dann danach.
function B.Zeige(nr)
  if not RH.bereit then
    return false
  end
  if Kampf() then
    if not wartetKampf then
      print(T("kampf"))
    end
    wartetKampf = tonumber(nr) or seite
    return false
  end
  if not fenster then
    local ok, f = pcall(BaueFenster)
    if not ok or not f then
      RH.Fehler("GROB Begruessung", f)
      return false
    end
    fenster = f
  end
  local a = Ablage()
  if a and (a.stand == nil or a.stand == "neu") then
    SetzeStand("gezeigt")
  end
  if a and a.gezeigt == nil then
    a.gezeigt = Jetzt()
  end
  wartetKampf, wartetAH = nil, nil
  fehlerText = nil
  seite = math.max(1, math.min(SEITEN, tonumber(nr) or 1))
  fenster:Show()
  if fenster.Raise then
    fenster:Raise()
  end
  Zeichne()
  return true
end

-- Die Seite mit der Adresse zum Kopieren (die letzte). Fuer den Hinweis "Neue Fassung" im Kopf (GrobKopf.lua), damit er die
-- Seitennummer nicht kennen muss. Gibt true zurueck, wenn das Fenster jetzt offen ist (im Kampf: false, es kommt danach).
function B.ZeigeAdresse()
  return B.Zeige(SEITEN)
end

-- Grob.lua ruft das bei jedem Oeffnen des GROB-Fensters. Nur beim ersten Mal (Stand "neu"), nur ausserhalb des AH, nie im Kampf.
function B.BeimOeffnen()
  local a = Ablage()
  if not a or a.stand ~= "neu" or AmAH() or Kampf() then
    return false
  end
  if fenster and fenster:IsShown() then
    return false
  end
  return B.Zeige(1)
end

function B.Offen()
  return fenster ~= nil and fenster:IsShown()
end

-- ---------------------------------------------------------------------------
-- Ereignisse und Befehl
-- ---------------------------------------------------------------------------

RH.Bei("ADDON_LOADED", function(name)
  if name ~= NAME then
    return
  end
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return
  end
  local stand = B.Erkenne(db, RH.geladenVorher, RH.nrBeimLaden)
  local a = Ablage()
  if a and a.stand == nil and stand then
    a.v = FASSUNG
    a.stand = stand
    a.zeit = Jetzt()
  end
end)

RH.Bei("PLAYER_REGEN_DISABLED", function()
  if fenster and fenster:IsShown() then
    wartetKampf = seite
    fenster:Hide()
  end
end)

RH.Bei("PLAYER_REGEN_ENABLED", function()
  if wartetKampf then
    local nr = wartetKampf
    RH.Spaeter(0.3, function()
      if wartetKampf ~= nr then
        return
      end
      if AmAH() then
        wartetAH, wartetKampf = nr, nil   -- AH offen: erst nach AUCTION_HOUSE_CLOSED, nie nach einem spaeteren Kampf
        return
      end
      B.Zeige(nr)
    end)
  end
end)

RH.Bei("AUCTION_HOUSE_SHOW", function()
  if fenster and fenster:IsShown() then
    wartetAH = seite
    fenster:Hide()
  end
end)

RH.Bei("AUCTION_HOUSE_CLOSED", function()
  if wartetAH then
    local nr = wartetAH
    wartetAH = nil
    RH.Spaeter(0.3, function()
      B.Zeige(nr)
    end)
  end
end)

-- "/grob hallo" (und "/grob welcome"): an den Befehl /grob aus Grob.lua gehaengt; alles andere geht unveraendert an ihn.
local grobBefehl = type(SlashCmdList) == "table" and SlashCmdList["ROBSHANDELGROB"] or nil
if type(grobBefehl) == "function" then
  SlashCmdList["ROBSHANDELGROB"] = function(text)
    local befehl = ""
    if type(text) == "string" then
      befehl = string.lower(string.match(text, "^%s*(%S*)") or "")
    end
    if BEFEHLE[befehl] then
      RH.Sicher("GROB Begruessung", B.Zeige, 1)
      return
    end
    return grobBefehl(text)
  end
end

B._intern = { Zeichne = function() return Zeichne() end, Weiter = function() return Weiter() end,
              Spaeter = function() return Spaeter() end, Zurueck = function() return Zurueck() end,
              Waehle = function(nr) return Waehle(nr) end, Fenster = function() return fenster end,
              Seite = function() return seite end }
