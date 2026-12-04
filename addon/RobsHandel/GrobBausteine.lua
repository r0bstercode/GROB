-- RobsHandel, GROB-Bausteine (GS2): kleine Teile, aus denen das GROB-Hauptfenster (Grob.lua) und spaeter die Bereiche
-- (GrobUebersicht.lua, GrobHandeln.lua ...) und nach dem Raidstart auch das AH-Fenster gebaut werden.
--
-- Regeln (Plan GROB-Eigenstaendig, Abschnitt 5):
--  - CreateFrame steht nur in Funktionen, deren Name mit "Baue" beginnt. Gebaut wird einmal; beim Zeichnen werden nur Texte,
--    Bilder und Sichtbarkeit gesetzt (Fuelle..., Setze...).
--  - Hier wird nur angezeigt. Nichts kauft, stellt ein, bricht ab oder spricht mit dem Auktionshaus.
--  - Texte vom Client (Itemnamen) gehen durch GB.Klar (geheime Werte, wie Klar in Journal.lua).
--  - Eigene Texte kommen aus RH.L (GrobSprache.lua).
-- Fenster.lua bleibt vor dem Raid unveraendert; es hat seine eigenen lokalen Bausteine.

local _, RH = ...

local GB = {}
RH.GB = GB

-- Farben wie die Seite (STIL in handel\fenster\seiten.py; Regeln und bekannte Abweichungen: doku\Gestaltung-Regeln.md, Test
-- tests\test_gestaltung_regeln.py). GB.WEISS ist --text der Seite, GB.GOLD das gedeckte --gold der Seite
-- (D-G1, Rob 03.12.2026; das Spielgold des Clients bleibt nur, wo der Client selbst zeichnet: Itemlinks, eigene Tooltipzeilen des
-- Spiels). GB.QUALITAET 2 bis 5 sind die Standardfarben des Clients (D-G2). Farben stehen nie als Zahl im Code: Text mit
-- GB.Farbig(GB.X, t) oder GB.SetzeFarbe(fontstring, GB.X), Flaechen mit GB.Faerbe(t, GB.RGBA(GB.X, alpha)).
GB.GRUEN, GB.GELB, GB.ROT, GB.GRAU, GB.GOLD, GB.WEISS = "5cc46b", "e3b341", "ee6a5f", "9aa3ad", "c9a65a", "e6e8eb"
GB.BLAU, GB.HINTERGRUND, GB.KARTE, GB.RAND, GB.TIEF = "7ab2ff", "14161a", "1c1f25", "2c313a", "101216"
GB.QUALITAET = { [0] = "9d9d9d", [1] = "f2f2f2", [2] = "1eff00", [3] = "0070dd", [4] = "a335ee", [5] = "ff8000" }
GB.FRAGEZEICHEN = 134400
GB.ALT_AB = 120 * 60               -- wie Kern.lua DATEN_ALT_AB: aelter gilt als alt

local L = RH.L

-- ---------------------------------------------------------------------------
-- Eigene Texte der gemeinsamen Bausteine (de + en), Muster wie GrobLager.lua. Die Aktionswoerter sind ueberall dieselben
-- (doku\Ein-Fenster-Layouts-2026-12-02.md Abschnitt 4): andere Module holen sie mit GB.Aktion(name).
-- ---------------------------------------------------------------------------

local DE = {
  aktion_im_ah_suchen = "Im AH suchen",
  aktion_preisverlauf = "Preisverlauf",
  aktion_limit_aendern = "Limit ändern",
  aktion_liste_scannen = "Liste scannen",
  aktion_zur_kaufliste = "Zur Kaufliste",
  aktion_zurueck = "‹ Zurück",
  status_ok = "unter Limit",
  status_nein = "über Limit",
  status_warten = "zurückgestellt",
  status_alt = "alt",
  status_fehlt = "keine Daten",
  status_live = "live",
  status_abgleich = "wartet auf Abgleich",
  status_teil = "Teilsumme",
  klick_hinweis = "Klick: im AH suchen (AH offen) oder Marktprofil",
  alter_jetzt = "gerade eben",
  alter_min = "vor %d Min.",
  alter_std = "vor %d Std.",
  alter_tage = "vor %d Tagen",
  bestand_da = "%d da",
  bestand_unterwegs = "%d unterwegs",
  bestand_mindest = "Mindest %d",
  bestand_ziel = "Ziel %d",
  bestand_hoechst = "Höchst %d",
  verlauf_titel = "Preisverlauf %d Tage · je Stück",
  verlauf_heute = "heute",
  verlauf_heute_teil = "heute (%d von 24 Std.)",
  verlauf_limit = "Mein Limit %s",
  verlauf_limit_ausser = "Mein Limit %s (außerhalb der Achse)",
  verlauf_luecke = "%s: keine Stundenstände an diesem Tag",
  verlauf_tag = "%s: %s",
  verlauf_tag_n = "%s: %s (%d Stundenstände)",
  verlauf_punkt = "Nur ein Tageswert: %s am %s",
  verlauf_punkt_n = "Nur ein Tageswert: %s am %s (%d Stundenstände)",
  verlauf_leer = "Kein Verlauf: in diesem Zeitraum gibt es keinen öffentlichen Stundenstand für dieses Item.",
  betrag_einsatz = "Einsatz",
  betrag_erloes = "erwarteter Erlös (netto)",
  betrag_potenzial = "erwartetes Potenzial",
  wort_potenzial = "Potenzial",
  betrag_unbekannt = "?",
  beleg_gemessen = "gemessen",
  beleg_nachgelesen = "nachgelesen",
  beleg_geschaetzt = "geschätzt",
  beleg_vermutet = "vermutet",
  beleg_veraltet = "veraltet",
  beleg_keine_daten = "keine Daten",
  tab_seite = "%d/%d",
  tab_zurueck = "Vorige Seite",
  tab_weiter = "Nächste Seite",
  tab_leer = "Keine Einträge.",
}

