-- RobsHandel, GROB-Bereich "Aktivitäten" (S2d, doku\Gestaltung-Regeln.md Abschnitt 8: Aktivitäten › Runden, Farm-Radar). Die
-- Wahrheit ist die Seite /aktivitaeten (handel\fenster\aktivitaetenseiten.py); Flaeche 760 x 500 (RH.Grob.Flaeche).
--
-- Reiter "Runden" (wie die Seite: Filter, Kacheln, Runden, Je Tätigkeit):
--  - oben der Filter Tätigkeit (alle, Angeln, Bergbau, Dungeon) und eine Kachelreihe: Runden, Aktive Zeit, Ertrag (geschätzt),
--    geschätzt je Stunde, gerechnet aus den Runden im Paket (runden), die der Filter zeigt
--  - darunter die Runden als Tabelle (Datum, Tätigkeit, Zone, Dauer, Ertrag, Gold je Stunde), wie der Companion sie gerechnet hat;
--    Beute und Muenzen einzeln im Tooltip der Zeile, Blaettern unten rechts in der Karte. Kurzrunden (S22, RH.RundeKurz in
--    Journal.lua) fehlen standardmaessig in der Tabelle, zaehlen aber in den Kacheln; rechts in der Titelzeile "3 Kurzrunden
--    ausgeblendet · alle anzeigen", ein Klick auf die Titelzeile schaltet um (RobsHandelDB.kurzrundenZeigen)
--  - unten "Je Tätigkeit" (Paket: rundenSchnitt, sieben Tage) und, nur im Spiel, die laufende (oder zuletzt eigene) Runde live aus
--    Journal.lua (RH.runde, RH.RundeLaeuft, RH.RundeDauer, RH.RundeWert, RH.RundeZone) mit ihrer meisten Beute (RH.runde.items).
--    Gold je Stunde der laufenden Runde wie in Leiste.lua: Beute plus Muenzen durch Dauer, erst ab fuenf Minuten.
--  Ohne Paket bleiben Kacheln, Liste und Schnitt ruhig leer; die laufende Runde zeigt das Addon immer selbst.
--  Mit den Feldern vom 03.12.2026 (doku\Spielfenster-Exportfelder-2026-12-03.md, alle freiwillig): Spalte und Kachel "realisiert"
--  (runden[].re), Filter Charakter (runden[].c, erst ab zwei Charakteren) und die Karte "Je Zone" (rundenZonen). Fehlen sie, bleibt
--  es wie vorher. Was die Seite mehr hat (Je Tag, Bild): nicht im Paket.
-- Reiter "Farm-Radar" (Paket: farmRadar, deineStunde; gerechnet wie die Seite /aktivitaeten?r=radar):
--  - oben die Kacheln "Deine Stunde ist wert" und je Taetigkeit
--  - darunter je Taetigkeit und Ort: Runden, je Stunde heute und damals, absetzbar, Eigenbedarf, Urteil; Muenzen, gedeckelte Items
--    und die Rechnung des Companions im Tooltip der Zeile. Ohne die Abschnitte im Paket ein ruhiger Satz.
--
-- Neu gezeichnet wird auf die Ereignisse, auf die Journal.lua die Runde fortschreibt (gedrosselt ueber Grob.lua), und, solange eine
-- Runde laeuft und der Reiter sichtbar ist, alle 30 s ueber RH.Spaeter (fuer die Dauer). Kein OnUpdate, im Kampf nichts.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local BREITE, HOEHE = 760, 500     -- Seitenflaeche ausserhalb des AH (RH.Grob.Flaeche); der Bereich meldet kein schmal
local ABSTAND = GB.KARTE_ABSTAND
local FILTER_HOCH = 16
local KACHEL_HOCH = 42             -- GB.BaueKachelReihe
local ZEILE_HOCH = 18
local TAB_KOPF, TAB_FUSS = 14, 18  -- wie GB.BaueTabelle
local UNTEN_HOCH = 156             -- untere Reihe: Je Tätigkeit, Je Zone, laufende Runde mit ihrer meisten Beute
local SCHNITT_BREITE, ZONE_BREITE = 220, 300   -- die laufende Runde bekommt den Rest der Breite
local LAUF_TEXT_HOCH = 40          -- drei Zeilen der laufenden Runde; alles steht im Tooltip der Karte
local BEUTE_ZEILEN = 3
local CHAR_KNOEPFE = 4             -- Filter Charakter: alle und die drei mit den meisten Runden
local CHAR_MAX = 110               -- breiteste Wahl (lange Namen kuerzt der Client)
local TAKT = 30                    -- Sekunden zwischen zwei Neuzeichnungen, solange eine Runde laeuft
local MIN_DAUER = 300              -- wie Leiste.lua und die Seite: gewertet und Gold je Stunde erst ab fuenf Minuten
local ARTEN = { "angeln", "bergbau", "dungeon" }
local ART = { angeln = true, bergbau = true, dungeon = true }
local RADAR_FARBE = { am_meisten = GB.GRUEN, weniger = GB.GELB, kein_vergleich = GB.WEISS, zu_wenig = GB.GRAU }
-- Keine UNIT_SPELLCAST_*: die kommen in Gruppe und Raid fuer alle Einheiten; der 30-s-Takt haelt die Dauer aktuell.
local EREIGNISSE = { "CHAT_MSG_LOOT", "CHAT_MSG_MONEY", "ZONE_CHANGED_NEW_AREA", "PLAYER_ENTERING_WORLD" }

-- ---------------------------------------------------------------------------
-- Eigene Texte (Deutsch und Englisch, gleiche Schluessel; spaeter nach GrobSprache.lua)
-- ---------------------------------------------------------------------------

