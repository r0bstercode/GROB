-- RobsHandel, GROB-Hauptfenster (GS2, doku\GROB-Eigenstaendig-Plan-2026-12-02.md, Abschnitt 5 und 12; Ein Fenster EF2,
-- doku\GROB-Ein-Fenster-Plan-2026-12-02.md und doku\Ein-Fenster-Layouts-2026-12-02.md, Abschnitt 1).
--
-- Ein Fenster (936 x 600, Seitenflaeche 760 x 500, RH.Grob.Flaeche()): links die Bereiche in der Reihenfolge der Seite (je Symbol und Name), oben die Reiter des Bereichs, unten
-- "Stand HH:MM · /reload holt neue Daten". Oeffnen mit /grob. Der Bereich "Übersicht" ist gebaut wie die Startseite (S2d, karten.seite_jetzt):
-- Kopf mit fuenf Kacheln, links Heute handeln und Diese Woche, rechts Versorgung, Markt-Radar und Gold, unten die Leiste. Was nur das Spiel
-- weiss: Jetzt entscheiden aus der Kaufliste RH.Kauf.Liste als eigene Zeilen oben in Heute handeln (jede springt nach "Am AH › Kaufen"
-- zu ihrem Item); Listen, letzte Runde, Datenstand hinten in der Leiste.
-- Hier wird nichts gerechnet, was die Engine rechnet.
--
-- AH-Modus (Ein Fenster): Bei AUCTION_HOUSE_SHOW geht GROB auf dem Bereich "Am AH" auf (GrobAH.lua; abschaltbar mit
-- RobsHandelDB.grob.amAH = false, Befehl "/grob ah") und legt sich 360 x 480 neben Blizzards AuctionHouseFrame (Platzregeln
-- Layouts 1.3: rechts ab 368 px frei, schmal 300 ab 300 px, sonst links, sonst als 28-px-Lasche am rechten Rand). Die Navigation
-- klappt ein (S11, Robs Entscheidung): eine 24 px schmale Leiste mit nur zwei Symbolen, dem Bereich, in dem man ist, und "Menü
-- aufklappen". Ein Klick darauf zeigt das ganze Menue mit Symbol und Name ueber dem Inhalt; nach der Wahl klappt es wieder ein. Bei AUCTION_HOUSE_CLOSED kommen Groesse, Lage und der vorige Bereich zurueck. Am Briefkasten
-- (MAIL_SHOW) oeffnet GROB "Am AH › Verkaufen" nur, wenn die Einstellung postOeffnen an ist (ab Werk aus, Kern.lua).
-- Blizzards Fenster wird nie bewegt; GROB setzt nur seine eigene Lage.
--
-- Springen: RH.Grob.Springe(bereich, reiter, zustand) merkt den Zustand des offenen Bereichs (Filter, Auswahl per Item-ID,
-- Seite) auf einem Stapel; RH.Grob.Zurueck() stellt ihn wieder her. Bereiche melden ihren Zustand mit RH.Grob.MeldeZustand und
-- holen einen uebergebenen mit RH.Grob.NimmZustand. RH.Grob.ItemKlick(item): AH offen -> RH.AH.Suche, sonst Markt-Itemprofil.
--
-- Bauregeln:
--  - Spaet bauen: Das Fenster entsteht beim ersten Oeffnen, ein Bereich beim ersten Anklicken, jeder in eigenem pcall.
--  - Kein OnUpdate: Neu gezeichnet wird beim Oeffnen, beim Wechsel von Bereich oder Reiter und auf wenige Ereignisse (Gold,
--    Itemdaten), hoechstens alle 0,5 s und nur, wenn das Fenster offen ist.
--  - Kampfregel (Robs Entscheidung E3, 02.12.): Bei PLAYER_REGEN_DISABLED blendet sich das Fenster aus und merkt sich, dass es
--    offen war; bei PLAYER_REGEN_ENABLED kommt es wieder. Im Kampf wird nichts gebaut und nichts gezeichnet.
--  - Diese Datei ruft das Auktionshaus nie selbst: Suchen, Einstellen, Abbrechen gehen nur ueber RH.AH (AHAktion.lua).
-- Lage, gewaehlter Bereich und Reiter stehen in RobsHandelDB.grob (kontoweit).

local _, RH = ...
local GB = RH.GB
local L = RH.L

-- Fenster ausserhalb des AH 936 x 600: Seitenflaeche 760 x 500 (RH.Grob.Flaeche, doku\Spielfenster-Bausteine.md "Breitenraster").
-- Am AH bleibt die Hoehe 480 (Inhalt 316 bzw. 256 x 380).
local BREITE, HOEHE = 936, 600
local HOEHE_AH = 480
local TITEL_ZUSATZ_BREITE, TITEL_ZUSATZ_HOCH = 56, 20   -- Titelleiste rechts, links neben dem X (S14: Duebel Counter)
local TITEL_ZUSATZ_X = 32                                -- Abstand vom rechten Rand (das X ist 32 breit)
local KOPF = 44                    -- Hoehe des Kopfs bis zur Navigation
local FUSS = 28
local NAV_BREITE = 150
local NAV_HOCH = 22
local INHALT_X = NAV_BREITE + 16
local REITER_MAX = 7
local REITER_HOCH = 20
local NAMEN_VERSUCHE = 5            -- so oft hoechstens neu zeichnen, weil der Client Itemnamen nachgeliefert hat
local INHALT_BREITE = BREITE - INHALT_X - 10

-- AH-Modus (doku\Ein-Fenster-Layouts-2026-12-02.md, 1.3 und 1.4)
local AH_BREITE, AH_SCHMAL = 360, 300
local AH_ABSTAND = 8
local AH_FREI_RECHTS = 368          -- ab so viel freiem Platz rechts vom AH: angedockt 360
local SYMBOL_BREITE = 24            -- Navigation als Symbolleiste
local SYMBOL_X = 8 + SYMBOL_BREITE + 4
local LASCHE_BREITE, LASCHE_HOEHE = 28, 96
local VERLAUF_MAX = 20

-- Bereiche wie auf der Seite (Plan Abschnitt 4), je mit den Reitern, die es im Spiel geben soll. "system" steht unten.
local BEREICHE = {
  { "am_ah", { "kaufen", "verkaufen", "meine_auktionen" } },
  { "uebersicht", {} },
  { "handeln", { "alle", "kaufen", "verkaufen", "herstellen", "pruefen", "chancen" } },
  { "lager", { "bestand", "reserviert", "liegt_lange", "kapital" } },
  { "versorgung", { "vorrat", "einkauf", "verbrauch", "buffs", "raidzettel" } },
  { "listen", { "listen_uebersicht", "ziel", "profile", "itemsuche", "charaktere" } },
  { "produktion", { "rezepte", "chargen", "kaufen_oder_herstellen", "rezept_oder_beruf" } },
  { "markt", { "suche" } },
  { "kalender", { "woche", "termine", "ziele" } },
  { "aktivitaeten", { "runden", "farm_radar" } },
  { "analysen", { "bilanz", "tag", "erfolg", "zeitstrahl" } },
  { "gilde", { "g_feed", "g_mitglieder", "g_runden", "g_preise", "g_rezepte", "g_bestand", "g_freigabe" } },
  { "system", { "status", "datenstand" } },
}
local UNTEN = { system = true }

-- Symbole der Navigation: aus dem einen Symbolsatz (S13, GB.SymPfad("bereich_..."), GrobSymbole.lua); fehlt die Datei, diese
-- Spielsymbole wie bisher. Eingeklappt (am AH) steht der Name im Tooltip.
local MENUE_AUF_BILD = "Interface\\ChatFrame\\ChatFrameExpandArrow"   -- Rueckfall fuer "Menü aufklappen" (S11)
local SYMBOLE = {
  am_ah = "Interface\\Icons\\INV_Misc_Coin_02",
  uebersicht = "Interface\\Icons\\INV_Misc_Note_01",
  handeln = "Interface\\Icons\\INV_Misc_Bag_10",
  lager = "Interface\\Icons\\INV_Box_01",
  versorgung = "Interface\\Icons\\INV_Potion_54",
  listen = "Interface\\Icons\\INV_Scroll_03",
  produktion = "Interface\\Icons\\Trade_BlackSmithing",
  markt = "Interface\\Icons\\INV_Misc_Spyglass_02",
  kalender = "Interface\\Icons\\INV_Misc_PocketWatch_01",
  aktivitaeten = "Interface\\Icons\\INV_Misc_Map_01",
  analysen = "Interface\\Icons\\INV_Misc_Book_09",
  gilde = "Interface\\Icons\\INV_Shirt_GuildTabard_01",
  system = "Interface\\Icons\\INV_Misc_Gear_01",
}

local AKTIONEN = { kaufen = true, einstellen = true, herstellen = true, behalten = true, haendler = true, farmen = true, pruefen = true }
local ARTEN = { angeln = true, bergbau = true, dungeon = true }

local fenster = nil
local titelZusatzZeichne = nil      -- RH.Grob.TitelZusatz: zeichnet den Platz in der Titelleiste
local zurueckNachKampf = false     -- war offen, als der Kampf begann
local neuZeichnen = false          -- im Kampf verpasstes Zeichnen
local zeichnenGeplant = false
local namenVersuche = 0
local nameWartet = false
local inhalt = {}                  -- Bereich -> { baue, zeichne }; was fehlt, zeigt "kommt"
local seiten = {}                  -- Bereich -> gebauter Rahmen (false: Bau gescheitert)
local PlaneZeichnen               -- unten definiert; die Anmeldestelle RH.GrobBereich ruft es erst zur Laufzeit
local schmalOk = {}                -- Bereich -> true: kann im 316-px-Inhalt am AH zeichnen (sonst volle Breite)

-- AH-Modus
local modus = "normal"             -- "normal" | "ah" (Auktionshaus offen) | "post" (vom Briefkasten geoeffnet)
local vorher = nil                 -- { offen, bereich } vor dem AH- oder Post-Modus
local lage = nil                   -- Ergebnis von BerechneLage: { art = "rechts"|"schmal"|"links"|"klapp"|"frei", breite, x, y }
local zugeklappt = false           -- Klappmodus: nur die Lasche ist zu sehen
local lasche = nil
local menueOffen = false           -- S11: am AH eingeklappte Navigation aufgeklappt (bis zur naechsten Wahl)

-- Springen und Zurueck
RH.Grob = RH.Grob or {}
local verlauf = {}                 -- Stapel { bereich, reiter, zustand }
RH.GrobVerlauf = verlauf
local wartend = {}                 -- Bereich -> Zustand fuer sein naechstes Zeichnen (Springe/Zurueck)
local melder = {}                  -- Bereich -> function() -> aktueller Zustand

RH.grobMessung = { bauen = nil, zeichnen = nil }

local function Uhr()
  if debugprofilestop then
    return debugprofilestop()
  end
  return nil
end

local function Ablage()
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  if type(db.grob) ~= "table" then
    db.grob = {}
  end
  if type(db.grob.reiter) ~= "table" then
    db.grob.reiter = {}
  end
  return db.grob
end

local function FindeBereich(schluessel)
  for i = 1, #BEREICHE do
    if BEREICHE[i][1] == schluessel then
      return BEREICHE[i]
    end
  end
  return nil
end

local function Bereich()
  local a = Ablage()
  if a and FindeBereich(a.bereich) then
    return a.bereich
  end
  return "uebersicht"
end

local function Reiter(bereich)
  local b = FindeBereich(bereich)
  if not b or #b[2] == 0 then
    return nil
  end
  local a = Ablage()
  local r = a and a.reiter[bereich]
  for i = 1, #b[2] do
    if b[2][i] == r then
      return r
    end
  end
  return b[2][1]
end

-- ---------------------------------------------------------------------------
-- Bereich "Übersicht": liest nur Daten.lua (ueber GB.Daten, auch gepackt), die Listensicht (RH.ListenLage, KaufLage.lua) und das Gold live.
-- ---------------------------------------------------------------------------

-- Der Kopf der Uebersicht (Statuszeile, Versionen, Kennzahlen, Graph Gold und Lagerwert) steht in GrobKopf.lua (RH.GrobKopf, in der
-- TOC vor dieser Datei). Fehlt er (z. B. nach einem Update nur mit /reload, ohne Neustart), bleibt die Uebersicht wie vorher.
local function Kopf()
  local k = RH.GrobKopf
  if type(k) == "table" and type(k.Baue) == "function" and type(k.Zeichne) == "function" then
    return k
  end
  return nil
end

-- Uebersicht wie die Startseite (S2d, doku\Gestaltung-Regeln.md Abschnitt 8, Zeile "Übersicht"; Vorbild handel\fenster\karten.seite_jetzt):
-- Kopf (Statuszeile, fuenf Kacheln in einer Reihe) · links "Heute handeln" und "Diese Woche" · rechts "Versorgung", "Markt-Radar" und
-- "Gold, 7 Tage" · unten die Leiste. Was nur das Spiel weiss (Listen, letzte Runde, Datenstand), steht hinten in der Leiste, damit die
-- gemeinsame Reihenfolge bleibt; Jetzt entscheiden steht als klickbare Zeilen oben in "Heute handeln". Muster fuer die anderen Bereiche: doku\Spielfenster-Bausteine.md.
local UEBERSICHT_BLOECKE = { "kopf", "kacheln", "heute_handeln", "diese_woche", "versorgung", "markt_radar", "gold", "leiste" }
RH.GrobUebersichtBloecke = UEBERSICHT_BLOECKE
local GRUPPEN = { { "kaufen", "farmen" }, { "einstellen", "haendler" }, { "herstellen" }, { "pruefen" } }   -- wie karten.GRUPPEN
local HOECHSTENS_GRUPPEN, HOECHSTENS_ZEILEN = 3, 8                                                    -- wie karten.py
-- Raster (doku\Spielfenster-Bausteine.md, "Muster: die Übersicht"): Flaeche UE_BREITE x (Seite + Reiterzeile), denn die Uebersicht
-- hat keine Reiter. Oben der Kopf (RH.GrobKopf.HOEHE), unten die Leiste als eigene Fusszeile, dazwischen zwei Spalten Karten
-- (GB.BaueKarte) mit GB.KARTE_ABSTAND; jede Karte hat feste Hoehe, Blaettern steht unten rechts in der Karte.
local UE_BREITE = INHALT_BREITE
local ABSTAND = GB.KARTE_ABSTAND
local LINKS_BREITE = 444
local RECHTS_X = LINKS_BREITE + ABSTAND
local RECHTS_BREITE = UE_BREITE - RECHTS_X
local HANDELN_HOCH = 24             -- Zeilen von "Heute handeln" (Itemzeile, Bild 20)
local ENTSCHEIDEN_MAX, ENTSCHEIDEN_HOCH = 3, 18   -- "Jetzt entscheiden" oben in "Heute handeln": je Entscheidung eine klickbare Zeile
local HANDELN_ITEM_MIN = 160        -- so breit bleibt der Itemname, bevor "Zweck" eine Spalte bekommt
local WOCHE_ZEILEN, WOCHE_HOCH = 7, 18   -- hoechstens so hoch; die Karte bekommt den Rest der linken Spalte
local PROFILE_MAX, PROFIL_HOCH = 3, 18   -- Profile der Versorgung nebeneinander (Name und Balken; Zahlen im Tooltip); = MAX_PROFILE in uebersicht.py
local KNAPP_SICHTBAR, RADAR_SICHTBAR = 3, 5   -- wie die Seite: die knappsten drei, fuenf Zeilen Markt-Radar
local RadarKlick, RadarZurueck       -- Markt-Radar: Klick, Rechtsklick (ausblenden) und zurueckholen (S17); unten bei ZeichneRadar
local KLEIN_HOCH = 18               -- Tabellenzeilen rechts (Bild 14)
local TAB_KOPF, TAB_FUSS = 14, 18   -- wie GB.BaueTabelle
local LEISTE_HOCH = 24              -- die Leiste unten: eine Karte ohne Titel
local LEISTE_KNOPF = 16
local LEISTE_LUECKE = 16            -- gleicher Abstand zwischen den Eintraegen
local GRAPH_UMRAND = 52             -- Titel/Legende und Tage um die Zeichenflaeche des Gold-Graphen (GrobKopf.lua: GRAPH_Y + TAGE_HOCH)
local AKTION_WORT = { kaufen = true, farmen = true, einstellen = true, haendler = true, herstellen = true, pruefen = true, behalten = true }