local EN = {
  aktion_im_ah_suchen = "Search AH",
  aktion_preisverlauf = "Price history",
  aktion_limit_aendern = "Change limit",
  aktion_liste_scannen = "Scan list",
  aktion_zur_kaufliste = "To buy list",
  aktion_zurueck = "‹ Back",
  status_ok = "below limit",
  status_nein = "above limit",
  status_warten = "deferred",
  status_alt = "old",
  status_fehlt = "no data",
  status_live = "live",
  status_abgleich = "waiting for sync",
  status_teil = "partial sum",
  klick_hinweis = "Click: search AH (AH open) or market profile",
  alter_jetzt = "just now",
  alter_min = "%d min ago",
  alter_std = "%d h ago",
  alter_tage = "%d days ago",
  bestand_da = "%d in stock",
  bestand_unterwegs = "%d on the way",
  bestand_mindest = "minimum %d",
  bestand_ziel = "target %d",
  bestand_hoechst = "maximum %d",
  verlauf_titel = "Price history %d days · per unit",
  verlauf_heute = "today",
  verlauf_heute_teil = "today (%d of 24 h)",
  verlauf_limit = "My limit %s",
  verlauf_limit_ausser = "My limit %s (outside the axis)",
  verlauf_luecke = "%s: no hourly data on this day",
  verlauf_tag = "%s: %s",
  verlauf_tag_n = "%s: %s (%d hourly snapshots)",
  verlauf_punkt = "Only one daily value: %s on %s",
  verlauf_punkt_n = "Only one daily value: %s on %s (%d hourly snapshots)",
  verlauf_leer = "No history: there is no public hourly snapshot for this item in this period.",
  betrag_einsatz = "Spend",
  betrag_erloes = "expected revenue (net)",
  betrag_potenzial = "expected potential",
  wort_potenzial = "potential",
  betrag_unbekannt = "?",
  beleg_gemessen = "measured",
  beleg_nachgelesen = "looked up",
  beleg_geschaetzt = "estimated",
  beleg_vermutet = "guessed",
  beleg_veraltet = "outdated",
  beleg_keine_daten = "no data",
  tab_seite = "%d/%d",
  tab_zurueck = "Previous page",
  tab_weiter = "Next page",
  tab_leer = "No entries.",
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

GB.DEUTSCH = (texte == DE)

-- ---------------------------------------------------------------------------
-- Kleine Helfer ohne Rahmen
-- ---------------------------------------------------------------------------

function GB.Farbig(farbe, text)
  return "|cff" .. tostring(farbe) .. tostring(text) .. "|r"
end

-- Geheime Werte (moderner Client, Kampf und Instanzen) nie weiterverarbeiten: dann nil.
function GB.Klar(v)
  if v == nil then
    return nil
  end
  if issecretvalue then
    local ok, geheim = pcall(issecretvalue, v)
    if ok and geheim then
      return nil
    end
  end
  return v
end

-- Ein Abschnitt des Pakets (Daten.lua). Gibt es RH.Abschnitt (Entpacken.lua, Schema 3), geht der Zugriff darueber, damit gepackte
-- Abschnitte (z. B. auftraege) beim ersten Gebrauch entpackt werden; sonst direkt aus RH.daten (Schema 2).
function GB.Daten(name)
  if type(RH.Abschnitt) == "function" then
    local ok, wert = pcall(RH.Abschnitt, name)
    if ok then
      return wert
    end
    return nil
  end
  local d = RH.daten
  if type(d) ~= "table" then
    return nil
  end
  return d[name]
end

-- Im Kampf wird nichts gebaut und nichts gezeichnet (Kampfregel).
function GB.Kampf()
  if InCombatLockdown then
    local ok, ja = pcall(InCombatLockdown)
    if ok and ja then
      return true
    end
  end
  return RH.grobImKampf == true
end

-- Hex aus der Farbtabelle als r, g, b, a fuer Flaechen und Tooltipzeilen: GB.Faerbe(t, GB.RGBA(GB.GOLD, 0.2)).
function GB.RGBA(hex, a)
  local r, g, b = GB.FarbeRGB(hex)
  return r, g, b, a or 1
end

-- Eine eigene Zeile im GameTooltip in einer Farbe der Tabelle (umbruch: lange Zeile umbrechen).
function GB.TippZeile(text, hex, umbruch)
  if GameTooltip and GameTooltip.AddLine then
    local r, g, b = GB.FarbeRGB(hex or GB.WEISS)
    GameTooltip:AddLine(text, r, g, b, umbruch)
  end
end

-- Erste Zeile eines eigenen Tooltips (GameTooltip:SetText) in einer Farbe der Tabelle (Vorgabe GB.WEISS), mit Umbruch.
function GB.TippText(text, hex)
  if GameTooltip and GameTooltip.SetText then
    local r, g, b = GB.FarbeRGB(hex or GB.WEISS)
    GameTooltip:SetText(text, r, g, b, 1, true)
  end
end

-- Die Tabellenfarbe zu einem Schriftobjekt des Clients: "Normal" (Spielgold) -> GB.GOLD, "Disable" (grau) -> GB.GRAU, sonst GB.WEISS.
function GB.SchriftFarbe(vorlage)
  vorlage = tostring(vorlage or "")
  if string.find(vorlage, "^GameFontNormal") then
    return GB.GOLD
  elseif string.find(vorlage, "^GameFontDisable") then
    return GB.GRAU
  end
  return GB.WEISS
end

-- Textfarbe eines Schriftfelds selbst setzen: Die Schriftobjekte des Clients bringen eigene Farben mit (GameFontNormal ist das
-- Spielgold); wer nichts setzt, bekommt Client-Farben statt der Tabelle.
function GB.SetzeFarbe(fs, hex)
  if fs and fs.SetTextColor then
    fs:SetTextColor(GB.FarbeRGB(hex))
  end
end

-- Schriftobjekt wechseln und die Farbe der Tabelle setzen (SetFontObject bringt die Farbe des Objekts mit).
function GB.SetzeSchrift(fs, vorlage, hex)
  if not fs then
    return
  end
  fs:SetFontObject(vorlage)
  GB.SetzeFarbe(fs, hex or GB.SchriftFarbe(vorlage))
end

function GB.Faerbe(textur, r, g, b, a)
  if textur.SetColorTexture then
    textur:SetColorTexture(r, g, b, a)
  else
    textur:SetTexture(r, g, b, a)
  end
end

-- Geld im GROB-Fenster und in Tooltips: die eine Geldregel aus Kern.lua (RH.Geld, D-G3), mit Muenzbildern. Es gibt nur diese drei:
--   GB.Geld(kupfer)       Regel: "893g 48s", "17s 61c", "46c" (ab 1 g ohne Kupfer)
--   GB.GeldGenau(kupfer)  bis aufs Kupfer, wo Rob danach handelt (Limit, Einstellpreis, Gebuehr, Stufe, Kosten eines Kaufs)
--   GB.Kurz(kupfer)       ab 100 g ganzes Gold ("893g"): nur Achsen, Graphlegende und kleine Zeile einer Kennzahl
-- Keine Ansicht formatiert Geld selbst. Ohne Kern.lua (nur in Tests denkbar) ein einfacher Rueckfall.
local function Muenzen(kupfer, art)
  if RH.Geld then
    return RH.Geld(kupfer, art, true)
  end
  kupfer = tonumber(kupfer)
  if not kupfer then
    return "-"
  end
  return tostring(math.floor(kupfer / 10000)) .. "g"
end

function GB.Geld(kupfer)
  return Muenzen(kupfer, "regel")
end

function GB.GeldGenau(kupfer)
  return Muenzen(kupfer, "genau")
end

function GB.Kurz(kupfer)
  return Muenzen(kupfer, "kurz")
end

-- Sekunden als "12 Min." oder "1 Std. 5 Min.".
function GB.Dauer(sekunden)
  local m = math.floor((tonumber(sekunden) or 0) / 60)
  if m < 60 then
    return RH.LF("minuten", m)
  end
  local h = math.floor(m / 60)
  return RH.LF("stunden_minuten", h, m - h * 60)
end

-- Zeitpunkt als "14:05" (heute) oder "01.12. 14:05".
function GB.Wann(t)
  t = tonumber(t)
  if not t or t <= 0 then
    return "-"
  end
  if date("%d.%m.%Y", t) == date("%d.%m.%Y") then
    return date("%H:%M", t)
  end
  return date("%d.%m. %H:%M", t)
end

-- "2026-12-07" als "07.12."; anderes bleibt, wie es ist.
function GB.Datum(text)
  if type(text) ~= "string" then
    return ""
  end
  local _, m, d = string.match(text, "^(%d%d%d%d)%-(%d%d)%-(%d%d)")
  if m and d then
    return d .. "." .. m .. "."
  end
  return text
end

function GB.ItemIcon(item)
  local bild = nil
  if item and C_Item and C_Item.GetItemIconByID then
    local ok, b = pcall(C_Item.GetItemIconByID, item)
    if ok then
      bild = b
    end
  end
  return bild or GB.FRAGEZEICHEN
end

-- Qualitaetsfarbe: vom Client, sonst aus dem Paket (q), sonst weiss.
function GB.ItemFarbe(item, q)
  local qual = nil
  if item and C_Item and C_Item.GetItemQualityByID then
    local ok, x = pcall(C_Item.GetItemQualityByID, item)
    if ok then
      qual = GB.Klar(x)
    end
  end
  if type(qual) ~= "number" then
    qual = tonumber(q)
    if qual == 0 then
      qual = nil              -- das Paket schreibt fehlende Qualitaet als 0; nicht grau zeigen
    end
  end
  return GB.QUALITAET[qual or 1] or GB.QUALITAET[1]
end

-- Name vom Client (passt zur Sprache des Clients). Zweiter Rueckgabewert: false, wenn der Client ihn noch nicht kennt;
-- dann gilt vorgabe (Name aus dem Paket) oder "Item 123", und der Client wird gebeten, ihn zu laden.
function GB.ItemName(item, vorgabe)
  local name = nil
  if item and C_Item and C_Item.GetItemNameByID then
    local ok, n = pcall(C_Item.GetItemNameByID, item)
    if ok then
      name = GB.Klar(n)
    end
  end
  if type(name) == "string" and name ~= "" then
    return name, true
  end
  RH.namenAngefragt = RH.namenAngefragt or {}
  if item and not RH.namenAngefragt[item] and C_Item and C_Item.RequestLoadItemDataByID then
    RH.namenAngefragt[item] = true
    pcall(C_Item.RequestLoadItemDataByID, item)
  end
  if type(vorgabe) == "string" and vorgabe ~= "" then
    return vorgabe, false
  end
  return "Item " .. tostring(item or "?"), false
end

-- Hat der Companion etwas uebersehen? Direkt nach einem /reload kann er die eben geschriebenen SavedVariables noch nicht gelesen
-- haben: die geladene Daten.lua ist von vorher, ihre Quittung kennt die Eintraege der letzten Sitzung nie. Auffaellig ist erst ein
-- Eintrag, der schon beim VORIGEN Laden in der Ablage stand (die Datei lag also seit damals auf der Platte), wenn die vorige Sitzung
-- mindestens GB.UNGESEHEN_AB lang war (so lange hatte der Companion Zeit). Ohne vorige Ladezeit (erstes Laden nach einem Update):
-- ruhig. Ist der Companion ganz weg, wird die Daten.lua alt; das meldet `alt`.
GB.UNGESEHEN_AB = 5 * 60

local function Ungesehen()
  local nr = tonumber(RH.nrBeimLaden) or 0
  local quittung = 0
  if RH.quittungGilt ~= false then
    quittung = tonumber(GB.Daten("quittung")) or 0
  end
  local vorher = tonumber(RH.geladenVorher)
  if nr <= 0 or quittung >= nr or not vorher then
    return false
  end
  local geladen = tonumber(RH.geladenUm) or time()
  if geladen - vorher < GB.UNGESEHEN_AB then
    return false
  end
  local db = RobsHandelDB
  for _, e in ipairs(type(db) == "table" and type(db.eintraege) == "table" and db.eintraege or {}) do
    if type(e) == "table" and (tonumber(e.nr) or 0) > quittung and tonumber(e.zeit) and tonumber(e.zeit) < vorher then
      return true
    end
  end
  return false
end

-- Alter der Companion-Daten, eine Quelle fuer die Fusszeile (GB.StandText) und die Statuszeile der Uebersicht (GrobKopf.lua):
-- { erzeugt = Zeit des Pakets (0: kein Paket), alt = true, wenn aelter als GB.ALT_AB, ungesehen = true, wenn der Companion Eintraege
--   nicht quittiert hat, die er laengst haette lesen koennen (siehe Ungesehen) }.
function GB.CompanionLage()
  local erzeugt = tonumber(GB.Daten("erzeugt")) or 0
  if erzeugt <= 0 then
    return { erzeugt = 0, alt = false, ungesehen = false }
  end
  return { erzeugt = erzeugt, alt = time() - erzeugt > GB.ALT_AB, ungesehen = Ungesehen() }
end

-- Der Stand der Daten des Companions fuer Fusszeile und Kopf: "Stand 14:05 · /reload holt neue Daten".
-- Ohne Paket ein ruhiger Satz ohne Hinweis auf ein fehlendes Programm (Stufe 0, Gruppe C).
function GB.StandText()
  local lage = GB.CompanionLage()
  local erzeugt = lage.erzeugt
  if erzeugt <= 0 then
    return GB.Farbig(GB.GRAU, L["stand_ohne"])
  end
  local farbe = GB.GRUEN
  local zusatz = ""
  if lage.alt then
    farbe = GB.GELB
    zusatz = " (" .. L["stand_alt"] .. ")"
  end
  return GB.Farbig(farbe, RH.LF("stand", GB.Wann(erzeugt)) .. zusatz) .. GB.Farbig(GB.GRAU, " · " .. L["stand_reload"])
end

-- ---------------------------------------------------------------------------
-- Bausteine mit Rahmen (nur beim Bauen aufrufen)
-- ---------------------------------------------------------------------------

-- Dunkler Grund wie beim AH-Fenster.
function GB.BaueGrund(f, a)
  local grund = f:CreateTexture(nil, "BACKGROUND")
  grund:SetAllPoints(f)
  GB.Faerbe(grund, GB.RGBA(GB.HINTERGRUND, a or 0.92))
  return grund
end

-- Kopf: grosses "GROB" und daneben der Untertitel (D13 offen: bis dahin der offizielle Name).
function GB.BaueKopf(f)
  local kopf = {}
  kopf.titel = f:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
  GB.SetzeFarbe(kopf.titel, GB.GOLD)
  kopf.titel:SetPoint("TOPLEFT", f, "TOPLEFT", 12, -10)
  kopf.titel:SetText(L["titel"])
  kopf.untertitel = f:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  kopf.untertitel:SetPoint("BOTTOMLEFT", kopf.titel, "BOTTOMRIGHT", 10, 1)
  kopf.untertitel:SetJustifyH("LEFT")
  kopf.untertitel:SetText(L["untertitel"])
  local linie = f:CreateTexture(nil, "ARTWORK")
  linie:SetHeight(1)
  linie:SetPoint("TOPLEFT", f, "TOPLEFT", 8, -36)
  linie:SetPoint("TOPRIGHT", f, "TOPRIGHT", -8, -36)
  GB.Faerbe(linie, GB.RGBA(GB.GOLD, 0.25))
  kopf.linie = linie
  return kopf
end

function GB.SetzeUntertitel(kopf, text)
  if kopf and kopf.untertitel then
    kopf.untertitel:SetText(text or "")
  end
end

-- Ein Textfeld, links oben ausgerichtet; Lage setzt der Aufrufer.
function GB.BaueText(eltern, vorlage)
  local t = eltern:CreateFontString(nil, "OVERLAY", vorlage or "GameFontHighlightSmall")
  t:SetJustifyH("LEFT")
  t:SetJustifyV("TOP")
  GB.SetzeFarbe(t, GB.SchriftFarbe(vorlage))           -- Schriftobjekte faerben selbst: immer die Farbe der Tabelle setzen
  return t
end

-- Titel eines Abschnitts (GB.GOLD ausdruecklich gesetzt, nicht das Spielgold von GameFontNormal).
function GB.BaueAbschnitt(eltern, text)
  local t = GB.BaueText(eltern, "GameFontNormal")
  GB.SetzeFarbe(t, GB.GOLD)
  t:SetText(text or "")
  return t
end

-- Ruhiger Text fuer "leer" oder "kommt" (grau).
function GB.BaueLeer(eltern)
  local t = GB.BaueText(eltern, "GameFontDisableSmall")
  return t
end

-- Ein flacher Knopf mit Text (Navigation links, Reiter oben). k.wahl ist die Markierung des gewaehlten Knopfs.
function GB.BaueKnopf(eltern, breite, hoehe, klick)
  local k = CreateFrame("Button", nil, eltern)
  k:SetSize(breite, hoehe)
  k.wahl = k:CreateTexture(nil, "BACKGROUND")
  k.wahl:SetAllPoints(k)
  GB.Faerbe(k.wahl, GB.RGBA(GB.GOLD, 0.20))
  k.wahl:Hide()
  local hell = k:CreateTexture(nil, "HIGHLIGHT")
  hell:SetAllPoints(k)
  GB.Faerbe(hell, GB.RGBA(GB.WEISS, 0.08))
  k.text = k:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(k.text, GB.WEISS)
  k.text:SetPoint("LEFT", k, "LEFT", 8, 0)
  k.text:SetPoint("RIGHT", k, "RIGHT", -4, 0)
  k.text:SetJustifyH("LEFT")
  if k.text.SetWordWrap then
    k.text:SetWordWrap(false)
  end
  k:SetScript("OnClick", function(self)
    RH.Sicher("GROB Knopf", klick, self)
  end)
  return k
end

function GB.WaehleKnopf(k, an)
  if an then
    k.wahl:Show()
    GB.SetzeSchrift(k.text, "GameFontNormalSmall", GB.GOLD)
  else
    k.wahl:Hide()
    GB.SetzeSchrift(k.text, "GameFontHighlightSmall", GB.WEISS)
  end
end

local function ZeigeItemTooltip(z)
  if not z.item or not GameTooltip then
    return
  end
  GameTooltip:SetOwner(z, "ANCHOR_RIGHT")
  if GameTooltip.SetItemByID then
    GameTooltip:SetItemByID(z.item)
  else
    GameTooltip:SetHyperlink("item:" .. z.item)
  end
  if type(z.tipp) == "string" and z.tipp ~= "" and GameTooltip.AddLine then
    GB.TippZeile(z.tipp, GB.WEISS, true)
  end
  local spark = GB.SparkTippOhneBild(z)
  if spark and GameTooltip.AddLine then
    GB.TippZeile(spark, GB.WEISS, true)
  end
  if z.itemKlick and RH.Grob and type(RH.Grob.ItemKlick) == "function" and GameTooltip.AddLine then
    GB.TippZeile(T("klick_hinweis"), GB.GRAU, true)
  end
  GameTooltip:Show()
end

-- Eine Itemzeile: Icon, Name (Qualitaetsfarbe), Menge, rechts Geld oder ein Wort. Zeigen ueber GB.FuelleItemZeile.
function GB.BaueItemZeile(eltern, breite, hoehe)
  local z = CreateFrame("Button", nil, eltern)
  z:SetSize(breite, hoehe)
  z.breite, z.hoehe = breite, hoehe
  local hell = z:CreateTexture(nil, "HIGHLIGHT")
  hell:SetAllPoints(z)
  GB.Faerbe(hell, GB.RGBA(GB.WEISS, 0.08))
  z.icon = z:CreateTexture(nil, "ARTWORK")
  z.icon:SetSize(hoehe - 4, hoehe - 4)
  z.icon:SetPoint("LEFT", z, "LEFT", 2, 0)
  z.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
  z.rechts = z:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(z.rechts, GB.WEISS)
  z.rechts:SetPoint("RIGHT", z, "RIGHT", -4, 0)
  z.rechts:SetJustifyH("RIGHT")
  z.name = z:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(z.name, GB.WEISS)
  z.name:SetPoint("LEFT", z.icon, "RIGHT", 6, 0)
  z.name:SetPoint("RIGHT", z.rechts, "LEFT", -6, 0)
  z.name:SetJustifyH("LEFT")
  if z.name.SetWordWrap then
    z.name:SetWordWrap(false)
  end
  z:SetScript("OnEnter", function(self)
    RH.Sicher("GROB Tooltip", ZeigeItemTooltip, self)
  end)
  z:SetScript("OnLeave", function()
    if GameTooltip then
      GameTooltip:Hide()
    end
  end)
  -- Klick auf die Zeile: RH.Grob.ItemKlick (AH offen: im AH suchen, sonst Marktprofil). Ohne Grob.ItemKlick tut der Klick nichts
  -- (wie bisher). Ein Bereich mit eigener Auswahl setzt sein eigenes OnClick und ersetzt diesen Klick.
  z.itemKlick = true
  z:SetScript("OnClick", function(self)
    RH.Sicher("GROB Item-Klick", GB.ItemKlick, self.item)
  end)
  z:Hide()
  return z
end

-- t = { item, name (Vorgabe aus dem Paket), q, menge, kupfer, wort, tipp, spark } oder nil (Zeile aus).
-- Gibt false zurueck, wenn der Client den Namen noch nicht kannte (der Aufrufer kann spaeter neu zeichnen).
-- Hat die Zeile einen Preisgraphen (GB.BaueZeilenSpark), zeigt sie ihn neben dem Namen, wenn der Name daneben ganz Platz hat;
-- t.spark = false schaltet ihn fuer diese Zeile aus.
function GB.FuelleItemZeile(z, t)
  if type(t) ~= "table" then
    z.item, z.tipp = nil, nil
    if z.spark then
      GB.FuelleSparkline(z.spark, nil)
    end
    z:Hide()
    return true
  end
  local item = tonumber(t.item)
  if item and item <= 0 then
    item = nil
  end
  z.item = item
  z.tipp = t.tipp
  GB.SetzeIcon(z.icon, item)
  local name, geladen = GB.ItemName(item, t.name)
  local links = GB.Farbig(GB.ItemFarbe(item, t.q), name)
  if tonumber(t.menge) and tonumber(t.menge) > 0 then
    links = tostring(t.menge) .. "x " .. links
  end
  z.name:SetText(links)
  local rechts = {}
  if type(t.wort) == "string" and t.wort ~= "" then
    table.insert(rechts, GB.Farbig(GB.GOLD, t.wort))
  end
  if tonumber(t.kupfer) and tonumber(t.kupfer) > 0 then
    table.insert(rechts, GB.Geld(t.kupfer))
  end
  z.rechts:SetText(table.concat(rechts, "  "))
  z:Show()
  if z.spark then
    local d = nil
    if t.spark ~= false then
      d = GB.Verlauf(item)
    end
    GB.FuelleSparkNeben(z.spark, d, z.name, GB.NamenZelle(z))
  end
  return geladen
end

-- ---------------------------------------------------------------------------
-- Ein Fenster (02.12.2026, doku\Ein-Fenster-Layouts-2026-12-02.md Abschnitt 3 bis 5): gemeinsame Bausteine fuer Marktprofil,
-- Vorrat, Kaufliste und Verkaufschancen. Signaturen (andere Module duerfen sie nutzen):
--   GB.Aktion(name) -> Text      name: im_ah_suchen | preisverlauf | limit_aendern | liste_scannen | zur_kaufliste | zurueck
--   GB.Kurz(kupfer) -> Text      Geld, ab 100 g ganzes Gold (Achsen, Legende, kleine Zeile einer Kennzahl; oben bei GB.Geld)
--   GB.Alter(t) -> Text          "vor 15 Std."
--   GB.SetzeIcon(textur, item)   echtes Icon, sonst das feste Fragezeichen an derselben Stelle
--   GB.ItemKlick(item) -> bool   RH.Grob.ItemKlick(item), wenn es das gibt (sonst nichts, wie bisher)
--   GB.Status(art, text) -> Text Marke mit Symbol und Wort (art: ok, nein, warten, alt, fehlt, live, abgleich, teil); nie nur Farbe
--   GB.BaueAktion(eltern, name, klick, breite) / GB.SetzeAktion(k, an, grund)
--   GB.BaueTippText(eltern, vorlage) -> text, halter   eine Zeile, abgeschnitten mit "…"; Maus darueber zeigt den ganzen Text
--   GB.BestandText(t) -> Text    t = { da, unterwegs, min, ziel, max }: "6 da · 2 unterwegs · Mindest 4 · Ziel 10"
--   GB.BaueBestandBalken(eltern, breite, textUnten) / GB.FuelleBestandBalken(b, t) -> Text
--   GB.Achse(kupfer) -> Text     Achsenbeschriftung, dasselbe wie GB.Kurz; GB.TagText(ab, n) -> "19.11."
--   GB.BaueVerlauf(eltern, breite, hoehe, tage) / GB.ZeichneVerlauf(v, t) -> "balken" | "punkt" | "leer"
--   GB.DreiBetraegeTexte(einsatz, erloes, gewinn) -> e, r, g (drei getrennte Texte, nie verrechnet; "gewinn" ist das Potenzial)
--   GB.BaueDreiBetraege(eltern, breite) / GB.FuelleDreiBetraege(b, einsatz, erloes, gewinn, hinweis)
-- ---------------------------------------------------------------------------

function GB.Aktion(name)
  return T("aktion_" .. tostring(name))
end

function GB.Alter(t)
  t = tonumber(t)
  if not t or t <= 0 then
    return ""
  end
  local d = math.max(0, time() - t)
  if d < 60 then
    return T("alter_jetzt")
  elseif d < 3600 then
    return TF("alter_min", math.floor(d / 60))
  elseif d < 86400 then
    return TF("alter_std", math.floor(d / 3600))
  end
  return TF("alter_tage", math.floor(d / 86400))
end

-- Das Icon springt nicht: solange der Client das Item nicht kennt, steht das Fragezeichen an derselben Stelle (gleiche Groesse).
function GB.SetzeIcon(textur, item)
  if not textur then
    return
  end
  local bild = GB.FRAGEZEICHEN
  if tonumber(item) and tonumber(item) > 0 then
    bild = GB.ItemIcon(tonumber(item)) or GB.FRAGEZEICHEN
  end
  textur:SetTexture(bild)
end

function GB.ItemKlick(item)
  item = tonumber(item)
  if not item or item <= 0 then
    return false
  end
  if RH.Grob and type(RH.Grob.ItemKlick) == "function" then
    RH.Grob.ItemKlick(item)
    return true
  end
  return false
end

-- Statusmarken: Symbol (Textur im Text) plus Wort in Farbe. Ohne Symbol steht nur das Wort; nie nur eine Farbe.
-- Das Symbol kommt beim Aufruf aus dem Symbolsatz (GB.Sym("zustand_<art>", 0), GrobSymbole.lua laedt nach dieser Datei); die Pfade
-- hier sind nur der Rueckfall, solange es ihn nicht gibt.
GB.STATUS = {
  ok = { GB.GRUEN, "Interface\\RaidFrame\\ReadyCheck-Ready" },
  nein = { GB.ROT, "Interface\\RaidFrame\\ReadyCheck-NotReady" },
  warten = { GB.GELB, "Interface\\RaidFrame\\ReadyCheck-Waiting" },
  alt = { GB.GELB },
  fehlt = { GB.GRAU },
  live = { GB.GRUEN },
  abgleich = { GB.GELB },
  teil = { GB.GELB },
}

-- Zeichen im Fenstertext: die Spielschrift (Friz Quadrata) hat keine Haken, Kreuze, Uhren, Pausenzeichen und Rahmenlinien aus Unicode (leere Kaestchen im Spiel).
-- Statt Unicode kleine Texturen des Clients, so hoch wie die Schrift (Test tests\test_schriftzeichen_addon.py). Nur fuer Flaechen
-- im Fenster und Tooltips, nie fuer Chat oder Eingabefelder (dort GB.SymboleAlsText).
-- Seit S13 kommen die Symbole beim Aufruf aus dem einen Symbolsatz ("zustand_ok", "zustand_nein", "zustand_alt" ueber GB.Sym und
-- GB.SymText); GB.SYM_* und die beiden Tabellen sind nur noch der Rueckfall (und GB.SYM_OK fuer GrobAH.lua).
GB.SYM_OK = "|TInterface\\RaidFrame\\ReadyCheck-Ready:0|t"
GB.SYM_NEIN = "|TInterface\\RaidFrame\\ReadyCheck-NotReady:0|t"
GB.SYM_ALT = "|TInterface\\Icons\\INV_Misc_PocketWatch_01:0:0:0:0:64:64:5:59:5:59|t"   -- Taschenuhr ohne Rand

local SYMBOLE = { ok = GB.SYM_OK, nein = GB.SYM_NEIN, alt = GB.SYM_ALT }
local SYMBOLE_TEXT = { ok = "+", nein = "x", alt = "~" }

-- Symbol "zustand_<name>" aus dem Symbolsatz, beim Aufruf nachgeschlagen; nil, wenn es den Satz oder den Begriff nicht gibt.
local function ZustandSym(name)
  if type(GB.Sym) == "function" then
    local ok, s = pcall(GB.Sym, "zustand_" .. tostring(name), 0)
    if ok and type(s) == "string" and s ~= "" then
      return s
    end
  end
  return nil
end

local function ZustandSymText(name)
  if type(GB.SymText) == "function" then
    local ok, s = pcall(GB.SymText, "zustand_" .. tostring(name))
    if ok and type(s) == "string" and s ~= "" then
      return s
    end
  end
  return nil
end

-- Sprachtexte schreiben "{ok}", "{nein}", "{alt}"; GB.Symbole macht daraus die Symbole. Unbekannte Namen bleiben stehen.
function GB.Symbole(text)
  if type(text) ~= "string" then
    return text
  end
  return (string.gsub(text, "{(%a+)}", function(name)
    if SYMBOLE[name] then
      return ZustandSym(name) or SYMBOLE[name]
    end
  end))
end

-- Dasselbe fuer Chat und Eingabefelder: schlichte ASCII-Zeichen statt Texturen.
function GB.SymboleAlsText(text)
  if type(text) ~= "string" then
    return text
  end
  return (string.gsub(text, "{(%a+)}", function(name)
    if SYMBOLE_TEXT[name] then
      return ZustandSymText(name) or SYMBOLE_TEXT[name]
    end
  end))
end

function GB.Status(art, text)
  local s = GB.STATUS[art] or GB.STATUS.fehlt
  if type(text) ~= "string" or text == "" then
    text = T("status_" .. tostring(art))
  end
  local symbol = ZustandSym(art)
  if symbol then
    symbol = symbol .. " "
  elseif s[2] then
    symbol = "|T" .. s[2] .. ":0|t "
  else
    symbol = ""
  end
  return symbol .. GB.Farbig(s[1], text)
end

-- Ein Knopf mit einem der festen Aktionswoerter. grund: warum er gerade nicht geht (Tooltip).
function GB.BaueAktion(eltern, name, klick, breite)
  local k = GB.BaueKnopf(eltern, breite or 96, 20, klick)
  local rand = k:CreateTexture(nil, "BORDER")
  rand:SetAllPoints(k)
  GB.Faerbe(rand, GB.RGBA(GB.GOLD, 0.10))
  k.text:ClearAllPoints()
  k.text:SetPoint("LEFT", k, "LEFT", 4, 0)
  k.text:SetPoint("RIGHT", k, "RIGHT", -4, 0)
  k.text:SetJustifyH("CENTER")
  k.text:SetText(GB.Aktion(name))
  k.aktion = name
  k:SetScript("OnEnter", function(self)
    if GameTooltip and type(self.grund) == "string" and self.grund ~= "" then
      GameTooltip:SetOwner(self, "ANCHOR_TOP")
      GB.TippText(self.grund)
      GameTooltip:Show()
    end
  end)
  k:SetScript("OnLeave", function()
    if GameTooltip then
      GameTooltip:Hide()
    end
  end)
  return k
end

function GB.SetzeAktion(k, an, grund)
  if not k then
    return
  end
  k.grund = grund
  if an then
    k:Enable()
    GB.SetzeSchrift(k.text, "GameFontHighlightSmall", GB.WEISS)
  else
    k:Disable()
    GB.SetzeSchrift(k.text, "GameFontDisableSmall", GB.GRAU)
  end
end

-- Eine Textzeile, die nie umbricht und nie ueberlappt: zu lang -> "…", der ganze Text im Tooltip. Der Aufrufer setzt Lage und
-- Breite am halter (z. B. TOPLEFT und TOPRIGHT); gezeigt wird mit text:SetText.
function GB.BaueTippText(eltern, vorlage)
  local h = CreateFrame("Frame", nil, eltern)
  h:SetHeight(12)
  h:EnableMouse(true)
  local t = h:CreateFontString(nil, "OVERLAY", vorlage or "GameFontHighlightSmall")
  GB.SetzeFarbe(t, GB.SchriftFarbe(vorlage))
  t:SetAllPoints(h)
  t:SetJustifyH("LEFT")
  if t.SetWordWrap then
    t:SetWordWrap(false)
  end
  h:SetScript("OnEnter", function(self)
    local text = t:GetText()
    local gekuerzt = true
    if t.IsTruncated then
      gekuerzt = t:IsTruncated()
    end
    if GameTooltip and gekuerzt and type(text) == "string" and text ~= "" then
      GameTooltip:SetOwner(self, "ANCHOR_TOP")
      GB.TippText(text)
      GameTooltip:Show()
    end
  end)
  h:SetScript("OnLeave", function()
    if GameTooltip then
      GameTooltip:Hide()
    end
  end)
  t.halter = h
  return t, h
end

-- ---------------------------------------------------------------------------
-- Vorratsbalken (3.3): Skala = max(da + unterwegs, Mindest, Ziel); da voll, unterwegs heller, Striche bei Mindest und Ziel.
-- Farbe rot unter Mindest, gelb unter Ziel, sonst gruen - und immer der Text dazu.
-- ---------------------------------------------------------------------------

local function Ganz(x)
  x = tonumber(x)
  if not x then
    return 0
  end
  return math.max(0, math.floor(x + 0.5))
end

function GB.BestandText(t)
  t = type(t) == "table" and t or {}
  local teile = { TF("bestand_da", Ganz(t.da)), TF("bestand_unterwegs", Ganz(t.unterwegs)) }
  if Ganz(t.min) > 0 then
    table.insert(teile, TF("bestand_mindest", Ganz(t.min)))
  end
  if Ganz(t.ziel) > 0 then
    table.insert(teile, TF("bestand_ziel", Ganz(t.ziel)))
  end
  return table.concat(teile, " · ")
end

function GB.BaueBestandBalken(eltern, breite, textUnten)
  local b = CreateFrame("Frame", nil, eltern)
  b:SetSize(breite, 8)
  b.breite = breite
  b.grund = b:CreateTexture(nil, "BACKGROUND")
  b.grund:SetAllPoints(b)
  GB.Faerbe(b.grund, GB.RGBA(GB.WEISS, 0.10))
  b.da = b:CreateTexture(nil, "ARTWORK")
  b.da:SetPoint("TOPLEFT", b, "TOPLEFT", 0, 0)
  b.da:SetPoint("BOTTOMLEFT", b, "BOTTOMLEFT", 0, 0)
  b.weg = b:CreateTexture(nil, "ARTWORK")
  b.weg:SetPoint("TOPLEFT", b.da, "TOPRIGHT", 0, 0)
  b.weg:SetPoint("BOTTOMLEFT", b.da, "BOTTOMRIGHT", 0, 0)
  b.min = b:CreateTexture(nil, "OVERLAY")
  b.min:SetSize(2, 12)
  GB.Faerbe(b.min, GB.RGBA(GB.WEISS, 0.9))
  b.ziel = b:CreateTexture(nil, "OVERLAY")
  b.ziel:SetSize(2, 12)
  GB.Faerbe(b.ziel, GB.RGBA(GB.GOLD, 1))
  b.text = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(b.text, GB.WEISS)
  b.text:SetJustifyH("LEFT")
  if b.text.SetWordWrap then
    b.text:SetWordWrap(false)
  end
  if textUnten then
    b.text:SetPoint("TOPLEFT", b, "BOTTOMLEFT", 0, -3)
    b.text:SetWidth(breite)
  else
    b.text:SetPoint("LEFT", b, "RIGHT", 6, 0)
  end
  b:Hide()
  return b
end

-- t = { da, unterwegs, min, ziel, max } oder nil (Balken aus). Gibt den Text zurueck.
function GB.FuelleBestandBalken(b, t)
  if type(t) ~= "table" then
    b:Hide()
    return ""
  end
  local da, weg, min, ziel = Ganz(t.da), Ganz(t.unterwegs), Ganz(t.min), Ganz(t.ziel)
  local skala = math.max(da + weg, min, ziel, 1)
  local breite = b.breite or 100
  local function X(n)
    return math.floor(breite * math.min(n, skala) / skala + 0.5)
  end
  b.da:SetWidth(math.max(0.01, X(da)))
  b.weg:SetWidth(math.max(0.01, X(da + weg) - X(da)))
  local farbe = GB.GRUEN
  if min > 0 and da + weg < min then
    farbe = GB.ROT
  elseif ziel > 0 and da + weg < ziel then
    farbe = GB.GELB
  end
  GB.Faerbe(b.da, GB.RGBA(farbe, 0.95))
  GB.Faerbe(b.weg, GB.RGBA(farbe, 0.40))
  if da <= 0 then
    b.da:SetAlpha(0)
  else
    b.da:SetAlpha(1)
  end
  if weg <= 0 then
    b.weg:SetAlpha(0)
  else
    b.weg:SetAlpha(1)
  end
  b.min:ClearAllPoints()
  b.ziel:ClearAllPoints()
  if min > 0 then
    b.min:SetPoint("CENTER", b, "LEFT", math.min(X(min), breite - 1), 0)
    b.min:Show()
  else
    b.min:Hide()
  end
  if ziel > 0 then
    b.ziel:SetPoint("CENTER", b, "LEFT", math.min(X(ziel), breite - 1), 0)
    b.ziel:Show()
  else
    b.ziel:Hide()
  end
  local text = GB.BestandText(t)
  b.text:SetText(text)
  b:Show()
  return text
end

-- ---------------------------------------------------------------------------
-- Preisverlauf (3.1): ein Balken je Tag, beschriftete Achse (Preis je Stueck), Zeitraum, Limitlinie mit Text, sichtbare Luecken,
-- Teiltag heute; ein Wert -> ein Satz mit Wert und Datum; kein Wert -> ein Satz, welche Beobachtung fehlt.
-- ---------------------------------------------------------------------------

local LIMIT_STRICHE = 32
local ACHSE_BREITE = 58            -- links: Achsenwerte nach GB.Kurz ("35g 40s" mit Muenzbildern, "893g")

-- Achsenwert: die Kurzform der Geldregel (Gestaltung-Regeln Abschnitt 5), nicht 0 statt "-".
function GB.Achse(kupfer)
  return GB.Kurz(tonumber(kupfer) or 0)
end

-- "2026-11-19" plus n Tage als "19.11." (Mittag, damit die Sommerzeit nichts verschiebt).
function GB.TagText(ab, n)
  if type(ab) ~= "string" then
    return ""
  end
  local j, m, d = string.match(ab, "^(%d%d%d%d)%-(%d%d)%-(%d%d)")
  if not j then
    return ""
  end
  local ok, t = pcall(time, { year = tonumber(j), month = tonumber(m), day = tonumber(d), hour = 12 })
  if not ok or not t then
    return ""
  end
  return date("%d.%m.", t + (tonumber(n) or 0) * 86400)
end

-- Ein runder Wert unter dem Tief (die Achse beginnt nicht bei 0 und sagt das an): 20,2g -> 18g.
local function Basis(tief)
  if tief <= 0 then
    return 0
  end
  local stufe = 10 ^ math.max(0, math.floor(math.log10(tief)) - 1)
  return math.floor(tief * 0.9 / stufe) * stufe
end

local function ZeigeTagTipp(self)
  if GameTooltip and type(self.tipp) == "string" and self.tipp ~= "" then
    GameTooltip:SetOwner(self, "ANCHOR_TOP")
    GB.TippText(self.tipp)
    GameTooltip:Show()
  end
end

-- Hoehe gesamt: hoehe + 54 (Titel 14, Flaeche, Datumszeile 14, Erklaerung zwei Zeilen). Breite folgt den Ankern des Aufrufers.
function GB.BaueVerlauf(eltern, breite, hoehe, tage)
  local v = CreateFrame("Frame", nil, eltern)
  v:SetSize(breite, hoehe + 54)
  v.breite, v.hoehe, v.tage = breite, hoehe, tage or 14
  v.titel = v:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  v.titel:SetPoint("TOPLEFT", v, "TOPLEFT", 0, 0)
  v.titel:SetJustifyH("LEFT")
  local f = CreateFrame("Frame", nil, v)
  f:SetPoint("TOPLEFT", v, "TOPLEFT", ACHSE_BREITE, -14)
  f:SetPoint("TOPRIGHT", v, "TOPRIGHT", 0, -14)
  f:SetHeight(hoehe)
  local boden = f:CreateTexture(nil, "BACKGROUND")
  boden:SetAllPoints(f)
  GB.Faerbe(boden, GB.RGBA(GB.TIEF, 0.25))
  local grundlinie = f:CreateTexture(nil, "BORDER")
  grundlinie:SetHeight(1)
  grundlinie:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", 0, 0)
  grundlinie:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", 0, 0)
  GB.Faerbe(grundlinie, GB.RGBA(GB.WEISS, 0.35))
  v.flaeche = f
  v.oben = v:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  v.oben:SetPoint("TOPRIGHT", f, "TOPLEFT", -3, 0)
  v.oben:SetJustifyH("RIGHT")
  v.unten = v:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  v.unten:SetPoint("BOTTOMRIGHT", f, "BOTTOMLEFT", -3, 0)
  v.unten:SetJustifyH("RIGHT")
  v.spalten = {}
  for i = 1, v.tage do
    local s = CreateFrame("Frame", nil, f)
    s:SetHeight(hoehe)
    s:EnableMouse(true)
    s.balken = s:CreateTexture(nil, "ARTWORK")
    s.balken:SetPoint("BOTTOMLEFT", s, "BOTTOMLEFT", 0, 0)
    s.balken:SetPoint("BOTTOMRIGHT", s, "BOTTOMRIGHT", 0, 0)
    s.luecke = s:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    s.luecke:SetPoint("BOTTOM", s, "BOTTOM", 0, 1)
    s.luecke:SetText("·")
    s:SetScript("OnEnter", function(self)
      RH.Sicher("GROB Verlauf Tooltip", ZeigeTagTipp, self)
    end)
    s:SetScript("OnLeave", function()
      if GameTooltip then
        GameTooltip:Hide()
      end
    end)
    s:Hide()
    v.spalten[i] = s
  end
  v.striche = {}
  for i = 1, LIMIT_STRICHE do
    local t = f:CreateTexture(nil, "OVERLAY")
    t:SetSize(4, 1)
    GB.Faerbe(t, GB.RGBA(GB.GOLD, 0.95))
    t:Hide()
    v.striche[i] = t
  end
  v.limitText = f:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
  GB.SetzeFarbe(v.limitText, GB.GOLD)
  v.limitText:SetJustifyH("RIGHT")
  v.von = v:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  v.von:SetPoint("TOPLEFT", f, "BOTTOMLEFT", 0, -2)
  v.bis = v:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  v.bis:SetPoint("TOPRIGHT", f, "BOTTOMRIGHT", 0, -2)
  v.bis:SetJustifyH("RIGHT")
  v.erklaerung = v:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  v.erklaerung:SetPoint("TOPLEFT", v, "TOPLEFT", 0, -14 - hoehe - 14)
  v.erklaerung:SetPoint("TOPRIGHT", v, "TOPRIGHT", 0, -14 - hoehe - 14)
  v.erklaerung:SetJustifyH("LEFT")
  v.erklaerung:SetJustifyV("TOP")
  v.satz = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  v.satz:SetPoint("LEFT", f, "LEFT", 8, 0)
  v.satz:SetPoint("RIGHT", f, "RIGHT", -8, 0)
  v.satz:SetJustifyH("CENTER")
  return v
end

-- t = { werte = { [1..n] = Kupfer oder false }, stunden = { [1..n] = Stundenstaende oder nil }, ab = "JJJJ-MM-TT" (erster Tag),
--       n = Zahl der Tage, heute = true (der letzte Tag ist heute), limit = Kupfer oder nil, leer = Satz, wenn es keinen Wert gibt
--       (sonst ein Standardsatz), erklaerung = was ein Balken ist }
-- Gibt die Art zurueck: "balken", "punkt" (ein Wert: Satz mit Wert und Datum) oder "leer".
function GB.ZeichneVerlauf(v, t)
  t = type(t) == "table" and t or {}
  local werte = type(t.werte) == "table" and t.werte or {}
  local stunden = type(t.stunden) == "table" and t.stunden or {}
  local n = math.min(v.tage, math.max(#werte, tonumber(t.n) or 0))
  local tief, hoch, zahl, einzig = nil, nil, 0, nil
  for i = 1, n do
    local w = tonumber(werte[i])
    if w and w > 0 then
      tief = (tief and math.min(tief, w)) or w
      hoch = (hoch and math.max(hoch, w)) or w
      zahl = zahl + 1
      einzig = i
    end
  end
  v.titel:SetText(TF("verlauf_titel", n))
  v.erklaerung:SetText(t.erklaerung or "")
  local function TagName(i)
    if t.heute and i == n then
      return T("verlauf_heute")
    end
    return GB.TagText(t.ab, i - 1)
  end
  for i = 1, LIMIT_STRICHE do
    v.striche[i]:Hide()
  end
  v.limitText:SetText("")
  if zahl <= 1 then
    for i = 1, v.tage do
      v.spalten[i]:Hide()
    end
    v.oben:SetText("")
    v.unten:SetText("")
    v.von:SetText("")
    v.bis:SetText("")
    if zahl == 1 then
      local h = tonumber(stunden[einzig])
      local tag = GB.TagText(t.ab, einzig - 1)          -- im Satz immer das Datum ("am 02.12."), auch fuer heute
      if h then
        v.satz:SetText(TF("verlauf_punkt_n", GB.Geld(werte[einzig]), tag, h))
      else
        v.satz:SetText(TF("verlauf_punkt", GB.Geld(werte[einzig]), tag))
      end
      v.satz:Show()
      return "punkt"
    end
    v.satz:SetText(t.leer or T("verlauf_leer"))
    v.satz:Show()
    return "leer"
  end
  v.satz:Hide()
  local limit = tonumber(t.limit)
  local unten, oben = tief, hoch
  local limitDrin = limit and limit > 0 and limit <= hoch * 3 and limit >= tief / 3
  if limitDrin then
    unten, oben = math.min(unten, limit), math.max(oben, limit)
  end
  local basis = Basis(unten)
  if oben <= basis then
    oben = basis + 1
  end
  local breite = v.flaeche:GetWidth()
  if not breite or breite <= 0 then
    breite = v.breite - ACHSE_BREITE
  end
  local hoehe = v.hoehe
  local abstand = 2
  local sb = math.max(2, math.floor((breite - (n - 1) * abstand) / n))
  for i = 1, v.tage do
    local s = v.spalten[i]
    if i <= n then
      s:ClearAllPoints()
      s:SetPoint("BOTTOMLEFT", v.flaeche, "BOTTOMLEFT", (i - 1) * (sb + abstand), 0)
      s:SetWidth(sb)
      local w = tonumber(werte[i])
      local h = tonumber(stunden[i])
      if w and w > 0 then
        s.balken:SetHeight(math.max(2, math.floor((w - basis) / (oben - basis) * hoehe + 0.5)))
        if t.heute and i == n then
          local teil = h and h < 24
          GB.Faerbe(s.balken, GB.RGBA(GB.GOLD, (teil and 0.5) or 0.9))
        else
          GB.Faerbe(s.balken, GB.RGBA(GB.BLAU, 0.85))           -- Preislinie der Seite: --blau
        end
        s.balken:Show()
        s.luecke:Hide()
        if h then
          s.tipp = TF("verlauf_tag_n", TagName(i), GB.Geld(w), h)
        else
          s.tipp = TF("verlauf_tag", TagName(i), GB.Geld(w))
        end
      else
        s.balken:Hide()
        s.luecke:Show()
        s.tipp = TF("verlauf_luecke", TagName(i))
      end
      s:Show()
    else
      s:Hide()
    end
  end
  v.oben:SetText(GB.Achse(oben))
  v.unten:SetText(GB.Achse(basis))
  v.von:SetText(TagName(1))
  local hn = tonumber(stunden[n])
  if t.heute and hn and hn < 24 then
    v.bis:SetText(TF("verlauf_heute_teil", hn))
  else
    v.bis:SetText(TagName(n))
  end
  if limit and limit > 0 then
    v.limitText:ClearAllPoints()
    if limitDrin then
      local y = math.floor((limit - basis) / (oben - basis) * hoehe + 0.5)
      local schritt = breite / LIMIT_STRICHE
      for i = 1, LIMIT_STRICHE do
        local st = v.striche[i]
        st:ClearAllPoints()
        st:SetPoint("BOTTOMLEFT", v.flaeche, "BOTTOMLEFT", math.floor((i - 1) * schritt), y)
        st:Show()
      end
      if y > hoehe - 12 then
        v.limitText:SetPoint("TOPRIGHT", v.flaeche, "BOTTOMRIGHT", -2, y - 2)
      else
        v.limitText:SetPoint("BOTTOMRIGHT", v.flaeche, "BOTTOMRIGHT", -2, y + 2)
      end
      v.limitText:SetText(TF("verlauf_limit", GB.GeldGenau(limit)))
    else
      v.limitText:SetPoint("TOPRIGHT", v.flaeche, "TOPRIGHT", -2, -2)
      v.limitText:SetText(TF("verlauf_limit_ausser", GB.GeldGenau(limit)))
    end
  end
  return "balken"
end

-- ---------------------------------------------------------------------------
-- Drei Betraege (3.4): Einsatz, erwarteter Nettoerloes, erwartetes Potenzial - getrennt, mit Zeichen und Wort, nie verrechnet.
-- Einsatz weiss mit "-", Erloes grau mit "~", Potenzial mit Vorzeichen und Wort ("+12g Potenzial"; wie die Seite: Potenzial, kein
-- Gewinn - der Parameter heisst aus alter Zeit noch "gewinn"). Unbekannt: "?". (Kein "−"/"≈": die Spielschrift
-- kennt diese Zeichen nicht.)
-- ---------------------------------------------------------------------------

function GB.DreiBetraegeTexte(einsatz, erloes, gewinn)
  local e, r, g = tonumber(einsatz), tonumber(erloes), tonumber(gewinn)
  local unbekannt = GB.Farbig(GB.GRAU, T("betrag_unbekannt"))
  local eText, rText, gText = unbekannt, unbekannt, unbekannt
  if e then
    eText = GB.Farbig(GB.WEISS, "-" .. GB.Kurz(math.abs(e)))
  end
  if r then
    rText = GB.Farbig(GB.GRAU, "~" .. GB.Kurz(r))
  end
  if g then
    if g >= 0 then
      gText = GB.Farbig(GB.GRUEN, "+" .. GB.Kurz(g) .. " " .. T("wort_potenzial"))
    else
      gText = GB.Farbig(GB.ROT, "-" .. GB.Kurz(math.abs(g)) .. " " .. T("wort_potenzial"))
    end
  end
  return eText, rText, gText
end

function GB.BaueDreiBetraege(eltern, breite)
  local b = CreateFrame("Frame", nil, eltern)
  b:SetSize(breite, 38)
  b.zeilen = {}
  local namen = { "betrag_einsatz", "betrag_erloes", "betrag_potenzial" }
  for i = 1, 3 do
    local wort = b:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    wort:SetPoint("TOPLEFT", b, "TOPLEFT", 0, -(i - 1) * 13)
    wort:SetWidth(math.min(140, math.floor(breite * 0.45)))
    wort:SetJustifyH("LEFT")
    wort:SetText(T(namen[i]))
    local wert = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    wert:SetPoint("LEFT", wort, "RIGHT", 4, 0)
    wert:SetPoint("RIGHT", b, "RIGHT", 0, 0)
    wert:SetJustifyH("LEFT")
    if wort.SetWordWrap then
      wort:SetWordWrap(false)
      wert:SetWordWrap(false)
    end
    b.zeilen[i] = { wort = wort, wert = wert }
  end
  b:Hide()
  return b
end

-- hinweis: kurzer Zusatz hinter dem Erloes (z. B. "geschaetzt"); nil = ohne.
function GB.FuelleDreiBetraege(b, einsatz, erloes, gewinn, hinweis)
  local e, r, g = GB.DreiBetraegeTexte(einsatz, erloes, gewinn)
  b.zeilen[1].wert:SetText(e)
  if type(hinweis) == "string" and hinweis ~= "" then
    r = r .. GB.Farbig(GB.GRAU, "  " .. hinweis)
  end
  b.zeilen[2].wert:SetText(r)
  b.zeilen[3].wert:SetText(g)
  b:Show()
  return e, r, g
end

-- ---------------------------------------------------------------------------
-- Kopf der Uebersicht (S1, S6, S7; Paare zu den Bausteinen der Seite, doku\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md 4.2):
--   GB.FarbeRGB(hex) -> r, g, b               "c9a65a" -> 0.79, 0.65, 0.35
--   GB.BaueStatusZeile(eltern, breite) / GB.FuelleStatusZeile(s, t)
--       t = { farbe = "gruen"|"gelb"|"rot"|"grau", links = Text, rechts = Text, tippLinks = Text, tippRechts = Text }
--   GB.BaueKennzahl(eltern, breite) / GB.FuelleKennzahl(k, t)       (Kachel der Seite: Titel, Wert, kleine Zeile)
--       t = { titel, wert, klein, farbe = "gruen"|"gelb"|"rot" (fuer die kleine Zeile), tipp, breite } oder nil (Kachel aus)
--   GB.HilfsWerte(lo, hi, einheit, hoechstens) -> Liste runder Werte (Schritt 1, 2 oder 5 x 10^k Einheiten), wie karten._hilfslinien
--   GB.BaueLinienGraph(eltern, breite, hoehe, o) / GB.ZeichneLinienGraph(g, t) -> Zahl der Reihen mit Linie
--       o = { punkte = hoechstens Punkte je Reihe (30), reihen = hoechstens Reihen (1), maus = Tooltip je Punkt, streifen = Tagesstreifen,
--             hilfslinien = Zahl der Hilfslinien (0) }
--       t = { reihen = { { werte = { Zahl oder false (Luecke) ... }, farbe = { r, g, b }, dicke = 2, punkte = true } ... },
--             n = Zahl der Punkte (sonst die laengste Reihe), streifen = { [i] = { r, g, b, a } oder false },
--             hilfslinien = true (rund, ueber einheit) oder Liste, einheit = 10000, hilfsText = function(wert) (sonst GB.Achse),
--             tipps = { [i] = Text } }
--     Linien mit Line-Objekten (frame:CreateLine; im Forever-Client vorhanden), sonst Stufen aus schmalen Texturen. Alles wird beim
--     Bauen angelegt; Zeichnen setzt nur Lage, Farbe und Sichtbarkeit. Im Kampf oder unsichtbar wartet das Zeichnen (OnShow holt es nach).
-- ---------------------------------------------------------------------------

function GB.FarbeRGB(hex)
  hex = tostring(hex or GB.WEISS)
  local r, g, b = tonumber(string.sub(hex, 1, 2), 16), tonumber(string.sub(hex, 3, 4), 16), tonumber(string.sub(hex, 5, 6), 16)
  return (r or 255) / 255, (g or 255) / 255, (b or 255) / 255
end

local STATUS_FARBE = { gruen = GB.GRUEN, gelb = GB.GELB, rot = GB.ROT, grau = GB.GRAU }

local function ZeigeTextTipp(self)
  if GameTooltip and type(self.tipp) == "string" and self.tipp ~= "" then
    GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
    GB.TippText(self.tipp)
    GameTooltip:Show()
  end
end

local function VersteckeTextTipp()
  if GameTooltip then
    GameTooltip:Hide()
  end
end

-- Eine Zeile: farbiger Punkt, links der Zustand, rechts (rechtsbuendig) z. B. die Versionen; Maus darueber zeigt je Seite eine Erklaerung.
function GB.BaueStatusZeile(eltern, breite)
  local s = CreateFrame("Frame", nil, eltern)
  s:SetSize(breite, 16)
  s.breite = breite
  local grund = s:CreateTexture(nil, "BACKGROUND")
  grund:SetAllPoints(s)
  GB.Faerbe(grund, GB.RGBA(GB.WEISS, 0.04))
  s.punkt = s:CreateTexture(nil, "ARTWORK")
  s.punkt:SetSize(8, 8)
  s.punkt:SetPoint("LEFT", s, "LEFT", 5, 0)
  s.halterRechts = CreateFrame("Frame", nil, s)
  s.halterRechts:SetPoint("TOPRIGHT", s, "TOPRIGHT", 0, 0)
  s.halterRechts:SetPoint("BOTTOMRIGHT", s, "BOTTOMRIGHT", 0, 0)
  s.halterRechts:SetWidth(math.floor(breite * 0.4))
  s.halterRechts:EnableMouse(true)
  s.rechts = s.halterRechts:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(s.rechts, GB.WEISS)
  s.rechts:SetPoint("RIGHT", s.halterRechts, "RIGHT", -5, 0)
  s.rechts:SetPoint("LEFT", s.halterRechts, "LEFT", 5, 0) -- beide Seiten fest: zu langer Text endet mit "…" statt ueber den linken zu laufen
  s.rechts:SetJustifyH("RIGHT")
  s.halterLinks = CreateFrame("Frame", nil, s)
  s.halterLinks:SetPoint("TOPLEFT", s, "TOPLEFT", 0, 0)
  s.halterLinks:SetPoint("BOTTOMRIGHT", s.halterRechts, "BOTTOMLEFT", -6, 0)
  s.halterLinks:EnableMouse(true)
  s.links = s.halterLinks:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(s.links, GB.WEISS)
  s.links:SetPoint("LEFT", s.halterLinks, "LEFT", 18, 0)
  s.links:SetPoint("RIGHT", s.halterLinks, "RIGHT", 0, 0)
  s.links:SetJustifyH("LEFT")
  for _, t in ipairs({ s.links, s.rechts }) do
    if t.SetWordWrap then
      t:SetWordWrap(false)
    end
  end
  for _, h in ipairs({ s.halterLinks, s.halterRechts }) do
    h:SetScript("OnEnter", function(self)
      RH.Sicher("GROB Tooltip", ZeigeTextTipp, self)
    end)
    h:SetScript("OnLeave", VersteckeTextTipp)
  end
  s:Hide()
  return s
end

function GB.FuelleStatusZeile(s, t)
  if type(t) ~= "table" then
    s:Hide()
    return
  end
  local r, g, b = GB.FarbeRGB(STATUS_FARBE[t.farbe] or GB.GRAU)
  GB.Faerbe(s.punkt, r, g, b, 1)
  s.links:SetText(t.links or "")
  s.rechts:SetText(t.rechts or "")
  -- rechts so breit wie der Text (hoechstens 60 % der Zeile), links den Rest
  local w = nil
  if s.rechts.GetUnboundedStringWidth then
    w = s.rechts:GetUnboundedStringWidth()
  elseif s.rechts.GetStringWidth then
    w = s.rechts:GetStringWidth()
  end
  w = tonumber(w) or math.floor(s.breite * 0.4)
  s.halterRechts:SetWidth(math.max(40, math.min(math.floor(s.breite * 0.6), math.floor(w + 12))))
  s.halterLinks.tipp = t.tippLinks
  s.halterRechts.tipp = t.tippRechts
  s:Show()
end

local KENNZAHL_HOCH = 42

function GB.BaueKennzahl(eltern, breite)
  local k = CreateFrame("Frame", nil, eltern)
  k:SetSize(breite, KENNZAHL_HOCH)
  k.hoehe = KENNZAHL_HOCH
  k.breite = breite
  local rand = k:CreateTexture(nil, "BACKGROUND")
  rand:SetAllPoints(k)
  GB.Faerbe(rand, GB.FarbeRGB(GB.RAND))
  local grund = k:CreateTexture(nil, "BORDER")
  grund:SetPoint("TOPLEFT", k, "TOPLEFT", 1, -1)
  grund:SetPoint("BOTTOMRIGHT", k, "BOTTOMRIGHT", -1, 1)
  GB.Faerbe(grund, GB.FarbeRGB(GB.KARTE))
  k.titel = k:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  GB.SetzeFarbe(k.titel, GB.GRAU)
  k.titel:SetPoint("TOPLEFT", k, "TOPLEFT", 8, -4)
  k.wert = k:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  GB.SetzeFarbe(k.wert, GB.WEISS)
  k.wert:SetPoint("TOPLEFT", k.titel, "BOTTOMLEFT", 0, -2)
  k.klein = k:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(k.klein, GB.WEISS)
  k.klein:SetPoint("TOPLEFT", k.wert, "BOTTOMLEFT", 0, -2)
  for _, t in ipairs({ k.titel, k.wert, k.klein }) do
    t:SetWidth(breite - 16)
    t:SetJustifyH("LEFT")
    if t.SetWordWrap then
      t:SetWordWrap(false)
    end
  end
  k:EnableMouse(true)
  k:SetScript("OnEnter", function(self)
    RH.Sicher("GROB Tooltip", ZeigeTextTipp, self)
  end)
  k:SetScript("OnLeave", VersteckeTextTipp)
  k:Hide()
  return k
end

function GB.FuelleKennzahl(k, t)
  if type(t) ~= "table" then
    k.tipp = nil
    k:Hide()
    return
  end
  local breite = tonumber(t.breite)
  if breite and breite > 16 then
    k:SetWidth(breite)
    k.breite = breite
    for _, x in ipairs({ k.titel, k.wert, k.klein }) do
      x:SetWidth(breite - 16)
    end
  end
  k.titel:SetText(t.titel or "")
  k.wert:SetText(t.wert or "")
  local klein = t.klein or ""
  if klein ~= "" then
    klein = GB.Farbig(STATUS_FARBE[t.farbe] or GB.GRAU, klein)
  end
  k.klein:SetText(klein)
  k.tipp = t.tipp
  -- Passt eine Zeile nicht in die Kachel, kuerzt der Client mit "..."; dann stehen Titel, Wert und kleine Zeile voll oben im Tooltip.
  local platz = (tonumber(k.breite) or 0) - 16
  k.gekuerzt = nil
  if platz > 0 then
    for _, x in ipairs({ k.titel, k.wert, k.klein }) do
      if GB.TextBreite(x) > platz + 0.5 then
        k.gekuerzt = true
      end
    end
  end
  if k.gekuerzt then
    local voll = {}
    for _, text in ipairs({ t.titel, t.wert, t.klein }) do
      if type(text) == "string" and text ~= "" then
        table.insert(voll, text)
      end
    end
    if type(t.tipp) == "string" and t.tipp ~= "" then
      table.insert(voll, "")
      table.insert(voll, t.tipp)
    end
    k.tipp = table.concat(voll, "\n")
  end
  k:Show()
end

function GB.HilfsWerte(lo, hi, einheit, hoechstens)
  lo, hi, einheit = tonumber(lo), tonumber(hi), tonumber(einheit) or 1
  hoechstens = tonumber(hoechstens) or 3
  if not lo or not hi or hi <= lo or einheit <= 0 or hoechstens <= 0 then
    return {}
  end
  local spanne = math.max(1, (hi - lo) / einheit)
  local schritt = 1
  for _ = 1, 12 do
    for _, f in ipairs({ 1, 2, 5 }) do
      local s = f * schritt * einheit
      if spanne / (f * schritt) <= 3 then
        local aus = {}
        local w = (math.floor(lo / s) + 1) * s
        while w < hi and #aus < hoechstens do
          if w > lo then
            table.insert(aus, w)
          end
          w = w + s
        end
        return aus
      end
    end
    schritt = schritt * 10
  end
  return {}
end

local GRAPH_RAND = 4               -- Luft oben und unten in der Flaeche (px)
local WEISS_RGB = { GB.FarbeRGB(GB.WEISS) }   -- Rueckfall fuer Reihen und Streifen ohne eigene Farbe (keine Zahl im Code)

function GB.BaueLinienGraph(eltern, breite, hoehe, o)
  o = type(o) == "table" and o or {}
  local P = math.max(2, math.floor(tonumber(o.punkte) or 30))
  local R = math.max(1, math.floor(tonumber(o.reihen) or 1))
  local g = CreateFrame("Frame", nil, eltern)
  g:SetSize(breite, hoehe)
  g.breite, g.hoehe, g.P, g.R = breite, hoehe, P, R
  g.achse = tonumber(o.achse)        -- Platz links ausserhalb der Flaeche fuer die Zahlen der Hilfslinien (der Aufrufer laesst ihn frei)
  g.mitLinie = type(g.CreateLine) == "function"
  g.streifen = {}
  if o.streifen then
    for i = 1, P do
      local t = g:CreateTexture(nil, "BACKGROUND")
      t:Hide()
      g.streifen[i] = t
    end
  end
  g.hilfe = {}
  for i = 1, math.floor(tonumber(o.hilfslinien) or 0) do
    local linie = g:CreateTexture(nil, "BORDER")
    linie:SetHeight(1)
    GB.Faerbe(linie, GB.FarbeRGB(GB.RAND))
    linie:Hide()
    local text = g:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    text:SetJustifyH("LEFT")
    if tonumber(o.achse) then
      text:SetJustifyH("RIGHT")        -- links neben der Flaeche: die Zahl deckt keine Linie zu
      text:SetWidth(math.max(1, tonumber(o.achse) - 4))
    end
    text:Hide()
    g.hilfe[i] = { linie = linie, text = text }
  end
  g.reihen = {}
  for r = 1, R do
    local s = { striche = {}, senkrecht = {}, waagrecht = {}, punkte = {} }
    for i = 1, P do
      if g.mitLinie then
        if i < P then
          local l = g:CreateLine(nil, "ARTWORK")
          l:Hide()
          s.striche[i] = l
        end
      else
        local w = g:CreateTexture(nil, "ARTWORK")
        w:Hide()
        s.waagrecht[i] = w
        if i < P then
          local senk = g:CreateTexture(nil, "ARTWORK")
          senk:Hide()
          s.senkrecht[i] = senk
        end
      end
      local pt = g:CreateTexture(nil, "OVERLAY")
      pt:Hide()
      s.punkte[i] = pt
    end
    g.reihen[r] = s
  end
  g.felder = {}
  if o.maus then
    for i = 1, P do
      local f = CreateFrame("Frame", nil, g)
      f:EnableMouse(true)
      f:SetScript("OnEnter", function(self)
        RH.Sicher("GROB Graph Tooltip", ZeigeTagTipp, self)
      end)
      f:SetScript("OnLeave", VersteckeTextTipp)
      f:Hide()
      g.felder[i] = f
    end
  end
  g:SetScript("OnShow", function(self)
    if self.wartet then
      RH.Sicher("GROB Graph", GB.ZeichneLinienGraph, self, self.wartet)
    end
  end)
  return g
end

-- Sichtbar, solange der Client nicht ausdruecklich "nicht sichtbar" sagt.
local function Sichtbar(g)
  if g.IsVisible then
    local ok, v = pcall(g.IsVisible, g)
    if ok and v == false then
      return false
    end
  end
  return true
end

local function Verstecke(liste)
  for _, x in pairs(liste) do
    x:Hide()
  end
end

-- Eine Reihe: Linien zwischen benachbarten Werten (Luecken brechen die Linie), sonst Stufen; Punkte auf Wunsch.
local function ZeichneReihe(g, s, def, pos, n, sp)
  Verstecke(s.striche)
  Verstecke(s.senkrecht)
  Verstecke(s.waagrecht)
  Verstecke(s.punkte)
  if type(def) ~= "table" then
    return false
  end
  local farbe = type(def.farbe) == "table" and def.farbe or WEISS_RGB
  local r, gr, b, a = tonumber(farbe[1]) or WEISS_RGB[1], tonumber(farbe[2]) or WEISS_RGB[2], tonumber(farbe[3]) or WEISS_RGB[3], tonumber(farbe[4]) or 1
  local dicke = math.max(1, tonumber(def.dicke) or 2)
  local linie = false
  for i = 1, n - 1 do
    if pos[i] and pos[i + 1] then
      linie = true
      if g.mitLinie then
        local l = s.striche[i]
        l:SetStartPoint("BOTTOMLEFT", g, pos[i][1], pos[i][2])
        l:SetEndPoint("BOTTOMLEFT", g, pos[i + 1][1], pos[i + 1][2])
        l:SetThickness(dicke)
        l:SetColorTexture(r, gr, b, a)
        l:Show()
      else
        local mitte = math.floor((pos[i][1] + pos[i + 1][1]) / 2 + 0.5)
        local senk = s.senkrecht[i]
        local y1, y2 = math.min(pos[i][2], pos[i + 1][2]), math.max(pos[i][2], pos[i + 1][2])
        senk:ClearAllPoints()
        senk:SetPoint("BOTTOMLEFT", g, "BOTTOMLEFT", mitte - math.floor(dicke / 2), y1 - math.floor(dicke / 2))
        senk:SetSize(dicke, math.max(1, y2 - y1 + dicke))
        GB.Faerbe(senk, r, gr, b, a)
        senk:Show()
      end
    end
  end
  if not g.mitLinie then
    -- waagrechte Stufe je Wert: von der Mitte zum Vorgaenger bis zur Mitte zum Nachfolger (am Rand eines Laufs bis zum Punkt)
    for i = 1, n do
      if pos[i] and ((i > 1 and pos[i - 1]) or (i < n and pos[i + 1])) then
        local links, rechts = pos[i][1], pos[i][1]
        if i > 1 and pos[i - 1] then
          links = math.floor((pos[i - 1][1] + pos[i][1]) / 2 + 0.5)
        end
        if i < n and pos[i + 1] then
          rechts = math.floor((pos[i][1] + pos[i + 1][1]) / 2 + 0.5)
        end
        local w = s.waagrecht[i]
        w:ClearAllPoints()
        w:SetPoint("BOTTOMLEFT", g, "BOTTOMLEFT", links, pos[i][2] - math.floor(dicke / 2))
        w:SetSize(math.max(1, rechts - links), dicke)
        GB.Faerbe(w, r, gr, b, a)
        w:Show()
      end
    end
  end
  if def.punkte then
    local gross = (n <= 14 and 4) or 3
    for i = 1, n do
      if pos[i] then
        local pt = s.punkte[i]
        pt:ClearAllPoints()
        pt:SetPoint("CENTER", g, "BOTTOMLEFT", pos[i][1], pos[i][2])
        pt:SetSize(gross, gross)
        GB.Faerbe(pt, r, gr, b, a)
        pt:Show()
      end
    end
  end
  return linie
end

function GB.ZeichneLinienGraph(g, t)
  t = type(t) == "table" and t or {}
  if GB.Kampf() or not Sichtbar(g) then
    g.wartet = t                    -- Kampfregel und "nur sichtbar zeichnen": nachholen bei OnShow oder beim naechsten Aufruf
    return g.gezeichnet or 0
  end
  g.wartet = nil
  local reihen = type(t.reihen) == "table" and t.reihen or {}
  local n = tonumber(t.n) or 0
  for r = 1, math.min(#reihen, g.R) do
    if type(reihen[r]) == "table" and type(reihen[r].werte) == "table" then
      n = math.max(n, #reihen[r].werte)
    end
  end
  n = math.min(n, g.P)
  local lo, hi = nil, nil
  for r = 1, math.min(#reihen, g.R) do
    local werte = type(reihen[r]) == "table" and type(reihen[r].werte) == "table" and reihen[r].werte or {}
    for i = 1, n do
      local w = werte[i]
      if type(w) == "number" then
        lo = (lo and math.min(lo, w)) or w
        hi = (hi and math.max(hi, w)) or w
      end
    end
  end
  Verstecke(g.felder)
  for i = 1, #g.hilfe do
    g.hilfe[i].linie:Hide()
    g.hilfe[i].text:Hide()
  end
  if not lo or n < 1 then
    Verstecke(g.streifen)
    for r = 1, g.R do
      ZeichneReihe(g, g.reihen[r], nil, {}, 0, 0)
    end
    g.gezeichnet = 0
    return 0
  end
  local einheit = tonumber(t.einheit) or 1
  if hi == lo then
    lo, hi = lo * 0.9, hi * 1.1 + einheit
  end
  local pad = (hi - lo) * 0.10
  if lo >= 0 then
    lo = math.max(0, lo - pad)
  else
    lo = lo - pad
  end
  hi = hi + pad
  local sp = g.breite / n
  local innen = g.hoehe - 2 * GRAPH_RAND
  local function Y(w)
    return math.floor(GRAPH_RAND + innen * (w - lo) / (hi - lo) + 0.5)
  end
  -- Tagesstreifen
  local streifen = type(t.streifen) == "table" and t.streifen or {}
  for i = 1, #g.streifen do
    local st = g.streifen[i]
    local f = i <= n and streifen[i]
    if type(f) == "table" then
      st:ClearAllPoints()
      st:SetPoint("BOTTOMLEFT", g, "BOTTOMLEFT", math.floor((i - 1) * sp + 0.5), 0)
      st:SetSize(math.max(1, math.floor(i * sp + 0.5) - math.floor((i - 1) * sp + 0.5)), g.hoehe)
      GB.Faerbe(st, tonumber(f[1]) or WEISS_RGB[1], tonumber(f[2]) or WEISS_RGB[2], tonumber(f[3]) or WEISS_RGB[3], tonumber(f[4]) or 0.05)
      st:Show()
    else
      st:Hide()
    end
  end
  -- Hilfslinien bei runden Werten
  local hilfe = t.hilfslinien
  if hilfe == true then
    hilfe = GB.HilfsWerte(lo, hi, einheit, #g.hilfe)
  end
  if type(hilfe) == "table" then
    local text = type(t.hilfsText) == "function" and t.hilfsText or GB.Achse
    for i = 1, math.min(#hilfe, #g.hilfe) do
      local w = tonumber(hilfe[i])
      if w and w > lo and w < hi then
        local h = g.hilfe[i]
        local y = Y(w)
        h.linie:ClearAllPoints()
        h.linie:SetPoint("BOTTOMLEFT", g, "BOTTOMLEFT", 0, y)
        h.linie:SetWidth(g.breite)
        h.linie:Show()
        h.text:ClearAllPoints()
        if g.achse then
          h.text:SetPoint("RIGHT", g, "BOTTOMLEFT", -4, y)
        else
          h.text:SetPoint("BOTTOMLEFT", g, "BOTTOMLEFT", 2, y + 1)
        end
        h.text:SetText(text(w))
        h.text:Show()
      end
    end
  end
  -- Reihen
  local mitLinie = 0
  for r = 1, g.R do
    local def = reihen[r]
    local pos = {}
    if type(def) == "table" and type(def.werte) == "table" then
      for i = 1, n do
        local w = def.werte[i]
        if type(w) == "number" then
          pos[i] = { math.floor(sp * (i - 0.5) + 0.5), Y(w) }
        end
      end
    end
    if ZeichneReihe(g, g.reihen[r], def, pos, n, sp) then
      mitLinie = mitLinie + 1
    end
  end
  -- Maus je Punkt
  local tipps = type(t.tipps) == "table" and t.tipps or {}
  for i = 1, math.min(n, #g.felder) do
    local f = g.felder[i]
    if type(tipps[i]) == "string" and tipps[i] ~= "" then
      f:ClearAllPoints()
      f:SetPoint("BOTTOMLEFT", g, "BOTTOMLEFT", math.floor((i - 1) * sp + 0.5), 0)
      f:SetSize(math.max(1, math.floor(sp + 0.5)), g.hoehe)
      f.tipp = tipps[i]
      f:Show()
    end
  end
  g.gezeichnet = mitLinie
  return mitLinie
end

-- ---------------------------------------------------------------------------
-- Preisgraph klein (Sparkline, doku\Preisverlauf-Daten-2026-12-03.md): 14 Tage Normalpreis je Tag in der Itemzeile, wie
-- bausteine.sparkline der Seite (eine Linie, Luecken unterbrechen, ein einzelner Wert ist ein Punkt, der letzte Wert ist
-- hervorgehoben, Farbe nach Lage; unter 2 Werten ein leerer Platz gleicher Groesse). Schlank statt GB.BaueLinienGraph: Listen
-- fuellen 8 bis 20 Zeilen bei jedem Blaettern neu. Alles wird beim Bauen angelegt (1 Rahmen, 13 Linien, 15 Punkte), Fuellen setzt
-- nur Lage, Farbe und Sichtbarkeit und legt keine Tabelle an; im Kampf und unsichtbar wird nicht gezeichnet (OnShow holt es nach).
--   GB.BaueSparkline(eltern, breite, hoehe) -> s
--   GB.FuelleSparkline(s, d) -> "linie" | "leer" | "wartet" | "aus"
--        d = { werte = { Kupfer oder false ... }, lage = "g" | "n" | "t" | nil, tipp = Text, zahl = Werte } (RH.GrobPreisVerlauf.Item)
--   GB.BaueZeilenSpark(z)              Graph an einer Itemzeile (GB.BaueItemZeile), rechts im Feld des Namens
--   GB.SparkAnker(z, bezug, punkt, x)  andere Lage: rechte Kante des Graphen an (bezug, punkt, x)
--   GB.FuelleSparkNeben(s, d, fs, zelle) -> bool   zeigt den Graphen nur, wenn der Text fs daneben ganz Platz hat (zelle px);
--                                      sonst steht der Text des Graphen im Tooltip der Zeile (GB.SparkTippOhneBild)
--   GB.Verlauf(item) -> d oder nil     GB.TextBreite(fs) -> px      GB.NamenZelle(z) -> px
-- ---------------------------------------------------------------------------

GB.SPARK_BREITE, GB.SPARK_HOEHE, GB.SPARK_TAGE = 48, 14, 14
local SPARK_RAND = 2
local SPARK_ABSTAND = 6            -- Luft zwischen Name und Graph
local SPARK_DICKE = 1.3            -- wie stroke-width der Seite
local ZEICHEN_BREITE = 5.2         -- Schaetzung je Zeichen bei 10 px, wenn der Client nicht misst (wie GrobAH.lua)
GB.LAGE_FARBE = { g = GB.GRUEN, n = GB.BLAU, t = GB.ROT }      -- wie bausteine.LAGE_FARBE der Seite; ohne Lage GB.GRAU
local LAGE_RGB = {}
for lage, hex in pairs(GB.LAGE_FARBE) do
  LAGE_RGB[lage] = { GB.FarbeRGB(hex) }
end
local OHNE_LAGE_RGB = { GB.FarbeRGB(GB.GRAU) }

local function ZeigeSparkTipp(self)
  if type(self.mausDa) == "function" then
    self.mausDa()
  end
  local z = self.zeile
  if z and z.LockHighlight then
    z:LockHighlight()
  end
  if GameTooltip and type(self.tipp) == "string" and self.tipp ~= "" then
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GB.TippText(self.tipp)
    GameTooltip:Show()
  end
end

local function VersteckeSparkTipp(self)
  local z = self.zeile
  if z and z.UnlockHighlight then
    z:UnlockHighlight()
  end
  if GameTooltip then
    GameTooltip:Hide()
  end
  if type(self.mausWeg) == "function" then
    self.mausWeg()
  end
end

-- Ein Klick auf den Graphen gilt der Zeile darunter (oder s.klickZiel).
local function SparkKlick(self, taste)
  local ziel = self.klickZiel or self.zeile
  if ziel and ziel.Click then
    ziel:Click(taste)
  end
end

local function ZeichneSpark(s)
  if GB.Kampf() or not Sichtbar(s) then
    s.wartet = true                 -- Kampfregel und "nur sichtbar zeichnen": OnShow holt es nach
    return "wartet"
  end
  s.wartet = nil
  for i = 1, #s.striche do
    s.striche[i]:Hide()
  end
  for i = 1, s.P do
    s.punkte[i]:Hide()
  end
  s.letzter:Hide()
  s.zustand = "leer"
  local d = s.daten
  local werte = type(d) == "table" and type(d.werte) == "table" and d.werte or nil
  if not werte then
    return "leer"
  end
  local n = math.min(#werte, s.P)
  local ab = #werte - n             -- die letzten Tage
  local lo, hi, zahl, letzt = nil, nil, 0, nil
  for i = 1, n do
    local w = werte[ab + i]
    if type(w) == "number" then
      lo = (lo and math.min(lo, w)) or w
      hi = (hi and math.max(hi, w)) or w
      zahl = zahl + 1
      letzt = i
    end
  end
  if zahl < 2 then
    return "leer"                   -- leerer Platz gleicher Groesse (die Zeile springt nicht)
  end
  local rgb = LAGE_RGB[d.lage] or OHNE_LAGE_RGB
  local r, g, b = rgb[1], rgb[2], rgb[3]
  local innenB, innenH = s.breite - 2 * SPARK_RAND, s.hoehe - 2 * SPARK_RAND
  for i = 1, n do
    local w = werte[ab + i]
    if type(w) == "number" then
      s.x[i] = SPARK_RAND + innenB * (i - 1) / math.max(1, n - 1)
      if hi == lo then
        s.y[i] = s.hoehe / 2
      else
        s.y[i] = SPARK_RAND + innenH * (w - lo) / (hi - lo)
      end
    else
      s.x[i] = false
    end
  end
  for i = 1, n do
    if s.x[i] then
      local links = i > 1 and s.x[i - 1]
      local rechts = i < n and s.x[i + 1]
      if rechts and s.mitLinie then
        local l = s.striche[i]
        l:SetStartPoint("BOTTOMLEFT", s, s.x[i], s.y[i])
        l:SetEndPoint("BOTTOMLEFT", s, s.x[i + 1], s.y[i + 1])
        l:SetThickness(SPARK_DICKE)
        l:SetColorTexture(r, g, b, 1)
        l:Show()
      end
      if not s.mitLinie or (not links and not rechts) then
        local pt = s.punkte[i]      -- ein einzelner Wert zwischen Luecken (ohne Line-Objekte: jeder Wert)
        pt:ClearAllPoints()
        pt:SetPoint("CENTER", s, "BOTTOMLEFT", s.x[i], s.y[i])
        GB.Faerbe(pt, r, g, b, 1)
        pt:Show()
      end
    end
  end
  local pt = s.letzter
  pt:ClearAllPoints()
  pt:SetPoint("CENTER", s, "BOTTOMLEFT", s.x[letzt], s.y[letzt])
  GB.Faerbe(pt, r, g, b, 1)
  pt:Show()
  s.zustand = "linie"
  return "linie"
end

function GB.BaueSparkline(eltern, breite, hoehe)
  local s = CreateFrame("Frame", nil, eltern)
  s:SetSize(breite, hoehe)
  s.breite, s.hoehe, s.P = breite, hoehe, GB.SPARK_TAGE
  s.zeile = eltern
  if s.SetFrameLevel and eltern.GetFrameLevel then
    local ok, stufe = pcall(eltern.GetFrameLevel, eltern)
    if ok and tonumber(stufe) then
      s:SetFrameLevel(tonumber(stufe) + 3)        -- ueber Klickflaechen der Zeile
    end
  end
  s.mitLinie = type(s.CreateLine) == "function"
  s.striche, s.punkte, s.x, s.y = {}, {}, {}, {}
  for i = 1, s.P do
    if s.mitLinie and i < s.P then
      local l = s:CreateLine(nil, "ARTWORK")
      if l then
        l:Hide()
        s.striche[i] = l
      else
        s.mitLinie = false
      end
    end
    local pt = s:CreateTexture(nil, "ARTWORK")
    pt:SetSize(2, 2)
    pt:Hide()
    s.punkte[i] = pt
  end
  s.letzter = s:CreateTexture(nil, "OVERLAY")
  s.letzter:SetSize(4, 4)
  s.letzter:Hide()
  s:EnableMouse(true)
  s:SetScript("OnEnter", function(self)
    RH.Sicher("GROB Preisgraph Tooltip", ZeigeSparkTipp, self)
  end)
  s:SetScript("OnLeave", function(self)
    RH.Sicher("GROB Preisgraph Tooltip", VersteckeSparkTipp, self)
  end)
  s:SetScript("OnMouseUp", function(self, taste)
    RH.Sicher("GROB Preisgraph Klick", SparkKlick, self, taste)
  end)
  s:SetScript("OnShow", function(self)
    if self.wartet then
      RH.Sicher("GROB Preisgraph", ZeichneSpark, self)
    end
  end)
  s:Hide()
  return s
end

function GB.FuelleSparkline(s, d)
  if type(d) ~= "table" then
    s.daten, s.tipp, s.wartet = nil, nil, nil
    s:Hide()
    return "aus"
  end
  s.daten, s.tipp = d, d.tipp
  if GB.Kampf() then
    s.wartet = true
    return "wartet"
  end
  if s:IsShown() then
    return ZeichneSpark(s)
  end
  s.wartet = true
  s:Show()                          -- OnShow zeichnet, sobald die Zeile sichtbar ist
  if s.wartet then
    return "wartet"
  end
  return s.zustand
end

function GB.BaueZeilenSpark(z)
  if not z.spark then
    z.spark = GB.BaueSparkline(z, GB.SPARK_BREITE, GB.SPARK_HOEHE)
    z.spark:SetPoint("RIGHT", z.rechts, "LEFT", -SPARK_ABSTAND, 0)     -- rechte Kante = Ende des Namensfelds
    z.sparkStandard = true
  end
  return z.spark
end

function GB.SparkAnker(z, bezug, punkt, x)
  if not z.spark then
    return
  end
  z.spark:ClearAllPoints()
  z.spark:SetPoint("RIGHT", bezug, punkt or "LEFT", tonumber(x) or 0, 0)
  z.sparkStandard = false
end

function GB.Verlauf(item)
  local v = RH.GrobPreisVerlauf
  item = tonumber(item)
  if not item or type(v) ~= "table" or type(v.Item) ~= "function" then
    return nil
  end
  local ok, d = pcall(v.Item, item)
  if ok and type(d) == "table" then
    return d
  end
  return nil
end

-- Breite eines Textes in Pixeln: vom Client gemessen, sonst geschaetzt (Farbcodes zaehlen nicht).
function GB.TextBreite(fs)
  if not fs then
    return 0
  end
  local w = nil
  if fs.GetUnboundedStringWidth then
    local ok, x = pcall(fs.GetUnboundedStringWidth, fs)
    if ok then
      w = tonumber(x)
    end
  end
  if (not w or w <= 0) and fs.GetStringWidth then
    local ok, x = pcall(fs.GetStringWidth, fs)
    if ok then
      w = tonumber(x)
    end
  end
  if w and w > 0 then
    return w
  end
  local text = nil
  if fs.GetText then
    local ok, x = pcall(fs.GetText, fs)
    if ok then
      text = x
    end
  end
  if type(text) ~= "string" or text == "" then
    return 0
  end
  text = string.gsub(text, "|c%x%x%x%x%x%x%x%x", "")
  text = string.gsub(text, "|r", "")
  text = string.gsub(text, "|T.-|t", "MM")
  local _, zeichen = string.gsub(text, "[^\128-\191]", "")
  return zeichen * ZEICHEN_BREITE
end

-- Breite des Namensfelds einer Itemzeile: fest (z.nameBreite), in der Grundlage gerechnet (Icon links, z.rechts rechts), sonst
-- vom Client (z.name:GetWidth) oder die kleinste Breite der Ansicht (z.nameBreiteMin).
function GB.NamenZelle(z)
  if tonumber(z.nameBreite) then
    return tonumber(z.nameBreite)
  end
  if z.sparkStandard ~= false then
    return (tonumber(z.breite) or 0) - (tonumber(z.hoehe) or 0) - 14 - GB.TextBreite(z.rechts)
  end
  if z.name and z.name.GetWidth then
    local ok, w = pcall(z.name.GetWidth, z.name)
    if ok and tonumber(w) and tonumber(w) > 0 then
      return tonumber(w)
    end
  end
  return tonumber(z.nameBreiteMin) or 0
end

function GB.FuelleSparkNeben(s, d, fs, zelle)
  if type(d) ~= "table" then
    GB.FuelleSparkline(s, nil)
    s.tippOhneBild = nil
    return false
  end
  if GB.TextBreite(fs) + s.breite + SPARK_ABSTAND > (tonumber(zelle) or 0) then
    GB.FuelleSparkline(s, nil)      -- kein Platz: der Name wird nie kuerzer; der Text des Graphen steht im Tooltip der Zeile
    s.tippOhneBild = nil
    if (tonumber(d.zahl) or 0) >= 2 then
      s.tippOhneBild = d.tipp
    end
    return false
  end
  s.tippOhneBild = nil
  GB.FuelleSparkline(s, d)
  return true
end

function GB.SparkTippOhneBild(z)
  if type(z) == "table" and z.spark and type(z.spark.tippOhneBild) == "string" then
    return z.spark.tippOhneBild
  end
  return nil
end

-- ---------------------------------------------------------------------------
-- S2d Grundlagen (doku\Gestaltung-Regeln.md Abschnitte 3, 4 und 8; Gebrauchsanleitung: doku\Spielfenster-Bausteine.md).
-- Paare zu den Bausteinen der Seite (handel\fenster\bausteine.py, seiten.py):
--   GB.Zahl(n, stellen) -> Text           seiten.zahl: "12.345" (Tausenderpunkt), mit stellen = 1 "1,1"
--   GB.BelegWort(wort) -> Schluessel|nil   bausteine.beleg_wort; GB.Beleg(wort) -> Text (leise, veraltet/keine Daten gelb)
--   GB.BaueTabelle(eltern, spalten, o) / GB.FuelleTabelle(t, zeilen, o) -> true, wenn alle Itemnamen da waren
--   GB.TabellenHoehe(t) -> px              Hoehe mit den gerade gezeigten Zeilen
--   GB.BaueKachelReihe(eltern, n, breite, o) / GB.FuelleKachelReihe(r, liste, o) -> Zahl der gezeigten Kacheln
--   GB.BaueFilterLeiste(eltern, gruppen, klick, o) / GB.FuelleFilterLeiste(f, gewaehlt) -> Breite in px
--   Symbole (S13): Spalten aktion/zustand/text, Kacheln und Filterknoepfe nehmen symbol = Begriff des Symbolsatzes; gezeigt ueber
--   GB.Sym aus GrobSymbole.lua (laedt nach dieser Datei), ohne die Datei ohne Symbol. GB.Sym, GB.SymPfad und GB.SymText stehen dort.
-- Bauen legt alle Rahmen an; Fuellen setzt nur Text, Bild, Lage und Sichtbarkeit (keine Rahmen, auch nicht beim Blaettern).
-- Im Kampf wird nicht gefuellt: die Tabelle merkt sich die Daten und holt das Zeichnen bei OnShow nach.
-- ---------------------------------------------------------------------------

-- Tausender und Dezimalzeichen wie seiten.zahl der Seite und RH.Geld ("1.234g"): eine Schreibweise in beiden Sprachen, damit eine
-- Stueckzahl neben einem Betrag nicht anders aussieht (doku\Spielfenster-Bausteine.md, Abschnitt "Zahl").
GB.TAUSENDER, GB.DEZIMAL = ".", ","

function GB.Zahl(n, stellen)
  n = tonumber(n)
  if not n or n ~= n or n == math.huge or n == -math.huge then
    return "-"
  end
  stellen = math.max(0, math.floor(tonumber(stellen) or 0))
  local vz = ""
  if n < 0 then
    vz = "-"
    n = -n
  end
  local f = 10 ^ stellen
  local k = math.floor(n * f + 0.5)
  local ganz = math.floor(k / f)
  local rest = k - ganz * f
  local s = string.format("%d", ganz)
  local aus = ""
  while string.len(s) > 3 do
    aus = GB.TAUSENDER .. string.sub(s, -3) .. aus
    s = string.sub(s, 1, -4)
  end
  local text = s .. aus
  if rest > 0 then
    text = text .. GB.DEZIMAL .. string.format("%0" .. stellen .. "d", rest)
  end
  if ganz == 0 and rest == 0 then
    vz = ""                                            -- nie "-0"
  end
  return vz .. text
end

-- Belegwoerter wie bausteine.BELEGE der Seite: gemessen, nachgelesen, geschaetzt, vermutet, veraltet, keine Daten.
local BELEG_AUS = {
  gemessen = "gemessen", nachgelesen = "nachgelesen", ["geschätzt"] = "geschaetzt", geschaetzt = "geschaetzt",
  vermutet = "vermutet", vermutung = "vermutet", veraltet = "veraltet", alt = "veraltet",
  ["keine daten"] = "keine_daten", keine_daten = "keine_daten", unbekannt = "keine_daten", [""] = "keine_daten",
}
local BELEG_WARN = { veraltet = true, keine_daten = true }

function GB.BelegWort(wort)
  if wort == nil then
    wort = ""
  end
  return BELEG_AUS[string.lower(tostring(wort))]
end

-- Das Belegwort in der einen leisen Form (veraltet und keine Daten gelb). Unbekannte Woerter erscheinen, wie sie sind.
function GB.Beleg(wort)
  local k = GB.BelegWort(wort)
  if not k then
    return GB.Farbig(GB.GRAU, tostring(wort))
  end
  local farbe = GB.GRAU
  if BELEG_WARN[k] then
    farbe = GB.GELB
  end
  return GB.Farbig(farbe, T("beleg_" .. k))
end

-- Ein Symbol aus dem einen Symbolsatz (S13). GB.Sym kommt aus GrobSymbole.lua (nach dieser Datei geladen); ohne die Datei kein Symbol.
local function SymbolText(begriff, groesse)
  if type(begriff) ~= "string" or begriff == "" or type(GB.Sym) ~= "function" then
    return ""
  end
  local ok, s = pcall(GB.Sym, begriff, groesse)
  if ok and type(s) == "string" then
    return s
  end
  return ""
end

local function MitSymbol(begriff, text)
  local s = SymbolText(begriff)
  if s ~= "" then
    return s .. " " .. tostring(text or "")
  end
  return text
end

-- ---------------------------------------------------------------------------
-- Tabelle (Paar zu bausteine.tabelle): Spaltenarten wie die Seite, Kopfzeile in s2 leise, Blaettern statt Rollen, Tooltip je Zeile
-- statt Aufklappen, Klick je Zeile. Die Itemspalte ist die Itemzeile aus Abschnitt 4 der Regeln (Bild, Name in Qualitaetsfarbe,
-- Preisgraph nur, wenn der ganze Name daneben Platz hat).
-- ---------------------------------------------------------------------------

GB.SPALTEN_ARTEN = { text = true, zahl = true, geld = true, item = true, zustand = true, aktion = true }
local TAB_ABSTAND = 6              -- Zellenabstand waagrecht (Regeln Abschnitt 2: 6 bis 8)
local TAB_KOPF = 14                -- Kopfzeile
local TAB_FUSS = 18                -- Blaettern
local TAB_NAME_MIN = 12 * ZEICHEN_BREITE   -- der Name bleibt mindestens 12 Zeichen breit (Regeln Abschnitt 4, "Nie faellt weg")
local RECHTSBUENDIG = { zahl = true, geld = true }

local function Geldtext(art, kupfer)
  if art == "genau" then
    return GB.GeldGenau(kupfer)
  elseif art == "kurz" then
    return GB.Kurz(kupfer)
  end
  return GB.Geld(kupfer)
end

-- Lage der Spalten: feste Breiten, die eine Spalte ohne Breite (meist das Item) bekommt den Rest. Reicht der Rest nicht fuer Bild und
-- 12 Zeichen, fallen Spalten mit weg = true von rechts nach links weg; ihr Inhalt steht dann im Tooltip der Zeile.
local function SpaltenLage(t)
  local spalten = t.spalten
  local function Rest()
    local fest, zahl, flex = 0, 0, nil
    for i = 1, #spalten do
      local s = spalten[i]
      if not s.aus then
        zahl = zahl + 1
        if tonumber(s.breite) then
          fest = fest + tonumber(s.breite)
        elseif not flex then
          flex = i
        end
      end
    end
    return t.breite - fest - math.max(0, zahl - 1) * TAB_ABSTAND, flex
  end
  local rest, flex = Rest()
  local mindest = TAB_NAME_MIN + t.hoehe
  if flex and spalten[flex].art ~= "item" then
    mindest = TAB_NAME_MIN
  end
  local hart = mindest
  if tonumber(t.itemMin) and tonumber(t.itemMin) > mindest then
    mindest = tonumber(t.itemMin)    -- o.itemMin: so breit soll der Name bleiben, bevor eine weg-Spalte bleiben darf
  end
  -- weg-Spalten fallen nach Rang (weg = Zahl, hoehere zuerst; true = 1), bei gleichem Rang von rechts nach links
  while rest < mindest do
    local wahl, rang = nil, 0
    for i = #spalten, 1, -1 do
      local s = spalten[i]
      local r = (s.weg == true and 1) or tonumber(s.weg) or 0
      if r > rang and not s.aus then
        wahl, rang = i, r
      end
    end
    if not wahl then
      break
    end
    spalten[wahl].aus = true
    rest, flex = Rest()
  end
  -- Reicht es auch ohne die weg-Spalten nicht fuer Bild und 12 Zeichen, ist die Tabelle falsch geplant: t.zuEng (Tests pruefen es).
  t.nameMin, t.nameRest = hart, rest
  t.zuEng = (flex ~= nil and rest < hart) or nil
  local x = 0
  for i = 1, #spalten do
    local s = spalten[i]
    if s.aus then
      s.x, s.w = 0, 0
    else
      s.x = x
      s.w = tonumber(s.breite) or ((i == flex) and math.max(0, rest)) or 0
      x = x + s.w + TAB_ABSTAND
    end
  end
end

-- Kompakte Zustandsspalte: nur das Symbol des Belegs (das Wort steht im Tooltip der Zeile)
-- Kompakte Zustandsspalte (nur Symbol): "geschätzt" ist der Normalfall einer Vorhersage (Einstellen, Herstellen) und bekommt kein
-- Zeichen (false: leer, das Wort steht im Tooltip der Zeile); frueher stand dort ein gelbes "…", das wie abgeschnitten aussah.
local BELEG_SYMBOL = { gemessen = "zustand_ok", nachgelesen = "zustand_ok", geschaetzt = false, vermutet = "zustand_warten",
                       veraltet = "zustand_alt", keine_daten = "zustand_fehlt" }

local function ZellText(s, w, voll)
  if w == nil or w == false then
    return GB.Farbig(GB.GRAU, "-")
  end
  local art = s.art
  if art == "zustand" and s.kompakt and not voll and type(w) == "table" and w.beleg ~= nil then
    local begriff = BELEG_SYMBOL[GB.BelegWort(w.beleg) or ""]
    if begriff == false then
      return ""
    end
    local zeichen = SymbolText(begriff or "", 0)
    if zeichen ~= "" then
      return zeichen
    end
  end
  if art == "zahl" then
    if type(w) == "number" then
      local stellen = 0
      if w ~= math.floor(w) then
        stellen = 1
      end
      return GB.Zahl(w, stellen)
    end
    return tostring(w)
  elseif art == "geld" then
    if type(w) == "table" then
      local k = tonumber(w.kupfer)
      local text = "-"
      if k then
        text = Geldtext(w.art or s.geldart, k)
      end
      if type(w.vor) == "string" and w.vor ~= "" then
        text = w.vor .. " " .. text
      end
      if w.farbe then
        text = GB.Farbig(w.farbe, text)
      end
      return text
    elseif type(w) == "number" then
      return Geldtext(s.geldart, w)
    end
    return tostring(w)
  elseif art == "zustand" then
    if type(w) == "table" then
      if w.beleg ~= nil then
        return MitSymbol(w.symbol, GB.Beleg(w.beleg))
      elseif w.status then
        return GB.Status(w.status, w.text)
      end
      return MitSymbol(w.symbol, GB.Farbig(w.farbe or GB.WEISS, tostring(w.text or "")))
    end
    return tostring(w)
  elseif art == "aktion" then
    if type(w) == "table" then
      return MitSymbol(w.symbol, GB.Farbig(w.farbe or GB.WEISS, tostring(w.wort or "")))
    end
    return tostring(w)
  elseif art == "item" then
    if type(w) == "table" then
      return GB.Farbig(GB.ItemFarbe(tonumber(w.item), w.q), (GB.ItemName(tonumber(w.item), w.name)))
    end
    return tostring(w)
  end
  if type(w) == "table" then
    return MitSymbol(w.symbol, GB.Farbig(w.farbe or GB.WEISS, tostring(w.text or "")))
  end
  return tostring(w)
end

local function ZeigeTabellenTipp(z)
  local t = z.tabelle
  if not GameTooltip or not t then
    return
  end
  GameTooltip:SetOwner(z, "ANCHOR_RIGHT")
  local leer = true
  if z.item then
    if GameTooltip.SetItemByID then
      GameTooltip:SetItemByID(z.item)
    else
      GameTooltip:SetHyperlink("item:" .. z.item)
    end
    leer = false
  end
  local function Zeile(text, hex)
    if type(text) ~= "string" or text == "" then
      return
    end
    if leer then
      GB.TippText(text, hex)
      leer = false
    else
      GB.TippZeile(text, hex or GB.WEISS, true)
    end
  end
  local r = z.daten
  if type(r) == "table" then
    if type(r.tipp) == "table" then
      for i = 1, #r.tipp do
        Zeile(r.tipp[i])
      end
    else
      Zeile(r.tipp)
    end
    -- Spalten, die wegen Platz fehlen oder nur ihr Symbol zeigen: "Titel: Wert"
    local zellen = type(r.zellen) == "table" and r.zellen or {}
    for i = 1, #t.spalten do
      local s = t.spalten[i]
      if (s.aus or s.kompakt) and zellen[i] ~= nil then
        Zeile(tostring(s.titel or "") .. ": " .. ZellText(s, zellen[i], true), GB.GRAU)
      end
    end
  end
  Zeile(GB.SparkTippOhneBild(z))
  if z.item and not t.klick and RH.Grob and type(RH.Grob.ItemKlick) == "function" then
    Zeile(T("klick_hinweis"), GB.GRAU)
  end
  if not leer then
    GameTooltip:Show()
  end
end

local function TabellenKlick(z, taste)
  local t = z.tabelle
  if not t or type(z.daten) ~= "table" then
    return
  end
  if type(t.klick) == "function" then
    t.klick(z.daten, taste, z)
  elseif z.item then
    GB.ItemKlick(z.item)
  end
end

local function VersteckeTabellenTipp(z)
  if GameTooltip then
    GameTooltip:Hide()
  end
end

local function BaueZelle(z, s, hoehe)
  local c = {}
  if s.art == "item" then
    c.icon = z:CreateTexture(nil, "ARTWORK")
    c.icon:SetSize(hoehe - 4, hoehe - 4)
    c.icon:SetPoint("LEFT", z, "LEFT", s.x + 2, 0)
    c.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
    c.text = z:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    c.text:SetPoint("LEFT", z, "LEFT", s.x + hoehe + 2, 0)
    c.text:SetWidth(math.max(1, s.w - hoehe - 2))
    z.nameBreite = math.max(1, s.w - hoehe - 2)                   -- fuer GB.NamenZelle: der Graph braucht Platz neben dem ganzen Namen
    z.icon, z.name = c.icon, c.text
    z.spark = GB.BaueSparkline(z, GB.SPARK_BREITE, GB.SPARK_HOEHE)
    z.spark:SetPoint("RIGHT", z, "LEFT", s.x + s.w, 0)
    z.sparkStandard = false
  else
    c.text = z:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    c.text:SetPoint("LEFT", z, "LEFT", s.x, 0)
    c.text:SetWidth(math.max(1, s.w))
  end
  GB.SetzeFarbe(c.text, GB.WEISS)
  if RECHTSBUENDIG[s.art] then
    c.text:SetJustifyH("RIGHT")
  else
    c.text:SetJustifyH("LEFT")
  end
  if c.text.SetWordWrap then
    c.text:SetWordWrap(false)
  end
  return c
end

local function BaueTabellenZeile(t, i)
  local z = CreateFrame("Button", nil, t)
  z:SetSize(t.breite, t.hoehe)
  z:SetPoint("TOPLEFT", t, "TOPLEFT", 0, -t.kopfHoehe - (i - 1) * t.hoehe)
  z.breite, z.hoehe, z.tabelle = t.breite, t.hoehe, t
  local hell = z:CreateTexture(nil, "HIGHLIGHT")
  hell:SetAllPoints(z)
  GB.Faerbe(hell, GB.RGBA(GB.WEISS, 0.08))
  z.zellen = {}
  for j = 1, #t.spalten do
    if not t.spalten[j].aus then
      z.zellen[j] = BaueZelle(z, t.spalten[j], t.hoehe)
    end
  end
  z:SetScript("OnEnter", function(self)
    RH.Sicher("GROB Tabelle Tooltip", ZeigeTabellenTipp, self)
  end)
  z:SetScript("OnLeave", VersteckeTabellenTipp)
  if z.RegisterForClicks then
    z:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  end
  z:SetScript("OnClick", function(self, taste)
    RH.Sicher("GROB Tabelle Klick", TabellenKlick, self, taste)
  end)
  z:Hide()
  return z
end

local ZeichneTabelle                -- unten; die Knoepfe zum Blaettern rufen es erst zur Laufzeit

local function Blaettere(t, richtung)
  t.seite = (t.seite or 1) + richtung
  ZeichneTabelle(t)
  if type(t.beimBlaettern) == "function" then
    t.beimBlaettern(t.seite)
  end
end

-- spalten = { { titel, art = text|zahl|geld|item|zustand|aktion, breite = px (eine Spalte ohne Breite nimmt den Rest),
--               geldart = regel|genau|kurz (nur geld), weg = true oder Rang (darf bei Platzmangel in den Tooltip; hoeherer Rang zuerst),
--               kompakt = true (nur zustand: nur das Symbol, Wort im Tooltip), tipp = Kurzinfo am Kopf } ... }
-- o = { breite = 330, zeilen = 8 (gebaute Zeilen), hoehe = 24 mit Itemspalte, sonst 18, kopf = true, blaettern = true,
--       itemMin = px (so breit bleibt die Itemspalte, bevor eine weg-Spalte stehen darf), fussUnten = true (Blaettern immer unten),
--       klick = function(zeile, taste, rahmen) (sonst Item-Klick), beimBlaettern = function(seite) }
function GB.BaueTabelle(eltern, spalten, o)
  o = type(o) == "table" and o or {}
  local t = CreateFrame("Frame", nil, eltern)
  t.breite = tonumber(o.breite) or 330
  t.zeilenZahl = math.max(1, math.floor(tonumber(o.zeilen) or 8))
  t.sichtbar = t.zeilenZahl
  t.spalten = {}
  local mitItem = false
  for i = 1, #(spalten or {}) do
    local s = spalten[i]
    local art = GB.SPALTEN_ARTEN[s.art] and s.art or "text"
    mitItem = mitItem or art == "item"
    t.spalten[i] = { titel = s.titel or s[1] or "", art = art, breite = s.breite, geldart = s.geldart or "regel", weg = s.weg, tipp = s.tipp,
                     kompakt = (art == "zustand" and s.kompakt) or nil }
  end
  t.hoehe = tonumber(o.hoehe) or ((mitItem and 24) or 18)
  t.itemMin = tonumber(o.itemMin)
  t.fussFest = o.fussUnten and true or nil
  t.mitKopf = o.kopf ~= false
  t.kopfHoehe = (t.mitKopf and TAB_KOPF) or 0
  t.mitBlaettern = o.blaettern ~= false
  t.klick, t.beimBlaettern = o.klick, o.beimBlaettern
  t.seite = 1
  t.daten = {}
  SpaltenLage(t)
  t.kopf = {}
  if t.mitKopf then
    for i = 1, #t.spalten do
      local s = t.spalten[i]
      if not s.aus then
        local h = CreateFrame("Frame", nil, t)
        h:SetSize(math.max(1, s.w), TAB_KOPF)
        h:SetPoint("TOPLEFT", t, "TOPLEFT", s.x, 0)
        local k = h:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
        GB.SetzeFarbe(k, GB.GRAU)                                  -- s2 leise wie die Spaltenkoepfe der Seite
        k:SetAllPoints(h)
        if RECHTSBUENDIG[s.art] then
          k:SetJustifyH("RIGHT")
        else
          k:SetJustifyH("LEFT")
        end
        if k.SetWordWrap then
          k:SetWordWrap(false)
        end
        k:SetText(s.titel)
        local tipp = s.tipp
        if s.kompakt then
          k:SetText("")                -- kompakte Spalte (nur Symbol): der Titel steht in der Kurzinfo des Kopfes
          tipp = s.titel .. ((type(s.tipp) == "string" and s.tipp ~= "" and (": " .. s.tipp)) or "")
        end
        if type(tipp) == "string" and tipp ~= "" then
          h.tipp = tipp
          h:EnableMouse(true)
          h:SetScript("OnEnter", function(self)
            RH.Sicher("GROB Tooltip", ZeigeTextTipp, self)
          end)
          h:SetScript("OnLeave", VersteckeTextTipp)
        end
        t.kopf[i] = k
      end
    end
  end
  t.zeilen = {}
  for i = 1, t.zeilenZahl do
    t.zeilen[i] = BaueTabellenZeile(t, i)
  end
  t.leer = GB.BaueLeer(t)
  t.leer:SetPoint("TOPLEFT", t, "TOPLEFT", 2, -t.kopfHoehe - 4)
  t.leer:SetWidth(t.breite - 4)
  t.leer:SetText(T("tab_leer"))
  t.leer:Hide()
  t.fuss = CreateFrame("Frame", nil, t)
  t.fuss:SetSize(t.breite, TAB_FUSS)
  t.fuss:SetPoint("TOPLEFT", t, "TOPLEFT", 0, -t.kopfHoehe - t.zeilenZahl * t.hoehe)
  t.weiter = GB.BaueKnopf(t.fuss, 20, 16, function()
    Blaettere(t, 1)
  end)
  t.weiter:SetPoint("RIGHT", t.fuss, "RIGHT", 0, 0)
  t.weiter.text:SetText("›")
  t.weiter.grund = T("tab_weiter")
  t.seitenText = t.fuss:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(t.seitenText, GB.GRAU)
  t.seitenText:SetPoint("RIGHT", t.weiter, "LEFT", -2, 0)
  t.seitenText:SetWidth(36)
  t.seitenText:SetJustifyH("CENTER")
  t.zurueck = GB.BaueKnopf(t.fuss, 20, 16, function()
    Blaettere(t, -1)
  end)
  t.zurueck:SetPoint("RIGHT", t.seitenText, "LEFT", -2, 0)
  t.zurueck.text:SetText("‹")
  t.fussText = t.fuss:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(t.fussText, GB.GRAU)
  t.fussText:SetPoint("LEFT", t.fuss, "LEFT", 0, 0)
  t.fussText:SetPoint("RIGHT", t.zurueck, "LEFT", -6, 0)
  t.fussText:SetJustifyH("LEFT")
  if t.fussText.SetWordWrap then
    t.fussText:SetWordWrap(false)
  end
  t.fuss:Hide()
  t:SetSize(t.breite, t.kopfHoehe + t.zeilenZahl * t.hoehe)
  t:SetScript("OnShow", function(self)
    if self.wartet then
      RH.Sicher("GROB Tabelle", ZeichneTabelle, self)
    end
  end)
  return t
end

-- Eine Zeile fuellen; false, wenn der Client den Itemnamen noch nicht kannte.
local function FuelleTabellenZeile(t, z, r)
  if type(r) ~= "table" then
    z.daten, z.item = nil, nil
    if z.spark then
      GB.FuelleSparkline(z.spark, nil)
    end
    z:Hide()
    return true
  end
  z.daten = r
  local zellen = type(r.zellen) == "table" and r.zellen or {}
  local geladen = true
  z.item = nil
  for j = 1, #t.spalten do
    local s, c = t.spalten[j], z.zellen[j]
    local w = zellen[j]
    if s.art == "item" and type(w) == "table" then
      local item = tonumber(w.item)
      if item and item <= 0 then
        item = nil
      end
      z.item = z.item or item
      if c then
        local name, da = GB.ItemName(item, w.name)
        geladen = geladen and da
        GB.SetzeIcon(c.icon, item)
        c.icon:Show()
        c.text:SetText(GB.Farbig(GB.ItemFarbe(item, w.q), name))
        local d = nil
        if w.spark ~= false then
          d = GB.Verlauf(item)
        end
        GB.FuelleSparkNeben(z.spark, d, c.text, z.nameBreite)
      end
    elseif c then
      if s.art == "item" then
        if c.icon then
          c.icon:Hide()
        end
        if z.spark then
          GB.FuelleSparkline(z.spark, nil)
        end
      end
      c.text:SetText(ZellText(s, w))
    end
  end
  if type(r.item) == "number" and r.item > 0 then
    z.item = r.item
  end
  if r.leise then
    z:SetAlpha(0.55)                -- erledigt, veraltet: leise wie die grauen Zeilen der Seite
  else
    z:SetAlpha(1)
  end
  z:Show()
  return geladen
end

ZeichneTabelle = function(t)
  if GB.Kampf() then
    t.wartet = true                 -- Kampfregel: OnShow oder das naechste Fuellen holt es nach
    return true
  end
  t.wartet = nil
  local daten = t.daten or {}
  local n = #daten
  local proSeite = math.max(1, math.min(t.sichtbar, t.zeilenZahl))
  local seiten = math.max(1, math.ceil(n / proSeite))
  t.seite = math.max(1, math.min(seiten, math.floor(tonumber(t.seite) or 1)))
  local ab = (t.seite - 1) * proSeite
  local alle = true
  for i = 1, t.zeilenZahl do
    local r = nil
    if i <= proSeite then
      r = daten[ab + i]
    end
    if not FuelleTabellenZeile(t, t.zeilen[i], r) then
      alle = false
    end
  end
  if n == 0 then
    t.leer:SetText(t.leerText or T("tab_leer"))
    t.leer:Show()
  else
    t.leer:Hide()
  end
  local fussText = t.fussInhalt or ""
  local blaettern = t.mitBlaettern and seiten > 1
  t.fuss:ClearAllPoints()
  local unter = math.max(1, math.min(proSeite, math.max(n, 1)))
  if t.fussFest then
    unter = proSeite                -- o.fussUnten: Blaettern und Fusszeile bleiben unten in der Karte, auch bei wenigen Zeilen
  end
  t.fuss:SetPoint("TOPLEFT", t, "TOPLEFT", 0, -t.kopfHoehe - unter * t.hoehe)
  if blaettern then
    t.seitenText:SetText(TF("tab_seite", t.seite, seiten))
    t.zurueck:Show()
    t.weiter:Show()
    t.seitenText:Show()
    GB.SetzeAktion(t.zurueck, t.seite > 1, T("tab_zurueck"))
    GB.SetzeAktion(t.weiter, t.seite < seiten, T("tab_weiter"))
  else
    t.zurueck:Hide()
    t.weiter:Hide()
    t.seitenText:Hide()
  end
  t.fussText:SetText(fussText)
  if blaettern or fussText ~= "" then
    t.fuss:Show()
  else
    t.fuss:Hide()
  end
  t.gezeigt = math.min(proSeite, n)
  t:SetHeight(GB.TabellenHoehe(t))
  return alle
end

-- zeilen = { { zellen = { Wert je Spalte }, tipp = Text oder { Texte }, item = Item-ID (Tooltip und Klick; sonst aus der Itemspalte),
--              leise = true (grau, ans Ende) } ... }
-- Werte je Art: text "Wort" oder { text, farbe, symbol }; zahl 1234 (Tausenderpunkt); geld Kupfer oder { kupfer, vor = "bis", art, farbe };
-- item { item, name, q, spark = false }; zustand Text, { beleg = "gemessen" } oder { status = "ok", text }; aktion "Kaufen" oder
-- { wort, symbol }; nil oder false: "-".
-- o = { zeilen = sichtbare Zeilen (hoechstens die gebauten), seite = n, leer = Satz ohne Zeilen, fuss = Text links unten }
function GB.FuelleTabelle(t, zeilen, o)
  o = type(o) == "table" and o or {}
  local vorn, hinten = {}, {}
  for _, r in ipairs(type(zeilen) == "table" and zeilen or {}) do
    if type(r) == "table" then
      if r.leise then
        table.insert(hinten, r)
      else
        table.insert(vorn, r)
      end
    end
  end
  for _, r in ipairs(hinten) do
    table.insert(vorn, r)            -- graue Zeilen (erledigt, veraltet) stehen am Ende, wie auf der Seite
  end
  t.daten = vorn
  if tonumber(o.zeilen) then
    t.sichtbar = math.max(1, math.min(t.zeilenZahl, math.floor(tonumber(o.zeilen))))
  end
  if tonumber(o.seite) then
    t.seite = tonumber(o.seite)
  end
  if o.leer ~= nil then
    t.leerText = o.leer
  end
  t.fussInhalt = o.fuss
  return ZeichneTabelle(t)
end

-- Hoehe der Tabelle, wie sie gerade gezeigt wird: Kopf, Zeilen (leer: eine Zeile fuer den Satz) und, wenn sichtbar, der Fuss.
function GB.TabellenHoehe(t)
  local n = math.max(1, tonumber(t.gezeigt) or t.sichtbar or 1)
  if t.fussFest then
    n = math.max(1, math.min(t.sichtbar or t.zeilenZahl, t.zeilenZahl))
  end
  local h = t.kopfHoehe + n * t.hoehe
  if t.fuss and t.fuss:IsShown() then
    h = h + TAB_FUSS
  end
  return h
end

-- ---------------------------------------------------------------------------
-- Karte (wie .karte/.block der Seite): Grund GB.KARTE, Rand GB.RAND, Innenabstand; oben eine Titelzeile mit dem Titel links (s4) und
-- dem Verweis rechts (s2 leise, "Versorgung ›"). Ein Klick auf die Titelzeile springt (bereich/reiter) oder ruft o.klick.
-- Raster: GB.KARTE_ABSTAND zwischen Karten, GB.KARTE_INNEN waagrecht und GB.KARTE_INNEN_Y senkrecht innen, GB.KARTE_KOPF Titelzeile.
-- ---------------------------------------------------------------------------

GB.KARTE_ABSTAND, GB.KARTE_INNEN, GB.KARTE_INNEN_Y, GB.KARTE_KOPF = 8, 8, 6, 16
local KARTE_LUECKE = 4              -- zwischen Titelzeile und Inhalt

-- Hoehe einer Karte fuer einen Inhalt von `inhalt` px (mit oder ohne Titelzeile).
function GB.KartenHoehe(inhalt, mitKopf)
  local h = (tonumber(inhalt) or 0) + 2 * GB.KARTE_INNEN_Y
  if mitKopf ~= false then
    h = h + GB.KARTE_KOPF + KARTE_LUECKE
  end
  return h
end

-- Lage des Inhalts in der Karte (x, y ab TOPLEFT) und seine Breite.
function GB.KartenInnen(k)
  local y = -GB.KARTE_INNEN_Y
  if k.mitKopf then
    y = y - GB.KARTE_KOPF - KARTE_LUECKE
  end
  return GB.KARTE_INNEN, y, math.max(1, (tonumber(k.breite) or 0) - 2 * GB.KARTE_INNEN)
end

local function KartenKlick(kopf)
  local k = kopf.karte
  if type(k.klick) == "function" then
    k.klick(k)
  elseif k.bereich and RH.Grob and type(RH.Grob.Springe) == "function" then
    RH.Grob.Springe(k.bereich, k.reiter)
  end
end

-- titel/verweis: Texte (nil: keine Titelzeile, wenn beide fehlen). o = { breite, hoehe, bereich, reiter, klick = function(karte) }.
function GB.BaueKarte(eltern, titel, verweis, o)
  o = type(o) == "table" and o or {}
  local k = CreateFrame("Frame", nil, eltern)
  k.breite, k.hoehe = tonumber(o.breite) or 200, tonumber(o.hoehe) or 100
  k:SetSize(k.breite, k.hoehe)
  local rand = k:CreateTexture(nil, "BACKGROUND")
  rand:SetAllPoints(k)
  GB.Faerbe(rand, GB.FarbeRGB(GB.RAND))
  local grund = k:CreateTexture(nil, "BORDER")
  grund:SetPoint("TOPLEFT", k, "TOPLEFT", 1, -1)
  grund:SetPoint("BOTTOMRIGHT", k, "BOTTOMRIGHT", -1, 1)
  GB.Faerbe(grund, GB.FarbeRGB(GB.KARTE))
  k.bereich, k.reiter, k.klick = o.bereich, o.reiter, o.klick
  k.mitKopf = titel ~= nil or verweis ~= nil
  if k.mitKopf then
    local kopf = CreateFrame("Button", nil, k)
    kopf:SetPoint("TOPLEFT", k, "TOPLEFT", GB.KARTE_INNEN, -GB.KARTE_INNEN_Y)
    kopf:SetPoint("TOPRIGHT", k, "TOPRIGHT", -GB.KARTE_INNEN, -GB.KARTE_INNEN_Y)
    kopf:SetHeight(GB.KARTE_KOPF)
    kopf.karte = k
    k.titel = kopf:CreateFontString(nil, "OVERLAY", "GameFontHighlight")       -- s4: Titel einer Karte, Farbe text
    GB.SetzeFarbe(k.titel, GB.WEISS)
    k.titel:SetPoint("LEFT", kopf, "LEFT", 0, 0)
    k.titel:SetJustifyH("LEFT")
    k.verweis = kopf:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")  -- s2 leise
    GB.SetzeFarbe(k.verweis, GB.GRAU)
    k.verweis:SetPoint("RIGHT", kopf, "RIGHT", 0, 0)
    k.verweis:SetJustifyH("RIGHT")
    for _, t in ipairs({ k.titel, k.verweis }) do
      if t.SetWordWrap then
        t:SetWordWrap(false)
      end
    end
    k.titel:SetText(titel or "")
    k.verweis:SetText(verweis or "")
    kopf:SetScript("OnClick", function(self)
      RH.Sicher("GROB Karte", KartenKlick, self)
    end)
    kopf:SetScript("OnEnter", function(self)
      self.tipp = self.karte.tipp
      RH.Sicher("GROB Tooltip", ZeigeTextTipp, self)
    end)
    kopf:SetScript("OnLeave", VersteckeTextTipp)
    k.kopf = kopf
  end
  k:Hide()
  return k
end

-- t = { titel, verweis, tipp (Kurzinfo der Titelzeile), breite, hoehe } (nil: Karte verstecken). Gibt die Hoehe zurueck.
function GB.FuelleKarte(k, t)
  if type(t) ~= "table" then
    k.tipp = nil
    k:Hide()
    return 0
  end
  if tonumber(t.breite) then
    k.breite = tonumber(t.breite)
    k:SetWidth(k.breite)
  end
  if tonumber(t.hoehe) then
    k.hoehe = tonumber(t.hoehe)
    k:SetHeight(k.hoehe)
  end
  if k.mitKopf then
    if t.titel ~= nil then
      k.titel:SetText(t.titel)
    end
    if t.verweis ~= nil then
      k.verweis:SetText(t.verweis)
    end
  end
  k.tipp = t.tipp
  k:Show()
  return k.hoehe
end

-- ---------------------------------------------------------------------------
-- Kachelreihe (Paar zu seiten.kacheln): n Kennzahlen nebeneinander, die gezeigten teilen sich die Breite.
-- ---------------------------------------------------------------------------

-- o = { abstand = 8, bezug = Rahmen, punkt = "TOPLEFT" (Punkt am Bezug), x = 0, y = 0 }: die erste Kachel liegt mit TOPLEFT dort.
function GB.BaueKachelReihe(eltern, n, breite, o)
  o = type(o) == "table" and o or {}
  local r = { n = math.max(1, math.floor(tonumber(n) or 1)), breite = tonumber(breite) or 0, abstand = tonumber(o.abstand) or 8,
              bezug = o.bezug or eltern, punkt = o.punkt or "TOPLEFT", x = tonumber(o.x) or 0, y = tonumber(o.y) or 0, kacheln = {} }
  for i = 1, r.n do
    r.kacheln[i] = GB.BaueKennzahl(eltern, r.breite)
  end
  r.hoehe = KENNZAHL_HOCH
  return r
end

-- liste = { Kachel wie GB.FuelleKennzahl (titel, wert, klein, farbe, tipp) und symbol = Begriff des Symbolsatzes } (hoechstens n);
-- o = { breite = verfuegbare Breite (sonst die beim Bauen) }. Gibt die Zahl der gezeigten Kacheln zurueck.
function GB.FuelleKachelReihe(r, liste, o)
  o = type(o) == "table" and o or {}
  liste = type(liste) == "table" and liste or {}
  local zahl = math.min(#liste, r.n)
  local breite = tonumber(o.breite) or r.breite
  local w = 0
  if zahl > 0 then
    w = math.floor((breite - (zahl - 1) * r.abstand) / zahl)
  end
  for i = 1, r.n do
    local k = r.kacheln[i]
    local t = liste[i]
    if type(t) == "table" and i <= zahl then
      local kachel = {}
      for schluessel, wert in pairs(t) do
        kachel[schluessel] = wert        -- Kopie: die Liste des Aufrufers bleibt, wie sie war
      end
      kachel.breite = w
      if kachel.symbol then
        kachel.titel = MitSymbol(kachel.symbol, kachel.titel)
      end
      k:ClearAllPoints()
      k:SetPoint("TOPLEFT", r.bezug, r.punkt, r.x + (i - 1) * (w + r.abstand), r.y)
      GB.FuelleKennzahl(k, kachel)
    else
      GB.FuelleKennzahl(k, nil)
    end
  end
  r.gezeigt = zahl
  return zahl
end

-- ---------------------------------------------------------------------------
-- Filterleiste (Paar zu bausteine.filterleiste): je Gruppe ein leises Wort und kleine Umschaltknoepfe, der gewaehlte in Gold.
-- ---------------------------------------------------------------------------

local FILTER_HOCH = 16

-- gruppen = { { schluessel, titel, wahl = { { schluessel, text, symbol } ... } } ... }; klick(gruppe, wahl) beim Umschalten.
-- o = { breite = hoechstens px (sonst unbegrenzt) }
function GB.BaueFilterLeiste(eltern, gruppen, klick, o)
  o = type(o) == "table" and o or {}
  local f = CreateFrame("Frame", nil, eltern)
  f:SetHeight(FILTER_HOCH)
  f.breite = tonumber(o.breite)
  f.gruppen = {}
  for gi, g in ipairs(type(gruppen) == "table" and gruppen or {}) do
    local gruppe = { schluessel = g.schluessel or g[1], knoepfe = {} }
    gruppe.titel = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    GB.SetzeFarbe(gruppe.titel, GB.GRAU)
    gruppe.titel:SetText(g.titel or g[2] or "")
    for _, w in ipairs(type(g.wahl) == "table" and g.wahl or {}) do
      local wahl = w.schluessel or w[1]
      local k = GB.BaueKnopf(f, 40, FILTER_HOCH, function()
        if type(klick) == "function" then
          klick(gruppe.schluessel, wahl)
        end
      end)
      k.text:ClearAllPoints()
      k.text:SetPoint("CENTER", k, "CENTER", 0, 0)
      k.text:SetJustifyH("CENTER")
      k.wahlSchluessel = wahl
      k.inhalt = MitSymbol(w.symbol, w.text or w[2] or tostring(wahl))
      table.insert(gruppe.knoepfe, k)
    end
    f.gruppen[gi] = gruppe
  end
  return f
end

-- gewaehlt = { [gruppe] = wahl }. Setzt Texte, Breiten (nach dem Text) und die Markierung; gibt die belegte Breite zurueck.
function GB.FuelleFilterLeiste(f, gewaehlt)
  gewaehlt = type(gewaehlt) == "table" and gewaehlt or {}
  local x = 0
  for gi, g in ipairs(f.gruppen) do
    if gi > 1 then
      x = x + 12
    end
    g.titel:ClearAllPoints()
    g.titel:SetPoint("LEFT", f, "LEFT", x, 0)
    x = x + math.floor(GB.TextBreite(g.titel) + 4)
    for _, k in ipairs(g.knoepfe) do
      k.text:SetText(k.inhalt)
      local w = math.max(24, math.floor(GB.TextBreite(k.text) + 12))
      k:SetWidth(w)
      k:ClearAllPoints()
      k:SetPoint("LEFT", f, "LEFT", x, 0)
      GB.WaehleKnopf(k, gewaehlt[g.schluessel] == k.wahlSchluessel)
      x = x + w + 2
    end
  end
  f:SetWidth(math.max(1, x))
  return x
end

-- ---------------------------------------------------------------------------
-- Auswahl (Paar zur Aufklappliste der Seite, <select>): ein Klick auf einen Knopf zeigt ALLE Moeglichkeiten auf einmal ueber dem
-- Inhalt, bei vielen in bis zu drei Spalten (nichts zu blaettern); die gewaehlte ist golden, ein Zusatz ("ungeprueft") steht rechts
-- im Eintrag und bleibt sichtbar, wenn der Name gekuerzt wird. Klick auf einen Eintrag waehlt und schliesst; Esc, ein Klick daneben
-- (auch auf den Knopf), ein Wechsel von Bereich oder Reiter (die Flaeche wird versteckt) schliessen ebenfalls.
-- Gebaut wird einmal (Spalten x Zeilen Eintraege); Zeigen setzt nur Texte, Lage und Sichtbarkeit. Im Kampf oeffnet sie nicht und
-- ruft nichts Geschuetztes (Tasten nur ausserhalb des Kampfes).
-- ---------------------------------------------------------------------------

local AUSWAHL_HOCH = 18             -- ein Eintrag
local AUSWAHL_RAND = 4              -- innen
local AUSWAHL_LUECKE = 4            -- zwischen den Spalten
local AUSWAHL_ZEICHEN = 6.5         -- je Zeichen (Englisch), wenn der Client weniger misst
local AUSWAHL_SPALTE_MIN = 120

local function AuswahlZeichen(text)
  text = string.gsub(tostring(text or ""), "|c%x%x%x%x%x%x%x%x", "")
  text = string.gsub(text, "|r", "")
  text = string.gsub(text, "|T.-|t", "MM")
  local _, n = string.gsub(text, "[^\128-\191]", "")
  return n
end

-- Breite eines Textfelds, eher zu gross als zu klein (der Client misst, sonst 6,5 px je Zeichen).
local function AuswahlBreite(fs)
  local text = fs.GetText and fs:GetText() or ""
  return math.max(GB.TextBreite(fs), AuswahlZeichen(text) * AUSWAHL_ZEICHEN)
end

function GB.SchliesseAuswahl(a)
  if type(a) ~= "table" then
    return
  end
  a.offen, a.von = false, nil
  a:Hide()
  a.faenger:Hide()
end

-- true, wenn die Auswahl offen ist (mit von: offen fuer diesen Knopf).
function GB.AuswahlOffen(a, von)
  return type(a) == "table" and a.offen == true and (von == nil or a.von == von)
end

local function AuswahlKlick(k)
  local a, e = k.auswahl, k.eintrag
  if not a or type(e) ~= "table" or e.mehr then
    return
  end
  local klick, von = a.klickJetzt or a.klick, a.von
  GB.SchliesseAuswahl(a)
  if type(klick) == "function" then
    klick(e.wert, e, von)
  end
end

local function AuswahlTipp(k)
  local e = k.eintrag
  if not GameTooltip or type(e) ~= "table" then
    return
  end
  GameTooltip:SetOwner(k, "ANCHOR_RIGHT")
  local kopf = tostring(e.text or "")
  if e.zusatz and e.zusatz ~= "" then
    kopf = kopf .. "  " .. e.zusatz
  end
  GB.TippText(kopf)
  local tipp = e.tipp
  if type(tipp) == "string" then
    tipp = { tipp }
  end
  for _, z in ipairs(type(tipp) == "table" and tipp or {}) do
    GB.TippZeile(z, GB.WEISS, true)
  end
  GameTooltip:Show()
end

-- flaeche: der Rahmen, in dem die Auswahl bleiben muss (ihre Groesse: o.breite/o.hoehe, sonst flaeche.breite/hoehe, sonst 760 x 500).
-- o = { breite, hoehe, spalten = 3 (hoechstens), zeilen = 12 (hoechstens je Spalte), klick = function(wert, eintrag, von) }
function GB.BaueAuswahl(flaeche, o)
  o = type(o) == "table" and o or {}
  local a = CreateFrame("Frame", nil, flaeche)
  a.flaeche = flaeche
  a.breite = tonumber(o.breite) or tonumber(flaeche.breite) or 760
  a.hoehe = tonumber(o.hoehe) or tonumber(flaeche.hoehe) or 500
  a.spaltenMax = math.max(1, math.min(3, math.floor(tonumber(o.spalten) or 3)))
  a.zeilenMax = math.max(1, math.floor(tonumber(o.zeilen) or 12))
  a.klick = o.klick
  a.offen = false
  -- Faenger ueber der ganzen Flaeche, unter der Auswahl: ein Klick daneben (auch auf den Knopf) schliesst
  local f = CreateFrame("Button", nil, flaeche)
  f:SetAllPoints(flaeche)
  f:SetFrameStrata("DIALOG")
  if f.RegisterForClicks then
    f:RegisterForClicks("AnyUp")
  end
  f:SetScript("OnClick", function()
    RH.Sicher("GROB Auswahl", GB.SchliesseAuswahl, a)
  end)
  f:Hide()
  a.faenger = f
  a:SetFrameStrata("DIALOG")
  if a.SetFrameLevel and f.GetFrameLevel then
    local stufe = tonumber(f:GetFrameLevel())
    if stufe then
      a:SetFrameLevel(stufe + 10)
    end
  end
  a:EnableMouse(true)                                   -- Klicks zwischen den Eintraegen fallen nicht auf den Faenger
  local rand = a:CreateTexture(nil, "BACKGROUND")
  rand:SetAllPoints(a)
  GB.Faerbe(rand, GB.FarbeRGB(GB.RAND))
  local grund = a:CreateTexture(nil, "BORDER")
  grund:SetPoint("TOPLEFT", a, "TOPLEFT", 1, -1)
  grund:SetPoint("BOTTOMRIGHT", a, "BOTTOMRIGHT", -1, 1)
  GB.Faerbe(grund, GB.FarbeRGB(GB.TIEF))
  a.knoepfe = {}
  for i = 1, a.spaltenMax * a.zeilenMax do
    local k = GB.BaueKnopf(a, AUSWAHL_SPALTE_MIN, AUSWAHL_HOCH, AuswahlKlick)
    k.auswahl = a
    k.zusatz = k:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    GB.SetzeFarbe(k.zusatz, GB.GRAU)
    k.zusatz:SetPoint("RIGHT", k, "RIGHT", -4, 0)
    k.zusatz:SetJustifyH("RIGHT")
    if k.zusatz.SetWordWrap then
      k.zusatz:SetWordWrap(false)
    end
    k:SetScript("OnEnter", function(self)
      RH.Sicher("GROB Tooltip", AuswahlTipp, self)
    end)
    k:SetScript("OnLeave", VersteckeTextTipp)
    k:Hide()
    a.knoepfe[i] = k
  end
  -- Esc schliesst nur die Auswahl (nicht das Fenster); alle anderen Tasten gehen weiter ans Spiel. Nur ausserhalb des Kampfes.
  if a.EnableKeyboard and a.SetPropagateKeyboardInput then
    a.mitTasten = true
    a:EnableKeyboard(true)
    a:SetScript("OnKeyDown", function(self, taste)
      if taste == "ESCAPE" and not GB.Kampf() then
        self:SetPropagateKeyboardInput(false)
        RH.Sicher("GROB Auswahl", GB.SchliesseAuswahl, self)
      end
    end)
  end
  -- Bereich oder Reiter gewechselt (die Flaeche wird versteckt): zu, damit sie beim naechsten Zeigen nicht wieder auftaucht
  a:SetScript("OnHide", function(self)
    if self.offen then
      GB.SchliesseAuswahl(self)
    end
  end)
  a:Hide()
  return a
end

-- eintraege = { { wert, text, zusatz = farbiger Text rechts, tipp = Text oder { Texte } } ... }
-- o = { x, y, h = Lage des Knopfs in der Flaeche (links, oben nach unten positiv, Hoehe), breite = kleinste Spaltenbreite,
--       gewaehlt = wert, von = Kennung des Knopfs, klick = function(wert, eintrag, von) (sonst die beim Bauen) }
-- Oeffnet unter dem Knopf (passt es dort nicht: darueber, sonst so tief es geht); ist sie fuer denselben Knopf offen, schliesst sie.
-- Gibt true zurueck, wenn sie jetzt offen ist. Im Kampf: nichts.
function GB.ZeigeAuswahl(a, eintraege, o)
  o = type(o) == "table" and o or {}
  if GB.Kampf() then
    return false
  end
  if a.offen and o.von ~= nil and a.von == o.von then
    GB.SchliesseAuswahl(a)
    return false
  end
  eintraege = type(eintraege) == "table" and eintraege or {}
  local n = #eintraege
  local kx, ky, kh = tonumber(o.x) or 0, tonumber(o.y) or 0, tonumber(o.h) or 0
  -- wie viele Zeilen passen: unter oder ueber dem Knopf, notfalls die ganze Hoehe
  local unten = a.hoehe - (ky + kh) - 2
  local oben = ky - 2
  local function Zeilen(platz)
    return math.floor((platz - 2 * AUSWAHL_RAND) / AUSWAHL_HOCH)
  end
  local je = math.min(a.zeilenMax, math.max(Zeilen(unten), Zeilen(oben), 1))
  if n > a.spaltenMax * je then
    je = math.min(a.zeilenMax, math.max(1, Zeilen(a.hoehe)))
  end
  local spalten = math.max(1, math.min(a.spaltenMax, math.ceil(n / je)))
  local platz = spalten * je
  local zeigen = math.min(n, platz, #a.knoepfe)
  local mehr = 0
  if n > zeigen then
    zeigen = math.max(0, math.min(platz, #a.knoepfe) - 1)
    mehr = n - zeigen
  end
  local zahl = zeigen + ((mehr > 0 and 1) or 0)
  local zeilen = math.max(1, math.ceil(zahl / spalten))
  -- Texte setzen und messen
  local noetig = math.max(AUSWAHL_SPALTE_MIN, tonumber(o.breite) or 0)
  for i = 1, #a.knoepfe do
    local k = a.knoepfe[i]
    local e = eintraege[i]
    if i <= zeigen and type(e) == "table" then
      k.eintrag = e
    elseif i == zeigen + 1 and mehr > 0 then
      k.eintrag = { mehr = true, text = "+" .. mehr }
    else
      k.eintrag = nil
    end
    if k.eintrag then
      k.text:SetText(tostring(k.eintrag.text or k.eintrag.wert or ""))
      k.zusatz:SetText(k.eintrag.zusatz or "")
      local zw = 0
      if (k.eintrag.zusatz or "") ~= "" then
        zw = AuswahlBreite(k.zusatz) + 8
      end
      k.zusatzBreite = zw
      noetig = math.max(noetig, math.floor(AuswahlBreite(k.text) + zw + 14 + 0.5))
    end
  end
  local hoechstens = math.floor((a.breite - 2 * AUSWAHL_RAND - (spalten - 1) * AUSWAHL_LUECKE) / spalten)
  local sw = math.min(noetig, hoechstens)
  local w = 2 * AUSWAHL_RAND + spalten * sw + (spalten - 1) * AUSWAHL_LUECKE
  local h = 2 * AUSWAHL_RAND + zeilen * AUSWAHL_HOCH
  -- Lage in der Flaeche
  local x = math.max(0, math.min(kx, a.breite - w))
  local y = ky + kh + 2
  if y + h > a.hoehe then
    if ky - 2 - h >= 0 then
      y = ky - 2 - h
    else
      y = math.max(0, a.hoehe - h)
    end
  end
  for i = 1, #a.knoepfe do
    local k = a.knoepfe[i]
    if k.eintrag then
      local sp = math.floor((i - 1) / zeilen)              -- spaltenweise: erst nach unten, dann die naechste Spalte
      local zl = (i - 1) % zeilen
      k:SetSize(sw, AUSWAHL_HOCH)
      k:ClearAllPoints()
      k:SetPoint("TOPLEFT", a, "TOPLEFT", AUSWAHL_RAND + sp * (sw + AUSWAHL_LUECKE), -(AUSWAHL_RAND + zl * AUSWAHL_HOCH))
      k.text:ClearAllPoints()
      k.text:SetPoint("LEFT", k, "LEFT", 8, 0)
      k.text:SetPoint("RIGHT", k, "RIGHT", -(4 + k.zusatzBreite), 0)
      GB.WaehleKnopf(k, (not k.eintrag.mehr) and o.gewaehlt ~= nil and k.eintrag.wert == o.gewaehlt)
      if k.eintrag.mehr then
        GB.SetzeFarbe(k.text, GB.GRAU)
      end
      k:Show()
    else
      k:Hide()
    end
  end
  a:SetSize(w, h)
  a:ClearAllPoints()
  a:SetPoint("TOPLEFT", a.flaeche, "TOPLEFT", x, -y)
  a.x, a.y, a.spalten, a.zeilen, a.gezeigt = x, y, spalten, zeilen, zahl
  a.klickJetzt = o.klick
  a.von = o.von
  a.offen = true
  a.faenger:Show()
  a:Show()
  if a.mitTasten then
    pcall(a.SetPropagateKeyboardInput, a, true)
  end
  return true
end