local DE = {
  laufend = "Laufende Runde",
  zuletzt = "Letzte eigene Runde",
  keine_laufende = "Gerade läuft keine Runde. Sie beginnt von selbst beim Angeln, beim Bergbau oder im Dungeon.",
  draussen = "draußen",
  auch_zone = "auch %s %d %%",
  seit = "seit %s",
  wuerfe = "%d Auswürfe",
  vorkommen = "%d Vorkommen",
  stueck = "%d Stück Beute",
  muenzen = "%s Münzen",
  schaetzwert = "Schätzwert der Beute %s",
  ohne_preis = "%d Stück ohne Preis",
  je_stunde_live = "je Stunde ~%s",
  live_hinweis = "Geschätzt zum Markt, ohne Abzug von Pausen.",
  seit_laden = "Seit dem Einloggen: %s",
  noch_nichts = "noch nichts",
  beute = "Meiste Beute",
  beute_leer = "Noch keine Beute.",
  liste = "Runden",
  liste_leer = "Noch keine abgeschlossene Runde.",
  liste_nur_kurz = "Nur Kurzrunden, ausgeblendet. Klick auf die Titelzeile zeigt sie.",
  kurz_weg = "%d Kurzrunden ausgeblendet · alle anzeigen",
  kurz_alle = "alle angezeigt · %d Kurzrunden ausblenden",
  kurz_tipp = "Kurzrunde: unter 60 Sekunden, Ertrag höchstens 2 g und nichts ab „selten“. Sie zählt weiter in allen Summen. Klick auf die Titelzeile schaltet um.",
  filter_taetigkeit = "Tätigkeit",
  f_alle = "alle",
  k_runden = "Runden",
  k_runden_klein = "%s bis %s",
  k_zeit = "Aktive Zeit",
  k_zeit_klein = "abgeschlossene Runden",
  k_ertrag = "Ertrag (geschätzt)",
  k_ertrag_klein = "kein ausgezahltes Gold",
  k_ertrag_tipp = "Beute zum heutigen Preis, als wäre nichts verkauft, plus Münzen: Potenzial, kein ausgezahltes Gold. Was davon realisiert ist, steht unter Realisiert.",
  k_je_stunde = "Geschätzt je Stunde",
  k_je_stunde_klein = "aus %d gewerteten Runden",
  k_je_stunde_tipp = "Ertrag der gewerteten Runden (ab 5 Minuten) durch ihre aktive Zeit.",
  sp_datum = "Datum",
  sp_taetigkeit = "Tätigkeit",
  sp_zone = "Zone",
  sp_dauer = "Dauer",
  sp_dauer_tipp = "Aktive Zeit ohne Offline und AFK.",
  sp_ertrag = "Ertrag",
  sp_ertrag_tipp = "Geschätzt: Beute zum heutigen Preis, als wäre nichts verkauft, plus Münzen.",
  sp_je_stunde = "Gold je Stunde",
  sp_je_stunde_tipp = "Ertrag durch die aktive Zeit, erst ab 5 Minuten.",
  sp_runden = "Runden",
  sp_schnitt = "je Stunde",
  sp_schnitt_tipp = "Geschätzt: Münzgold plus Schätzwert der Beute je aktiver Stunde.",
  sp_item = "Item",
  sp_menge = "Menge",
  sp_wert = "Schätzwert",
  sp_realisiert = "realisiert",
  sp_realisiert_tipp = "Münzgold plus die Händler- und AH-Erlöse (netto), die den Funden dieser Runde zugeordnet sind.",
  k_realisiert = "Realisiert",
  k_realisiert_klein = "Münzen, Händler, AH",
  k_realisiert_tipp = "Münzen, Händler und AH netto der gezeigten Runden; wächst, solange Beute noch verkauft wird.",
  filter_charakter = "Charakter",
  zonen = "Je Zone",
  zonen_mehr = "%d von %d",
  zonen_leer = "Noch keine Zone.",
  sp_z_zone = "Zone",
  zone_beste = "Beste Zone bisher für %s",
  tipp_zone = "%d Runden, davon %d gewertet, %s Std.",
  tipp_zone_gold = "Münzgold %s, Beute geschätzt %s",
  sieben_tage = "7 Tage",
  tipp_beginn = "Beginn: %s",
  tipp_dauer = "Dauer: %s",
  tipp_ertrag = "Ertrag, geschätzt: %s (Beute %s, Münzen %s)",
  tipp_kurz = "Unter 5 Minuten: kein Gold je Stunde.",
  schnitt = "Je Tätigkeit",
  schnitt_leer = "Noch kein Schnitt.",
  radar_titel = "Farm-Radar",
  radar_unter = "je Tätigkeit und Ort aus deinen Runden",
  radar_kommt = "Das Farm-Radar kommt: welcher Ort dir eine Stunde am meisten bringt.",
  radar_hinweis = "Bis dahin steht Gold je Stunde je Tätigkeit im Reiter Runden.",
  stunde_titel = "Deine Stunde ist wert",
  stunde_klein = "aus %d gewerteten Runden",
  stunde_offen = "offen",
  stunde_offen_klein = "erst %d von %d Runden",
  stunde_tipp = "Beute zum heutigen Preis nach Provision (gebundene Beute zum Händlerpreis) plus Münzen, aus %d gewerteten Runden in %s Std.; nicht die tatsächlichen Verkäufe.",
  art_je_stunde = "%s je Stunde",
  art_runden = "%d Runden",
  art_zu_wenig = "%d Runden, zu wenig",
  stand = "Stand %s",
  sp_r_taetigkeit = "Tätigkeit",
  sp_r_ort = "Ort",
  sp_r_runden = "Runden",
  sp_r_runden_tipp = "Gewertete Runden (ab 5 Minuten) an diesem Ort.",
  sp_r_heute = "je Stunde heute",
  sp_r_heute_tipp = "Beute zum heutigen Preis nach Provision, je Item nur so viel, wie der Markt an einem Tag aufnimmt; dazu Eigenbedarf und Münzen.",
  sp_r_damals = "damals",
  sp_r_damals_tipp = "Dieselbe Beute zum Preis zur Zeit der Runden.",
  sp_r_absetzbar = "absetzbar",
  sp_r_absetzbar_tipp = "Davon Verkauf je Stunde: AH nach Provision bis zur Tagesmenge des Markts, der Rest zum Händlerpreis.",
  sp_r_eigen = "Eigenbedarf",
  sp_r_eigen_tipp = "Davon, was du selbst verbrauchst, zum Kaufpreis, den du sparst.",
  sp_r_urteil = "Urteil",
  u_am_meisten = "am meisten",
  u_weniger = "weniger",
  u_kein_vergleich = "kein Vergleich",
  u_zu_wenig = "zu wenig Runden",
  radar_leer = "Noch keine Runde aufgezeichnet; danach steht hier, was eine Stunde an jedem Ort bringt.",
  tipp_runden = "%d gewertete Runden von %d, %s Std.",
  tipp_heute = "Heute je Stunde %s: %s zum Verkauf, %s Eigenbedarf, %s Münzen",
  tipp_damals = "Zur Zeit der Runden %s je Stunde",
  tipp_gedeckelt = "Der Markt nimmt weniger, als du farmst (Rest zum Händlerpreis): %s",
  tipp_weniger = "%s weniger je Stunde als %s",
  tipp_zu_wenig = "Ab %d gewerteten Runden gibt es ein Urteil.",
  radar_hinweis_unten = "Heute: Beute zum heutigen Preis nach Provision, je Item nur so viel, wie der Markt am Tag aufnimmt.",
}