local function ZeichneUeTipp(self)
  if GameTooltip and type(self.tipp) == "string" and self.tipp ~= "" then
    GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
    GB.TippText(self.tipp)
    GameTooltip:Show()
  end
end

local function VersteckeUeTipp()
  if GameTooltip then
    GameTooltip:Hide()
  end
end

local function BaueLeistenKnopf(p, klick)
  local k = GB.BaueKnopf(p, 80, LEISTE_KNOPF, klick)
  k.text:ClearAllPoints()
  k.text:SetPoint("LEFT", k, "LEFT", 4, 0)
  k.text:SetPoint("RIGHT", k, "RIGHT", -4, 0)
  if k.text.SetWordWrap then
    k.text:SetWordWrap(false)           -- zu lang: der Client kuerzt mit "...", der volle Text steht im Tooltip
  end
  k:SetScript("OnEnter", ZeichneUeTipp)
  k:SetScript("OnLeave", VersteckeUeTipp)
  k:Hide()
  return k
end

-- Ein Profil der Versorgung: der volle Name oben, darunter ein schmaler Balken ueber die ganze Breite (Deckung in Farbe).
local function BaueProfil(p, breite)
  local z = CreateFrame("Frame", nil, p)
  z:SetSize(breite, PROFIL_HOCH)
  z.breite = breite
  z:EnableMouse(true)
  z.name = GB.BaueText(z, "GameFontHighlightSmall")
  z.name:SetPoint("TOPLEFT", z, "TOPLEFT", 0, 0)
  z.name:SetWidth(breite)
  if z.name.SetWordWrap then
    z.name:SetWordWrap(false)
  end
  z.grund = z:CreateTexture(nil, "BACKGROUND")
  z.grund:SetSize(breite, 4)
  z.grund:SetPoint("BOTTOMLEFT", z, "BOTTOMLEFT", 0, 0)
  GB.Faerbe(z.grund, GB.FarbeRGB(GB.RAND))
  z.balken = z:CreateTexture(nil, "ARTWORK")
  z.balken:SetHeight(4)
  z.balken:SetPoint("LEFT", z.grund, "LEFT", 0, 0)
  z:SetScript("OnEnter", ZeichneUeTipp)
  z:SetScript("OnLeave", VersteckeUeTipp)
  z:Hide()
  return z
end

-- Eine Zeile von "Diese Woche": Datum links (leise), der wichtigste Eintrag, rechts dezent "+n"; alles Weitere im Tooltip.
local function BaueWochenZeile(p, breite, hoch)
  local z = CreateFrame("Button", nil, p)
  z:SetSize(breite, hoch)
  z.tag = GB.BaueText(z, "GameFontHighlightSmall")
  GB.SetzeFarbe(z.tag, GB.GRAU)
  z.tag:SetPoint("LEFT", z, "LEFT", 0, 0)
  z.tag:SetWidth(64)
  z.plus = GB.BaueText(z, "GameFontHighlightSmall")
  GB.SetzeFarbe(z.plus, GB.GRAU)
  z.plus:SetPoint("RIGHT", z, "RIGHT", 0, 0)
  z.plus:SetWidth(32)
  z.plus:SetJustifyH("RIGHT")
  z.text = GB.BaueText(z, "GameFontHighlightSmall")
  z.text:SetPoint("LEFT", z, "LEFT", 70, 0)
  z.text:SetPoint("RIGHT", z, "RIGHT", -38, 0)
  for _, t in ipairs({ z.tag, z.text, z.plus }) do
    if t.SetWordWrap then
      t:SetWordWrap(false)
    end
  end
  z:SetScript("OnEnter", ZeichneUeTipp)
  z:SetScript("OnLeave", VersteckeUeTipp)
  z:SetScript("OnClick", function()
    if RH.Grob.Springe then
      RH.Sicher("GROB Uebersicht Sprung", RH.Grob.Springe, "kalender", "woche")
    end
  end)
  z:Hide()
  return z
end

local function BaueUebersicht(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  local kopf = Kopf()
  local oben = 0
  p.hoehe = HOEHE - KOPF - FUSS - REITER_HOCH - 8
  if kopf then
    -- Die Uebersicht hat keine Reiter: Der Kopf nutzt deren Platz.
    p:SetPoint("TOPLEFT", eltern, "TOPLEFT", 0, REITER_HOCH + 8)
    p:SetPoint("BOTTOMRIGHT", eltern, "BOTTOMRIGHT", 0, 0)
    local ok, k = pcall(kopf.Baue, p, INHALT_BREITE)
    if ok and k then
      p.kopf = k
      oben = -(tonumber(kopf.HOEHE) or 0)
      p.hoehe = HOEHE - KOPF - FUSS
    else
      RH.Fehler("GROB Kopf bauen", k)
      p:ClearAllPoints()
      p:SetAllPoints(eltern)
    end
  else
    p:SetAllPoints(eltern)
  end
  p.oben = oben
  -- Hoehe fuer die Karten: zwischen Kopf und Leiste (mit je einem Abstand)
  p.flaeche = p.hoehe + oben - LEISTE_HOCH - ABSTAND
  -- links: Heute handeln so hoch wie seine acht Zeilen, Diese Woche bekommt den Rest; rechts: Versorgung und Markt-Radar fest,
  -- Gold den Rest (gleiche Unterkante)
  local hHandeln = GB.KartenHoehe(TAB_KOPF + HOECHSTENS_ZEILEN * HANDELN_HOCH + TAB_FUSS)
  local hWoche = p.flaeche - ABSTAND - hHandeln
  local wocheHoch = math.max(14, math.min(WOCHE_HOCH, math.floor((hWoche - GB.KartenHoehe(0)) / WOCHE_ZEILEN)))
  local hVers = GB.KartenHoehe(PROFIL_HOCH + 4 + TAB_KOPF + KNAPP_SICHTBAR * KLEIN_HOCH)
  local hRadar = GB.KartenHoehe(TAB_KOPF + RADAR_SICHTBAR * KLEIN_HOCH + TAB_FUSS)
  p.hoehen = { handeln = hHandeln, woche = hWoche, vers = hVers, radar = hRadar, gold = p.flaeche - hVers - hRadar - 2 * ABSTAND }

  -- links: Heute handeln (Tabelle wie _block_handeln), darunter Diese Woche
  p.handelnKopf = GB.BaueKarte(p, L["ue_handeln"], "", { breite = LINKS_BREITE, hoehe = hHandeln, bereich = "handeln", reiter = "alle" })
  p.handelnKopf:SetPoint("TOPLEFT", p, "TOPLEFT", 0, oben)
  local x, y, w = GB.KartenInnen(p.handelnKopf)
  local zeilen = math.floor((hHandeln - GB.KartenHoehe(0) - TAB_KOPF - TAB_FUSS) / HANDELN_HOCH)
  zeilen = math.max(3, math.min(HOECHSTENS_ZEILEN, zeilen))
  -- Aktion (Symbol und "Zum Händler"), Item (voller Name), Menge, Grenze genau ("≤ 1.234g 56s 78c"), Zustand als Symbol (Wort im
  -- Tooltip); Zweck bekommt eine Spalte nur, wenn der Name trotzdem HANDELN_ITEM_MIN breit bleibt (sonst im Tooltip).
  p.handeln = GB.BaueTabelle(p.handelnKopf, {
    { titel = L["sp_aktion"], art = "aktion", breite = 84 },
    { titel = L["sp_item"], art = "item" },
    { titel = L["sp_menge"], art = "zahl", breite = 36 },
    { titel = L["sp_grenze"], art = "geld", breite = 98, geldart = "genau", tipp = L["sp_grenze_tipp"] },
    { titel = L["sp_zweck"], art = "text", breite = 64, weg = true },
    { titel = L["sp_zustand"], art = "zustand", breite = 16, kompakt = true },
  }, { breite = w, zeilen = zeilen, hoehe = HANDELN_HOCH, itemMin = HANDELN_ITEM_MIN, fussUnten = true })
  p.handeln:SetPoint("TOPLEFT", p.handelnKopf, "TOPLEFT", x, y)     -- die Itemspalte hat ihren Preisgraphen (Regeln Abschnitt 4)
  -- "Jetzt entscheiden" (nur im Spiel, aus der Kaufliste): bis zu drei Zeilen oben in der Karte, jede springt zu ihrem eigenen Ziel
  -- (Am AH › Kaufen); die Tabelle rueckt dann darunter und zeigt weniger Zeilen je Seite (Blaettern unten rechts).
  p.handelnInnen = { x = x, y = y, zeilen = zeilen }
  p.entscheiden = {}
  for i = 1, ENTSCHEIDEN_MAX do
    local b = BaueLeistenKnopf(p.handelnKopf, function(self)
      if self.ziel and RH.Grob.Springe then
        RH.Grob.Springe("am_ah", "kaufen", self.ziel)
      end
    end)
    b:SetSize(w, ENTSCHEIDEN_HOCH)
    b.text:ClearAllPoints()
    b.text:SetPoint("LEFT", b, "LEFT", 0, 0)
    b.text:SetPoint("RIGHT", b, "RIGHT", 0, 0)
    b:SetPoint("TOPLEFT", p.handelnKopf, "TOPLEFT", x, y - (i - 1) * ENTSCHEIDEN_HOCH)
    p.entscheiden[i] = b
  end
  p.wocheKopf = GB.BaueKarte(p, L["ue_woche"], L["bereich_kalender"] .. " ›", { breite = LINKS_BREITE, hoehe = hWoche, bereich = "kalender",
                                                                                reiter = "woche" })
  p.wocheKopf:SetPoint("TOPLEFT", p.handelnKopf, "BOTTOMLEFT", 0, -ABSTAND)
  x, y, w = GB.KartenInnen(p.wocheKopf)
  p.woche = {}
  for i = 1, WOCHE_ZEILEN do
    p.woche[i] = BaueWochenZeile(p.wocheKopf, w, wocheHoch)
    p.woche[i]:SetPoint("TOPLEFT", p.wocheKopf, "TOPLEFT", x, y - (i - 1) * wocheHoch)
  end
  p.wocheLeer = GB.BaueLeer(p.wocheKopf)
  p.wocheLeer:SetPoint("TOPLEFT", p.wocheKopf, "TOPLEFT", x, y)
  p.wocheLeer:SetWidth(w)

  -- rechts: Versorgung (Profile und die knappsten drei), Markt-Radar, Gold
  p.versKopf = GB.BaueKarte(p, L["ue_versorgung"], L["bereich_versorgung"] .. " ›", { breite = RECHTS_BREITE, hoehe = hVers,
                                                                                      bereich = "versorgung", reiter = "vorrat" })
  x, y, w = GB.KartenInnen(p.versKopf)
  p.profile = {}
  local pb = math.floor((w - (PROFILE_MAX - 1) * ABSTAND) / PROFILE_MAX)
  for i = 1, PROFILE_MAX do
    p.profile[i] = BaueProfil(p.versKopf, pb)
    p.profile[i]:SetPoint("TOPLEFT", p.versKopf, "TOPLEFT", x + (i - 1) * (pb + ABSTAND), y)
  end
  p.knapp = GB.BaueTabelle(p.versKopf, {
    { titel = L["sp_item"], art = "item" },
    { titel = L["sp_fehlt"], art = "zahl", breite = 48 },
    { titel = L["sp_kostet"], art = "geld", breite = 72 },                  -- Geldregel (kurz nur in Leiste und Fusszeile)
  }, { breite = w, zeilen = KNAPP_SICHTBAR, hoehe = KLEIN_HOCH })
  p.knappX, p.knappY = x, y - PROFIL_HOCH - 4
  p.radarKopf = GB.BaueKarte(p, L["ue_radar"], L["bereich_markt"] .. " ›", { breite = RECHTS_BREITE, hoehe = hRadar, bereich = "markt",
                                                                            reiter = "suche" })
  x, y, w = GB.KartenInnen(p.radarKopf)
  p.radar = GB.BaueTabelle(p.radarKopf, {
    { titel = L["sp_item"], art = "item" },
    { titel = L["sp_sieben_tage"], art = "text", breite = 48, tipp = L["sp_sieben_tage_tipp"] },
    { titel = L["sp_betrifft"], art = "text", breite = 96, weg = true },
  }, { breite = w, zeilen = RADAR_SICHTBAR, hoehe = KLEIN_HOCH, itemMin = 150, fussUnten = true,
        klick = function(zeile, taste, rahmen) RadarKlick(p, zeile, taste, rahmen) end })
  p.radar:SetPoint("TOPLEFT", p.radarKopf, "TOPLEFT", x, y)
  -- S17: links in der Fusszeile der Tabelle (TAB_FUSS; fussUnten haelt sie unten) "n ausgeblendet · zurückholen"; rechts bleibt
  -- Platz fuer das Blaettern der Tabelle (‹ 1/2 › = 20 + 2 + 36 + 2 + 20, dazu 6 Abstand wie t.fussText)
  p.radarZurueck = GB.BaueKnopf(p.radarKopf, w - 86, TAB_FUSS - 2, function() RadarZurueck(p) end)
  p.radarZurueck:SetPoint("TOPLEFT", p.radarKopf, "TOPLEFT", x, y - TAB_KOPF - RADAR_SICHTBAR * KLEIN_HOCH - 1)
  p.radarZurueck.text:ClearAllPoints()
  p.radarZurueck.text:SetPoint("LEFT", p.radarZurueck, "LEFT", 0, 0)
  p.radarZurueck.text:SetPoint("RIGHT", p.radarZurueck, "RIGHT", 0, 0)
  p.radarZurueck.text:SetJustifyH("LEFT")
  p.radarZurueck:SetScript("OnEnter", ZeichneUeTipp)
  p.radarZurueck:SetScript("OnLeave", VersteckeUeTipp)
  p.radarZurueck:Hide()
  -- Gold und Lagerwert als letzte Karte der rechten Spalte (wie "Gold, 7 Tage" auf der Seite); der Graph traegt seinen Titel selbst
  p.goldKarte = GB.BaueKarte(p, nil, nil, { breite = RECHTS_BREITE, hoehe = p.hoehen.gold })
  if p.kopf and type(kopf.BaueGraph) == "function" then
    x, y, w = GB.KartenInnen(p.goldKarte)
    local plot = p.hoehen.gold - GB.KartenHoehe(0, false) - (tonumber(kopf.GRAPH_UMRAND) or GRAPH_UMRAND)
    local ok, b = pcall(kopf.BaueGraph, p.goldKarte, w, plot)
    if ok and b then
      p.gold = b
      p.gold:SetPoint("TOPLEFT", p.goldKarte, "TOPLEFT", x, y)
    else
      RH.Fehler("GROB Graph bauen", b)
    end
  end

  -- unten: die Leiste der Seite (Fuers AH im Lager, Fuer den Haendler, Deine Stunde), dann was nur das Spiel weiss
  p.leisteKarte = GB.BaueKarte(p, nil, nil, { breite = UE_BREITE, hoehe = LEISTE_HOCH })
  p.leisteKarte:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -(p.hoehe - LEISTE_HOCH))
  local lk = p.leisteKarte
  p.leiste = {
    ah = BaueLeistenKnopf(lk, function() RH.Grob.Springe("lager", "bestand") end),
    haendler = BaueLeistenKnopf(lk, function() RH.Grob.Springe("lager", "bestand") end),
    stunde = BaueLeistenKnopf(lk, function() RH.Grob.Springe("aktivitaeten", "runden") end),
    mehr = BaueLeistenKnopf(lk, function() RH.Grob.Springe("listen", "listen_uebersicht") end),
  }
  p.leistenFolge = { "ah", "haendler", "stunde", "mehr" }          -- "Jetzt entscheiden" steht als eigene Zeilen in "Heute handeln"
  return p
end

local function LageText(mitKopf)
  local z = {}
  local gold = nil
  if GetMoney then
    local ok, g = pcall(GetMoney)
    if ok then
      gold = GB.Klar(g)
    end
  end
  -- Mit Kopf: das eigene Gold nur, wenn die Kennzahl oben das Gold aller Charaktere zeigt (sonst steht es dort schon).
  local zeigeGold = true
  if mitKopf and type(RH.GrobKopf.ZeigtGoldAlle) == "function" then
    local ok, alle = pcall(RH.GrobKopf.ZeigtGoldAlle)
    zeigeGold = ok and alle == true
  end
  if type(gold) == "number" and zeigeGold then
    table.insert(z, RH.LF("gold", GB.Geld(gold)))
  end
  -- Lage des Pakets nur, wenn es eins gibt und es nicht passt (ohne Paket kein Hinweis auf ein fehlendes Programm). Mit Kopf steht
  -- das in der Statuszeile oben (Alter links, "zu neu" rechts bei den Versionen).
  local erzeugt = tonumber(GB.Daten("erzeugt")) or 0
  if RH.PruefeDatenLage then
    pcall(RH.PruefeDatenLage)
  end
  if not mitKopf and (RH.datenLage == "zu_alt" or RH.datenLage == "zu_neu") and type(RH.datenLageText) == "string" and (erzeugt > 0 or RH.datenLage == "zu_neu") then
    table.insert(z, GB.Farbig(GB.GELB, RH.datenLageText))
  end
  local d = GB.Daten("datenstand")
  if type(d) == "table" and type(d.bereiche) == "table" then
    local alle, nichtVoll = 0, 0
    for i = 1, #d.bereiche do
      local b = d.bereiche[i]
      if type(b) == "table" and type(b.z) == "string" then
        alle = alle + 1
        if b.z ~= "voll" then
          nichtVoll = nichtVoll + 1
        end
      end
    end
    if alle > 0 and nichtVoll == 0 then
      table.insert(z, GB.Farbig(GB.GRUEN, L["datenstand_voll"]))
    elseif nichtVoll > 0 then
      table.insert(z, GB.Farbig(GB.GELB, RH.LF("datenstand_nicht_voll", nichtVoll, alle)))
    end
    if type(d.tipp) == "string" and d.tipp ~= "" then
      table.insert(z, GB.Farbig(GB.GRAU, RH.LF("datenstand_tipp", d.tipp)))
    end
  end
  if #z == 0 then
    return GB.Farbig(GB.GRAU, L["stand_ohne"])          -- kein leerer Block
  end
  return table.concat(z, "\n")
end

local function ListenText()
  if not RH.ListenLage then
    return GB.Farbig(GB.GRAU, L["listen_leer"])
  end
  local ok, lage = pcall(RH.ListenLage)
  if not ok or type(lage) ~= "table" then
    return GB.Farbig(GB.GRAU, L["listen_leer"])
  end
  local offen, bereit = tonumber(lage.kaufenOffen) or 0, tonumber(lage.kaufbereit) or 0
  local fehlen, posten = tonumber(lage.fehlen) or 0, tonumber(lage.vorratPosten) or 0
  if offen == 0 and posten == 0 then
    return GB.Farbig(GB.GRAU, L["listen_leer"])
  end
  local z = {}
  local farbe = GB.GRAU
  if bereit > 0 then
    farbe = GB.GRUEN
  end
  table.insert(z, GB.Farbig(farbe, RH.LF("listen_kaufen", offen, bereit)))
  if posten > 0 then
    local f2 = GB.GRUEN
    if fehlen > 0 then
      f2 = GB.GELB
    end
    table.insert(z, GB.Farbig(f2, RH.LF("listen_vorrat", fehlen, posten)))
  end
  return table.concat(z, "\n")
end

local function RundeText()
  local liste = GB.Daten("runden")
  local r = type(liste) == "table" and liste[1] or nil
  if type(r) ~= "table" then
    return GB.Farbig(GB.GRAU, L["runde_leer"])
  end
  local art = tostring(r.art or "")
  local kopf = art
  if ARTEN[art] then
    kopf = L["art_" .. art]
  end
  if type(r.zone) == "string" and r.zone ~= "" then
    kopf = kopf .. ", " .. r.zone
  end
  local z = { kopf }
  table.insert(z, GB.Dauer(r.dauer) .. ", " .. GB.Geld((tonumber(r.wert) or 0) + (tonumber(r.muenzen) or 0)))
  if tonumber(r.jeStunde) then
    table.insert(z, RH.LF("runde_je_stunde", GB.Geld(tonumber(r.jeStunde))))
  end
  if tonumber(r.beginn) then
    table.insert(z, GB.Farbig(GB.GRAU, GB.Wann(tonumber(r.beginn))))
  end
  return table.concat(z, "\n")
end

-- Wenige konkrete Entscheidungen aus der einen Kaufliste (RH.Kauf.Liste, KaufLage.lua), je mit Sprungziel fuer "Am AH › Kaufen":
--  1. das wichtigste Vorrat-Item mit Angebot unter dem Limit ("2 × Flask of the Titans fehlen · Angebot unter deinem Limit"),
--  2. die Liste (ausser Vorrat) mit den meisten Posten unter dem Limit ("Rohstoff-Offensive: 15 von 19 unter deinem Limit · 596g"),
--  3. zurueckgestellte Posten ("3 zurückgestellt: Gold reicht nicht").
-- Ohne KaufLage oder ohne Kaufliste: keine Zeile.
local function Entscheidungen()
  local aus = {}
  if not (RH.Kauf and RH.Kauf.Liste) then
    return aus
  end
  local ok, zeilen = pcall(RH.Kauf.Liste, nil)
  if not ok or type(zeilen) ~= "table" then
    return aus
  end
  local vorrat, listen, folge, zurueck = nil, {}, {}, 0
  for i = 1, #zeilen do
    local z = zeilen[i]
    local offen = type(z) == "table" and (tonumber(z.offenJetzt) or tonumber(z.bedarf) or 0) or 0
    if offen > 0 then
      local unter = math.min(offen, tonumber(z.unterJetzt) or 0)
      if z.bez == false then
        zurueck = zurueck + 1
      end
      local teile = type(z.teile) == "table" and z.teile or {}
      local schon = {}
      for j = 1, #teile do
        local t = teile[j]
        if type(t) == "table" then
          if t.art == "vorrat" and unter > 0 and z.bez ~= false and not vorrat then
            vorrat = { item = z.item, name = z.name, offen = offen, liste = t.l }
          end
          if t.l ~= nil and t.art ~= "vorrat" and not schon[t.l] then
            schon[t.l] = true
            local l = listen[t.l]
            if not l then
              l = { id = t.l, name = t.n, posten = 0, unter = 0, kosten = 0 }
              listen[t.l] = l
              table.insert(folge, l)
            end
            l.posten = l.posten + 1
            if unter > 0 then
              l.unter = l.unter + 1
              l.kosten = l.kosten + (tonumber(z.kostenJetzt) or 0)
            end
          end
        end
      end
    end
  end
  if vorrat then
    local name = GB.ItemName(tonumber(vorrat.item), vorrat.name)
    table.insert(aus, { text = RH.LF("entscheidung_fehlen", vorrat.offen, name),
                        ziel = { liste = vorrat.liste, auswahl = tonumber(vorrat.item) } })
  end
  local beste = nil
  for i = 1, #folge do
    if folge[i].unter > 0 and (not beste or folge[i].unter > beste.unter) then
      beste = folge[i]
    end
  end
  if beste then
    table.insert(aus, { text = RH.LF("entscheidung_liste", tostring(beste.name or beste.id), beste.unter, beste.posten, GB.Geld(beste.kosten)),
                        ziel = { liste = beste.id } })
  end
  if zurueck > 0 then
    table.insert(aus, { text = RH.LF("entscheidung_zurueck", zurueck), ziel = {} })
  end
  return aus
end

-- ---------------------------------------------------------------------------
-- Zeichnen der Uebersicht: nur Text, Lage und Sichtbarkeit; gerechnet wird nichts, was die Engine rechnet.
-- ---------------------------------------------------------------------------

local function Ueb()
  local u = GB.Daten("uebersicht")
  if type(u) == "table" then
    return u
  end
  return nil
end