local EN = {
  laufend = "Current run",
  zuletzt = "Your last run",
  keine_laufende = "No run in progress. A run starts by itself when you fish, mine or enter a dungeon.",
  draussen = "outside",
  auch_zone = "also %s %d%%",
  seit = "since %s",
  wuerfe = "%d casts",
  vorkommen = "%d nodes",
  stueck = "%d items looted",
  muenzen = "%s coins",
  schaetzwert = "Estimated loot value %s",
  ohne_preis = "%d items without price",
  je_stunde_live = "~%s per hour",
  live_hinweis = "Estimated at market price, breaks not deducted.",
  seit_laden = "Since login: %s",
  noch_nichts = "nothing yet",
  beute = "Top loot",
  beute_leer = "No loot yet.",
  liste = "Runs",
  liste_leer = "No finished run yet.",
  liste_nur_kurz = "Only short runs, hidden. Click the title row to show them.",
  kurz_weg = "%d short runs hidden · show all",
  kurz_alle = "all shown · hide %d short runs",
  kurz_tipp = "Short run: under 60 seconds, yield at most 2 g and nothing rare or better. It still counts in all totals. Click the title row to switch.",
  filter_taetigkeit = "Activity",
  f_alle = "all",
  k_runden = "Runs",
  k_runden_klein = "%s to %s",
  k_zeit = "Active time",
  k_zeit_klein = "finished runs",
  k_ertrag = "Yield (estimated)",
  k_ertrag_klein = "not gold paid out",
  k_ertrag_tipp = "Loot at today's price as if nothing was sold, plus coins: potential, not gold paid out. What has been realised is under Realised.",
  k_je_stunde = "Estimated per hour",
  k_je_stunde_klein = "from %d rated runs",
  k_je_stunde_tipp = "Yield of the rated runs (5 minutes or more) divided by their active time.",
  sp_datum = "Date",
  sp_taetigkeit = "Activity",
  sp_zone = "Zone",
  sp_dauer = "Duration",
  sp_dauer_tipp = "Active time without offline and AFK.",
  sp_ertrag = "Yield",
  sp_ertrag_tipp = "Estimated: loot at today's price as if nothing was sold, plus coins.",
  sp_je_stunde = "Gold per hour",
  sp_je_stunde_tipp = "Yield divided by active time, from 5 minutes.",
  sp_runden = "Runs",
  sp_schnitt = "per hour",
  sp_schnitt_tipp = "Estimated: coins plus loot value per active hour.",
  sp_item = "Item",
  sp_menge = "Qty",
  sp_wert = "Value",
  sp_realisiert = "realised",
  sp_realisiert_tipp = "Coins plus the vendor and AH proceeds (net) assigned to the loot of this run.",
  k_realisiert = "Realised",
  k_realisiert_klein = "coins, vendor, AH",
  k_realisiert_tipp = "Coins, vendor and AH net of the runs shown; grows while loot is still being sold.",
  filter_charakter = "Character",
  zonen = "Per zone",
  zonen_mehr = "%d of %d",
  zonen_leer = "No zone yet.",
  sp_z_zone = "Zone",
  zone_beste = "Best zone so far for %s",
  tipp_zone = "%d runs, %d rated, %s h",
  tipp_zone_gold = "Coins %s, loot estimated %s",
  sieben_tage = "7 days",
  tipp_beginn = "Start: %s",
  tipp_dauer = "Duration: %s",
  tipp_ertrag = "Yield, estimated: %s (loot %s, coins %s)",
  tipp_kurz = "Under 5 minutes: no gold per hour.",
  schnitt = "Per activity",
  schnitt_leer = "No average yet.",
  radar_titel = "Farm radar",
  radar_unter = "per activity and zone from your runs",
  radar_kommt = "The farm radar is coming: which place earns you the most per hour.",
  radar_hinweis = "Until then, gold per hour per activity is on the Runs tab.",
  stunde_titel = "Your hour is worth",
  stunde_klein = "from %d rated runs",
  stunde_offen = "open",
  stunde_offen_klein = "only %d of %d runs",
  stunde_tipp = "Loot at today's price after the AH cut (bound loot at vendor price) plus coins, from %d rated runs in %s h; not the actual sales.",
  art_je_stunde = "%s per hour",
  art_runden = "%d runs",
  art_zu_wenig = "%d runs, too few",
  stand = "as of %s",
  sp_r_taetigkeit = "Activity",
  sp_r_ort = "Zone",
  sp_r_runden = "Runs",
  sp_r_runden_tipp = "Rated runs (5 minutes or more) in this place.",
  sp_r_heute = "per hour today",
  sp_r_heute_tipp = "Loot at today's price after the AH cut, per item only as much as the market takes in a day; plus own use and coins.",
  sp_r_damals = "back then",
  sp_r_damals_tipp = "The same loot at the price at the time of the runs.",
  sp_r_absetzbar = "sellable",
  sp_r_absetzbar_tipp = "Of which sales per hour: AH after the cut up to the market's daily amount, the rest at vendor price.",
  sp_r_eigen = "own use",
  sp_r_eigen_tipp = "Of which what you use yourself, at the buying price you save.",
  sp_r_urteil = "Verdict",
  u_am_meisten = "most",
  u_weniger = "less",
  u_kein_vergleich = "no comparison",
  u_zu_wenig = "too few runs",
  radar_leer = "No run recorded yet; afterwards this shows what an hour earns in each place.",
  tipp_runden = "%d rated runs of %d, %s h",
  tipp_heute = "Today per hour %s: %s to sell, %s own use, %s coins",
  tipp_damals = "At the time of the runs %s per hour",
  tipp_gedeckelt = "The market takes less than you farm (rest at vendor price): %s",
  tipp_weniger = "%s less per hour than %s",
  tipp_zu_wenig = "A verdict needs %d rated runs.",
  radar_hinweis_unten = "Today: loot at today's price after the AH cut, per item only as much as the market takes in a day.",
}

local function Deutsch()
  if type(RH.sprache) == "string" then
    return RH.sprache ~= "en"
  end
  if GetLocale then
    local ok, ort = pcall(GetLocale)
    return ok and ort == "deDE"
  end
  return true
end

local TEXTE = DE
if not Deutsch() then
  TEXTE = EN
end

local function T(schluessel)
  return TEXTE[schluessel] or DE[schluessel] or tostring(schluessel)
end

local function TF(schluessel, ...)
  local muster = T(schluessel)
  local ok, text = pcall(string.format, muster, ...)
  if ok then
    return text
  end
  return muster
end

local function ArtName(art)
  art = tostring(art or "")
  if ART[art] then
    return L["art_" .. art]
  end
  return art
end

-- Taetigkeit als Zelle: Symbol des Symbolsatzes (taetigkeit_angeln ...) und das Wort.
local function ArtZelle(art)
  local zelle = { text = ArtName(art) }
  if ART[tostring(art or "")] then
    zelle.symbol = "taetigkeit_" .. art
  end
  return zelle
end

local function Flaeche()
  if RH.Grob and type(RH.Grob.Flaeche) == "function" then
    local ok, w, h = pcall(RH.Grob.Flaeche)
    if ok and tonumber(w) and tonumber(h) and tonumber(w) >= BREITE then
      return tonumber(w), tonumber(h)
    end
  end
  return BREITE, HOEHE
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal, beim ersten Anklicken des Bereichs)
-- ---------------------------------------------------------------------------

local filterArt = "alle"           -- gewaehlte Taetigkeit im Reiter Runden
local filterChar = nil             -- gewaehlter Charakter (nil = alle)
local taktGeplant = false

local function FilterKlick(_, wahl)
  filterArt = wahl
  if RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