-- karten._auswahl: die wichtigsten HOECHSTENS_GRUPPEN Gruppen (nach ihrer besten Zeile) in der festen Reihenfolge, reihum je Gruppe eine
-- Zeile, zusammen hoechstens HOECHSTENS_ZEILEN.
local function Auswahl(liste)
  local gruppen = {}
  for gi = 1, #GRUPPEN do
    local teil, bester = {}, nil
    local erlaubt = {}
    for _, a in ipairs(GRUPPEN[gi]) do
      erlaubt[a] = true
    end
    for i = 1, #liste do
      local r = liste[i]
      if type(r) == "table" and erlaubt[r.a] then
        table.insert(teil, r)
        local rang = tonumber(r.rang) or 1e9
        if not bester or rang < bester then
          bester = rang
        end
      end
    end
    if #teil > 0 then
      table.insert(gruppen, { nr = gi, teil = teil, bester = bester })
    end
  end
  local wichtig = {}
  for i = 1, #gruppen do
    wichtig[i] = gruppen[i]
  end
  table.sort(wichtig, function(a, b)
    if a.bester ~= b.bester then
      return a.bester < b.bester
    end
    return a.nr < b.nr
  end)
  local nimm = {}
  for i = 1, math.min(HOECHSTENS_GRUPPEN, #wichtig) do
    nimm[wichtig[i].nr] = true
  end
  local gewaehlt = {}
  for i = 1, #gruppen do
    if nimm[gruppen[i].nr] then
      table.insert(gewaehlt, gruppen[i])
    end
  end
  local anzahl, gezeigt = {}, 0
  for i = 1, #gewaehlt do
    anzahl[i] = 0
  end
  while gezeigt < HOECHSTENS_ZEILEN do
    local weiter = false
    for i = 1, #gewaehlt do
      if anzahl[i] < #gewaehlt[i].teil and gezeigt < HOECHSTENS_ZEILEN then
        anzahl[i] = anzahl[i] + 1
        gezeigt = gezeigt + 1
        weiter = true
      end
    end
    if not weiter then
      break
    end
  end
  local aus = {}
  for i = 1, #gewaehlt do
    for j = 1, anzahl[i] do
      table.insert(aus, gewaehlt[i].teil[j])
    end
  end
  return aus
end

local function TagKurz(iso)
  local _, m, d = string.match(tostring(iso or ""), "^(%d+)%-(%d+)%-(%d+)")
  if not m then
    return tostring(iso or "")
  end
  return tonumber(d) .. "." .. tonumber(m) .. "."
end

-- Eine Zeile von "Heute handeln" wie karten._handlung: Aktion, Item, Menge, Grenze (<= / >=, genau), Zweck, Zustand (Beleg).
local function HandelnZeile(r)
  local a = tostring(r.a or "")
  local wort = a
  if AKTION_WORT[a] then
    wort = L["ue_aktion_" .. a]
  end
  local grenze = ""                     -- ohne Grenze (Einstellen ohne Mindestpreis, Herstellen, Haendler): die Zelle bleibt leer
  if tonumber(r.grenze) and tonumber(r.grenze) > 0 then
    local vor = "≤"
    if a == "einstellen" then
      vor = "≥"
    end
    grenze = { kupfer = tonumber(r.grenze), vor = vor }
  end
  local veraltet = tonumber(r.bis) and tonumber(r.bis) > 0 and time() >= tonumber(r.bis)
  local zustand = { beleg = r.beleg }
  if veraltet then
    zustand = { beleg = "veraltet" }
  elseif type(r.beleg) ~= "string" or r.beleg == "" then
    zustand = { beleg = "keine Daten" }
  end
  local tipp = {}
  if type(r.grund) == "string" and r.grund ~= "" then
    table.insert(tipp, r.grund)
  end
  if veraltet then
    table.insert(tipp, L["ue_veraltet_tipp"])
  end
  if type(r.dg) == "string" and r.dg ~= "" then
    table.insert(tipp, "~ " .. r.dg)
  end
  local zweck = nil
  if type(r.zweck) == "string" and r.zweck ~= "" then
    zweck = r.zweck
  end
  local menge = tonumber(r.menge)
  if menge and menge <= 0 then
    menge = nil
  end
  return { zellen = { { wort = wort, symbol = "aktion_" .. a }, { item = tonumber(r.item), name = r.name, q = r.q }, menge, grenze, zweck,
                      zustand }, tipp = tipp, leise = veraltet or nil }
end

local function ZeichneHandeln(p)
  local liste = GB.Daten("auftraege")
  if type(liste) ~= "table" then
    liste = {}
  end
  local zeilen, fristen, fristZahl = {}, nil, 0
  for _, r in ipairs(Auswahl(liste)) do
    table.insert(zeilen, HandelnZeile(r))
    if type(r.frist) == "string" and r.frist ~= "" and (r.a == "kaufen" or r.a == "farmen") and r.frist ~= fristen then
      fristen = r.frist
      fristZahl = fristZahl + 1
    end
  end
  local gesamt = 0
  for i = 1, #liste do
    if type(liste[i]) == "table" then
      gesamt = gesamt + 1
    end
  end
  -- Kopf rechts: "Alle n Aktionen ›" (wie der Verweis unter der Tabelle der Seite); Kurzinfo: was die Tabelle zeigt, Marktstand, Frist
  local k = p.handelnKopf
  GB.FuelleKarte(k, {})
  if gesamt > 1 then
    k.verweis:SetText(RH.LF("ue_alle_aktionen", gesamt) .. " ›")
  elseif gesamt == 1 then
    k.verweis:SetText(L["ue_alle_aktionen_eins"] .. " ›")
  else
    k.verweis:SetText("")
  end
  local tipp = { L["ue_handeln_tipp"] }
  local stand = tonumber(GB.Daten("preisstand"))
  if stand and stand > 0 then
    table.insert(tipp, RH.LF("ue_marktstand", GB.Wann(stand)))
  end
  if fristZahl == 1 then
    table.insert(tipp, RH.LF("ue_frist_versorgung", TagKurz(fristen)))
  end
  -- unter der Tabelle: die zwei Toepfe (karten._block_handeln "Gold dafür"), voll in der Kurzinfo
  local fuss = ""
  local u = Ueb()
  local t = u and u.toepfe
  if type(t) == "table" then
    local hg = "-"
    if tonumber(t.hg) then
      hg = GB.Kurz(tonumber(t.hg))
    end
    fuss = GB.Farbig(GB.GRAU, RH.LF("ue_gold_dafuer_kurz", GB.Kurz(tonumber(t.ve) or 0), GB.Kurz(tonumber(t.he) or 0), hg))
    local hgGenau = "-"
    if tonumber(t.hg) then
      hgGenau = GB.Geld(tonumber(t.hg))
    end
    table.insert(tipp, RH.LF("ue_gold_dafuer", GB.Geld(tonumber(t.ve) or 0), GB.Geld(tonumber(t.he) or 0), hgGenau))
  end
  k.tipp = table.concat(tipp, "\n")
  -- Jetzt entscheiden (nur im Spiel): je Entscheidung eine eigene Zeile oben in der Karte, Klick springt zu ihrem Ziel
  -- (Am AH › Kaufen). Die Tabelle rueckt darunter und zeigt so viele Zeilen weniger, wie die Entscheidungen Platz brauchen.
  local ent = Entscheidungen()
  local n = math.min(#ent, ENTSCHEIDEN_MAX)
  for i = 1, ENTSCHEIDEN_MAX do
    local b, e = p.entscheiden[i], ent[i]
    if e and i <= n then
      b.text:SetText(GB.Farbig(GB.GELB, e.text .. " ›"))
      b.ziel = e.ziel
      b.tipp = L["abschnitt_entscheidungen"] .. "\n" .. e.text .. "\n\n" .. L["ue_entscheiden_tipp"]
      b:Show()
    else
      b.ziel, b.tipp = nil, nil
      b:Hide()
    end
  end
  local innen = p.handelnInnen
  local oben = 0
  if n > 0 then
    oben = n * ENTSCHEIDEN_HOCH + 4
  end
  p.handeln:ClearAllPoints()
  p.handeln:SetPoint("TOPLEFT", k, "TOPLEFT", innen.x, innen.y - oben)
  local sichtbar = math.max(1, innen.zeilen - math.ceil(oben / HANDELN_HOCH))
  return GB.FuelleTabelle(p.handeln, zeilen, { leer = L["ue_handeln_leer"], fuss = fuss, zeilen = sichtbar })
end

-- "Diese Woche" wie karten._block_woche, aus kalWoche: je Tag hoechstens zwei Eintraege (Feststehendes zuerst), Preisfenster hoechstens
-- zwei in der Woche. Im Spiel steht je Tag mit Eintraegen eine ruhige Zeile: der wichtigste Eintrag, der Rest als "+n" und im Tooltip.
-- Gibt { { tag, gezeigt = { e ... }, rest = n } ... } und ob der Abschnitt da ist zurueck.
local function WochenTage()
  local w = GB.Daten("kalWoche")
  local aus, muster = {}, 0
  if type(w) ~= "table" then
    return aus, false
  end
  local tage = w
  if type(w.tage) == "table" then
    tage = w.tage
  end
  for ti = 1, math.min(7, #tage) do
    local tag = tage[ti]
    if type(tag) == "table" and type(tag.e) == "table" then
      local fest, fenster = {}, {}
      for _, e in ipairs(tag.e) do
        if type(e) == "table" then
          if e.k == "fenster" then
            table.insert(fenster, e)
          else
            table.insert(fest, e)
          end
        end
      end
      local gezeigt, rest = {}, (tonumber(tag.mf) or 0) + (tonumber(tag.m) or 0)
      for _, e in ipairs(fest) do
        if #gezeigt < 2 then
          table.insert(gezeigt, e)
        else
          rest = rest + 1
        end
      end
      for _, e in ipairs(fenster) do
        if #gezeigt >= 2 then
          rest = rest + 1
        elseif muster < 2 then
          muster = muster + 1
          table.insert(gezeigt, e)
        end
      end
      if #gezeigt > 0 or rest > 0 then
        table.insert(aus, { tag = tag.t, gezeigt = gezeigt, rest = rest })
      end
    end
  end
  return aus, true
end

local function WochenTag(iso)
  local j, m, d = string.match(tostring(iso or ""), "^(%d+)%-(%d+)%-(%d+)")
  if not j then
    return tostring(iso or "")
  end
  local ok, t = pcall(time, { year = tonumber(j), month = tonumber(m), day = tonumber(d), hour = 12 })
  local wt = ""
  if ok and t then
    local namen = {}
    for x in string.gmatch(L["wochentage"], "[^,]+") do
      table.insert(namen, x)
    end
    wt = (namen[date("*t", t).wday] or "") .. " "
  end
  return wt .. tonumber(d) .. "." .. tonumber(m) .. "."
end

-- Titel eines Eintrags der Woche (mit "vermutet" bei Preisfenstern); zweiter Wert false, solange ein Itemname fehlt.
local function WochenTitel(e, tag)
  local titel, geladen = tostring(e.n or ""), true
  if RH.GrobKopf and type(RH.GrobKopf.EintragTitel) == "function" then
    titel, geladen = RH.GrobKopf.EintragTitel(e, true, tag)
  end
  if e.k == "fenster" or e.k == "vermutet" then
    titel = titel .. " " .. GB.Beleg("vermutet")
  end
  return titel, geladen ~= false
end

local function ZeichneWoche(p)
  local tage, da = WochenTage()
  local karte = p.wocheKopf
  if not da then
    GB.FuelleKarte(karte, nil)          -- ohne Abschnitt kalWoche (alter Companion): keine leere Karte
    return true
  end
  GB.FuelleKarte(karte, {})
  local alle = true
  for i = 1, WOCHE_ZEILEN do
    local z = p.woche[i]
    local x = tage[i]
    if x then
      local tagText = WochenTag(x.tag)
      z.tag:SetText(tagText)
      local tipp = { tagText }
      local plus = x.rest
      if x.gezeigt[1] then
        local titel, geladen = WochenTitel(x.gezeigt[1], x.tag)
        alle = alle and geladen
        z.text:SetText(titel)
        plus = plus + #x.gezeigt - 1
        local kt = RH.GrobKalenderText
        for j, e in ipairs(x.gezeigt) do
          if j > 1 then
            table.insert(tipp, "")
          end
          table.insert(tipp, (WochenTitel(e, x.tag)))
          if type(kt) == "table" and type(kt.TippZeilen) == "function" then
            pcall(kt.TippZeilen, e, tipp)
          end
        end
      else
        z.text:SetText(GB.Farbig(GB.GRAU, RH.LF("ue_weitere", x.rest)))
      end
      if x.rest > 0 then
        table.insert(tipp, GB.Farbig(GB.GRAU, RH.LF("ue_weitere", x.rest)))
      end
      if plus > 0 and x.gezeigt[1] then
        z.plus:SetText("+" .. plus)
      else
        z.plus:SetText("")
      end
      z.tipp = table.concat(tipp, "\n")
      z:Show()
    else
      z.tipp = nil
      z:Hide()
    end
  end
  if #tage == 0 then
    p.wocheLeer:SetText(L["ue_woche_leer"])
    p.wocheLeer:Show()
  else
    p.wocheLeer:Hide()
  end
  return alle
end

-- Gibt (alle Namen da, Karte sichtbar) zurueck.
local function ZeichneVersorgung(p, u)
  local k = p.versKopf
  local prof = u and type(u.prof) == "table" and u.prof or {}
  local knapp = u and type(u.knapp) == "table" and u.knapp or nil
  if #prof == 0 and not knapp then
    GB.FuelleKarte(k, nil)
    return true, false
  end
  for i = 1, PROFILE_MAX do
    local z = p.profile[i]
    local x = prof[i]
    if type(x) == "table" then
      local d = math.max(0, math.min(100, tonumber(x.d) or 0))
      z.name:SetText(tostring(x.n or ""))
      z.balken:SetWidth(math.max(0.01, z.breite * d / 100))
      local farbe = GB.GRUEN
      if d < 50 then
        farbe = GB.ROT
      elseif d < 100 then
        farbe = GB.GELB
      end
      GB.Faerbe(z.balken, GB.RGBA(farbe, 0.95))
      local reicht = nil
      if RH.GrobKopf and type(RH.GrobKopf.Reicht) == "function" then
        reicht = RH.GrobKopf.Reicht(x.r, x.e)
      end
      local tipp = { tostring(x.n or ""), RH.LF("ue_deckung", d), reicht or GB.Beleg("keine Daten") }
      if type(x.en) == "string" and x.en ~= "" then
        table.insert(tipp, RH.LF("ue_engpass", x.en))
      end
      z.tipp = table.concat(tipp, "\n")
      z:Show()
    else
      z:Hide()
    end
  end
  local y = p.knappY
  if #prof == 0 then
    y = y + PROFIL_HOCH + 4
  end
  local alle = true
  local tipp = nil
  if knapp then
    local zeilen = {}
    for _, x in ipairs(type(knapp.z) == "table" and knapp.z or {}) do
      if type(x) == "table" then
        table.insert(zeilen, { zellen = { { item = tonumber(x.i), name = x.n, q = x.q }, tonumber(x.f), tonumber(x.k) } })
      end
    end
    local f, po = tonumber(knapp.f) or 0, tonumber(knapp.po) or 0
    tipp = RH.LF("ue_unter_mindest", f, po)
    if f > 3 then
      tipp = tipp .. L["ue_knappste_drei"]
    end
    p.knapp:ClearAllPoints()
    p.knapp:SetPoint("TOPLEFT", k, "TOPLEFT", p.knappX, y)
    p.knapp:Show()
    alle = GB.FuelleTabelle(p.knapp, zeilen, { leer = L["ue_alle_mindest"] })
  else
    p.knapp:Hide()
  end
  GB.FuelleKarte(k, { tipp = tipp })
  return alle, true
end

-- Markt-Radar: Rechtsklick blendet ein Item aus (S17). Gemerkt wird es in RobsHandelDB.grob.radarAus[item] = Nummer eines Eintrags
-- "radar_aus" ({ item = id }, RH.Eintrag), den das Programm beim naechsten Einlesen uebernimmt (auswertung\radarwahl.py). Bis seine
-- Quittung (Daten.lua) diese Nummer erreicht, blendet das Addon selbst aus; danach entscheidet die Daten.lua (dort fehlt das Item
-- dann, ausser Rob hat es auf der Seite zurueckgeholt), und die Merke faellt weg.
local function RadarVersteckt(item)
  local db = RobsHandelDB
  local aus = item and type(db) == "table" and type(db.grob) == "table" and type(db.grob.radarAus) == "table" and db.grob.radarAus or nil
  local nr = aus and tonumber(aus[item])
  if not nr then
    return false
  end
  local quittung = 0
  if RH.quittungGilt then
    quittung = tonumber(GB.Daten("quittung")) or 0
  end
  if quittung >= nr then
    aus[item] = nil
    return false
  end
  return true
end

-- Zurueckholen im Spiel: RobsHandelDB.grob.radarAusListe = { { i = Item, nr = Eintragsnummer, z = time(), n = Name } ... }, das
-- zuletzt Ausgeblendete hinten. Ein Klick auf "n ausgeblendet · zurückholen" holt das letzte zurueck (Eintrag "radar_ein"; die
-- juengste Wahl gilt auch im Programm). Die Liste kennt nur, was im Spiel ausgeblendet wurde: was auf der Seite ausgeblendet ist,
-- fehlt in der Daten.lua ganz. Sie haelt hoechstens RADAR_AUS_MAX Eintraege und vergisst sie nach RADAR_AUS_TAGE Tagen.
local RADAR_AUS_MAX, RADAR_AUS_TAGE = 10, 14

local function RadarAusListe(anlegen)
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  if type(db.grob) ~= "table" then
    if not anlegen then
      return nil
    end
    db.grob = {}
  end
  if type(db.grob.radarAusListe) ~= "table" then
    if not anlegen then
      return nil
    end
    db.grob.radarAusListe = {}
  end
  return db.grob.radarAusListe
end

-- Raeumt die Liste auf: zu alt, kaputt, oder wieder im Radar zu sehen (auf der Seite zurueckgeholt, quittiert und nicht mehr versteckt).
local function RadarAusAufraeumen(sichtbar)
  local liste = RadarAusListe(false)
  if not liste then
    return 0
  end
  local jetzt = time and time() or 0
  local neu = {}
  for _, e in ipairs(liste) do
    local item = type(e) == "table" and tonumber(e.i) or nil
    local alt = jetzt > 0 and tonumber(e and e.z) and jetzt - tonumber(e.z) > RADAR_AUS_TAGE * 86400
    if item and not alt and not sichtbar[item] then
      table.insert(neu, e)
    end
  end
  while #neu > RADAR_AUS_MAX do
    table.remove(neu, 1)
  end
  RobsHandelDB.grob.radarAusListe = neu
  return #neu
end

local function ZeichneRadarZurueck(p, n)
  local k = p.radarZurueck
  if not k then
    return
  end
  if n <= 0 then
    k:Hide()
    return
  end
  k.text:SetText(GB.Farbig(GB.GRAU, RH.LF("radar_aus_zahl", n)) .. GB.Farbig(GB.GRAU, " · ") .. GB.Farbig(GB.BLAU, L["radar_zurueck"]))
  k.tipp = L["radar_zurueck_tipp"]
  k:Show()
end

-- Gibt (alle Namen da, Karte sichtbar) zurueck. Was Rob hier per Rechtsklick ausgeblendet hat, fehlt (RadarVersteckt).
-- Solange etwas im Spiel ausgeblendet ist, bleibt die Karte stehen (auch leer), damit "zurückholen" erreichbar ist.
local function ZeichneRadar(p, u)
  local roh = u and type(u.radar) == "table" and u.radar or {}
  local liste, sichtbar = {}, {}
  for _, x in ipairs(roh) do
    if type(x) == "table" and not RadarVersteckt(tonumber(x.i)) then
      table.insert(liste, x)
      if tonumber(x.i) then
        sichtbar[tonumber(x.i)] = true
      end
    end
  end
  local aus = RadarAusAufraeumen(sichtbar)
  ZeichneRadarZurueck(p, aus)
  local k = p.radarKopf
  if #liste == 0 and aus > 0 then
    GB.FuelleKarte(k, { tipp = L["ue_radar_stand"] })
    return GB.FuelleTabelle(p.radar, {}, { leer = L["radar_leer"] }), true
  end
  if #liste == 0 then
    GB.FuelleKarte(k, nil)
    return true, false
  end
  local zeilen = {}
  for _, x in ipairs(liste) do
    if type(x) == "table" then
      local pr = tonumber(x.p) or 0
      local schlecht = (pr > 0) == (x.k == 1)          -- steigt, was man kaufen muss, oder faellt, was man verkaufen will
      local farbe = GB.GRUEN
      if schlecht then
        farbe = GB.ROT
      end
      local zeichen = "+"
      if pr < 0 then
        zeichen = "-"                  -- die Seite schreibt das Minuszeichen U+2212; die Spielschrift hat es nicht
      end
      local wort = tostring(x.w or "")
      local w = L["radar_" .. wort]
      if w == "radar_" .. wort then
        w = wort
      end
      table.insert(zeilen, { zellen = { { item = tonumber(x.i), name = x.n, q = x.q }, { text = zeichen .. math.abs(pr) .. " %", farbe = farbe }, w },
                             item = tonumber(x.i), name = x.n, tipp = { L["radar_klick"], L["radar_rechtsklick"] } })
    end
  end
  GB.FuelleKarte(k, { tipp = L["ue_radar_stand"] })
  return GB.FuelleTabelle(p.radar, zeilen), true
end

RadarKlick = function(p, zeile, taste, rahmen)
  local item = type(zeile) == "table" and tonumber(zeile.item) or nil
  if not item then
    return
  end
  if taste ~= "RightButton" then
    GB.ItemKlick(item)
    return
  end
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return
  end
  if type(db.grob) ~= "table" then
    db.grob = {}
  end
  if type(db.grob.radarAus) ~= "table" then
    db.grob.radarAus = {}
  end
  local e = RH.Eintrag("radar_aus", { item = item })
  local nr = (e and e.nr) or (tonumber(db.nr) or 0)
  db.grob.radarAus[item] = nr
  local liste = RadarAusListe(true)
  for j = #liste, 1, -1 do
    if type(liste[j]) ~= "table" or tonumber(liste[j].i) == item then
      table.remove(liste, j)
    end
  end
  table.insert(liste, { i = item, nr = nr, z = time and time() or 0, n = zeile.name })
  if GameTooltip then
    GameTooltip:Hide()
  end
  print(RH.LF("radar_ausgeblendet", (GB.ItemName(item, zeile.name))))
  if not GB.Kampf() and inhalt.uebersicht and type(inhalt.uebersicht.zeichne) == "function" then
    inhalt.uebersicht.zeichne(p)             -- sofort ohne das Item; unten steht dann "n ausgeblendet · zurückholen"
  end
end

-- Holt das zuletzt im Spiel Ausgeblendete zurueck (ein Klick = ein Item, wie "Rueckgaengig"). Steht das Item noch in der Daten.lua
-- (Programm hat das Ausblenden noch nicht gesehen), ist es sofort wieder da; sonst kommt es mit den naechsten Daten vom Programm.
RadarZurueck = function(p)
  local liste = RadarAusListe(false)
  local e = liste and table.remove(liste)
  local item = type(e) == "table" and tonumber(e.i) or nil
  if not item then
    return
  end
  local db = RobsHandelDB
  local sofort = type(db.grob.radarAus) == "table" and db.grob.radarAus[item] ~= nil
  if type(db.grob.radarAus) == "table" then
    db.grob.radarAus[item] = nil
  end
  RH.Eintrag("radar_ein", { item = item })
  if GameTooltip then
    GameTooltip:Hide()
  end
  local name = (GB.ItemName(item, e.n))
  if sofort then
    print(RH.LF("radar_zurueck_meldung", name))
  else
    print(RH.LF("radar_zurueck_spaeter", name))
  end
  if not GB.Kampf() and inhalt.uebersicht and type(inhalt.uebersicht.zeichne) == "function" then
    inhalt.uebersicht.zeichne(p)
  end
end

-- Die Leiste: die drei Eintraege der Seite (karten._leiste), dann Mehr (nur im Spiel). Breiten nach dem Text.
-- "Jetzt entscheiden" steht nicht hier, sondern als eigene klickbare Zeilen oben in "Heute handeln".
local function LeistenText(titel, wert)
  return GB.Farbig(GB.GRAU, titel) .. " " .. wert
end

local function RundeZoneText()
  -- Runde aus Journal.lua: Zone nach der Regel des Tools, mit zweiter Zone und ihrem Anteil; "Laufende Runde" nur, solange
  -- RH.RundeLaeuft sie laufen sieht, sonst "Letzte Runde"
  if type(RH.RundeZone) ~= "function" or type(RH.runde) ~= "table" then
    return nil
  end
  local ok, zone, zweite, anteil = pcall(RH.RundeZone)
  if not ok or type(zone) ~= "string" or zone == "" then
    return nil
  end
  if type(zweite) == "string" and zweite ~= "" and tonumber(anteil) then
    zone = RH.LF("ue_zone_zwei", zone, zweite, tonumber(anteil))
  end
  local laeuft = false
  if type(RH.RundeLaeuft) == "function" then
    local ok2, ja = pcall(RH.RundeLaeuft, RH.runde)
    laeuft = ok2 and ja == true
  end
  if laeuft then
    return RH.LF("ue_runde_laeuft", zone)
  end
  return RH.LF("ue_runde_vorbei", zone)
end

local function ZeichneLeiste(p, u)
  local l = p.leiste
  local karte = p.leisteKarte
  GB.FuelleKarte(karte, {})
  local leiste = u and type(u.leiste) == "table" and u.leiste or nil
  local inhalt = {}
  if leiste then
    -- kurz: ohne die Zahl der Posten (wenn der Platz fehlt; die volle Zeile steht dann im Tooltip)
    inhalt.ah = { LeistenText(L["ue_leiste_ah"], RH.LF("ue_leiste_posten", GB.Kurz(tonumber(leiste.ah) or 0), tonumber(leiste.ahn) or 0)),
                  L["ue_leiste_ah_tipp"], kurz = LeistenText(L["ue_leiste_ah"], GB.Kurz(tonumber(leiste.ah) or 0)) }
    inhalt.haendler = { LeistenText(L["ue_leiste_haendler"], RH.LF("ue_leiste_posten", GB.Kurz(tonumber(leiste.hd) or 0), tonumber(leiste.hdn) or 0)),
                        kurz = LeistenText(L["ue_leiste_haendler"], GB.Kurz(tonumber(leiste.hd) or 0)) }
  end
  local s = GB.Daten("deineStunde")
  if type(s) == "table" and tonumber(s.wert) then
    inhalt.stunde = { LeistenText(L["ue_stunde"], GB.Kurz(tonumber(s.wert))), RH.LF("ue_stunde_tipp", tonumber(s.runden) or 0) }
  end
  inhalt.mehr = { GB.Farbig(GB.GRAU, L["ue_mehr"] .. " ›") }
  local innen = UE_BREITE - 2 * GB.KARTE_INNEN
  local function Natur(name, text)
    local k = l[name]
    k.text:SetText(text)
    return math.max(24, math.floor(GB.TextBreite(k.text) + 10))
  end
  -- Stufen, bis alles in eine Zeile passt (nichts abgeschnitten): 1. alles voll; 2. ohne die Zahl der Posten; 3. "Deine Stunde"
  -- in den Tooltip von "Mehr". Der volle Text steht jeweils oben im Tooltip.
  local natur, gezeigt, kurz, stundeInMehr = {}, {}, {}, false
  for stufe = 1, 3 do
    natur, gezeigt, kurz = {}, {}, {}
    stundeInMehr = stufe >= 3 and inhalt.stunde ~= nil
    local summe = 0
    for _, name in ipairs(p.leistenFolge) do
      local t = inhalt[name]
      if t and not (name == "stunde" and stundeInMehr) then
        local text = t[1]
        if t.kurz and stufe >= 2 then
          text = t.kurz
          kurz[name] = true
        end
        natur[name] = Natur(name, text)
        table.insert(gezeigt, name)
        summe = summe + natur[name] + LEISTE_LUECKE
      end
    end
    if summe - LEISTE_LUECKE <= innen then
      break
    end
  end
  -- Notfalls (sehr lange Woerter) teilen sich die Eintraege vor "Mehr" den Rest; der Client kuerzt dann mit "...".
  local summe = 0
  for _, name in ipairs(gezeigt) do
    summe = summe + natur[name] + LEISTE_LUECKE
  end
  local breiten = {}
  for _, name in ipairs(gezeigt) do
    breiten[name] = natur[name]
  end
  if summe - LEISTE_LUECKE > innen then
    local rest, zahl = innen - natur.mehr, #gezeigt - 1
    local nach = {}
    for _, name in ipairs(gezeigt) do
      if name ~= "mehr" then
        table.insert(nach, name)
      end
    end
    table.sort(nach, function(a, b) return natur[a] < natur[b] end)
    for _, name in ipairs(nach) do
      breiten[name] = math.max(24, math.min(natur[name], math.floor(rest / zahl) - LEISTE_LUECKE))
      rest = rest - breiten[name] - LEISTE_LUECKE
      zahl = zahl - 1
    end
  end
  -- Tooltip von "Mehr": Listen, Runde (Zone), letzte Runde, Lage; dazu Deine Stunde, wenn sie keinen Platz hatte
  local mehr = {}
  if stundeInMehr then
    table.insert(mehr, L["ue_stunde"] .. ": " .. GB.Kurz(tonumber(s.wert)) .. " (" .. RH.LF("ue_stunde_tipp", tonumber(s.runden) or 0) .. ")")
  end
  table.insert(mehr, L["abschnitt_listen"] .. ": " .. string.gsub(ListenText(), "\n", " · "))
  local laeuft = RundeZoneText()
  if laeuft then
    table.insert(mehr, laeuft)
  end
  table.insert(mehr, L["abschnitt_runde"] .. ": " .. string.gsub(RundeText(), "\n", " · "))
  table.insert(mehr, L["abschnitt_lage"] .. ": " .. string.gsub(LageText(Kopf() ~= nil and p.kopf ~= nil), "\n", " · "))
  inhalt.mehr[2] = L["ue_mehr_tipp"] .. "\n\n" .. table.concat(mehr, "\n")
  -- Lage: von links nach rechts mit gleichem Abstand, "Mehr" rechts; alles in der Karte (Innenabstand zum Rand)
  local x = GB.KARTE_INNEN
  local da = {}
  for _, name in ipairs(gezeigt) do
    da[name] = true
  end
  for _, name in ipairs(p.leistenFolge) do
    local k, t = l[name], inhalt[name]
    if da[name] then
      k.tipp, k.ziel = t[2], t.ziel
      k.gekuerzt = (kurz[name] or breiten[name] < natur[name]) or nil
      if k.gekuerzt then
        k.tipp = t[1] .. ((k.tipp and ("\n" .. k.tipp)) or "")
      end
      k.breiteJetzt = breiten[name]
      k:SetWidth(breiten[name])
      k:ClearAllPoints()
      if name == "mehr" then
        k:SetPoint("RIGHT", karte, "RIGHT", -GB.KARTE_INNEN, 0)
        k.x = UE_BREITE - GB.KARTE_INNEN - breiten[name]
      else
        k:SetPoint("LEFT", karte, "LEFT", x, 0)
        k.x = x
        x = x + breiten[name] + LEISTE_LUECKE
      end
      k:Show()
    else
      k.tipp, k.ziel, k.gekuerzt, k.x = nil, nil, nil, nil
      k:Hide()
    end
  end
end

-- Gibt true zurueck, wenn alle Itemnamen schon da waren.
local function ZeichneUebersicht(p)
  local alle = true
  local kopf = Kopf()
  if kopf and p.kopf then
    local ok, fehler = pcall(kopf.Zeichne, p.kopf)
    if not ok then
      RH.Fehler("GROB Kopf zeichnen", fehler)
    end
  end
  local u = Ueb()
  -- links
  if not ZeichneHandeln(p) then
    alle = false
  end
  if not ZeichneWoche(p) then
    alle = false
  end
  -- rechts: Versorgung und Markt-Radar von oben, Gold unten an der Spalte (gleiche Unterkante wie links)
  local y = p.oben
  local ok1, da1 = ZeichneVersorgung(p, u)
  alle = alle and ok1
  if da1 then
    p.versKopf:ClearAllPoints()
    p.versKopf:SetPoint("TOPLEFT", p, "TOPLEFT", RECHTS_X, y)
    y = y - p.hoehen.vers - ABSTAND
  end
  local ok2, da2 = ZeichneRadar(p, u)
  alle = alle and ok2
  if da2 then
    p.radarKopf:ClearAllPoints()
    p.radarKopf:SetPoint("TOPLEFT", p, "TOPLEFT", RECHTS_X, y)
  end
  p.goldKarte:ClearAllPoints()
  p.goldKarte:SetPoint("TOPLEFT", p, "TOPLEFT", RECHTS_X, p.oben - p.flaeche + p.hoehen.gold)
  local goldDa = false
  if p.gold and kopf and type(kopf.ZeichneGraph) == "function" then
    local ok, da = pcall(kopf.ZeichneGraph, p.gold)
    if not ok then
      RH.Fehler("GROB Graph zeichnen", da)
    end
    goldDa = ok and da == true
  end
  if goldDa then
    GB.FuelleKarte(p.goldKarte, {})
  else
    GB.FuelleKarte(p.goldKarte, nil)
  end
  ZeichneLeiste(p, u)
  return alle
end

inhalt.uebersicht = { baue = BaueUebersicht, zeichne = ZeichneUebersicht }

-- Anmeldestelle fuer Bereiche aus eigenen Dateien (GrobLager.lua usw., in der TOC nach Grob.lua):
--   RH.GrobBereich(schluessel, baue, zeichne, ereignisse, optionen)
--   baue(eltern) -> Rahmen (einmal, beim ersten Anklicken; der Rahmen startet versteckt)
--   zeichne(rahmen, reiter) -> false, wenn noch Itemnamen fehlen (dann zeichnet das Fenster nach GET_ITEM_INFO_RECEIVED neu)
--   ereignisse: optionale Liste von Ereignisnamen, bei denen der offene Bereich neu gezeichnet wird (gedrosselt)
-- Der Bereich zeichnet alle seine Reiter selbst; einen Reiter, den er noch nicht kann, zeigt er mit GB.BaueLeer ruhig an.
local neuBei = { PLAYER_MONEY = { uebersicht = true } }
-- optionen (freiwillig): { schmal = true } -> der Bereich zeichnet auch im 316-px-Inhalt am AH; sonst wird GROB dort fuer ihn breit.
function RH.GrobBereich(schluessel, baue, zeichne, ereignisse, optionen)
  if type(schluessel) ~= "string" or type(baue) ~= "function" or type(zeichne) ~= "function" then
    return
  end
  inhalt[schluessel] = { baue = baue, zeichne = zeichne }
  if type(optionen) == "table" and optionen.schmal then
    schmalOk[schluessel] = true
  end
  for _, e in ipairs(ereignisse or {}) do
    if not neuBei[e] then
      neuBei[e] = {}
      local name = e
      RH.Bei(name, function()
        if fenster and fenster:IsShown() and neuBei[name][Bereich()] then
          PlaneZeichnen()
        end
      end)
    end
    neuBei[e][schluessel] = true
  end
end

-- ---------------------------------------------------------------------------
-- Rahmen: Kopf, Navigation, Reiter, Platzhalter, Fusszeile
-- ---------------------------------------------------------------------------

local Zeichne                      -- unten definiert; Knoepfe rufen es erst nach dem Bauen
local ZeichneLasche                -- unten definiert (Klappmodus am AH)

local function WaehleBereich(schluessel)
  local a = Ablage()
  if a and FindeBereich(schluessel) then
    a.bereich = schluessel
  end
  menueOffen = false                -- S11: nach der Wahl klappt das Menue am AH wieder ein
  namenVersuche = 0
  Zeichne()
end

-- S11: Menue einklappen beim Schliessen, beim Verlassen des AH und bei jedem neuen AH-Besuch (die Leiste faengt dann keine Maus)
local function KlappeMenueEin()
  menueOffen = false
  if fenster and fenster.navRahmen then
    fenster.navRahmen:EnableMouse(false)
  end
end

-- S11: "Menü aufklappen" / "Menü zuklappen" am AH
local function SchalteMenue()
  menueOffen = not menueOffen
  Zeichne()
end

-- Bild eines Bereichs: Symbolsatz (GrobSymbole.lua), sonst SYMBOLE. Gibt Pfad und Ausschnitt (l, r, o, u) zurueck.
local function NavBild(begriff, ersatz)
  if type(GB.SymPfad) == "function" then
    local ok, pfad = pcall(GB.SymPfad, begriff)
    if ok and pfad then
      local l, r, o, u = 0.07, 0.93, 0.07, 0.93
      if type(GB.SymKoord) == "function" then
        local ok2, a, b, c, d = pcall(GB.SymKoord, begriff)
        if ok2 and a then
          l, r, o, u = a, b, c, d
        end
      end
      return pfad, l, r, o, u
    end
  end
  return ersatz or GB.FRAGEZEICHEN, 0.07, 0.93, 0.07, 0.93
end

local function WaehleReiter(k)
  local a = Ablage()
  local bereich = Bereich()
  if a and k.schluessel then
    a.reiter[bereich] = k.schluessel
  end
  namenVersuche = 0
  Zeichne()
end

-- Tooltip mit einer Zeile (Symbolleiste, Lasche).
local function ZeichneTipp(k, text)
  if not GameTooltip or type(text) ~= "string" then
    return
  end
  GameTooltip:SetOwner(k, "ANCHOR_RIGHT")
  GB.TippZeile(text, GB.WEISS)
  GameTooltip:Show()
end

local function VersteckeTipp()
  if GameTooltip then
    GameTooltip:Hide()
  end
end

local function BaueFenster()
  local start = Uhr()
  local f = CreateFrame("Frame", "RobsHandelGrob", UIParent)
  f:Hide()                       -- erst am Ende zeigen; bricht der Bau ab, bleibt kein halbes Fenster stehen
  f:SetSize(BREITE, HOEHE)
  f:SetFrameStrata("HIGH")
  if f.SetToplevel then
    f:SetToplevel(true)
  end
  f:SetClampedToScreen(true)
  f:SetMovable(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", function(self)
    self:StopMovingOrSizing()
    local a = Ablage()
    -- Am AH legt GROB sich selbst an Blizzards Fenster; gemerkt wird nur die Lage ausserhalb des AH.
    if a and modus ~= "ah" then
      local punkt, _, bezug, x, y = self:GetPoint(1)
      a.punkt, a.bezug, a.x, a.y = punkt, bezug, x, y
    end
  end)
  local a = Ablage()
  f:ClearAllPoints()
  if a and type(a.punkt) == "string" then
    f:SetPoint(a.punkt, UIParent, a.bezug or a.punkt, tonumber(a.x) or 0, tonumber(a.y) or 0)
  else
    f:SetPoint("CENTER", UIParent, "CENTER", 0, 40)
  end
  f.lageSchluessel = nil                 -- SetzeLage setzt Groesse und Lage beim ersten Zeichnen (und prueft, ob sie im Bild liegt)

  GB.BaueGrund(f)
  f.kopf = GB.BaueKopf(f)
  local zu = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  zu:SetPoint("TOPRIGHT", f, "TOPRIGHT", 2, 2)
  zu:SetScript("OnClick", function()
    RH.Sicher("GROB schliessen", RH.GrobVerstecke)
  end)
  -- Titelleiste rechts, links neben dem X: Platz fuer eine kleine Anzeige (RH.Grob.TitelZusatz), in allen Bereichen
  local tz = CreateFrame("Frame", nil, f)
  tz:SetSize(TITEL_ZUSATZ_BREITE, TITEL_ZUSATZ_HOCH)
  tz:SetPoint("TOPRIGHT", f, "TOPRIGHT", -TITEL_ZUSATZ_X, -8)
  tz.breite, tz.hoehe = TITEL_ZUSATZ_BREITE, TITEL_ZUSATZ_HOCH
  tz:Hide()
  f.titelZusatz = tz

  -- Navigation links: Knoepfe mit Symbol und Name; am AH eingeklappt nur zwei Symbole (S11). Lage setzt ZeichneNav.
  local nav = CreateFrame("Frame", nil, f)
  nav:SetPoint("TOPLEFT", f, "TOPLEFT", 8, -KOPF)
  nav:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", 8, FUSS)
  nav:SetWidth(NAV_BREITE)
  local navGrund = nav:CreateTexture(nil, "BACKGROUND")
  navGrund:SetAllPoints(nav)
  GB.Faerbe(navGrund, GB.RGBA(GB.WEISS, 0.03))
  nav.grund = navGrund
  -- S11: aufgeklappt faengt die Navigation die Maus (kein Klick geht durch auf den Inhalt darunter); ein Klick auf ihre freie
  -- Flaeche klappt das Menue zu. Eingeklappt und ausserhalb des AH faengt sie nichts (ZeichneNav).
  nav:SetScript("OnMouseDown", function()
    if menueOffen then
      RH.Sicher("GROB Menue", SchalteMenue)
    end
  end)
  nav:EnableMouse(false)
  f.navRahmen = nav
  f.nav = {}
  for i = 1, #BEREICHE do
    local schluessel = BEREICHE[i][1]
    local k = GB.BaueKnopf(nav, NAV_BREITE, NAV_HOCH, function()
      WaehleBereich(schluessel)
    end)
    k.schluessel = schluessel
    k.text:SetText(L["bereich_" .. schluessel])
    k.text:ClearAllPoints()
    k.text:SetPoint("LEFT", k, "LEFT", NAV_HOCH + 2, 0)                -- Platz fuer das Symbol
    k.text:SetPoint("RIGHT", k, "RIGHT", -4, 0)
    k.bild = k:CreateTexture(nil, "ARTWORK")
    k.bild:SetSize(NAV_HOCH - 6, NAV_HOCH - 6)
    k.bild:SetPoint("LEFT", k, "LEFT", 4, 0)
    k.bild:SetTexture(SYMBOLE[schluessel] or GB.FRAGEZEICHEN)
    k.bild:SetTexCoord(0.07, 0.93, 0.07, 0.93)
    k:SetScript("OnEnter", function(self)
      if not self.text:IsShown() then -- eingeklappt (nur Bild): sonst steht der Name schon da
        RH.Sicher("GROB Tooltip", ZeichneTipp, self, L["bereich_" .. self.schluessel])
      end
    end)
    k:SetScript("OnLeave", VersteckeTipp)
    k:SetPoint("TOPLEFT", nav, "TOPLEFT", 0, -(i - 1) * NAV_HOCH)
    f.nav[i] = k
  end
  -- S11: "Menü aufklappen" (nur am AH, eingeklappt; aufgeklappt heisst er "Menü zuklappen")
  local auf = GB.BaueKnopf(nav, SYMBOL_BREITE, NAV_HOCH, SchalteMenue)
  auf.text:SetText(L["menue_auf"])
  auf.text:ClearAllPoints()
  auf.text:SetPoint("LEFT", auf, "LEFT", NAV_HOCH + 2, 0)
  auf.text:SetPoint("RIGHT", auf, "RIGHT", -4, 0)
  auf.bild = auf:CreateTexture(nil, "ARTWORK")
  auf.bild:SetSize(NAV_HOCH - 6, NAV_HOCH - 6)
  auf.bild:SetPoint("LEFT", auf, "LEFT", 4, 0)
  auf.bild:SetTexture(MENUE_AUF_BILD)
  auf:SetScript("OnEnter", function(self)
    if not self.text:IsShown() then
      RH.Sicher("GROB Tooltip", ZeichneTipp, self, L["menue_auf"])
    end
  end)
  auf:SetScript("OnLeave", VersteckeTipp)
  auf:Hide()
  f.menueKnopf = auf

  -- Inhalt rechts: oben die Reiter, darunter die Seite des Bereichs
  local feld = CreateFrame("Frame", nil, f)
  feld:SetPoint("TOPLEFT", f, "TOPLEFT", INHALT_X, -KOPF)
  feld:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -10, FUSS)
  f.feld = feld
  f.reiter = {}
  for i = 1, REITER_MAX do
    local k = GB.BaueKnopf(feld, 80, REITER_HOCH, WaehleReiter)
    k:Hide()
    f.reiter[i] = k
  end
  local seite = CreateFrame("Frame", nil, feld)
  seite:SetPoint("TOPLEFT", feld, "TOPLEFT", 0, -(REITER_HOCH + 8))
  seite:SetPoint("BOTTOMRIGHT", feld, "BOTTOMRIGHT", 0, 0)
  f.seite = seite

  -- Ein Platzhalter fuer alle Bereiche, die noch nicht gebaut sind (wiederverwendet)
  f.kommt = GB.BaueText(seite, "GameFontNormal")
  f.kommt:SetPoint("TOPLEFT", seite, "TOPLEFT", 4, -40)
  f.kommt:SetPoint("RIGHT", seite, "RIGHT", -4, 0)
  f.kommtHinweis = GB.BaueLeer(seite)
  f.kommtHinweis:SetPoint("TOPLEFT", f.kommt, "BOTTOMLEFT", 0, -8)
  f.kommtHinweis:SetPoint("RIGHT", seite, "RIGHT", -4, 0)

  -- Fusszeile (zwei Zeilen Platz fuer den Hinweis im Klappmodus)
  f.fuss = GB.BaueText(f, "GameFontHighlightSmall")
  f.fuss:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", 12, 6)
  f.fuss:SetPoint("RIGHT", f, "RIGHT", -12, 0)
  f.fuss:SetJustifyV("BOTTOM")

  if UISpecialFrames then
    table.insert(UISpecialFrames, "RobsHandelGrob")      -- Escape schliesst das Fenster
  end
  f:SetScript("OnHide", function(self)
    menueOffen = false                                   -- S11: auch Escape (ohne RH.GrobVerstecke) klappt das Menue ein
    if self.navRahmen then
      self.navRahmen:EnableMouse(false)
    end
  end)
  f:Hide()
  local ende = Uhr()
  if start and ende then
    RH.grobMessung.bauen = ende - start
  end
  return f
end

-- Klappmodus (zu wenig Platz neben dem AH): ein 28 px breiter Reiter "GROB ‹" am rechten Bildschirmrand.
local function BaueLasche()
  local b = CreateFrame("Button", nil, UIParent)
  b:Hide()
  b:SetSize(LASCHE_BREITE, LASCHE_HOEHE)
  b:SetFrameStrata("HIGH")
  b:SetPoint("RIGHT", UIParent, "RIGHT", 0, 0)
  GB.BaueGrund(b)
  local hell = b:CreateTexture(nil, "HIGHLIGHT")
  hell:SetAllPoints(b)
  GB.Faerbe(hell, GB.RGBA(GB.WEISS, 0.08))
  local t = b:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
  GB.SetzeFarbe(t, GB.GOLD)
  t:SetPoint("CENTER", b, "CENTER", 0, 0)
  t:SetWidth(LASCHE_BREITE - 4)
  local zeichen = {}
  for c in string.gmatch(L["lasche"], "[%z\1-\127\194-\244][\128-\191]*") do
    if c ~= " " then
      table.insert(zeichen, c)
    end
  end
  t:SetText(table.concat(zeichen, "\n"))
  b:SetScript("OnClick", function()
    RH.Sicher("GROB Lasche", function()
      zugeklappt = false
      RH.GrobZeige()
    end)
  end)
  b:SetScript("OnEnter", function(self)
    RH.Sicher("GROB Tooltip", ZeichneTipp, self, L["lasche_tipp"])
  end)
  b:SetScript("OnLeave", VersteckeTipp)
  return b
end

-- Seite eines Bereichs bei Bedarf bauen (einmal, in eigenem pcall). Gibt den Rahmen oder nil zurueck.
local function BaueSeite(bereich)
  if seiten[bereich] ~= nil then
    return seiten[bereich] or nil
  end
  local m = inhalt[bereich]
  if not m then
    return nil
  end
  local ok, p = pcall(m.baue, fenster.seite)
  if not ok or not p then
    RH.Fehler("GROB bauen " .. bereich, p)
    seiten[bereich] = false
    return nil
  end
  seiten[bereich] = p
  return p
end

-- ---------------------------------------------------------------------------
-- AH-Modus: Platz neben Blizzards Fenster (Layouts 1.3). GROB setzt nur seine eigene Lage, relativ zu UIParent.
-- ---------------------------------------------------------------------------

local function Wert(f, methode)
  if type(f) == "table" and type(f[methode]) == "function" then
    local ok, v = pcall(f[methode], f)
    if ok then
      return tonumber(v)
    end
  end
  return nil
end

-- Eine gemerkte Lage aus einer Fassung mit kleinerem Fenster darf GROB nicht aus dem Bild schieben: liegt eine Kante ausserhalb von
-- UIParent, steht GROB in der Mitte (und die alte Lage wird vergessen).
local function ImBild(f)
  local l, r, o, u = Wert(f, "GetLeft"), Wert(f, "GetRight"), Wert(f, "GetTop"), Wert(f, "GetBottom")
  local uiR, uiO = Wert(UIParent, "GetRight"), Wert(UIParent, "GetTop")
  local uiL, uiU = Wert(UIParent, "GetLeft") or 0, Wert(UIParent, "GetBottom") or 0
  if not (l and r and o and u and uiR and uiO) then
    return true
  end
  if l >= uiL - 1 and r <= uiR + 1 and o <= uiO + 1 and u >= uiU - 1 then
    return true
  end
  f:ClearAllPoints()
  f:SetPoint("CENTER", UIParent, "CENTER", 0, 0)
  local a = Ablage()
  if a then
    a.punkt, a.bezug, a.x, a.y = nil, nil, nil, nil
  end
  return false
end

-- Gibt { art, breite, x, y } zurueck: x/y in UIParent-Koordinaten (y von oben); bei "links" ist x die rechte Kante von GROB.
local function BerechneLage()
  local ah = AuctionHouseFrame
  local r, l, t = Wert(ah, "GetRight"), Wert(ah, "GetLeft"), Wert(ah, "GetTop")
  local uiR, uiT = Wert(UIParent, "GetRight"), Wert(UIParent, "GetTop")
  if not (r and l and t and uiR and uiT) then
    return { art = "frei", breite = BREITE }
  end
  local s = (Wert(ah, "GetEffectiveScale") or 1) / (Wert(UIParent, "GetEffectiveScale") or 1)
  r, l, t = r * s, l * s, t * s
  local uiL = Wert(UIParent, "GetLeft") or 0
  local y = math.floor(t - uiT + 0.5)
  local rechts = uiR - r
  if rechts >= AH_FREI_RECHTS then
    return { art = "rechts", breite = AH_BREITE, x = math.floor(r + AH_ABSTAND - uiL + 0.5), y = y }
  end
  if rechts >= AH_SCHMAL then
    return { art = "schmal", breite = AH_SCHMAL, x = math.floor(math.min(r + AH_ABSTAND, uiR - AH_SCHMAL) - uiL + 0.5), y = y }
  end
  if l - uiL >= AH_FREI_RECHTS then
    return { art = "links", breite = AH_BREITE, x = math.floor(l - AH_ABSTAND - uiL + 0.5), y = y }
  end
  return { art = "klapp", breite = AH_BREITE, x = math.floor(uiR - uiL - AH_BREITE + 0.5), y = y }
end

-- Schmal (Symbolleiste, 316-px-Inhalt) nur am AH und nur fuer Bereiche, die das koennen; sonst die volle Breite.
local function Kompakt(bereich)
  return modus == "ah" and lage ~= nil and lage.art ~= "frei" and schmalOk[bereich] == true
end

local function AmAHSichtbar(bereich)
  return modus ~= "normal" or bereich == "am_ah"
end

-- Groesse, Lage und Raster des Fensters fuer den Modus. Die Lage wird nur gesetzt, wenn sie sich aendert (sonst wuerde ein
-- Neuzeichnen waehrend des Ziehens das Fenster zuruecksetzen). Gibt true fuer den schmalen Modus zurueck.
local function SetzeLage(bereich)
  local f = fenster
  if modus == "ah" then
    lage = BerechneLage()
  end
  local kompakt = Kompakt(bereich)
  local breite, hoehe = BREITE, HOEHE
  if kompakt then
    breite, hoehe = lage.breite, HOEHE_AH
  end
  local schluessel = "normal"
  if modus == "ah" and lage and lage.art ~= "frei" then
    schluessel = lage.art .. ":" .. tostring(lage.x) .. ":" .. tostring(lage.y) .. ":" .. tostring(breite) .. ":" .. tostring(hoehe)
  end
  if f.lageSchluessel ~= schluessel then
    f.lageSchluessel = schluessel
    f:SetSize(breite, hoehe)
    f:ClearAllPoints()
    if schluessel == "normal" then
      local a = Ablage()
      if a and type(a.punkt) == "string" then
        f:SetPoint(a.punkt, UIParent, a.bezug or a.punkt, tonumber(a.x) or 0, tonumber(a.y) or 0)
      else
        f:SetPoint("CENTER", UIParent, "CENTER", 0, 40)
      end
      ImBild(f)
    elseif lage.art == "links" then
      f:SetPoint("TOPRIGHT", UIParent, "TOPLEFT", lage.x, lage.y)
    else
      f:SetPoint("TOPLEFT", UIParent, "TOPLEFT", lage.x, lage.y)
    end
  end
  -- S11: eingeklappt 24 px; aufgeklappt liegt das ganze Menue ueber dem Inhalt (der Inhalt bleibt, wo er ist)
  if kompakt and not menueOffen then
    f.navRahmen:SetWidth(SYMBOL_BREITE)
  else
    f.navRahmen:SetWidth(NAV_BREITE)
  end
  if not kompakt then
    menueOffen = false
  end
  f.feld:ClearAllPoints()
  if kompakt then
    f.feld:SetPoint("TOPLEFT", f, "TOPLEFT", SYMBOL_X, -KOPF)
    f.feld:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -AH_ABSTAND, FUSS)
    GB.SetzeUntertitel(f.kopf, "› " .. L["bereich_" .. bereich])
  else
    f.feld:SetPoint("TOPLEFT", f, "TOPLEFT", INHALT_X, -KOPF)
    f.feld:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -10, FUSS)
    GB.SetzeUntertitel(f.kopf, L["untertitel"])
  end
  return kompakt