local function CharKlick(knopf)
  filterChar = knopf.charakter
  if RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

-- Klick auf die Titelzeile der Runden: Kurzrunden ausblenden oder alle anzeigen (S22); die Wahl steht in den SavedVariables.
local function KurzKlick(karte)
  if not karte.kurzWeg or type(RH.SetzeKurzrundenZeigen) ~= "function" then
    return
  end
  RH.SetzeKurzrundenZeigen(not RH.KurzrundenZeigen())
  if RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

local function BaueKarte(r, titel, breite, hoehe, x, y, klick)
  local k = GB.BaueKarte(r, titel, "", { breite = breite, hoehe = hoehe, klick = klick })
  k:SetPoint("TOPLEFT", r, "TOPLEFT", x, y)
  table.insert(r.karten, k)
  return k
end

local function TabellenZeilen(hoehe, mitFuss)
  local rest = hoehe - GB.KartenHoehe(0) - TAB_KOPF
  if mitFuss then
    rest = rest - TAB_FUSS
  end
  return math.max(1, math.floor(rest / ZEILE_HOCH))
end

local function BaueRunden(p, breite, hoehe)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.karten = {}

  -- Filter Taetigkeit und Kachelreihe
  local wahl = { { schluessel = "alle", text = T("f_alle") } }
  for i = 1, #ARTEN do
    table.insert(wahl, { schluessel = ARTEN[i], text = ArtName(ARTEN[i]), symbol = "taetigkeit_" .. ARTEN[i] })
  end
  r.filter = GB.BaueFilterLeiste(r, { { schluessel = "art", titel = T("filter_taetigkeit"), wahl = wahl } }, FilterKlick, { breite = breite })
  r.filter:SetPoint("TOPLEFT", r, "TOPLEFT", 0, 0)
  -- Filter Charakter: Wort und Knoepfe wie GB.BaueFilterLeiste, beschriftet beim Zeichnen (Namen aus dem Paket)
  r.charTitel = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(r.charTitel, GB.GRAU)
  r.charTitel:SetText(T("filter_charakter"))
  r.charTitel:Hide()
  r.charKnoepfe = {}
  for i = 1, CHAR_KNOEPFE do
    local k = GB.BaueKnopf(r, 40, FILTER_HOCH, CharKlick)
    k.text:ClearAllPoints()
    k.text:SetPoint("LEFT", k, "LEFT", 6, 0)
    k.text:SetPoint("RIGHT", k, "RIGHT", -6, 0)
    k.text:SetJustifyH("CENTER")
    k:Hide()
    r.charKnoepfe[i] = k
  end
  local ky = -(FILTER_HOCH + ABSTAND)
  r.kacheln = GB.BaueKachelReihe(r, 4, breite, { bezug = r, x = 0, y = ky })

  -- Runden (Paket) ueber die ganze Breite
  local oben = FILTER_HOCH + ABSTAND + KACHEL_HOCH + ABSTAND
  local hListe = hoehe - oben - ABSTAND - UNTEN_HOCH
  r.listeKarte = BaueKarte(r, T("liste"), breite, hListe, 0, -oben, KurzKlick)
  local x, y, w = GB.KartenInnen(r.listeKarte)
  r.liste = GB.BaueTabelle(r.listeKarte, {
    { titel = T("sp_datum"), art = "text", breite = 80 },
    { titel = T("sp_taetigkeit"), art = "text", breite = 84 },
    { titel = T("sp_zone"), art = "text" },
    { titel = T("sp_dauer"), art = "zahl", breite = 64, tipp = T("sp_dauer_tipp") },
    { titel = T("sp_ertrag"), art = "geld", breite = 84, tipp = T("sp_ertrag_tipp") },
    { titel = T("sp_realisiert"), art = "geld", breite = 84, tipp = T("sp_realisiert_tipp"), weg = 3 },
    { titel = T("sp_je_stunde"), art = "geld", breite = 96, tipp = T("sp_je_stunde_tipp") },
  }, { breite = w, zeilen = TabellenZeilen(hListe, true), hoehe = ZEILE_HOCH, fussUnten = true })
  r.liste:SetPoint("TOPLEFT", r.listeKarte, "TOPLEFT", x, y)

  -- unten: Je Taetigkeit (Paket), Je Zone (Paket) und die laufende Runde mit ihrer meisten Beute (nur im Spiel)
  local uy = -(hoehe - UNTEN_HOCH)
  r.schnittKarte = BaueKarte(r, T("schnitt"), SCHNITT_BREITE, UNTEN_HOCH, 0, uy)
  x, y, w = GB.KartenInnen(r.schnittKarte)
  r.schnitt = GB.BaueTabelle(r.schnittKarte, {
    { titel = T("sp_taetigkeit"), art = "text" },
    { titel = T("sp_runden"), art = "zahl", breite = 44 },
    { titel = T("sp_schnitt"), art = "geld", breite = 84, tipp = T("sp_schnitt_tipp") },
  }, { breite = w, zeilen = TabellenZeilen(UNTEN_HOCH, true), hoehe = ZEILE_HOCH, blaettern = false })
  r.schnitt:SetPoint("TOPLEFT", r.schnittKarte, "TOPLEFT", x, y)

  local zx = SCHNITT_BREITE + ABSTAND
  r.zonenKarte = BaueKarte(r, T("zonen"), ZONE_BREITE, UNTEN_HOCH, zx, uy)
  x, y, w = GB.KartenInnen(r.zonenKarte)
  r.zonen = GB.BaueTabelle(r.zonenKarte, {
    { titel = T("sp_z_zone"), art = "text" },
    { titel = T("sp_runden"), art = "zahl", breite = 44 },
    { titel = T("sp_schnitt"), art = "geld", breite = 84, tipp = T("sp_schnitt_tipp") },
  }, { breite = w, zeilen = TabellenZeilen(UNTEN_HOCH, true), hoehe = ZEILE_HOCH, fussUnten = true })
  r.zonen:SetPoint("TOPLEFT", r.zonenKarte, "TOPLEFT", x, y)

  local lx = zx + ZONE_BREITE + ABSTAND
  r.laufKarte = BaueKarte(r, T("laufend"), breite - lx, UNTEN_HOCH, lx, uy)
  x, y, w = GB.KartenInnen(r.laufKarte)
  r.lauf = GB.BaueText(r.laufKarte, "GameFontHighlightSmall")
  r.lauf:SetPoint("TOPLEFT", r.laufKarte, "TOPLEFT", x, y)
  r.lauf:SetWidth(w)
  r.lauf:SetHeight(LAUF_TEXT_HOCH)   -- zu viel Text kuerzt der Client; alles steht im Tooltip der Karte
  r.beute = GB.BaueTabelle(r.laufKarte, {
    { titel = T("sp_item"), art = "item" },
    { titel = T("sp_menge"), art = "zahl", breite = 36 },
    { titel = T("sp_wert"), art = "geld", breite = 68 },
  }, { breite = w, zeilen = BEUTE_ZEILEN, hoehe = ZEILE_HOCH, blaettern = false })
  r.beute:SetPoint("TOPLEFT", r.laufKarte, "TOPLEFT", x, y - LAUF_TEXT_HOCH - 4)
  return r
end

local function BaueRadar(p, breite, hoehe)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.karten = {}
  r.kacheln = GB.BaueKachelReihe(r, 1 + #ARTEN, breite, { bezug = r, x = 0, y = 0 })
  local oben = KACHEL_HOCH + ABSTAND
  r.karte = BaueKarte(r, T("radar_titel"), breite, hoehe - oben, 0, -oben)
  local x, y, w = GB.KartenInnen(r.karte)
  r.tabelle = GB.BaueTabelle(r.karte, {
    { titel = T("sp_r_taetigkeit"), art = "text", breite = 72 },
    { titel = T("sp_r_ort"), art = "text" },
    { titel = T("sp_r_runden"), art = "zahl", breite = 48, tipp = T("sp_r_runden_tipp") },
    { titel = T("sp_r_heute"), art = "geld", breite = 100, tipp = T("sp_r_heute_tipp") },
    { titel = T("sp_r_damals"), art = "geld", breite = 84, tipp = T("sp_r_damals_tipp") },
    { titel = T("sp_r_absetzbar"), art = "geld", breite = 84, tipp = T("sp_r_absetzbar_tipp") },
    { titel = T("sp_r_eigen"), art = "geld", breite = 84, tipp = T("sp_r_eigen_tipp") },
    { titel = T("sp_r_urteil"), art = "text", breite = 100 },
  }, { breite = w, zeilen = TabellenZeilen(hoehe - oben, true), hoehe = ZEILE_HOCH, fussUnten = true })
  r.tabelle:SetPoint("TOPLEFT", r.karte, "TOPLEFT", x, y)
  return r
end

local function BaueAktivitaeten(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  local breite, hoehe = Flaeche()
  p.breite, p.hoehe = breite, hoehe
  p.runden = BaueRunden(p, breite, hoehe)
  p.radar = BaueRadar(p, breite, hoehe)
  return p
end

-- ---------------------------------------------------------------------------
-- Zeichnen: laufende Runde (Journal.lua, nur lesen)
-- ---------------------------------------------------------------------------

-- Die laufende oder zuletzt eigene Runde aus Journal.lua als Zahlen, oder nil. Nur lesen.
local function Lauf()
  local r = RH.runde
  if type(r) ~= "table" or type(RH.RundeLaeuft) ~= "function" or type(RH.RundeDauer) ~= "function" then
    return nil
  end
  local ok, laeuft = pcall(RH.RundeLaeuft, r)
  local ok2, dauer = pcall(RH.RundeDauer, r)
  if not ok or not ok2 then
    return nil
  end
  local wert, ohne = 0, 0
  if type(RH.RundeWert) == "function" then
    local ok3, w, o = pcall(RH.RundeWert, r)
    if ok3 then
      wert, ohne = tonumber(w) or 0, tonumber(o) or 0
    end
  end
  dauer = tonumber(dauer) or 0
  local summe = wert + (tonumber(r.kupfer) or 0)
  local jeStunde = nil
  if dauer >= MIN_DAUER then
    jeStunde = math.floor(summe * 3600 / dauer)
  end
  return { r = r, laeuft = laeuft and true or false, dauer = dauer, wert = wert, ohne = ohne, summe = summe, jeStunde = jeStunde }
end

local function ZaehlerText()
  local zz = RH.zaehler
  local teile = {}
  if type(zz) == "table" then
    if (tonumber(zz.wurf) or 0) > 0 then
      table.insert(teile, TF("wuerfe", zz.wurf))
    end
    if (tonumber(zz.abbau) or 0) > 0 then
      table.insert(teile, TF("vorkommen", tonumber(zz.vorkommen) or zz.abbau))   -- Vorkommen, nicht Schlaege (Journal.lua)
    end
    if (tonumber(zz.stueck) or 0) > 0 then
      table.insert(teile, TF("stueck", zz.stueck))
    end
    if (tonumber(zz.kupfer) or 0) > 0 then
      table.insert(teile, TF("muenzen", GB.Geld(zz.kupfer)))
    end
  end
  if #teile == 0 then
    table.insert(teile, T("noch_nichts"))
  end
  return GB.Farbig(GB.GRAU, TF("seit_laden", table.concat(teile, ", ")))
end

-- Text der Karte (kurz, passt in die Karte) und Tooltip (alles, auch was seit dem Einloggen erfasst wurde).
local function LaufText(lauf)
  if not lauf then
    local text = GB.Farbig(GB.GRAU, T("keine_laufende"))
    return text, text .. "\n" .. ZaehlerText()
  end
  local r = lauf.r
  local kopf = ArtName(r.art)
  -- Ort der Taetigkeit (nicht der Startort): dieselbe Regel wie das Tool, aus Journal.lua; zweite Zone mit Anteil dahinter.
  local ort, zweite, anteil = nil, nil, nil
  if r.art == "dungeon" then
    ort = GB.Klar(r.name)
  elseif type(RH.RundeZone) == "function" then
    local ok, a, b, c = pcall(RH.RundeZone, r)
    if ok then
      ort, zweite, anteil = GB.Klar(a), GB.Klar(b), tonumber(c)
    end
  end
  if type(ort) == "string" and ort ~= "" then
    kopf = kopf .. ", " .. ort
    if type(zweite) == "string" and zweite ~= "" and anteil then
      kopf = kopf .. " (" .. TF("auch_zone", zweite, anteil) .. ")"
    end
  end
  if lauf.laeuft and r.draussen then
    kopf = kopf .. " (" .. T("draussen") .. ")"
  end
  local z = { GB.Farbig(GB.GOLD, kopf), TF("seit", GB.Wann(r.beginn)) .. ", " .. GB.Dauer(lauf.dauer) }
  local was = {}
  if (tonumber(r.wurf) or 0) > 0 then
    table.insert(was, TF("wuerfe", r.wurf))
  end
  if (tonumber(r.abbau) or 0) > 0 then
    table.insert(was, TF("vorkommen", tonumber(r.vorkommen) or r.abbau))
  end
  table.insert(was, TF("stueck", tonumber(r.stueck) or 0))
  if (tonumber(r.kupfer) or 0) > 0 then
    table.insert(was, TF("muenzen", GB.Geld(r.kupfer)))
  end
  table.insert(z, table.concat(was, ", "))
  local tipp = {}
  if lauf.wert > 0 or lauf.ohne > 0 or lauf.summe > 0 then
    local t = TF("schaetzwert", GB.Geld(lauf.wert))
    if lauf.ohne > 0 then
      t = t .. " (" .. TF("ohne_preis", lauf.ohne) .. ")"
    end
    table.insert(z, t)
    if lauf.jeStunde and lauf.summe > 0 then
      table.insert(z, TF("je_stunde_live", GB.Geld(lauf.jeStunde)))
    end
    table.insert(tipp, GB.Farbig(GB.GRAU, T("live_hinweis")))
  end
  table.insert(tipp, ZaehlerText())
  local text = table.concat(z, "\n")
  return text, text .. "\n" .. table.concat(tipp, "\n")
end

-- Die meiste Beute der Runde: nach Schaetzwert (Marktpreis aus dem Paket, wenn es einen gibt), sonst nach Stueck.
local function ZeichneBeute(r, lauf)
  local liste = {}
  local items = lauf and type(lauf.r.items) == "table" and lauf.r.items or {}
  local preise = GB.Daten("tooltip")
  if type(preise) ~= "table" then
    preise = {}
  end
  for id, n in pairs(items) do
    id, n = tonumber(id), tonumber(n) or 0
    if id and n > 0 then
      local p = preise[id]
      local je = type(p) == "table" and tonumber(p.n) or 0
      table.insert(liste, { item = id, menge = n, kupfer = je * n })
    end
  end
  table.sort(liste, function(a, b)
    if a.kupfer ~= b.kupfer then
      return a.kupfer > b.kupfer
    end
    if a.menge ~= b.menge then
      return a.menge > b.menge
    end
    return a.item < b.item
  end)
  local zeilen = {}
  for i = 1, math.min(#liste, BEUTE_ZEILEN) do
    local x = liste[i]
    local wert = nil
    if x.kupfer > 0 then
      wert = x.kupfer
    end
    table.insert(zeilen, { zellen = { { item = x.item }, x.menge, wert } })
  end
  return GB.FuelleTabelle(r.beute, zeilen, { leer = T("beute_leer") })
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Runden aus dem Paket
-- ---------------------------------------------------------------------------

local function PaketRunden()
  local liste = GB.Daten("runden")
  local aus = {}
  if type(liste) == "table" then
    for i = 1, #liste do
      if type(liste[i]) == "table" and (filterArt == "alle" or liste[i].art == filterArt) and (not filterChar or liste[i].c == filterChar) then
        table.insert(aus, liste[i])
      end
    end
  end
  return aus
end

local function Zeitpunkt(t)
  t = tonumber(t)
  if not t then
    return nil
  end
  return date("%d.%m. %H:%M", t)
end

-- Ist die Runde als Kurzrunde ausgeblendet (S22)? Regel und Wahl aus Journal.lua; ohne sie wird nichts ausgeblendet.
local function Ausgeblendet(x)
  if type(RH.RundeKurz) ~= "function" or type(RH.KurzrundenZeigen) ~= "function" or RH.KurzrundenZeigen() then
    return false
  end
  return RH.RundeKurz(x)
end

-- Die Titelzeile der Runden: rechts "23 Kurzrunden ausgeblendet · alle anzeigen" (oder der Weg zurueck), Klick schaltet um.
local function KurzVerweis(karte, weg, kurz)
  karte.kurzWeg = kurz > 0
  local verweis, tipp = "", T("sp_ertrag_tipp")
  if weg > 0 then
    verweis = TF("kurz_weg", weg)
  elseif kurz > 0 then
    verweis = TF("kurz_alle", kurz)
  end
  if kurz > 0 then
    tipp = tipp .. "\n" .. T("kurz_tipp")
  end
  GB.FuelleKarte(karte, { verweis = verweis, tipp = tipp })
end

-- Tabelle der Runden und die Summen fuer die Kacheln. Kurzrunden fehlen nur in der Tabelle; die Summen rechnen mit allen.
local function ZeichneListe(r)
  local liste = PaketRunden()
  local zeilen = {}
  local weg, kurz = 0, 0
  local s = { n = 0, dauer = 0, ertrag = 0, gewertet = 0, gDauer = 0, gErtrag = 0, von = nil, bis = nil, re = nil }
  for i = 1, #liste do
    local x = liste[i]
    local dauer = tonumber(x.dauer) or 0
    local wert, muenzen = tonumber(x.wert) or 0, tonumber(x.muenzen) or 0
    local ertrag = wert + muenzen
    local beginn = tonumber(x.beginn)
    s.n = s.n + 1
    s.dauer = s.dauer + dauer
    s.ertrag = s.ertrag + ertrag
    local re = tonumber(x.re)
    if re then
      s.re = (s.re or 0) + re
    end
    if dauer >= MIN_DAUER then
      s.gewertet = s.gewertet + 1
      s.gDauer = s.gDauer + dauer
      s.gErtrag = s.gErtrag + ertrag
    end
    if beginn then
      s.von = math.min(s.von or beginn, beginn)
      s.bis = math.max(s.bis or beginn, beginn)
    end
    local zone = nil
    if type(x.zone) == "string" and x.zone ~= "" then
      zone = x.zone
    end
    local was = ArtName(x.art)
    if zone then
      was = was .. ", " .. zone
    end
    if type(x.c) == "string" and x.c ~= "" then
      was = was .. " · " .. x.c
    end
    local tipp = { was, TF("tipp_beginn", Zeitpunkt(beginn) or "-"), TF("tipp_dauer", GB.Dauer(dauer)),
                   TF("tipp_ertrag", GB.Geld(ertrag), GB.Geld(wert), GB.Geld(muenzen)) }
    if not tonumber(x.jeStunde) then
      table.insert(tipp, GB.Farbig(GB.GRAU, T("tipp_kurz")))
    end
    if type(RH.RundeKurz) == "function" and RH.RundeKurz(x) then
      kurz = kurz + 1
    end
    if Ausgeblendet(x) then
      weg = weg + 1
    else
      table.insert(zeilen, { zellen = { Zeitpunkt(beginn), ArtZelle(x.art), zone, GB.Dauer(dauer), ertrag, re, tonumber(x.jeStunde) },
                             tipp = tipp })
    end
  end
  KurzVerweis(r.listeKarte, weg, kurz)
  local leer = T("liste_leer")
  if weg > 0 then
    leer = T("liste_nur_kurz")
  end
  GB.FuelleTabelle(r.liste, zeilen, { leer = leer })
  return s
end

local function Kacheln(r, s)
  if s.n == 0 then
    GB.FuelleKachelReihe(r.kacheln, {})
    return
  end
  local jeStunde = "–"
  if s.gDauer > 0 then
    jeStunde = GB.Geld(math.floor(s.gErtrag * 3600 / s.gDauer))
  end
  local zeitraum = ""
  if s.von and s.bis then
    zeitraum = TF("k_runden_klein", date("%d.%m.", s.von), date("%d.%m.", s.bis))
  end
  local liste = {
    { titel = T("k_runden"), wert = GB.Zahl(s.n), klein = zeitraum },
    { titel = T("k_zeit"), wert = GB.Dauer(s.dauer), klein = T("k_zeit_klein") },
    { titel = T("k_ertrag"), wert = GB.Geld(s.ertrag), klein = T("k_ertrag_klein"), tipp = T("k_ertrag_tipp") },
  }
  if s.re then
    table.insert(liste, { titel = T("k_realisiert"), wert = GB.Geld(s.re), klein = T("k_realisiert_klein"), tipp = T("k_realisiert_tipp") })
  end
  table.insert(liste, { titel = T("k_je_stunde"), wert = jeStunde, klein = TF("k_je_stunde_klein", s.gewertet), tipp = T("k_je_stunde_tipp") })
  GB.FuelleKachelReihe(r.kacheln, liste)
end

-- Je Taetigkeit (Paket: rundenSchnitt, sieben Tage), die drei bekannten zuerst.
local function SchnittZeilen()
  local s = GB.Daten("rundenSchnitt")
  local zeilen = {}
  if type(s) == "table" then
    local reihe = {}
    for i = 1, #ARTEN do
      table.insert(reihe, ARTEN[i])
    end
    local weitere = {}
    for art in pairs(s) do
      if type(art) == "string" and not ART[art] then
        table.insert(weitere, art)
      end
    end
    table.sort(weitere)
    for i = 1, #weitere do
      table.insert(reihe, weitere[i])
    end
    for i = 1, #reihe do
      local d = s[reihe[i]]
      if type(d) == "table" and tonumber(d.jeStunde) then
        table.insert(zeilen, { zellen = { ArtZelle(reihe[i]), tonumber(d.runden) or 0, tonumber(d.jeStunde) } })
      end
    end
  end
  return zeilen
end

local function Stunden(h)
  local s = string.format("%.1f", tonumber(h) or 0)
  if Deutsch() then
    s = string.gsub(s, "%.", ",")
  end
  return s
end

-- Je Zone (Paket: rundenZonen, wie die Seite ueber alle Runden; der Filter Taetigkeit wirkt, der Charakter nicht: die Zeilen tragen
-- keinen). Die beste Zone einer Taetigkeit gruen, Zeit, Muenzgold und Beute im Tooltip.
local function ZonenZeilen()
  local rz = GB.Daten("rundenZonen")
  local zeilen = {}
  if type(rz) ~= "table" or type(rz.z) ~= "table" then
    return zeilen, nil
  end
  for _, x in ipairs(rz.z) do
    if type(x) == "table" and (filterArt == "alle" or x.a == filterArt) then
      local zelle = ArtZelle(x.a)
      zelle.text = tostring(x.z or "")
      if zelle.text == "" then
        zelle.text = ArtName(x.a)
      end
      local tipp = { ArtName(x.a) .. ", " .. zelle.text, TF("tipp_zone", tonumber(x.n) or 0, tonumber(x.g) or 0, Stunden((tonumber(x.s) or 0) / 3600)),
                     TF("tipp_zone_gold", GB.Geld(tonumber(x.m) or 0), GB.Geld(tonumber(x.w) or 0)) }
      if tonumber(x.b) == 1 then
        zelle.farbe = GB.GRUEN
        table.insert(tipp, GB.Farbig(GB.GRUEN, TF("zone_beste", ArtName(x.a))))
      end
      if not tonumber(x.h) then
        table.insert(tipp, GB.Farbig(GB.GRAU, T("tipp_kurz")))
      end
      table.insert(zeilen, { zellen = { zelle, tonumber(x.n) or 0, tonumber(x.h) }, tipp = tipp })
    end
  end
  local verweis = ""
  if tonumber(rz.n) and tonumber(rz.n) > #rz.z then
    verweis = TF("zonen_mehr", #rz.z, tonumber(rz.n))
  end
  return zeilen, verweis
end

-- Filter Charakter: alle und die Charaktere mit den meisten Runden (runden[].c), erst ab zwei; rechts neben dem Filter Taetigkeit.
local function ZeichneCharFilter(r, x)
  local liste = GB.Daten("runden")
  local zahl, namen = {}, {}
  if type(liste) == "table" then
    for i = 1, #liste do
      local c = type(liste[i]) == "table" and liste[i].c
      if type(c) == "string" and c ~= "" then
        if not zahl[c] then
          table.insert(namen, c)
        end
        zahl[c] = (zahl[c] or 0) + 1
      end
    end
  end
  table.sort(namen, function(a, b)
    if zahl[a] ~= zahl[b] then
      return zahl[a] > zahl[b]
    end
    return a < b
  end)
  if filterChar and not zahl[filterChar] then
    filterChar = nil
  end
  local knoepfe = r.charKnoepfe
  if #namen < 2 then
    filterChar = nil
    r.charTitel:Hide()
    for i = 1, #knoepfe do
      knoepfe[i]:Hide()
    end
    r.charEnde = x
    return
  end
  -- der gewaehlte bleibt sichtbar, auch wenn er nicht unter den ersten ist
  local wahl = {}
  for i = 1, #namen do
    if #wahl < CHAR_KNOEPFE - 1 then
      table.insert(wahl, namen[i])
    end
  end
  if filterChar then
    local da = false
    for i = 1, #wahl do
      da = da or wahl[i] == filterChar
    end
    if not da then
      wahl[#wahl] = filterChar
    end
  end
  x = x + 12
  r.charTitel:ClearAllPoints()
  r.charTitel:SetPoint("LEFT", r.filter, "LEFT", x, 0)
  r.charTitel:Show()
  x = x + math.floor(GB.TextBreite(r.charTitel) + 4)
  for i = 1, #knoepfe do
    local k = knoepfe[i]
    if i == 1 or wahl[i - 1] then
      if i == 1 then
        k.charakter = nil
        k.text:SetText(T("f_alle"))
      else
        k.charakter = wahl[i - 1]
        k.text:SetText(wahl[i - 1])
      end
      local w = math.min(CHAR_MAX, math.max(24, math.floor(GB.TextBreite(k.text) + 12)))
      k:SetWidth(w)
      k:ClearAllPoints()
      k:SetPoint("LEFT", r.filter, "LEFT", x, 0)
      GB.WaehleKnopf(k, k.charakter == filterChar)
      k:Show()
      x = x + w + 2
    else
      k.charakter = nil
      k:Hide()
    end
  end
  r.charEnde = x
end

-- Solange eine Runde laeuft und der Reiter zu sehen ist, alle TAKT Sekunden neu zeichnen (Dauer). Hoechstens ein Takt zugleich.
local function PlaneTakt(r)
  if taktGeplant then
    return
  end
  taktGeplant = true
  RH.Spaeter(TAKT, function()
    taktGeplant = false
    if r:IsVisible() and not GB.Kampf() and RH.GrobZeichne then
      RH.GrobZeichne()
    end
  end)
end

local function ZeichneRunden(r)
  local fx = GB.FuelleFilterLeiste(r.filter, { art = filterArt })
  r.filter:Show()
  ZeichneCharFilter(r, fx)
  local s = ZeichneListe(r)
  Kacheln(r, s)
  GB.FuelleKarte(r.schnittKarte, { verweis = T("sieben_tage") })
  GB.FuelleTabelle(r.schnitt, SchnittZeilen(), { leer = T("schnitt_leer") })
  local zonen, verweis = ZonenZeilen()
  GB.FuelleKarte(r.zonenKarte, { verweis = verweis or "" })
  GB.FuelleTabelle(r.zonen, zonen, { leer = T("zonen_leer") })
  local lauf = Lauf()
  local titel = T("laufend")
  if lauf and not lauf.laeuft then
    titel = T("zuletzt")
  end
  local text, tipp = LaufText(lauf)
  GB.FuelleKarte(r.laufKarte, { titel = titel, tipp = tipp })
  r.lauf:SetText(text)
  local alle = ZeichneBeute(r, lauf)
  if lauf and lauf.laeuft then
    PlaneTakt(r)
  end
  return alle
end

-- ---------------------------------------------------------------------------
-- Farm-Radar (Paket: farmRadar, deineStunde)
-- ---------------------------------------------------------------------------


-- Tooltip der Kachel "Deine Stunde ist wert" (wie das Info-Zeichen der Seite).
local function StundeText(st)
  if type(st) ~= "table" then
    return ""
  end
  return TF("stunde_tipp", tonumber(st.runden) or 0, Stunden(st.stunden))
end

-- Kacheln wie die Seite: "Deine Stunde ist wert", dann je Taetigkeit (die drei bekannten zuerst).
local function StundeKacheln(st)
  if type(st) ~= "table" then
    return {}
  end
  local liste = {}
  if tonumber(st.wert) then
    table.insert(liste, { titel = T("stunde_titel"), wert = GB.Geld(tonumber(st.wert)), klein = TF("stunde_klein", tonumber(st.runden) or 0),
                          tipp = StundeText(st) })
  else
    table.insert(liste, { titel = T("stunde_titel"), wert = T("stunde_offen"),
                          klein = TF("stunde_offen_klein", tonumber(st.runden) or 0, tonumber(st.min) or 0), farbe = "gelb", tipp = StundeText(st) })
  end
  if type(st.jeArt) == "table" then
    for i = 1, #ARTEN do
      local d = st.jeArt[ARTEN[i]]
      if type(d) == "table" then
        local kachel = { titel = TF("art_je_stunde", ArtName(ARTEN[i])), symbol = "taetigkeit_" .. ARTEN[i] }
        if tonumber(d.wert) then
          kachel.wert = GB.Geld(tonumber(d.wert))
          kachel.klein = TF("art_runden", tonumber(d.runden) or 0)
        else
          kachel.wert = "–"
          kachel.klein = TF("art_zu_wenig", tonumber(d.runden) or 0)
          kachel.farbe = "grau"
        end
        table.insert(liste, kachel)
      end
    end
  end
  return liste
end

local function RadarTipp(x, erster)
  local was = ArtName(x.art)
  if type(x.zone) == "string" and x.zone ~= "" then
    was = was .. ", " .. x.zone
  end
  local z = { was }
  table.insert(z, TF("tipp_runden", tonumber(x.runden) or 0, tonumber(x.alle) or tonumber(x.runden) or 0, Stunden(x.stunden)))
  if tonumber(x.heute) then
    table.insert(z, TF("tipp_heute", GB.Geld(tonumber(x.heute)), GB.Geld(tonumber(x.absetzbar) or 0), GB.Geld(tonumber(x.eigen) or 0),
                       GB.Geld(tonumber(x.muenzen) or 0)))
  end
  if tonumber(x.damals) then
    table.insert(z, TF("tipp_damals", GB.Geld(tonumber(x.damals))))
  end
  if type(x.gedeckelt) == "table" and #x.gedeckelt > 0 then
    table.insert(z, TF("tipp_gedeckelt", table.concat(x.gedeckelt, ", ")))
  end
  if x.urteil == "weniger" and erster and tonumber(erster.heute) and tonumber(x.heute) then
    table.insert(z, TF("tipp_weniger", GB.Geld(tonumber(erster.heute) - tonumber(x.heute)), tostring(erster.zone or "")))
  elseif x.urteil == "zu_wenig" then
    local st = GB.Daten("deineStunde")
    table.insert(z, TF("tipp_zu_wenig", type(st) == "table" and tonumber(st.min) or 0))
  end
  -- x.grund (deutscher Satz der Webseite) nicht zusaetzlich: er wiederholt nur die Zeilen oben.
  return z
end

local function ZeichneRadar(r, liste, stunde)
  GB.FuelleKachelReihe(r.kacheln, StundeKacheln(stunde))
  local erzeugt = tonumber(GB.Daten("erzeugt")) or 0
  local tipp = T("radar_hinweis_unten")
  if erzeugt > 0 then
    tipp = tipp .. "\n" .. TF("stand", GB.Wann(erzeugt))
  end
  GB.FuelleKarte(r.karte, { verweis = T("radar_unter"), tipp = tipp })
  local erster = nil
  for i = 1, #liste do
    if type(liste[i]) == "table" and liste[i].urteil == "am_meisten" then
      erster = liste[i]
    end
  end
  local zeilen = {}
  for i = 1, #liste do
    local x = liste[i]
    if type(x) == "table" then
      local u = tostring(x.urteil or "")
      local wort = TEXTE["u_" .. u] or DE["u_" .. u] or u
      local ort = nil
      if type(x.zone) == "string" and x.zone ~= "" then
        ort = x.zone
      end
      table.insert(zeilen, { zellen = { ArtZelle(x.art), ort, tonumber(x.runden) or 0, tonumber(x.heute), tonumber(x.damals),
                                        tonumber(x.absetzbar), tonumber(x.eigen), { text = wort, farbe = RADAR_FARBE[u] or GB.WEISS } },
                             tipp = RadarTipp(x, erster) })
    end
  end
  return GB.FuelleTabelle(r.tabelle, zeilen, { leer = T("radar_leer") })
end

-- Ohne die Abschnitte im Paket: ruhig "kommt" in der Karte, keine Kacheln.
local function ZeichneRadarKommt(r)
  GB.FuelleKachelReihe(r.kacheln, {})
  GB.FuelleKarte(r.karte, { verweis = "", tipp = nil })
  return GB.FuelleTabelle(r.tabelle, {}, { leer = T("radar_kommt") .. " " .. T("radar_hinweis") })
end

-- Gibt false zurueck, wenn noch Itemnamen fehlen (dann zeichnet Grob.lua nach GET_ITEM_INFO_RECEIVED neu).
local function ZeichneAktivitaeten(p, reiter)
  if GB.Kampf() then
    return true
  end
  if reiter == "farm_radar" then
    p.runden:Hide()
    p.radar:Show()
    local liste = GB.Daten("farmRadar")
    if type(liste) == "table" then
      return ZeichneRadar(p.radar, liste, GB.Daten("deineStunde"))
    end
    return ZeichneRadarKommt(p.radar)
  end
  p.radar:Hide()
  p.runden:Show()
  return ZeichneRunden(p.runden)
end

if RH.GrobBereich then
  RH.GrobBereich("aktivitaeten", BaueAktivitaeten, ZeichneAktivitaeten, EREIGNISSE)
end