end

-- Navigation: "Am AH" steht oben, solange das AH (oder der Briefkasten) offen ist oder der Bereich gewaehlt ist. Jeder Knopf hat
-- Symbol und Name. Am AH (kompakt) eingeklappt nur zwei Symbole: der Bereich, in dem man ist, und "Menü aufklappen" (S11); aufgeklappt
-- das ganze Menue ueber dem Inhalt, mit deckendem Grund, bis zur naechsten Wahl.
local function ZeichneNav(kompakt, bereich)
  local eingeklappt = kompakt and not menueOffen
  local breite = NAV_BREITE
  if eingeklappt then
    breite = SYMBOL_BREITE
  end
  local nav = fenster.navRahmen
  nav:EnableMouse(kompakt and menueOffen)
  if kompakt and menueOffen then
    GB.Faerbe(nav.grund, GB.RGBA(GB.HINTERGRUND, 0.98))
    if nav.SetFrameLevel and fenster.feld.GetFrameLevel then
      nav:SetFrameLevel((tonumber(fenster.feld:GetFrameLevel()) or 1) + 20)
    end
  else
    GB.Faerbe(nav.grund, GB.RGBA(GB.WEISS, 0.03))
  end
  local oben, unten = 0, 0
  for i = 1, #fenster.nav do
    local k = fenster.nav[i]
    local pfad, l, r, o, u = NavBild("bereich_" .. k.schluessel, SYMBOLE[k.schluessel])
    k.bild:SetTexture(pfad)
    k.bild:SetTexCoord(l, r, o, u)
    if (k.schluessel == "am_ah" and not AmAHSichtbar(bereich)) or (eingeklappt and k.schluessel ~= bereich) then
      k:Hide()
    else
      k:SetWidth(breite)
      k:ClearAllPoints()
      if UNTEN[k.schluessel] and not eingeklappt then
        k:SetPoint("BOTTOMLEFT", nav, "BOTTOMLEFT", 0, unten * NAV_HOCH)
        unten = unten + 1
      else
        k:SetPoint("TOPLEFT", nav, "TOPLEFT", 0, -oben * NAV_HOCH)
        oben = oben + 1
      end
      if eingeklappt then
        k.text:Hide()
      else
        k.text:Show()
      end
      k.bild:Show()
      GB.WaehleKnopf(k, k.schluessel == bereich)
      k:Show()
    end
  end
  local auf = fenster.menueKnopf
  if kompakt then
    local pfad, l, r, o, u = NavBild("menue_auf", MENUE_AUF_BILD)
    auf.bild:SetTexture(pfad)
    auf.bild:SetTexCoord(l, r, o, u)
    auf:SetWidth(breite)
    auf:ClearAllPoints()
    auf:SetPoint("TOPLEFT", nav, "TOPLEFT", 0, -oben * NAV_HOCH)
    if eingeklappt then
      auf.text:SetText(L["menue_auf"])
      auf.text:Hide()
    else
      auf.text:SetText(L["menue_zu"])
      auf.text:Show()
    end
    GB.WaehleKnopf(auf, false)
    auf:Show()
  else
    auf:Hide()
  end
end

local function ZeichneReiter(bereich)
  local b = FindeBereich(bereich)
  local liste = b and b[2] or {}
  local gewaehlt = Reiter(bereich)
  local x = 0
  for i = 1, REITER_MAX do
    local k = fenster.reiter[i]
    local schluessel = liste[i]
    if schluessel then
      k.schluessel = schluessel
      k.text:SetText(L["reiter_" .. schluessel])
      local breite = 60
      if k.text.GetStringWidth then
        local w = k.text.GetUnboundedStringWidth and k.text:GetUnboundedStringWidth() or k.text:GetStringWidth()
        breite = math.max(60, math.floor((w or 40) + 22))
      end
      k:SetWidth(breite)
      k:ClearAllPoints()
      k:SetPoint("TOPLEFT", fenster.feld, "TOPLEFT", x, 0)
      x = x + breite + 4
      GB.WaehleKnopf(k, schluessel == gewaehlt)
      k:Show()
    else
      k.schluessel = nil
      k:Hide()
    end
  end
end

-- Die Titelleiste rechts (RH.Grob.TitelZusatz): in jedem Bereich; am AH nur, wenn Titel und Untertitel daneben Platz lassen.
local function ZeichneTitelZusatz(kompakt)
  local tz = fenster.titelZusatz
  if not tz then
    return
  end
  local zeichne = titelZusatzZeichne
  local breite = BREITE
  if kompakt and lage and lage.breite then
    breite = lage.breite
  end
  local belegt = 12 + GB.TextBreite(fenster.kopf.titel) + 10 + GB.TextBreite(fenster.kopf.untertitel) + 8
  tz.platz = breite - TITEL_ZUSATZ_X - TITEL_ZUSATZ_BREITE >= belegt
  if type(zeichne) ~= "function" or not tz.platz then
    tz:Hide()
    return
  end
  local ok, fehler = pcall(zeichne, tz)
  if not ok then
    RH.Fehler("GROB Titelleiste", fehler)
    tz:Hide()
  end
end

Zeichne = function()
  if not fenster or not fenster:IsShown() then
    return
  end
  if GB.Kampf() then
    neuZeichnen = true              -- Kampfregel: nachholen nach PLAYER_REGEN_ENABLED
    return
  end
  neuZeichnen = false
  local start = Uhr()
  local bereich = Bereich()
  local kompakt = SetzeLage(bereich)
  ZeichneTitelZusatz(kompakt)
  ZeichneNav(kompakt, bereich)
  ZeichneReiter(bereich)
  for schluessel, p in pairs(seiten) do
    if p and schluessel ~= bereich then
      p:Hide()
    end
  end
  local p = BaueSeite(bereich)
  if p then
    fenster.kommt:Hide()
    fenster.kommtHinweis:Hide()
    p:Show()
    local ok, alle = pcall(inhalt[bereich].zeichne, p, Reiter(bereich))
    if not ok then
      RH.Fehler("GROB zeichnen " .. bereich, alle)
      alle = true
    end
    nameWartet = (alle == false)
  else
    nameWartet = false
    local name = L["bereich_" .. bereich]
    local r = Reiter(bereich)
    if r then
      name = name .. ": " .. L["reiter_" .. r]
    end
    if seiten[bereich] == false then
      fenster.kommt:SetText(L["fehler_bereich"])
    else
      fenster.kommt:SetText(RH.LF("kommt", name))
    end
    fenster.kommtHinweis:SetText(L["kommt_hinweis"])
    fenster.kommt:Show()
    fenster.kommtHinweis:Show()
  end
  if modus == "ah" and lage and lage.art == "klapp" then
    fenster.fuss:SetText(GB.Farbig(GB.GELB, L["klapp_hinweis"]))
  else
    fenster.fuss:SetText(GB.StandText())
  end
  local ende = Uhr()
  if start and ende then
    RH.grobMessung.zeichnen = ende - start
  end
end

-- Ein Neuzeichnen in 0,5 s, hoechstens eins zugleich (fuer Ereignisse, die schnell hintereinander kommen).
PlaneZeichnen = function()
  if zeichnenGeplant or not fenster or not fenster:IsShown() then
    return
  end
  zeichnenGeplant = true
  RH.Spaeter(0.5, function()
    zeichnenGeplant = false
    Zeichne()
  end)
end

-- Lasche im Klappmodus zeigen oder verstecken (gebaut beim ersten Bedarf).
ZeichneLasche = function()
  local zeigen = modus == "ah" and lage ~= nil and lage.art == "klapp" and zugeklappt and not GB.Kampf()
  if zeigen and not lasche then
    local ok, b = pcall(BaueLasche)
    if not ok or not b then
      RH.Fehler("GROB Lasche", b)
      return
    end
    lasche = b
  end
  if not lasche then
    return
  end
  if zeigen then
    lasche:Show()
  else
    lasche:Hide()
  end
end

-- ---------------------------------------------------------------------------
-- Oeffnen, Schliessen, Kampfregel, Befehl
-- ---------------------------------------------------------------------------

function RH.GrobZeige()
  if not RH.bereit then
    return
  end
  if GB.Kampf() then
    if not zurueckNachKampf then
      zurueckNachKampf = true
      print(L["im_kampf"])
    end
    return
  end
  if not fenster then
    local ok, f = pcall(BaueFenster)
    if not ok or not f then
      RH.Fehler("GROB Fenster", f)
      return
    end
    fenster = f
  end
  zurueckNachKampf = false
  zugeklappt = false
  ZeichneLasche()
  namenVersuche = 0
  fenster:Show()
  Zeichne()
  if RH.GrobBegruessung and RH.GrobBegruessung.BeimOeffnen then          -- IN3: Begruessung beim ersten Oeffnen (GrobBegruessung.lua)
    RH.Sicher("GROB Begruessung", RH.GrobBegruessung.BeimOeffnen)
  end
end

function RH.GrobVerstecke()
  zurueckNachKampf = false
  KlappeMenueEin()                  -- S11: beim Schliessen (X, Befehl) klappt das Menue ein; Escape: OnHide
  if fenster then
    fenster:Hide()
  end
  -- Im Klappmodus bleibt die Lasche, damit GROB am AH wieder aufgeht.
  if modus == "ah" and lage and lage.art == "klapp" then
    zugeklappt = true
    ZeichneLasche()
  end
end

function RH.GrobUmschalten()
  if GB.Kampf() then
    if zurueckNachKampf then
      zurueckNachKampf = false
      print(L["im_kampf_aus"])
    else
      RH.GrobZeige()
    end
    return
  end
  if fenster and fenster:IsShown() then
    RH.GrobVerstecke()
  else
    RH.GrobZeige()
  end
end

function RH.GrobZeichne()
  namenVersuche = 0
  Zeichne()
end

-- ---------------------------------------------------------------------------
-- Springen, Zurueck, Item-Klick (Schnittstellen fuer alle Bereiche)
-- ---------------------------------------------------------------------------

-- Ein Bereich meldet, wie er seinen Zustand beschreibt ({ filter, auswahl = item, seite, offen = item, ... }).
function RH.Grob.MeldeZustand(bereich, f)
  if type(bereich) == "string" and type(f) == "function" then
    melder[bereich] = f
  end
end

-- Der Zustand, den Springe oder Zurueck fuer diesen Bereich hinterlegt hat (einmal; danach nil).
function RH.Grob.NimmZustand(bereich)
  local z = wartend[bereich]
  wartend[bereich] = nil
  return z
end

local function ZustandJetzt(bereich)
  local f = melder[bereich]
  if not f then
    return nil
  end
  local ok, z = pcall(f)
  if ok and type(z) == "table" then
    return z
  end
  return nil
end

-- Springt in einen Bereich (und Reiter) und gibt ihm einen Zustand mit; der bisherige Zustand kommt auf den Rueckweg-Stapel.
function RH.Grob.Springe(bereich, reiter, zustand)
  local b = FindeBereich(bereich)
  if not b then
    return false
  end
  local a = Ablage()
  local jetzt = Bereich()
  table.insert(verlauf, { bereich = jetzt, reiter = Reiter(jetzt), zustand = ZustandJetzt(jetzt) })
  while #verlauf > VERLAUF_MAX do
    table.remove(verlauf, 1)
  end
  if a then
    a.bereich = bereich
    if type(reiter) == "string" then
      for i = 1, #b[2] do
        if b[2][i] == reiter then
          a.reiter[bereich] = reiter
        end
      end
    end
  end
  if type(zustand) == "table" then
    wartend[bereich] = zustand
  else
    wartend[bereich] = nil
  end
  namenVersuche = 0
  if fenster and fenster:IsShown() then
    Zeichne()
  else
    RH.GrobZeige()
  end
  return true
end

-- Zurueck zum letzten Sprungpunkt: Bereich, Reiter und Zustand (Filter, Auswahl per Item-ID, Seite). false, wenn leer.
function RH.Grob.Zurueck()
  local v = table.remove(verlauf)
  if not v then
    return false
  end
  local a = Ablage()
  if a and FindeBereich(v.bereich) then
    a.bereich = v.bereich
    if v.reiter then
      a.reiter[v.bereich] = v.reiter
    end
  end
  wartend[v.bereich] = v.zustand
  namenVersuche = 0
  if fenster and fenster:IsShown() then
    Zeichne()
  else
    RH.GrobZeige()
  end
  return true
end

function RH.Grob.KannZurueck()
  return #verlauf > 0
end

-- Klick auf ein Item, ueberall in GROB: AH offen -> Blizzards Suche (RH.AH.Suche, eine Suche je Klick); sonst Markt-Itemprofil.
-- Im Klappmodus klappt GROB dabei zu, damit Angebotsliste, Mengenfeld und Kaufknopf frei sind.
function RH.Grob.ItemKlick(item)
  item = tonumber(item)
  if not item or item <= 0 then
    return false
  end
  local ah = RH.AH
  if type(ah) == "table" and ah.Offen and ah.Suche and ah.Offen() then
    local ok, grund = ah.Suche(item)
    if modus == "ah" and lage and lage.art == "klapp" and fenster then
      fenster:Hide()
      zugeklappt = true
      ZeichneLasche()
    end
    return ok, grund
  end
  return RH.Grob.Springe("markt", "suche", { item = item })
end

-- Fuer Bereiche: gedrosselt neu zeichnen; Modus und Lage lesen.
-- Der gebaute Rahmen eines Bereichs (fuer Tests und Erweiterungen, z. B. den Duebel-Zaehler im Kopf der Uebersicht: p.kopf); sonst nil.
function RH.Grob.Seite(bereich)
  return seiten[bereich] or nil
end

function RH.Grob.Plane()
  PlaneZeichnen()
end

function RH.Grob.Modus()
  return modus, lage and lage.art or nil
end

function RH.Grob.Kompakt()
  return Kompakt(Bereich())
end

-- Platz in der Titelleiste (rechts, links neben dem X; TITEL_ZUSATZ_BREITE x TITEL_ZUSATZ_HOCH): f(rahmen) zeichnet ihn bei jedem
-- Zeichnen des Fensters (in pcall, nie im Kampf) und zeigt ihn selbst. Am AH bleibt er weg, wenn der Titel den Platz braucht.
-- S14: der Duebel Counter (GrobDuebel.lua).
function RH.Grob.TitelZusatz(f)
  if type(f) == "function" then
    titelZusatzZeichne = f
  end
end

-- Die Seitenflaeche, in der ein Bereich zeichnet (Breite, Hoehe): ausserhalb des AH 760 x 500, am AH 316 x 380 (schmal 256 x 380).
-- Bereiche mit festem Raster (544 x 380 aus der Zeit vor 0.33) zeichnen vorerst oben links darin.
function RH.Grob.Flaeche()
  if modus == "ah" and lage and lage.breite and Kompakt(Bereich()) then
    return lage.breite - SYMBOL_X - AH_ABSTAND, HOEHE_AH - KOPF - FUSS - REITER_HOCH - 8
  end
  return INHALT_BREITE, HOEHE - KOPF - FUSS - REITER_HOCH - 8
end

-- ---------------------------------------------------------------------------
-- Auktionshaus und Briefkasten
-- ---------------------------------------------------------------------------

local function MerkeVorher()
  if modus == "normal" then
    vorher = { offen = (fenster ~= nil and fenster:IsShown()) or zurueckNachKampf, bereich = Bereich() }
  end
end

-- Zurueck aus dem AH- oder Post-Modus: voriger Bereich, normale Groesse und Lage (SetzeLage beim naechsten Zeichnen).
local function VerlasseModus()
  local v = vorher
  vorher, modus, lage, zugeklappt = nil, "normal", nil, false
  KlappeMenueEin()                  -- S11: beim naechsten AH-Besuch wieder eingeklappt
  ZeichneLasche()
  local a = Ablage()
  if a and v and FindeBereich(v.bereich) then
    a.bereich = v.bereich
  end
  if not fenster then
    return
  end
  if v and v.offen then
    -- Auch wenn GROB am AH zugeklappt oder von Hand geschlossen war: es war vorher offen, also wieder zeigen
    -- (Zeichne allein tut bei verstecktem Fenster nichts; GrobZeige beachtet die Kampfregel).
    RH.GrobZeige()
  else
    fenster:Hide()
    zurueckNachKampf = false
  end
end

local function AmAHAuf()
  if modus ~= "ah" then
    return                          -- inzwischen wieder zu
  end
  local a = Ablage()
  if a then
    a.bereich = "am_ah"
  end
  lage = BerechneLage()
  zugeklappt = lage.art == "klapp"
  KlappeMenueEin()                  -- S11: am AH startet das Menue eingeklappt
  if zugeklappt then
    if fenster then
      fenster:Hide()
    end
    ZeichneLasche()
  else
    RH.GrobZeige()
  end
end

local function SchalteAmAH()
  local a = Ablage()
  if not a then
    return
  end
  if a.amAH == false then
    a.amAH = true
    print(L["amah_an"])
  else
    a.amAH = false
    print(L["amah_aus"])
  end
end

RH.Bei("AUCTION_HOUSE_SHOW", function()
  local a = Ablage()
  if not RH.bereit or (a and a.amAH == false) then
    return
  end
  MerkeVorher()
  modus = "ah"
  -- Blizzard legt sein Fenster im selben Ereignis an; die Lage wird danach gemessen.
  RH.Spaeter(0.1, AmAHAuf)
end)

RH.Bei("AUCTION_HOUSE_CLOSED", function()
  if modus == "ah" then
    VerlasseModus()
  end
end)

RH.Bei("MAIL_SHOW", function()
  if not RH.bereit or modus ~= "normal" then
    return
  end
  -- Nur, wenn die Einstellung an ist (ab Werk aus, Kern.lua RH.STANDARD.postOeffnen; umschalten mit /grob post).
  if not (RH.Einstellung and RH.Einstellung("postOeffnen")) then
    return
  end
  MerkeVorher()
  modus = "post"
  local a = Ablage()
  if a then
    a.bereich = "am_ah"
    a.reiter.am_ah = "verkaufen"
  end
  RH.GrobZeige()
end)

RH.Bei("MAIL_CLOSED", function()
  if modus == "post" then
    VerlasseModus()
  end
end)

local function NeueLage()
  if modus ~= "ah" then
    return
  end
  local war = lage and lage.art
  lage = BerechneLage()
  if war == "klapp" and lage.art ~= "klapp" and zugeklappt then
    zugeklappt = false
    RH.GrobZeige()
    return
  end
  if lage.art == "klapp" and war ~= "klapp" then
    zugeklappt = true
    if fenster then
      fenster:Hide()
    end
  end
  ZeichneLasche()
  PlaneZeichnen()
end

RH.Bei("UI_SCALE_CHANGED", function()
  RH.Spaeter(0.2, NeueLage)
end)

RH.Bei("DISPLAY_SIZE_CHANGED", function()
  RH.Spaeter(0.2, NeueLage)
end)

RH.Bei("PLAYER_REGEN_DISABLED", function()
  RH.grobImKampf = true
  if fenster and fenster:IsShown() then
    fenster:Hide()
    zurueckNachKampf = true
  end
  if lasche then
    lasche:Hide()
  end
end)

RH.Bei("PLAYER_REGEN_ENABLED", function()
  RH.grobImKampf = false
  if zurueckNachKampf then
    -- kurz warten, falls der Client die Kampfsperre noch einen Augenblick haelt; GrobZeige prueft selbst noch einmal
    RH.Spaeter(0.2, RH.GrobZeige)
  else
    RH.Spaeter(0.2, ZeichneLasche)
  end
end)

RH.Bei("PLAYER_MONEY", function()
  if fenster and fenster:IsShown() and neuBei.PLAYER_MONEY[Bereich()] then
    PlaneZeichnen()
  end
end)

RH.Bei("GET_ITEM_INFO_RECEIVED", function()
  if nameWartet and not zeichnenGeplant and namenVersuche < NAMEN_VERSUCHE then
    namenVersuche = namenVersuche + 1
    PlaneZeichnen()
  end
end)

SLASH_ROBSHANDELGROB1 = "/grob"
SlashCmdList["ROBSHANDELGROB"] = function(text)
  local befehl = ""
  if type(text) == "string" then
    befehl = string.lower(string.match(text, "^%s*(%S*)") or "")
  end
  if befehl == "ah" then
    RH.Sicher("GROB ah", SchalteAmAH)
    return
  end
  if befehl == "post" then
    local an = not (RH.Einstellung and RH.Einstellung("postOeffnen"))
    if RH.SetzeEinstellung then
      RH.SetzeEinstellung("postOeffnen", an)
    end
    if an then
      print(L["post_an"])
    else
      print(L["post_aus"])
    end
    return
  end
  RH.Sicher("GROB", RH.GrobUmschalten)
end
