-- RobsHandel, GROB-Bereich "Markt" (S2d, doku\Gestaltung-Regeln.md Abschnitt 8: Markt › Suche und Itemseite). Die Wahrheit ist
-- die Seite /markt und die Itemseite /item (handel\fenster\marktansicht.py). Flaeche 760 x 500 (RH.Grob.Flaeche); der Bereich meldet
-- kein schmal, am AH bleibt es beim heutigen Verhalten.
--
-- Reiter Suche, zwei Ansichten in derselben Flaeche:
--   Liste    wie die Seite: Kacheln (Betreffen dich bzw. Treffer, Angeboten, Günstig, Teuer, In deinem Lager), Suchfeld (Name, Teil
--            des Namens, gross/klein egal; auch eine Item-ID oder ein eingefuegter Itemlink; ein Item hineinziehen geht auch),
--            Filter (Sortieren, Umsatz je Tag, Betrifft) und die Tabelle "Was dich betrifft" (Item, Preis, gegen 14 Tage, Angebot,
--            verkauft je Tag, eigener Bestand, betrifft dich). Klick auf eine Zeile: die Itemseite.
--   Profil   (Itemseite) Kopf mit Zurück, Item und Preis jetzt (genau), Im AH suchen, Limit ändern; Kacheln (Preis jetzt, gegen
--            14 Tage, Markt, Angebot, Bestand); links Preisverlauf (GB.BaueLinienGraph: blau je Tag der Median der stuendlichen
--            Billigstpreise je Stueck aus den oeffentlichen AH-Daten, KEIN Verkaufspreis; grau der Markt aus RH.GrobPreisVerlauf;
--            gold mein Limit), Angebot (Preisstufen mit Menge, kumuliert und Kosten fuer meine offene Menge, Quelle und Alter
--            dabei), Tageszeit; rechts Empfehlungen (Auftraege der Engine, Verkaufschance als drei Betraege), Dein Bestand,
--            Einstand, Versorgung (Vorratsbalken, Vorrat wird nie verkauft), Preislage. Andere Bereiche springen mit
--            RH.Grob.Springe("markt", "suche", { item = 13510 }) hierher.
--   Paket: marktSuche (handel\grobexport\markt.py) je Item r (Verlauf, Basis 36), rn (Stundenstaende heute, Teiltag),
--          p, n, g, l, v, a, k, name; kaufliste (Limit, offene Menge, Preisstufen des Companions), versorgung, handelnChancen,
--          auftraege, listenBestand und tooltip nur gelesen. Live (dieser Sitzung): RH.AH.ScanFuer(item) (AHAktion.lua),
--          RH.Kauf.Liste/Gekauft (KaufLage.lua), sonst die eigenen Scans (RH.scan.ergebnis, Eintraege "scan" in RobsHandelDB).
-- Shift-Klick auf ein Item fuellt das Feld nicht: Das ginge nur mit einem Haken auf ChatEdit_InsertLink; die Haken in Fenster.lua
-- gehoeren dem AH-Fenster und bleiben, wie sie sind. Ziehen und Tippen (Name, ID, Link) gehen.
-- Hier wird nur gelesen und angezeigt. Einziger Weg zum AH: der Knopf "Im AH suchen" ruft je echtem Klick genau einmal RH.AH.Suche.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local BREITE, HOEHE = 760, 500     -- Seitenflaeche ausserhalb des AH (RH.Grob.Flaeche)
local ABSTAND = GB.KARTE_ABSTAND
local KACHEL_HOCH = 42             -- GB.BaueKachelReihe
local FILTER_HOCH = 16
local FELD_BREITE, FELD_HOCH = 220, 20
local ITEM_HOCH = 24               -- Tabellenzeile mit Item (Bild 20)
local ZEILE_HOCH = 18
local TAB_KOPF, TAB_FUSS = 14, 18  -- wie GB.BaueTabelle
local TAGE = 14
local RANG = { liste = 1, beob = 2, lager = 3, auftrag = 4, scan = 5, id = 6 }
local SORTIEREN = { "umsatz", "gegen", "angebot", "preis", "name" }
local UMSATZ = { "alle", "1", "5", "20" }
local BETRIFFT = { "alle", "mich" }
-- Kategorie (marktSuche.items[id].c = Itemklasse des Clients): die am AH haeufigen Klassen fest, der Rest unter "andere" (ruhig: die
-- Leiste aendert sich nicht mit den Daten; ohne c im Paket bleibt sie aus)
local KATEGORIEN = { "alle", "0", "7", "5", "4", "9", "andere" }
local KLASSE = { [0] = "0", [7] = "7", [5] = "5", [4] = "4", [9] = "9" }
-- Itemseite: Kopfzeile, Kacheln, darunter zwei Spalten wie die Seite (links 444, rechts der Rest)
local P_KOPF_HOCH = 28
local P_KNOPF = 96                 -- "Im AH suchen", "Limit ändern"
local P_ZURUECK = 76
local P_WOWHEAD = 64               -- Knopf "Wowhead" (S18)
local WOWHEAD_BREITE, WOWHEAD_HOCH = 430, 76     -- Feld mit der Adresse zum Kopieren
-- S18: Adresse der Itemseite bei Wowhead; dieselbe steht im Programm (handel\fenster\marktseiten.py, WOWHEAD_ITEM). Ein Addon kann
-- keine Webseite oeffnen: der Knopf zeigt die Adresse markiert in einem Feld zum Kopieren (Strg+C), Esc schliesst.
local WOWHEAD_ITEM = "https://www.wowhead.com/forever/item=%d"
local P_LINKS = 444
local P_GRAPH_HOCH = 104
local P_ACHSE = 48                 -- Platz links fuer die Zahlen der Hilfslinien
local P_STUFEN = 6
local P_EMPFEHLUNGEN = 2
local AKTION_WORT = { kaufen = true, farmen = true, einstellen = true, haendler = true, herstellen = true, pruefen = true, behalten = true }

-- ---------------------------------------------------------------------------
-- Eigene Texte (de + en), Muster wie GrobLager.lua
-- ---------------------------------------------------------------------------

local DE = {
  suche_hinweis = "Name, ID oder Item hineinziehen",
  titel_liste = "Was dich betrifft",
  marktstand = "Marktstand %s",
  info_scan = "%d Items aus deinen eigenen AH-Scans",
  info_treffer = "Treffer für „%s“: %d",
  leer = "Noch keine Marktpreise. Nach einem Besuch am Auktionshaus stehen hier die Preise deiner eigenen Scans.",
  leer_treffer = "Nichts gefunden. Gesucht wird in den Items, die dich betreffen (Listen, Beobachtung, Lager, Aufträge), und in deinen Scans.",
  k_betreffen = "Betreffen dich",
  k_treffer = "Treffer",
  k_scans = "+ %d aus Scans",
  k_angeboten = "Angeboten",
  k_angeboten_klein = "im Marktstand",
  k_guenstig = "Günstig",
  k_teuer = "Teuer",
  k_gegen_klein = "gegen 14 Tage",
  k_guenstig_tipp = "Preis unter der Mitte der letzten 14 Tage; die Schwelle steht in deinen Einstellungen. Keine Kaufempfehlung.",
  k_teuer_tipp = "Preis über der Mitte der letzten 14 Tage; die Schwelle steht in deinen Einstellungen.",
  k_lager = "In deinem Lager",
  k_lager_klein = "der gezeigten Items",
  k_lager_tipp = "Gezeigte Items, von denen du auf irgendeinem Charakter etwas hast.",
  f_sortieren = "Sortieren",
  s_umsatz = "Umsatz",
  s_gegen = "gegen 14 Tage",
  s_angebot = "Angebot",
  s_preis = "Preis",
  s_name = "Name",
  f_umsatz = "Umsatz je Tag",
  u_alle = "alle",
  u_1 = "ab 1",
  u_5 = "ab 5",
  u_20 = "ab 20",
  f_betrifft = "Betrifft",
  b_alle = "alle",
  b_mich = "nur mich",
  f_kategorie = "Kategorie",
  c_alle = "alle",
  c_0 = "Verbrauch",
  c_7 = "Handwerk",
  c_5 = "Reagenz",
  c_4 = "Rüstung",
  c_9 = "Rezept",
  c_andere = "andere",
  sp_item = "Item",
  sp_preis = "Preis",
  sp_preis_tipp = "Billigstes Angebot je Stück im letzten öffentlichen Marktstand.",
  sp_gegen = "gegen 14 Tage",
  sp_gegen_tipp = "Preis gegen die Mitte der letzten 14 Tage. Grün: günstig, rot: teuer.",
  sp_angebot = "Angebot",
  sp_angebot_tipp = "Gelistete Stück im letzten Marktstand (nicht Auktionen).",
  sp_vpt = "verkauft je Tag",
  sp_vpt_tipp = "Geschätzt aus der Preisdatei.",
  sp_bestand = "eigener Bestand",
  sp_bestand_tipp = "Alle Charaktere, aus deinem Lager.",
  sp_betrifft = "betrifft dich",
  w_liste = "Liste",
  w_beob = "beobachtet",
  w_lager = "im Lager",
  w_auftrag = "Auftrag",
  w_scan = "dein Scan",
  w_id = "nach ID",
  tipp_preis = "Preis jetzt genau: %s",
  jetzt = "Preis jetzt %s (billigstes Angebot, %s)",
  jetzt_ohne_zeit = "Preis jetzt %s (billigstes Angebot)",
  jetzt_scan = "Preis jetzt %s (dein Scan, %s)",
  jetzt_keiner = "Kein Preis von jetzt bekannt.",
  pk_jetzt = "Preis jetzt",
  pk_jetzt_klein = "billigstes Angebot",
  pk_jetzt_scan = "dein Scan",
  pk_gegen = "gegen 14 Tage",
  pk_markt = "Markt",
  pk_markt_klein = "aus der Preisdatei",
  pk_bestand_vorrat = "laut Versorgung",
  pk_angebot = "Angebot",
  pk_angebot_klein = "im Marktstand",
  pk_bestand = "Bestand",
  pk_bestand_klein = "alle Charaktere",
  pk_bestand_offen = "unbekannt",
  markt = "Markt %s",
  gegen = "%s gegen 14 Tage",
  vpt = "verkauft je Tag ~%s (geschätzt)",
  angebot = "%d Stück angeboten",
  scan = "dein Scan %s am %s",
  scan_nie = "in deinen Scans noch nicht gesehen",
  grund_liste = "auf einer deiner Listen",
  grund_beob = "beobachtet",
  grund_lager = "in deinem Lager",
  grund_auftrag = "in deinen Aufträgen",
  grund_scan = "aus deinem Scan",
  grund_id = "nach ID gesucht",
  lage_guenstig = "günstig",
  lage_teuer = "teuer",
  t_verlauf = "Preisverlauf · 14 Tage",
  t_angebot = "Angebot",
  t_tageszeit = "Tageszeit",
  t_empfehlungen = "Empfehlungen",
  t_bestand = "Dein Bestand",
  t_einstand = "Einstand",
  t_versorgung = "Versorgung",
  t_preislage = "Preislage",
  balken_erklaerung = "Blau je Tag: Median der stündlichen Billigstpreise je Stück (öffentliche AH-Daten), kein Verkaufspreis. Grau: Markt.",
  limit_linie = "Gold: dein Limit %s",
  heute = "heute",
  tag_tipp = "%s: %s",
  tag_stunden = "(%d von 24 Std.)",
  tag_markt = "Markt %s",
  ein_wert = "Nur ein Tageswert: %s am %s",
  verlauf_ohne = "Kein Verlauf: in den letzten 14 Tagen gibt es keinen öffentlichen Stundenstand für dieses Item.",
  verlauf_ohne_scan = "Kein öffentlicher Stundenstand in 14 Tagen. Dein eigener Scan: %s am %s.",
  verlauf_ohne_nie = "Kein öffentlicher Stundenstand in 14 Tagen, und du hast es noch nicht gescannt.",
  stufen_kopf = "%s · %s",
  stufen_keine = "Keine Preisstufen: weder ein Scan noch ein Orderbuch für dieses Item.",
  quelle_live = "deine AH-Suche",
  quelle_scan = "dein Scan",
  quelle_markt = "öffentliches Orderbuch",
  sp_je_stueck = "Preis je Stück",
  sp_limit = "gegen dein Limit",
  sp_menge = "Menge",
  sp_kum = "kumuliert",
  sp_kosten = "für deine %d",
  sp_kosten_ohne = "Kosten",
  stufe_ueber = "%s drüber",
  summe_wunsch = "Für deine %d: %s",
  summe_unter = "%d Stück unter deinem Limit",
  summe_zuwenig = "nur %d von %d im Angebot",
  summe_kein_bedarf = "Auf deinen Listen ist nichts offen.",
  summe_warten = "wartet: Preis über deinem Limit",
  tz_zeile = "%d–%d Uhr: %d %% %s",
  tz_billiger = "billiger",
  tz_teurer = "teurer",
  tz_leer = "Kein Muster nach Tageszeit bekannt.",
  tz_tipp = "Abweichung des billigsten Preises vom Tagesmittel in diesem Fenster, aus den letzten Wochen: eine Vermutung, sagt nur, was war.",
  emp_leer = "Heute keine Empfehlung zu diesem Item.",
  emp_tipp = "Was die Engine heute zu diesem Item vorschlägt. Gekauft und eingestellt wird von Hand im Spiel.",
  emp_zweck = "Zweck: %s",
  bestand_gesamt = "%d auf allen Charakteren",
  bestand_ort = "%s %d + %d Bank",
  bestand_vorrat = "%d im Vorrat der Versorgung",
  bestand_offen = "Kein Bestand bekannt: auf keinem Charakter gezählt.",
  einstand_zeile = "Einstand %s je Stück",
  einstand_null = "null ab %s",
  einstand_leer = "Kein Einstand bekannt.",
  vorrat = "Vorrat",
  verkauf_vorrat = "Verkauf: nicht vorgesehen – Vorrat wird nie zum Verkauf vorgeschlagen.",
  vers_leer = "Nicht in deiner Versorgung.",
  verkauf_chance = "Marktchance (geschätzt)",
  verkauf_auftrag = "Einstellen (geschätzt)",
  grund_ah_zu = "Das Auktionshaus ist zu: erst am AH suchen.",
  grund_kein_ah = "Die AH-Suche ist in diesem Addon noch nicht da.",
  grund_kein_limit = "Kein Limit: das Item steht auf keiner deiner Listen.",
  grund_kein_springen = "Listen bearbeiten geht in diesem Addon noch nicht.",
  wowhead = "Wowhead",
  wowhead_tipp = "Zeigt die Adresse der Itemseite bei Wowhead zum Kopieren. Ein Addon kann keine Webseite öffnen.",
  wowhead_titel = "Auf Wowhead ansehen",
  wowhead_hinweis = "Strg+C kopiert, im Browser einfügen. Esc schließt.",
}

local EN = {
  suche_hinweis = "Name, ID or drop an item here",
  titel_liste = "What concerns you",
  marktstand = "market as of %s",
  info_scan = "%d items from your own AH scans",
  info_treffer = "Matches for “%s”: %d",
  leer = "No market prices yet. After a visit to the auction house, prices from your own scans show up here.",
  leer_treffer = "Nothing found. The search covers the items that concern you (lists, watched, storage, orders) and your scans.",
  k_betreffen = "Concern you",
  k_treffer = "Matches",
  k_scans = "+ %d from scans",
  k_angeboten = "On offer",
  k_angeboten_klein = "in the snapshot",
  k_guenstig = "Cheap",
  k_teuer = "Expensive",
  k_gegen_klein = "vs. 14 days",
  k_guenstig_tipp = "Price below the middle of the last 14 days; the threshold is in your settings. Not a buy recommendation.",
  k_teuer_tipp = "Price above the middle of the last 14 days; the threshold is in your settings.",
  k_lager = "In your storage",
  k_lager_klein = "of the items shown",
  k_lager_tipp = "Items shown that you have on any character.",
  f_sortieren = "Sort",
  s_umsatz = "Sales",
  s_gegen = "vs. 14 days",
  s_angebot = "On offer",
  s_preis = "Price",
  s_name = "Name",
  f_umsatz = "Sales per day",
  u_alle = "all",
  u_1 = "1+",
  u_5 = "5+",
  u_20 = "20+",
  f_betrifft = "Concerns",
  b_alle = "all",
  b_mich = "only me",
  f_kategorie = "Category",
  c_alle = "all",
  c_0 = "Consumable",
  c_7 = "Trade Goods",
  c_5 = "Reagent",
  c_4 = "Armor",
  c_9 = "Recipe",
  c_andere = "other",
  sp_item = "Item",
  sp_preis = "Price",
  sp_preis_tipp = "Cheapest listing per unit in the last public market snapshot.",
  sp_gegen = "vs. 14 days",
  sp_gegen_tipp = "Price against the middle of the last 14 days. Green: cheap, red: expensive.",
  sp_angebot = "On offer",
  sp_angebot_tipp = "Units listed in the last market snapshot (not auctions).",
  sp_vpt = "sold per day",
  sp_vpt_tipp = "Estimated from the price file.",
  sp_bestand = "own stock",
  sp_bestand_tipp = "All characters, from your storage.",
  sp_betrifft = "concerns you",
  w_liste = "list",
  w_beob = "watched",
  w_lager = "in storage",
  w_auftrag = "order",
  w_scan = "your scan",
  w_id = "by ID",
  tipp_preis = "Price now exactly: %s",
  jetzt = "Price now %s (cheapest listing, %s)",
  jetzt_ohne_zeit = "Price now %s (cheapest listing)",
  jetzt_scan = "Price now %s (your scan, %s)",
  jetzt_keiner = "No current price known.",
  pk_jetzt = "Price now",
  pk_jetzt_klein = "cheapest listing",
  pk_jetzt_scan = "your scan",
  pk_gegen = "vs. 14 days",
  pk_markt = "Market",
  pk_markt_klein = "from the price file",
  pk_bestand_vorrat = "per your supplies",
  pk_angebot = "On offer",
  pk_angebot_klein = "in the snapshot",
  pk_bestand = "Stock",
  pk_bestand_klein = "all characters",
  pk_bestand_offen = "unknown",
  markt = "market %s",
  gegen = "%s vs. 14 days",
  vpt = "sold per day ~%s (estimated)",
  angebot = "%d on offer",
  scan = "your scan %s on %s",
  scan_nie = "not seen in your scans yet",
  grund_liste = "on one of your lists",
  grund_beob = "watched",
  grund_lager = "in your storage",
  grund_auftrag = "in your orders",
  grund_scan = "from your scan",
  grund_id = "searched by ID",
  lage_guenstig = "cheap",
  lage_teuer = "expensive",
  t_verlauf = "Price history · 14 days",
  t_angebot = "On offer",
  t_tageszeit = "Time of day",
  t_empfehlungen = "Recommendations",
  t_bestand = "Your stock",
  t_einstand = "Cost basis",
  t_versorgung = "Supplies",
  t_preislage = "Price level",
  balken_erklaerung = "Blue per day: median of the hourly cheapest unit prices (public AH data), not a sale price. Grey: market.",
  limit_linie = "Gold: your limit %s",
  heute = "today",
  tag_tipp = "%s: %s",
  tag_stunden = "(%d of 24 h)",
  tag_markt = "market %s",
  ein_wert = "Only one daily value: %s on %s",
  verlauf_ohne = "No history: there is no public hourly snapshot for this item in the last 14 days.",
  verlauf_ohne_scan = "No public hourly snapshot in 14 days. Your own scan: %s on %s.",
  verlauf_ohne_nie = "No public hourly snapshot in 14 days, and you have not scanned it yet.",
  stufen_kopf = "%s · %s",
  stufen_keine = "No price tiers: neither a scan nor an order book for this item.",
  quelle_live = "your AH search",
  quelle_scan = "your scan",
  quelle_markt = "public order book",
  sp_je_stueck = "Price each",
  sp_limit = "vs. your limit",
  sp_menge = "Qty",
  sp_kum = "total",
  sp_kosten = "for your %d",
  sp_kosten_ohne = "Cost",
  stufe_ueber = "%s above",
  summe_wunsch = "For your %d: %s",
  summe_unter = "%d below your limit",
  summe_zuwenig = "only %d of %d on offer",
  summe_kein_bedarf = "Nothing open on your lists.",
  summe_warten = "waiting: price above your limit",
  tz_zeile = "%d–%d h: %d %% %s",
  tz_billiger = "cheaper",
  tz_teurer = "pricier",
  tz_leer = "No time-of-day pattern known.",
  tz_tipp = "How far the cheapest price differs from the daily mean in this window, over the last weeks: a guess, it only shows what was.",
  emp_leer = "No recommendation for this item today.",
  emp_tipp = "What the engine suggests for this item today. Buying and posting happen by hand in the game.",
  emp_zweck = "Purpose: %s",
  bestand_gesamt = "%d on all characters",
  bestand_ort = "%s %d + %d bank",
  bestand_vorrat = "%d in your supplies",
  bestand_offen = "No stock known: not counted on any character.",
  einstand_zeile = "Cost basis %s each",
  einstand_null = "break-even from %s",
  einstand_leer = "No cost basis known.",
  vorrat = "Supply",
  verkauf_vorrat = "Selling: not planned – supplies are never suggested for sale.",
  vers_leer = "Not in your supplies.",
  verkauf_chance = "market chance (estimated)",
  verkauf_auftrag = "posting (estimated)",
  grund_ah_zu = "The auction house is closed: search there first.",
  grund_kein_ah = "AH search is not available in this addon yet.",
  grund_kein_limit = "No limit: the item is not on any of your lists.",
  grund_kein_springen = "Editing lists is not available in this addon yet.",
  wowhead = "Wowhead",
  wowhead_tipp = "Shows the address of the item page on Wowhead to copy. An addon cannot open web pages.",
  wowhead_titel = "View on Wowhead",
  wowhead_hinweis = "Ctrl+C copies, paste it into your browser. Esc closes.",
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
-- Zustand (nur fuer diese Sitzung) und aufbereitete Daten
-- ---------------------------------------------------------------------------

-- profil: Item des offenen Marktprofils (nil = Liste); vonSprung: hergesprungen (dann fuehrt "Zurück" mit RH.Grob.Zurueck zurueck)
local zustand = { suche = "", seite = 1, wahl = nil, profil = nil, vonSprung = false, sortieren = "umsatz", umsatz = "alle", betrifft = "alle", kategorie = "alle" }
local letzterSprung = nil
local verlaeufe = { quelle = nil, je = {} }          -- je Paket einmal zerlegt (Rechnen einmal je Stand)
local scans = { nr = nil, je = {} }                  -- eigene Scans, neu nur, wenn RobsHandelDB neue Eintraege hat

local function Prozent(g)
  g = tonumber(g)
  if not g then
    return ""
  end
  if g > 0 then
    return "+" .. g .. " %"
  end
  return g .. " %"
end

local function LageFarbe(e)
  if e and e.l == "guenstig" then
    return GB.GRUEN
  elseif e and e.l == "teuer" then
    return GB.ROT
  end
  return GB.WEISS
end

local function Paket()
  local d = GB.Daten("marktSuche")
  if type(d) == "table" and type(d.items) == "table" then
    return d
  end
  return nil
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

-- Verlauf "a1,,b2,..." (Basis 36, leer = kein Wert) -> { [1..TAGE] = Kupfer oder false }; dazu rn (Stundenstaende heute)
-- -> { [TAGE] = Zahl der Stundenstaende }.
local function Verlauf(d, id)
  if verlaeufe.quelle ~= d then
    verlaeufe.quelle = d
    verlaeufe.je = {}
  end
  local v = verlaeufe.je[id]
  if v then
    return v.werte, v.stunden
  end
  local werte, stunden = {}, {}
  local e = d and d.items[id]
  if e and type(e.r) == "string" then
    for teil in string.gmatch(e.r .. ",", "([^,]*),") do
      table.insert(werte, tonumber(teil, 36) or false)
    end
  end
  if e and tonumber(e.rn) and #werte > 0 then
    stunden[#werte] = tonumber(e.rn)            -- nur heute (letzter Tag), und nur, wenn heute noch keine 24 Stundenstaende hat
  end
  verlaeufe.je[id] = { werte = werte, stunden = stunden }
  return werte, stunden
end

-- Billigster fremder Preis eines Scans (e = 1: nur eigene Stueck; die zaehlen nicht).
local function ScanPreis(zeilen)
  local bester = nil
  for _, z in ipairs(type(zeilen) == "table" and zeilen or {}) do
    local p = type(z) == "table" and tonumber(z.p)
    if p and p > 0 and z.e ~= 1 and (not bester or p < bester) then
      bester = p
    end
  end
  return bester
end

-- item -> { zeit, preis, zeilen }: der juengste eigene Scan je Item (Eintraege "scan" in RobsHandelDB und Ergebnisse dieser Sitzung).
local function Scans()
  local db = RobsHandelDB
  local nr = type(db) == "table" and db.nr or 0
  local sitzung = RH.scan and RH.scan.fertig or 0
  local kennung = tostring(nr) .. "/" .. tostring(sitzung)
  if scans.nr == kennung then
    return scans.je
  end
  local je = {}
  local function merke(item, zeit, zeilen)
    item, zeit = tonumber(item), tonumber(zeit)
    if not item or not zeit then
      return
    end
    local preis = ScanPreis(zeilen)
    if preis and (not je[item] or je[item].zeit < zeit) then
      je[item] = { zeit = zeit, preis = preis, zeilen = zeilen }
    end
  end
  if type(db) == "table" and type(db.eintraege) == "table" then
    for _, x in ipairs(db.eintraege) do
      if type(x) == "table" and x.art == "scan" then
        merke(x.item, x.zeit, x.zeilen)
      end
    end
  end
  if RH.scan and type(RH.scan.ergebnis) == "table" then
    for item, x in pairs(RH.scan.ergebnis) do
      if type(x) == "table" then
        merke(item, x.zeit, x.zeilen)
      end
    end
  end
  scans.nr = kennung
  scans.je = je
  return je
end

-- Item-ID aus dem Suchtext: Link ("item:123") oder reine Zahl; sonst nil.
local function SucheId(text)
  local id = tonumber(string.match(text, "item:(%d+)"))
  if id then
    return id
  end
  if string.match(text, "^%d+$") then
    return tonumber(text)
  end
  return nil
end

-- Kleinbuchstaben auch fuer deutsche Umlaute (string.lower kennt nur ASCII).
local function Klein(s)
  return (string.gsub(string.lower(s), "\195([\132\150\156])", function(b)
    return "\195" .. string.char(string.byte(b) + 32)
  end))
end

-- Sortierung wie der Filter "Sortieren" der Seite; ohne Wert ans Ende, dann nach Name.
local function Vergleiche(a, b)
  local art = zustand.sortieren
  local ea, eb = a.e or {}, b.e or {}
  local wa, wb = nil, nil
  if art == "umsatz" then
    wa, wb = tonumber(ea.v), tonumber(eb.v)
  elseif art == "angebot" then
    wa, wb = tonumber(ea.a), tonumber(eb.a)
  elseif art == "preis" then
    wa, wb = tonumber(ea.p), tonumber(eb.p)
  elseif art == "gegen" then
    wa, wb = tonumber(ea.g), tonumber(eb.g)
    if wa then
      wa = -wa                       -- guenstig zuerst
    end
    if wb then
      wb = -wb
    end
  end
  if art ~= "name" and wa ~= wb then
    if wa == nil then
      return false
    elseif wb == nil then
      return true
    end
    return wa > wb
  end
  if a.name ~= b.name then
    return a.name < b.name
  end
  return a.id < b.id
end

-- Die Trefferliste: { id, e (Paketeintrag oder nil), s (Scan oder nil), name, rang }. Zweiter Rueckgabewert: false, wenn Namen fehlten.
local function Treffer(d, je)
  local liste, gesehen, alle = {}, {}, true
  local roh = zustand.suche or ""
  local id = SucheId(roh)
  local suche = Klein(roh)
  local ab = tonumber(zustand.umsatz)
  local function nimm(item, e)
    if gesehen[item] then
      return
    end
    gesehen[item] = true
    local name, geladen = GB.ItemName(item, e and e.name)
    if not geladen and not (e and e.name) then
      alle = false
    end
    local passt = suche == ""
    if id then
      passt = item == id
    elseif not passt and type(name) == "string" then
      passt = string.find(Klein(name), suche, 1, true) ~= nil
    end
    if passt and ab and not id then
      passt = e ~= nil and (tonumber(e.v) or 0) >= ab
    end
    if passt and zustand.betrifft == "mich" and not id then
      passt = e ~= nil and e.k ~= nil
    end
    if passt and zustand.kategorie ~= "alle" and not id then
      local c = e and tonumber(e.c)
      passt = c ~= nil and (KLASSE[c] or "andere") == zustand.kategorie
    end
    if passt then
      local rang = RANG[e and e.k or "scan"] or RANG.scan
      table.insert(liste, { id = item, e = e, s = je[item], name = name or "", rang = rang })
    end
  end
  if d then
    for item, e in pairs(d.items) do
      if tonumber(item) and type(e) == "table" then
        nimm(tonumber(item), e)
      end
    end
  end
  for item in pairs(je) do
    nimm(item, nil)
  end
  if id and id > 0 and not gesehen[id] then
    -- nach ID gesucht und nicht unter den Items des Pakets: wenigstens der Marktpreis aus dem Tooltip-Abschnitt
    local tt = GB.Daten("tooltip")
    local t = type(tt) == "table" and tt[id]
    local e = { k = "id" }
    if type(t) == "table" and tonumber(t.n) then
      e.n = tonumber(t.n)
    end
    table.insert(liste, { id = id, e = e, name = GB.ItemName(id), rang = RANG.id })
  end
  table.sort(liste, Vergleiche)
  return liste, alle
end

-- Ein Eintrag (Item) fuer das Profil, auch wenn er nicht in der Trefferliste steht (Sprung aus einem anderen Bereich).
local function Eintrag(d, je, item)
  local e = d and d.items[item]
  if type(e) ~= "table" then
    e = nil
  end
  return { id = item, e = e, s = je[item] }
end

-- ---------------------------------------------------------------------------
-- Kaufliste, Preisstufen, Vorrat, Bestand, Verkauf (nur lesen)
-- ---------------------------------------------------------------------------

local function Zeilen(x)
  if type(x) ~= "table" then
    return {}
  end
  if type(x.zeilen) == "table" then
    return x.zeilen
  end
  return x
end

-- Die Zeile der einen Kaufliste fuer dieses Item: zuerst RH.Kauf.Liste (offen jetzt, frischer Scan), sonst der Abschnitt kaufliste.
-- Zweiter Rueckgabewert true: die Zeile wartet (Preis ueber dem Limit).
local function KaufZeile(item)
  if RH.Kauf and type(RH.Kauf.Liste) == "function" then
    local ok, liste = pcall(RH.Kauf.Liste)
    if ok then
      for _, kz in ipairs(Zeilen(liste)) do
        if type(kz) == "table" and tonumber(kz.item) == item then
          return kz, false
        end
      end
    end
  end
  local kl = GB.Daten("kaufliste")
  if type(kl) == "table" then
    for _, kz in ipairs(type(kl.zeilen) == "table" and kl.zeilen or {}) do
      if type(kz) == "table" and tonumber(kz.item) == item then
        return kz, false
      end
    end
    for _, kz in ipairs(type(kl.warten) == "table" and kl.warten or {}) do
      if type(kz) == "table" and tonumber(kz.item) == item then
        return kz, true
      end
    end
  end
  return nil, false
end

-- Offene Menge: offen jetzt (KaufLage), sonst der Bedarf aus dem Paket.
local function Wunsch(kz)
  if type(kz) ~= "table" then
    return 0
  end
  return math.max(0, math.floor(tonumber(kz.offenJetzt) or tonumber(kz.bedarf) or 0))
end

-- Preisstufen { {p, m} } aufsteigend, nur fremde Stueck, mit Quelle ("live", "scan", "markt") und Zeit. Reihenfolge: Live-Suche bzw.
-- Scan dieser Sitzung (RH.AH.ScanFuer), eigener Scan (Eintraege), Orderbuch des Companions (kaufliste.stufen).
local function Stufen(item, kz, s)
  local roh, quelle, zeit = nil, nil, nil
  if RH.AH and type(RH.AH.ScanFuer) == "function" then
    local ok, x = pcall(RH.AH.ScanFuer, item)
    if ok and type(x) == "table" and type(x.stufen) == "table" and #x.stufen > 0 then
      roh, quelle, zeit = x.stufen, x.quelle or "live", tonumber(x.zeit)
    end
  end
  if not roh and s and type(s.zeilen) == "table" and #s.zeilen > 0 then
    roh, quelle, zeit = s.zeilen, "scan", tonumber(s.zeit)
  end
  local kzeit = type(kz) == "table" and tonumber(kz.bz) or nil
  if type(kz) == "table" and type(kz.stufen) == "table" and #kz.stufen > 0 and (not roh or (kzeit and zeit and kzeit > zeit)) then
    roh, quelle, zeit = kz.stufen, kz.bq or "markt", kzeit
  end
  if not roh then
    return nil
  end
  local aus = {}
  for _, st in ipairs(roh) do
    local p, m = type(st) == "table" and tonumber(st.p), type(st) == "table" and tonumber(st.m)
    if p and m and p > 0 and m > 0 and st.e ~= 1 then
      table.insert(aus, { p = p, m = m })
    end
  end
  table.sort(aus, function(a, b)
    return a.p < b.p
  end)
  if #aus == 0 then
    return nil
  end
  if quelle ~= "live" and quelle ~= "scan" then
    quelle = "markt"
  end
  return aus, quelle, zeit
end

local function VorratEintrag(item)
  local v = GB.Daten("versorgung")
  if type(v) == "table" and type(v.items) == "table" then
    for _, x in ipairs(v.items) do
      if type(x) == "table" and tonumber(x.id) == item then
        return x
      end
    end
  end
  return nil
end

local function Gekauft(item)
  if RH.Kauf and type(RH.Kauf.Gekauft) == "function" then
    local ok, n = pcall(RH.Kauf.Gekauft, item)
    if ok then
      return tonumber(n) or 0
    end
  end
  return 0
end

-- Die Auftraege der Engine fuer dieses Item (nur lesen).
local function Auftraege(item)
  local aus = {}
  local liste = GB.Daten("auftraege")
  if type(liste) == "table" then
    for _, a in ipairs(liste) do
      if type(a) == "table" and tonumber(a.item) == item then
        table.insert(aus, a)
      end
    end
  end
  return aus
end

-- Eigener Bestand: listenBestand (Listen, mit Orten), sonst ein Auftrag (bestand, orte), sonst marktSuche.items[id].b (alle Charaktere,
-- nur wenn > 0), sonst der Vorrat der Versorgung. Gibt (Zahl, Orte { {n, t, b} } oder nil, Vorrat) zurueck; nil, wenn unbekannt.
local function Bestand(item)
  local lb = GB.Daten("listenBestand")
  local x = type(lb) == "table" and lb[item]
  if type(x) == "table" and tonumber(x.g) then
    return tonumber(x.g), type(x.orte) == "table" and x.orte or nil, false
  end
  for _, a in ipairs(Auftraege(item)) do
    if tonumber(a.bestand) then
      return tonumber(a.bestand), type(a.orte) == "table" and a.orte or nil, false
    end
  end
  local d = Paket()
  local e = d and d.items[item]
  if type(e) == "table" and tonumber(e.b) then
    return tonumber(e.b), nil, false
  end
  local v = VorratEintrag(item)
  if v and tonumber(v.bestand) then
    return tonumber(v.bestand), nil, true
  end
  return nil
end

-- Verkaufschance: Marktchance (handelnChancen: e Einsatz, p erwarteter Gewinn netto) oder eine Einstellzeile der Engine (pot).
local function Verkauf(item)
  local ch = GB.Daten("handelnChancen")
  if type(ch) == "table" and tonumber(ch.g) == 1 and type(ch.i) == "table" then
    for _, c in ipairs(ch.i) do
      if type(c) == "table" and tonumber(c.id) == item and tonumber(c.e) and tonumber(c.p) then
        return tonumber(c.e), tonumber(c.e) + tonumber(c.p), tonumber(c.p), T("verkauf_chance")
      end
    end
  end
  for _, a in ipairs(Auftraege(item)) do
    if a.a == "einstellen" and tonumber(a.pot) then
      local einsatz = tonumber(a.einsatz)
      if einsatz and einsatz <= 0 then
        einsatz = nil
      end
      local erloes = nil
      if einsatz then
        erloes = einsatz + tonumber(a.pot)
      end
      return einsatz, erloes, tonumber(a.pot), T("verkauf_auftrag")
    end
  end
  return nil
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal)
-- ---------------------------------------------------------------------------

local function Neu()
  if GB.Kampf() or not RH.GrobZeichne then
    return
  end
  RH.GrobZeichne()
end

local function Waehle(item)
  item = tonumber(item)
  if not item then
    return
  end
  zustand.wahl = item
  zustand.profil = item
  zustand.vonSprung = false
  Neu()
end

local function FilterKlick(gruppe, wahl)
  zustand[gruppe] = wahl
  zustand.seite = 1
  Neu()
end

-- "Zurück": hergesprungen -> zurueck in den Bereich davor (RH.Grob.Zurueck); sonst zur Trefferliste.
local function ProfilZurueck()
  local sprung = zustand.vonSprung
  zustand.profil = nil
  zustand.vonSprung = false
  if sprung and RH.Grob and type(RH.Grob.Zurueck) == "function" then
    RH.Grob.Zurueck()
    return
  end
  Neu()
end

-- Je echtem Klick genau eine AH-Suche (RH.AH.Suche prueft selbst, ob das AH offen ist).
local function ImAHSuchen()
  local item = zustand.profil
  if item and RH.AH and type(RH.AH.Suche) == "function" then
    RH.AH.Suche(item)
  end
end

local function LimitAendern(k)
  if k.ziel and RH.Grob and type(RH.Grob.Springe) == "function" then
    RH.Grob.Springe("listen", "listen_uebersicht", k.ziel)
  end
end

-- S18: Adresse der Itemseite bei Wowhead, oder nil ohne gueltige Item-ID.
local function WowheadAdresse(item)
  item = tonumber(item)
  if not item or item <= 0 or item ~= math.floor(item) then
    return nil
  end
  return string.format(WOWHEAD_ITEM, item)
end

local function WowheadZu(pr)
  if pr and pr.wowheadFeld then
    pr.wowheadFeld.feld:ClearFocus()
    pr.wowheadFeld:Hide()
  end
end

-- Knopf "Wowhead": das Feld mit der Adresse zeigen (Text markiert, Fokus im Feld, damit Strg+C sofort geht); zweiter Klick schliesst.
local function WowheadKlick(knopf)
  local pr = knopf.pr
  local box = pr and pr.wowheadFeld
  if not box or GB.Kampf() then
    return
  end
  local adresse = WowheadAdresse(zustand.profil)
  if not adresse or (box:IsShown() and box.adresse == adresse) then
    WowheadZu(pr)
    return
  end
  box.adresse = adresse
  box.feld:SetText(adresse)
  box:Show()
  box.feld:SetFocus()
  box.feld:HighlightText()
end

local function SucheGeaendert(feld, vonHand)
  local text = GB.Klar(feld:GetText()) or ""
  if type(text) ~= "string" then
    text = ""
  end
  text = string.gsub(text, "^%s+", "")
  text = string.gsub(text, "%s+$", "")
  if feld.platzhalter then
    if text == "" and not feld:HasFocus() then
      feld.platzhalter:Show()
    else
      feld.platzhalter:Hide()
    end
  end
  if text == zustand.suche then
    return
  end
  zustand.suche = text
  zustand.seite = 1
  if vonHand ~= false then
    Neu()
  end
end

-- Ein Item ins Feld gezogen: nur die ID uebernehmen, das Item geht an seinen Platz zurueck (nichts wird bewegt).
local function NimmZiehen(feld)
  if not GetCursorInfo then
    return
  end
  local art, id, link = GetCursorInfo()
  if art ~= "item" then
    return
  end
  if ClearCursor then
    ClearCursor()
  end
  id = tonumber(id) or (type(link) == "string" and tonumber(string.match(link, "item:(%d+)"))) or nil
  if id then
    zustand.wahl = id
    feld:SetText(tostring(id))
    feld:ClearFocus()
  end
end

local function BaueSuchfeld(p, x, y)
  local feld = CreateFrame("EditBox", nil, p, "InputBoxTemplate")
  feld:SetSize(FELD_BREITE - 6, FELD_HOCH)
  feld:SetPoint("TOPLEFT", p, "TOPLEFT", x + 6, y)
  feld:SetAutoFocus(false)
  feld:SetMaxLetters(120)
  feld.platzhalter = feld:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  feld.platzhalter:SetPoint("LEFT", feld, "LEFT", 2, 0)
  feld.platzhalter:SetText(T("suche_hinweis"))
  GB.SetzeFarbe(feld.platzhalter, GB.GRAU)
  feld:SetScript("OnEscapePressed", function(self)
    self:ClearFocus()
  end)
  feld:SetScript("OnEnterPressed", function(self)
    self:ClearFocus()
  end)
  -- Versteckt (Kampf, Reiter-/Bereichswechsel): Fokus abgeben, sonst blockiert das Feld die Bewegungstasten.
  feld:HookScript("OnHide", function(self)
    self:ClearFocus()
  end)
  feld:HookScript("OnTextChanged", function(self)
    RH.Sicher("GROB Markt Suche", SucheGeaendert, self)
  end)
  feld:HookScript("OnEditFocusGained", function(self)
    RH.Sicher("GROB Markt Suche", SucheGeaendert, self, false)
  end)
  feld:HookScript("OnEditFocusLost", function(self)
    RH.Sicher("GROB Markt Suche", SucheGeaendert, self, false)
  end)
  feld:HookScript("OnReceiveDrag", function(self)
    RH.Sicher("GROB Markt Ziehen", NimmZiehen, self)
  end)
  feld:HookScript("OnMouseDown", function(self)
    if GetCursorInfo and GetCursorInfo() == "item" then
      RH.Sicher("GROB Markt Ziehen", NimmZiehen, self)
    end
  end)
  return feld
end

-- Eine Textzeile in einer Karte (abgeschnitten mit "…", nie umgebrochen; zu lang: der ganze Text im Tooltip).
local function BaueZeile(eltern, x, y, breite, vorlage)
  local t, h = GB.BaueTippText(eltern, vorlage)
  h:SetPoint("TOPLEFT", eltern, "TOPLEFT", x, y)
  h:SetWidth(breite)
  return t
end

-- Im Kopf (ein Knopf mit dem Item-Tooltip) nur einfache Zeilen; der ganze Text steht im Tooltip des Kopfs.
local function BaueKopfZeile(kopf, y, vorlage)
  local t = GB.BaueText(kopf, vorlage)
  t:SetPoint("TOPLEFT", kopf, "TOPLEFT", 30, y)
  t:SetPoint("TOPRIGHT", kopf, "TOPRIGHT", 0, y)
  if t.SetWordWrap then
    t:SetWordWrap(false)
  end
  return t
end

local function BaueFilter(eltern, gruppen, breite)
  local g = {}
  for _, x in ipairs(gruppen) do
    local wahl = {}
    for _, w in ipairs(x[3]) do
      table.insert(wahl, { schluessel = w, text = T(x[4] .. w) })
    end
    table.insert(g, { schluessel = x[1], titel = T(x[2]), wahl = wahl })
  end
  return GB.BaueFilterLeiste(eltern, g, FilterKlick, { breite = breite })
end

-- Die Liste (Seite /markt): Kacheln, Suchfeld und Filter, Tabelle in einer Karte.
local function BaueListe(p, breite, hoehe)
  local liste = CreateFrame("Frame", nil, p)
  liste:SetAllPoints(p)
  liste.karten = {}
  p.liste = liste
  p.kacheln = GB.BaueKachelReihe(liste, 5, breite, { bezug = liste, x = 0, y = 0 })
  local y = -(KACHEL_HOCH + ABSTAND)
  p.feld = BaueSuchfeld(liste, 0, y)
  p.sortieren = BaueFilter(liste, { { "sortieren", "f_sortieren", SORTIEREN, "s_" }, { "betrifft", "f_betrifft", BETRIFFT, "b_" } },
                           breite - FELD_BREITE - ABSTAND)
  p.sortieren:SetPoint("TOPLEFT", liste, "TOPLEFT", FELD_BREITE + ABSTAND, y - 2)
  y = y - FELD_HOCH - 6
  p.filter = BaueFilter(liste, { { "umsatz", "f_umsatz", UMSATZ, "u_" } }, breite)
  p.filter:SetPoint("TOPLEFT", liste, "TOPLEFT", 0, y)
  -- Kategorie rechts daneben (Lage beim Zeichnen nach der Breite der Umsatz-Leiste); nur, wenn das Paket Itemklassen traegt
  p.kategorie = BaueFilter(liste, { { "kategorie", "f_kategorie", KATEGORIEN, "c_" } }, breite)
  p.kategorie:Hide()
  p.filterY = y
  y = y - FILTER_HOCH - ABSTAND
  local hKarte = hoehe + y
  p.karte = GB.BaueKarte(liste, T("titel_liste"), "", { breite = breite, hoehe = hKarte })
  p.karte:SetPoint("TOPLEFT", liste, "TOPLEFT", 0, y)
  table.insert(liste.karten, p.karte)
  local x, ky, w = GB.KartenInnen(p.karte)
  local zeilen = math.max(1, math.floor((hKarte - GB.KartenHoehe(0) - TAB_KOPF - TAB_FUSS) / ITEM_HOCH))
  p.tabelle = GB.BaueTabelle(p.karte, {
    { titel = T("sp_item"), art = "item" },
    { titel = T("sp_preis"), art = "geld", breite = 84, tipp = T("sp_preis_tipp") },
    { titel = T("sp_gegen"), art = "text", breite = 88, tipp = T("sp_gegen_tipp") },
    { titel = T("sp_angebot"), art = "zahl", breite = 64, tipp = T("sp_angebot_tipp") },
    { titel = T("sp_vpt"), art = "zahl", breite = 100, tipp = T("sp_vpt_tipp") },
    { titel = T("sp_bestand"), art = "zahl", breite = 100, tipp = T("sp_bestand_tipp") },
    { titel = T("sp_betrifft"), art = "text", breite = 96 },
  }, { breite = w, zeilen = zeilen, hoehe = ITEM_HOCH, fussUnten = true, itemMin = 160,
       klick = function(zeile)
         Waehle(zeile.item)
       end,
       beimBlaettern = function(seite)
         zustand.seite = seite
       end })
  p.tabelle:SetPoint("TOPLEFT", p.karte, "TOPLEFT", x, ky)
  p.zeilen = p.tabelle.zeilen          -- fuer Tests und Graphen: die Itemzeilen der Tabelle
  -- die gewaehlte Zeile (zuletzt geoeffnetes Item) leise hervorheben, wie die Seite
  for _, z in ipairs(p.zeilen) do
    z.markiert = z:CreateTexture(nil, "BACKGROUND")
    z.markiert:SetAllPoints(z)
    GB.Faerbe(z.markiert, GB.RGBA(GB.GOLD, 0.12))
    z.markiert:Hide()
  end
  return liste
end

local function BaueProfilKarte(pr, titel, breite, hoehe)
  local k = GB.BaueKarte(pr, T(titel), "", { breite = breite, hoehe = hoehe })
  table.insert(pr.karten, k)
  return k
end

-- Kopf: Icon, Name (Tooltip des Items), Preis jetzt.
local function BaueProfilKopf(pr, x, breite)
  local kopf = CreateFrame("Button", nil, pr)
  kopf:SetPoint("TOPLEFT", pr, "TOPLEFT", x, 0)
  kopf:SetSize(breite, P_KOPF_HOCH)
  kopf.icon = kopf:CreateTexture(nil, "ARTWORK")
  kopf.icon:SetSize(26, 26)
  kopf.icon:SetPoint("TOPLEFT", kopf, "TOPLEFT", 0, 0)
  kopf.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
  kopf.name = BaueKopfZeile(kopf, 0, "GameFontNormal")
  kopf.jetzt = BaueKopfZeile(kopf, -15, "GameFontHighlightSmall")
  kopf:SetScript("OnEnter", function(self)
    if self.item and GameTooltip then
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      if GameTooltip.SetItemByID then
        GameTooltip:SetItemByID(self.item)
      else
        GameTooltip:SetHyperlink("item:" .. self.item)
      end
      local jetzt = self.jetzt:GetText()
      if type(jetzt) == "string" and jetzt ~= "" then
        GB.TippZeile(jetzt, GB.WEISS, true)
      end
      GameTooltip:Show()
    end
  end)
  kopf:SetScript("OnLeave", function()
    if GameTooltip then
      GameTooltip:Hide()
    end
  end)
  return kopf
end

-- Itemseite: Knoepfe und Kopf, Kacheln, links Preisverlauf, Angebot, Tageszeit, rechts Empfehlungen, Bestand, Einstand,
-- Versorgung, Preislage. Die Karten haben feste Breite; Hoehe und Lage setzt das Zeichnen (es stapelt nur, was Daten hat).
local function BaueProfil(p, breite, hoehe)
  local pr = CreateFrame("Frame", nil, p)
  pr:SetAllPoints(p)
  pr:Hide()
  pr.karten = {}
  pr.breite, pr.hoehe = breite, hoehe
  pr.zurueck = GB.BaueAktion(pr, "zurueck", function()
    ProfilZurueck()
  end, P_ZURUECK)
  pr.zurueck:SetPoint("TOPLEFT", pr, "TOPLEFT", 0, -4)
  pr.limit = GB.BaueAktion(pr, "limit_aendern", function(self)
    LimitAendern(self)
  end, P_KNOPF)
  pr.limit:SetPoint("TOPLEFT", pr, "TOPLEFT", breite - P_KNOPF, -4)
  pr.suchen = GB.BaueAktion(pr, "im_ah_suchen", function()
    ImAHSuchen()
  end, P_KNOPF)
  pr.suchen:SetPoint("TOPLEFT", pr, "TOPLEFT", breite - 2 * P_KNOPF - 4, -4)
  -- S18: Knopf "Wowhead" links neben "Im AH suchen", darunter (ueber den Kacheln) das Feld mit der Adresse zum Kopieren
  pr.wowhead = GB.BaueAktion(pr, "wowhead", function(self)
    WowheadKlick(self)
  end, P_WOWHEAD)
  pr.wowhead.text:SetText(T("wowhead"))
  pr.wowhead.pr = pr
  pr.wowhead.grund = T("wowhead_tipp")
  pr.wowhead:SetPoint("TOPLEFT", pr, "TOPLEFT", breite - 2 * P_KNOPF - P_WOWHEAD - 8, -4)
  local box = GB.BaueKarte(pr, T("wowhead_titel"), "", { breite = WOWHEAD_BREITE, hoehe = WOWHEAD_HOCH })
  box:SetPoint("TOPRIGHT", pr, "TOPRIGHT", 0, -(P_KOPF_HOCH + 2))
  box:SetFrameLevel((tonumber(pr:GetFrameLevel()) or 1) + 20)       -- ueber den Kacheln
  local bx, by, bw = GB.KartenInnen(box)
  box.feld = CreateFrame("EditBox", nil, box, "InputBoxTemplate")
  box.feld:SetSize(bw - 8, FELD_HOCH)
  box.feld:SetPoint("TOPLEFT", box, "TOPLEFT", bx + 6, by)
  box.feld:SetAutoFocus(false)
  box.feld:SetMaxLetters(120)
  box.feld:SetScript("OnEscapePressed", function()
    WowheadZu(pr)
  end)
  box.feld:SetScript("OnEnterPressed", function()
    WowheadZu(pr)
  end)
  -- nur zum Kopieren: Tippen stellt die Adresse wieder her und markiert sie
  box.feld:SetScript("OnTextChanged", function(self, vonHand)
    if vonHand and box.adresse and self:GetText() ~= box.adresse then
      self:SetText(box.adresse)
      self:HighlightText()
    end
  end)
  box.feld:SetScript("OnEditFocusGained", function(self)
    self:HighlightText()
  end)
  -- Den Fokus nie festhalten (ein Klick in die Spielwelt loest ihn nicht): nach Strg+C schliessen (Taste C wieder oben, Strg dabei
  -- gedrueckt oder beim Druecken von C gedrueckt gewesen); eine getippte Taste ohne Strg (etwa W zum Loslaufen) schliesst ebenfalls;
  -- verliert das Feld den Fokus auf anderem Weg, geht es zu.
  box.feld:SetScript("OnKeyDown", function(self, taste)
    if taste == "C" and IsControlKeyDown and IsControlKeyDown() then
      box.kopiert = true
    end
  end)
  box.feld:SetScript("OnKeyUp", function(self, taste)
    if taste == "C" and (box.kopiert or (IsControlKeyDown and IsControlKeyDown())) then
      box.kopiert = false
      WowheadZu(pr)
    end
  end)
  box.feld:SetScript("OnChar", function()
    if not (IsControlKeyDown and IsControlKeyDown()) then
      WowheadZu(pr)
    end
  end)
  box.feld:SetScript("OnEditFocusLost", function()
    box.kopiert = false
    if box:IsShown() then
      box:Hide()
    end
  end)
  box.hinweis = BaueZeile(box, bx, by - FELD_HOCH - 4, bw, "GameFontDisableSmall")
  box.hinweis:SetText(T("wowhead_hinweis"))
  -- Versteckt (Kampf, Zurueck, Bereichswechsel): Fokus abgeben, sonst blockiert das Feld die Bewegungstasten.
  box:SetScript("OnHide", function(self)
    self.feld:ClearFocus()
  end)
  pr:HookScript("OnHide", function()
    WowheadZu(pr)
  end)
  pr.wowheadFeld = box
  local kx = P_ZURUECK + ABSTAND
  pr.kopf = BaueProfilKopf(pr, kx, breite - kx - 2 * P_KNOPF - P_WOWHEAD - 8 - ABSTAND)
  pr.kacheln = GB.BaueKachelReihe(pr, 5, breite, { bezug = pr, x = 0, y = -(P_KOPF_HOCH + ABSTAND) })
  pr.oben = P_KOPF_HOCH + ABSTAND + KACHEL_HOCH + ABSTAND
  local rechts = breite - P_LINKS - ABSTAND
  pr.rechtsX, pr.rechtsBreite = P_LINKS + ABSTAND, rechts

  -- Preisverlauf: Linien (blau billigstes Angebot je Tag, grau Markt, gold Limit), Daten links und rechts, Legende
  pr.verlaufKarte = BaueProfilKarte(pr, "t_verlauf", P_LINKS, GB.KartenHoehe(P_GRAPH_HOCH + 4 + 12 + 2 + 12))
  local x, y, w = GB.KartenInnen(pr.verlaufKarte)
  pr.graph = GB.BaueLinienGraph(pr.verlaufKarte, w - P_ACHSE, P_GRAPH_HOCH, { punkte = TAGE, reihen = 3, maus = true, hilfslinien = 3,
                                                                              achse = P_ACHSE })
  pr.graph:SetPoint("TOPLEFT", pr.verlaufKarte, "TOPLEFT", x + P_ACHSE, y)
  pr.graphLeer = GB.BaueLeer(pr.verlaufKarte)
  pr.graphLeer:SetPoint("TOPLEFT", pr.verlaufKarte, "TOPLEFT", x + 4, y - 24)
  pr.graphLeer:SetWidth(w - 8)
  pr.tagVon = GB.BaueText(pr.verlaufKarte, "GameFontHighlightSmall")
  GB.SetzeFarbe(pr.tagVon, GB.GRAU)
  pr.tagVon:SetPoint("TOPLEFT", pr.verlaufKarte, "TOPLEFT", x + P_ACHSE, y - P_GRAPH_HOCH - 4)
  pr.tagVon:SetWidth(80)
  pr.tagBis = GB.BaueText(pr.verlaufKarte, "GameFontHighlightSmall")
  GB.SetzeFarbe(pr.tagBis, GB.GRAU)
  pr.tagBis:SetPoint("TOPLEFT", pr.verlaufKarte, "TOPLEFT", x + w - 80, y - P_GRAPH_HOCH - 4)
  pr.tagBis:SetWidth(80)
  pr.tagBis:SetJustifyH("RIGHT")
  pr.legende = BaueZeile(pr.verlaufKarte, x, y - P_GRAPH_HOCH - 4 - 12 - 2, w, "GameFontDisableSmall")

  -- Angebot: die Preisstufen als Tabelle, Summe in der Fusszeile
  pr.angebotKarte = BaueProfilKarte(pr, "t_angebot", P_LINKS, GB.KartenHoehe(TAB_KOPF + P_STUFEN * ZEILE_HOCH + TAB_FUSS))
  x, y, w = GB.KartenInnen(pr.angebotKarte)
  pr.stufen = GB.BaueTabelle(pr.angebotKarte, {
    { titel = T("sp_je_stueck"), art = "geld", breite = 96, geldart = "genau" },
    { titel = T("sp_limit"), art = "zustand" },
    { titel = T("sp_menge"), art = "zahl", breite = 44 },
    { titel = T("sp_kum"), art = "zahl", breite = 60 },
    { titel = T("sp_kosten_ohne"), art = "geld", breite = 96, geldart = "genau" },
  }, { breite = w, zeilen = P_STUFEN, hoehe = ZEILE_HOCH, fussUnten = true })
  pr.stufen:SetPoint("TOPLEFT", pr.angebotKarte, "TOPLEFT", x, y)

  -- Tageszeit: eine Zeile je Fenster (hoechstens zwei), sonst ein ruhiger Satz
  pr.zeitKarte = BaueProfilKarte(pr, "t_tageszeit", P_LINKS, GB.KartenHoehe(24))
  x, y, w = GB.KartenInnen(pr.zeitKarte)
  pr.zeit = { BaueZeile(pr.zeitKarte, x, y, w), BaueZeile(pr.zeitKarte, x, y - 12, w) }

  -- rechts: Empfehlungen (Auftraege, darunter die Verkaufschance als drei Betraege)
  pr.empKarte = BaueProfilKarte(pr, "t_empfehlungen", rechts, GB.KartenHoehe(TAB_KOPF + P_EMPFEHLUNGEN * ZEILE_HOCH))
  x, y, w = GB.KartenInnen(pr.empKarte)
  pr.emp = GB.BaueTabelle(pr.empKarte, {
    { titel = L["sp_aktion"], art = "aktion" },
    { titel = L["sp_menge"], art = "zahl", breite = 40 },
    { titel = L["sp_grenze"], art = "geld", breite = 98, geldart = "genau", tipp = L["sp_grenze_tipp"] },
    { titel = L["sp_zustand"], art = "zustand", breite = 16, kompakt = true },
  }, { breite = w, zeilen = P_EMPFEHLUNGEN, hoehe = ZEILE_HOCH, blaettern = false })
  pr.emp:SetPoint("TOPLEFT", pr.empKarte, "TOPLEFT", x, y)
  pr.drei = GB.BaueDreiBetraege(pr.empKarte, w)
  pr.empInnen = { x = x, y = y, w = w }

  -- Dein Bestand, Einstand: je zwei bzw. eine Zeile
  pr.bestandKarte = BaueProfilKarte(pr, "t_bestand", rechts, GB.KartenHoehe(24))
  x, y, w = GB.KartenInnen(pr.bestandKarte)
  pr.bestand = { BaueZeile(pr.bestandKarte, x, y, w), BaueZeile(pr.bestandKarte, x, y - 12, w, "GameFontDisableSmall") }
  pr.einstandKarte = BaueProfilKarte(pr, "t_einstand", rechts, GB.KartenHoehe(12))
  x, y, w = GB.KartenInnen(pr.einstandKarte)
  pr.einstand = BaueZeile(pr.einstandKarte, x, y, w)

  -- Versorgung: Vorratsbalken mit Text darunter, dann der Satz zum Verkauf
  pr.versKarte = BaueProfilKarte(pr, "t_versorgung", rechts, GB.KartenHoehe(8 + 3 + 12 + 4 + 12))
  x, y, w = GB.KartenInnen(pr.versKarte)
  pr.vorratWort = GB.BaueText(pr.versKarte, "GameFontDisableSmall")
  GB.SetzeFarbe(pr.vorratWort, GB.GRAU)
  pr.vorratWort:SetPoint("TOPLEFT", pr.versKarte, "TOPLEFT", x, y + 2)
  pr.vorratWort:SetWidth(52)
  pr.balken = GB.BaueBestandBalken(pr.versKarte, w - 56, true)
  pr.balken:SetPoint("TOPLEFT", pr.versKarte, "TOPLEFT", x + 56, y)
  pr.verkaufText = BaueZeile(pr.versKarte, x, y - 27, w, "GameFontDisableSmall")

  -- Preislage: drei Zeilen
  pr.lageKarte = BaueProfilKarte(pr, "t_preislage", rechts, GB.KartenHoehe(3 * 14))
  x, y, w = GB.KartenInnen(pr.lageKarte)
  pr.lage = { BaueZeile(pr.lageKarte, x, y, w), BaueZeile(pr.lageKarte, x, y - 14, w), BaueZeile(pr.lageKarte, x, y - 28, w, "GameFontDisableSmall") }
  return pr
end

local function BaueMarkt(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  local breite, hoehe = Flaeche()
  p.breite, p.hoehe = breite, hoehe
  BaueListe(p, breite, hoehe)
  p.profil = BaueProfil(p, breite, hoehe)
  return p
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Liste
-- ---------------------------------------------------------------------------

local function BetrifftWort(x)
  local k = x.e and x.e.k
  if not k and x.s then
    k = "scan"
  end
  if k and RANG[k] then
    return T("w_" .. k)
  end
  return nil
end

local function TrefferZeile(x)
  local e = x.e
  local tipp = {}
  local preis = nil
  if e and tonumber(e.p) then
    preis = tonumber(e.p)
    table.insert(tipp, TF("tipp_preis", GB.GeldGenau(e.p)))
  elseif x.s then
    preis = { kupfer = x.s.preis, farbe = GB.GRAU }
    table.insert(tipp, TF("scan", GB.GeldGenau(x.s.preis), GB.Wann(x.s.zeit)))
  elseif e and tonumber(e.n) then
    preis = { kupfer = tonumber(e.n), farbe = GB.GRAU }
    table.insert(tipp, TF("markt", GB.Geld(e.n)))
  end
  if e and e.k then
    table.insert(tipp, T("grund_" .. e.k))
  elseif x.s then
    table.insert(tipp, T("grund_scan"))
  end
  local gegen = nil
  if e and tonumber(e.g) then
    gegen = { text = Prozent(e.g), farbe = LageFarbe(e) }
  end
  local vpt = e and tonumber(e.v)
  if vpt and vpt >= 10 then
    vpt = math.floor(vpt + 0.5)
  end
  local bestand = Bestand(x.id)
  return { zellen = { { item = x.id, name = e and e.name }, preis, gegen, e and tonumber(e.a), vpt, bestand, BetrifftWort(x) },
           tipp = tipp, item = x.id }
end

local function ListenKacheln(p, d, liste)
  local mich, scansNur, angeboten, guenstig, teuer, lager = 0, 0, 0, 0, 0, 0
  for _, x in ipairs(liste) do
    local e = x.e
    if e and e.k and e.k ~= "id" then
      mich = mich + 1
    elseif x.s then
      scansNur = scansNur + 1
    end
    if e and (tonumber(e.a) or 0) > 0 then
      angeboten = angeboten + 1
    end
    if e and e.l == "guenstig" then
      guenstig = guenstig + 1
    elseif e and e.l == "teuer" then
      teuer = teuer + 1
    end
    if (e and e.k == "lager") or (Bestand(x.id) or 0) > 0 then
      lager = lager + 1
    end
  end
  if not d and #liste == 0 then
    GB.FuelleKachelReihe(p.kacheln, {})
    return
  end
  local erste = { titel = T("k_betreffen"), wert = GB.Zahl(mich) }
  if zustand.suche ~= "" then
    erste = { titel = T("k_treffer"), wert = GB.Zahl(#liste) }
  end
  if scansNur > 0 then
    erste.klein = TF("k_scans", scansNur)
  end
  GB.FuelleKachelReihe(p.kacheln, {
    erste,
    { titel = T("k_angeboten"), wert = GB.Zahl(angeboten), klein = T("k_angeboten_klein") },
    { titel = T("k_guenstig"), wert = GB.Farbig(GB.GRUEN, GB.Zahl(guenstig)), klein = T("k_gegen_klein"), tipp = T("k_guenstig_tipp") },
    { titel = T("k_teuer"), wert = GB.Farbig(GB.ROT, GB.Zahl(teuer)), klein = T("k_gegen_klein"), tipp = T("k_teuer_tipp") },
    { titel = T("k_lager"), wert = GB.Zahl(lager), klein = T("k_lager_klein"), tipp = T("k_lager_tipp") },
  })
end

local function ZeichneListe(p, d, je)
  p.profil:Hide()
  p.liste:Show()
  local alleKlassen = true
  for _, x in pairs(d and d.items or {}) do
    if type(x) == "table" and tonumber(x.c) then
      alleKlassen = false
      break
    end
  end
  if alleKlassen then
    zustand.kategorie = "alle"         -- Paket ohne Itemklassen: kein Kategorie-Filter, keiner wirkt
  end
  local liste, alle = Treffer(d, je)
  ListenKacheln(p, d, liste)
  GB.FuelleFilterLeiste(p.sortieren, { sortieren = zustand.sortieren, betrifft = zustand.betrifft })
  local bu = GB.FuelleFilterLeiste(p.filter, { umsatz = zustand.umsatz })
  local mitKlasse = false
  for _, x in pairs(d and d.items or {}) do
    if type(x) == "table" and tonumber(x.c) then
      mitKlasse = true
      break
    end
  end
  if mitKlasse then
    p.kategorie:ClearAllPoints()
    p.kategorie:SetPoint("TOPLEFT", p.liste, "TOPLEFT", bu + 12, p.filterY)
    GB.FuelleFilterLeiste(p.kategorie, { kategorie = zustand.kategorie })
    p.kategorie:Show()
  else
    p.kategorie:Hide()
  end
  local titel, verweis = T("titel_liste"), ""
  if zustand.suche ~= "" then
    local gesucht = zustand.suche
    local id = SucheId(gesucht)
    if id then
      gesucht = GB.ItemName(id)
    end
    titel = TF("info_treffer", gesucht, #liste)
  end
  if d and (tonumber(d.stand) or 0) > 0 then
    verweis = TF("marktstand", GB.Wann(d.stand))
  elseif not d then
    verweis = TF("info_scan", #liste)
  end
  GB.FuelleKarte(p.karte, { titel = titel, verweis = verweis })
  local zeilen = {}
  for i = 1, #liste do
    table.insert(zeilen, TrefferZeile(liste[i]))
  end
  local leer = T("leer")
  if zustand.suche ~= "" then
    leer = T("leer_treffer")
  end
  local geladen = GB.FuelleTabelle(p.tabelle, zeilen, { leer = leer, seite = zustand.seite })
  zustand.seite = p.tabelle.seite
  for _, z in ipairs(p.zeilen) do
    if zustand.wahl and z:IsShown() and z.item == zustand.wahl then
      z.markiert:Show()
    else
      z.markiert:Hide()
    end
  end
  return alle and geladen
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Itemseite
-- ---------------------------------------------------------------------------

-- Kopf des Profils: Name und "Preis jetzt" (billigstes Angebot) genau: zu diesem Preis kauft Rob am AH (Review 03.12.2026).
local function ZeichneKopf(pr, d, x, kz)
  local e = x.e
  local kopf = pr.kopf
  kopf.item = x.id
  GB.SetzeIcon(kopf.icon, x.id)
  local name, geladen = GB.ItemName(x.id, (e and e.name) or (kz and kz.name))
  kopf.name:SetText(GB.Farbig(GB.ItemFarbe(x.id, kz and kz.q), name))
  if e and tonumber(e.p) then
    if d and (tonumber(d.stand) or 0) > 0 then
      kopf.jetzt:SetText(TF("jetzt", GB.GeldGenau(e.p), GB.Wann(d.stand)))
    else
      kopf.jetzt:SetText(TF("jetzt_ohne_zeit", GB.GeldGenau(e.p)))
    end
  elseif x.s then
    kopf.jetzt:SetText(TF("jetzt_scan", GB.GeldGenau(x.s.preis), GB.Alter(x.s.zeit)))
  elseif kz and tonumber(kz.preis) then
    kopf.jetzt:SetText(TF("jetzt_ohne_zeit", GB.GeldGenau(kz.preis)))
  else
    kopf.jetzt:SetText(GB.Farbig(GB.GRAU, T("jetzt_keiner")))
  end
  return geladen
end

-- Kacheln der Itemseite: Preis jetzt (genau), gegen 14 Tage, Markt, Angebot, Bestand.
local function ProfilKacheln(pr, x, kz)
  local e = x.e
  local jetzt = { titel = T("pk_jetzt"), wert = "–", klein = T("pk_jetzt_klein") }
  if e and tonumber(e.p) then
    jetzt.wert = GB.GeldGenau(e.p)
  elseif x.s then
    jetzt.wert, jetzt.klein = GB.GeldGenau(x.s.preis), T("pk_jetzt_scan") .. ", " .. GB.Alter(x.s.zeit)
  elseif kz and tonumber(kz.preis) then
    jetzt.wert = GB.GeldGenau(kz.preis)
  end
  local gegen = { titel = T("pk_gegen"), wert = "–" }
  if e and tonumber(e.g) then
    gegen.wert = GB.Farbig(LageFarbe(e), Prozent(e.g))
    if e.l == "guenstig" or e.l == "teuer" then
      gegen.klein = T("lage_" .. e.l)
      gegen.farbe = (e.l == "guenstig" and "gruen") or "rot"
    end
  end
  local markt = { titel = T("pk_markt"), wert = "–", klein = T("pk_markt_klein") }
  if e and tonumber(e.n) then
    markt.wert = GB.Geld(e.n)
  end
  local angebot = { titel = T("pk_angebot"), wert = "–", klein = T("pk_angebot_klein") }
  if e and tonumber(e.a) then
    angebot.wert = GB.Zahl(tonumber(e.a))
  end
  local bestand = { titel = T("pk_bestand"), wert = "–", klein = T("pk_bestand_offen"), tipp = T("bestand_offen") }
  local zahl, _, vorrat = Bestand(x.id)
  if zahl then
    bestand.wert, bestand.klein, bestand.tipp = GB.Zahl(zahl), T("pk_bestand_klein"), nil
    if vorrat then
      bestand.klein = T("pk_bestand_vorrat")
    end
  end
  GB.FuelleKachelReihe(pr.kacheln, { jetzt, gegen, markt, angebot, bestand })
end

-- Preisverlauf: blau die Tageswerte aus marktSuche (Median der stuendlichen Billigstpreise), grau der Markt aus GrobPreisVerlauf, gold
-- das Limit. Ohne Werte ein Satz, welche Beobachtung fehlt.
local function ZeichneGraph(pr, d, x, kz)
  local werte, stunden = {}, {}
  if x.e and d then
    werte, stunden = Verlauf(d, x.id)
  end
  local markt = {}
  if RH.GrobPreisVerlauf and type(RH.GrobPreisVerlauf.Item) == "function" then
    local ok, v = pcall(RH.GrobPreisVerlauf.Item, x.id)
    if ok and type(v) == "table" and type(v.werte) == "table" then
      markt = v.werte
    end
  end
  local limit = kz and tonumber(kz.limit) or nil
  local n, blau, grau, letzter = TAGE, 0, 0, nil
  local tipps = {}
  for i = 1, n do
    local teile = {}
    if type(werte[i]) == "number" then
      blau = blau + 1
      letzter = i
      local t = GB.Geld(werte[i])
      if stunden[i] then
        t = t .. " " .. TF("tag_stunden", stunden[i])
      end
      table.insert(teile, t)
    end
    if type(markt[i]) == "number" then
      grau = grau + 1
      table.insert(teile, TF("tag_markt", GB.Geld(markt[i])))
    end
    if #teile > 0 then
      tipps[i] = TF("tag_tipp", GB.TagText(d and d.ab, i - 1), table.concat(teile, " · "))
    end
  end
  local leer = T("verlauf_ohne")
  if x.s then
    leer = TF("verlauf_ohne_scan", GB.GeldGenau(x.s.preis), GB.Wann(x.s.zeit))
  elseif not x.e then
    leer = T("verlauf_ohne_nie")
  end
  local verweis = ""
  if limit then
    verweis = GB.Farbig(GB.GOLD, TF("limit_linie", GB.GeldGenau(limit)))
  end
  GB.FuelleKarte(pr.verlaufKarte, { verweis = verweis, tipp = T("balken_erklaerung") })
  pr.legende:SetText(T("balken_erklaerung"))
  if blau + grau == 0 then
    GB.ZeichneLinienGraph(pr.graph, { reihen = {} })
    pr.graphLeer:SetText(leer)
    pr.graphLeer:Show()
    pr.tagVon:SetText("")
    pr.tagBis:SetText("")
    return
  end
  if blau == 1 and grau == 0 then
    pr.graphLeer:SetText(TF("ein_wert", GB.Geld(werte[letzter]), GB.TagText(d and d.ab, letzter - 1)))
    pr.graphLeer:Show()
  else
    pr.graphLeer:Hide()
  end
  local reihen = {
    { werte = markt, farbe = { GB.FarbeRGB(GB.GRAU) }, dicke = 1 },
    { werte = werte, farbe = { GB.FarbeRGB(GB.BLAU) }, dicke = 1.5, punkte = true },
  }
  if limit then
    local linie = {}
    for i = 1, n do
      linie[i] = limit
    end
    table.insert(reihen, { werte = linie, farbe = { GB.FarbeRGB(GB.GOLD) }, dicke = 1 })
  end
  GB.ZeichneLinienGraph(pr.graph, { reihen = reihen, n = n, hilfslinien = true, tipps = tipps })
  pr.tagVon:SetText(GB.TagText(d and d.ab, 0))
  if d and d.bis == date("%Y-%m-%d") then
    pr.tagBis:SetText(T("heute"))
  else
    pr.tagBis:SetText(GB.TagText(d and d.ab, n - 1))
  end
end

-- Angebot: Preisstufen mit Menge, kumuliert und Kosten fuer die offene Menge; die erste Stufe ueber dem Limit mit Abstand.
local function ZeichneStufen(pr, x, kz, warten)
  local stufen, quelle, zeit = Stufen(x.id, kz, x.s)
  local limit = kz and tonumber(kz.limit) or nil
  local wunsch = Wunsch(kz)
  local kopf = pr.stufen.kopf[5]
  if kopf then
    if wunsch > 0 then
      kopf:SetText(TF("sp_kosten", wunsch))
    else
      kopf:SetText(T("sp_kosten_ohne"))
    end
  end
  if not stufen then
    GB.FuelleKarte(pr.angebotKarte, { verweis = "" })
    GB.FuelleTabelle(pr.stufen, {}, { leer = GB.Status("fehlt", T("stufen_keine")), fuss = "" })
    return
  end
  GB.FuelleKarte(pr.angebotKarte, { verweis = TF("stufen_kopf", T("quelle_" .. quelle), GB.Alter(zeit)) })
  local zeilen = {}
  local kum, kosten, unter, gedeckt = 0, 0, 0, 0
  local ersteUeber = true
  for i = 1, #stufen do
    local st = stufen[i]
    local vorher = kum
    kum = kum + st.m
    local status = nil
    if limit and st.p <= limit then
      unter = unter + st.m
      status = { status = "ok" }
    elseif limit and ersteUeber then
      status = { status = "nein", text = TF("stufe_ueber", GB.GeldGenau(st.p - limit)) }
      ersteUeber = false
    end
    local kostenZelle = nil
    if wunsch > 0 and vorher < wunsch then
      local n = math.min(st.m, wunsch - vorher)
      kosten = kosten + n * st.p
      gedeckt = gedeckt + n
      kostenZelle = kosten
    end
    table.insert(zeilen, { zellen = { st.p, status, st.m, kum, kostenZelle } })
  end
  local summe = {}
  if wunsch <= 0 then
    table.insert(summe, GB.Farbig(GB.GRAU, T("summe_kein_bedarf")))
  else
    table.insert(summe, TF("summe_wunsch", wunsch, GB.GeldGenau(kosten)))
    if gedeckt < wunsch then
      table.insert(summe, GB.Farbig(GB.GELB, TF("summe_zuwenig", gedeckt, wunsch)))
    end
  end
  if limit then
    table.insert(summe, TF("summe_unter", unter))
  end
  if warten then
    table.insert(summe, GB.Status("warten", T("summe_warten")))
  end
  local fuss = table.concat(summe, " · ")
  GB.FuelleTabelle(pr.stufen, zeilen, { fuss = fuss })
  pr.angebotKarte.tipp = fuss
end

-- Tageszeit (Paket: tooltip[item].zeit = { {von, pz} }): je Fenster vier Stunden, Abweichung in Prozent.
local function ZeichneTageszeit(pr, item)
  local tt = GB.Daten("tooltip")
  local t = type(tt) == "table" and tt[item]
  local fenster = type(t) == "table" and type(t.zeit) == "table" and t.zeit or {}
  local zeilen = {}
  for _, f in ipairs(fenster) do
    local von, pz = type(f) == "table" and tonumber(f.von), type(f) == "table" and tonumber(f.pz)
    if von and pz and pz ~= 0 then
      local wort, farbe = T("tz_teurer"), GB.GELB
      if pz < 0 then
        wort, farbe = T("tz_billiger"), GB.GRUEN
      end
      table.insert(zeilen, GB.Farbig(farbe, TF("tz_zeile", von, von + 4, math.abs(pz), wort)))
    end
  end
  GB.FuelleKarte(pr.zeitKarte, { tipp = T("tz_tipp") })
  pr.zeit[1]:SetText(zeilen[1] or GB.Farbig(GB.GRAU, T("tz_leer")))
  pr.zeit[2]:SetText(zeilen[2] or "")
end

-- Empfehlungen: die Auftraege der Engine (Aktion, Menge, Grenze genau, Zustand; Zweck und Grund im Tooltip), dann die Verkaufschance.
-- Gibt die Hoehe des Inhalts zurueck.
local function ZeichneEmpfehlungen(pr, item, vorrat)
  local zeilen = {}
  for _, a in ipairs(Auftraege(item)) do
    local art = tostring(a.a or "")
    local wort = art
    if AKTION_WORT[art] then
      wort = L["ue_aktion_" .. art]
    end
    local grenze = nil
    if tonumber(a.grenze) and tonumber(a.grenze) > 0 then
      local vor = "≤"
      if art == "einstellen" then
        vor = "≥"
      end
      grenze = { kupfer = tonumber(a.grenze), vor = vor }
    end
    local tipp = {}
    if type(a.zweck) == "string" and a.zweck ~= "" then
      table.insert(tipp, TF("emp_zweck", a.zweck))
    end
    if type(a.grund) == "string" and a.grund ~= "" then
      table.insert(tipp, a.grund)
    end
    local zustandZelle = nil
    if a.beleg ~= nil then
      zustandZelle = { beleg = a.beleg }
    end
    table.insert(zeilen, { zellen = { { wort = wort, symbol = "aktion_" .. art }, tonumber(a.menge), grenze, zustandZelle }, tipp = tipp })
  end
  GB.FuelleTabelle(pr.emp, zeilen, { leer = T("emp_leer") })
  local h = GB.TabellenHoehe(pr.emp)
  local einsatz, erloes, gewinn, wort = nil, nil, nil, nil
  if not vorrat then
    einsatz, erloes, gewinn, wort = Verkauf(item)
  end
  if gewinn then
    local i = pr.empInnen
    pr.drei:ClearAllPoints()
    pr.drei:SetPoint("TOPLEFT", pr.empKarte, "TOPLEFT", i.x, i.y - h - 4)
    GB.FuelleDreiBetraege(pr.drei, einsatz, erloes, gewinn, wort)
    h = h + 4 + 38
  else
    pr.drei:Hide()
  end
  return h
end

local function ZeichneBestand(pr, item)
  local zahl, orte, vorrat = Bestand(item)
  if not zahl then
    pr.bestand[1]:SetText(GB.Farbig(GB.GRAU, T("pk_bestand_offen")))
    pr.bestand[2]:SetText(T("bestand_offen"))
    return
  end
  if vorrat then
    pr.bestand[1]:SetText(TF("bestand_vorrat", zahl))
  else
    pr.bestand[1]:SetText(TF("bestand_gesamt", zahl))
  end
  local teile = {}
  for _, o in ipairs(orte or {}) do
    if type(o) == "table" then
      table.insert(teile, TF("bestand_ort", tostring(o.n or "?"), tonumber(o.t) or 0, tonumber(o.b) or 0))
    end
  end
  pr.bestand[2]:SetText(table.concat(teile, " · "))
end

-- Einstand aus dem Tooltip-Abschnitt (e: je Stueck, nb: null ab), genau: danach entscheidet Rob beim Einstellen.
local function ZeichneEinstand(pr, item)
  local tt = GB.Daten("tooltip")
  local t = type(tt) == "table" and tt[item]
  if type(t) ~= "table" or not tonumber(t.e) then
    return false
  end
  local text = TF("einstand_zeile", GB.GeldGenau(tonumber(t.e)))
  if tonumber(t.nb) then
    text = text .. " · " .. TF("einstand_null", GB.GeldGenau(tonumber(t.nb)))
  end
  pr.einstand:SetText(text)
  return true
end

-- Versorgung: Vorratsbalken (Vorrat wird nie verkauft); ohne Vorrat keine Karte.
local function ZeichneVersorgung(pr, item)
  local x = VorratEintrag(item)
  if not x then
    GB.FuelleBestandBalken(pr.balken, nil)
    return false
  end
  pr.vorratWort:SetText(T("vorrat"))
  GB.FuelleBestandBalken(pr.balken, { da = tonumber(x.bestand) or 0, unterwegs = Gekauft(item), min = x.min, ziel = x.ziel, max = x.max })
  pr.verkaufText:SetText(T("verkauf_vorrat"))
  return true
end

-- Preislage: gegen 14 Tage mit Lage, Markt und Angebot, verkauft je Tag und eigener Scan.
local function ZeichnePreislage(pr, x)
  local e = x.e
  local a = {}
  if e and tonumber(e.g) then
    local wort = TF("gegen", Prozent(e.g))
    if e.l == "guenstig" or e.l == "teuer" then
      wort = wort .. " · " .. T("lage_" .. e.l)
    end
    table.insert(a, GB.Farbig(LageFarbe(e), wort))
  end
  local b = {}
  if e and tonumber(e.n) then
    table.insert(b, TF("markt", GB.Geld(e.n)))
  end
  if e and tonumber(e.a) then
    table.insert(b, TF("angebot", tonumber(e.a)))
  end
  local c = {}
  if e and tonumber(e.v) then
    local v = tonumber(e.v)
    if v >= 10 then
      v = math.floor(v + 0.5)
    end
    table.insert(c, TF("vpt", tostring(v)))
  end
  if x.s then
    table.insert(c, TF("scan", GB.GeldGenau(x.s.preis), GB.Wann(x.s.zeit)))          -- billigster Preis des eigenen Scans: genau
  else
    table.insert(c, T("scan_nie"))
  end
  if e and e.k then
    table.insert(c, T("grund_" .. e.k))
  end
  pr.lage[1]:SetText(table.concat(a, " · "))
  pr.lage[2]:SetText(table.concat(b, " · "))
  pr.lage[3]:SetText(table.concat(c, " · "))
end

-- Karten einer Spalte untereinander: nur die gezeigten, jede mit Abstand; was nicht mehr in die Flaeche passt, bleibt aus.
local function Stapel(pr, x, karten)
  local y = -pr.oben
  for _, k in ipairs(karten) do
    if k.zeigen then
      k:ClearAllPoints()
      k:SetPoint("TOPLEFT", pr, "TOPLEFT", x, y)
      if y - k.hoehe < -pr.hoehe then
        GB.FuelleKarte(k, nil)
      else
        y = y - k.hoehe - ABSTAND
      end
    else
      GB.FuelleKarte(k, nil)
    end
  end
end

local function ZeichneProfil(p, d, x)
  local pr = p.profil
  p.liste:Hide()
  pr:Show()
  local kz, warten = KaufZeile(x.id)
  local geladen = ZeichneKopf(pr, d, x, kz)
  ProfilKacheln(pr, x, kz)

  -- Knoepfe: je Klick genau eine Suche; ohne offenes AH aus, mit Grund im Tooltip
  if not (RH.AH and type(RH.AH.Suche) == "function") then
    GB.SetzeAktion(pr.suchen, false, T("grund_kein_ah"))
  elseif type(RH.AH.Offen) == "function" and not RH.AH.Offen() then
    GB.SetzeAktion(pr.suchen, false, T("grund_ah_zu"))
  else
    GB.SetzeAktion(pr.suchen, true, nil)
  end
  -- S18: Wowhead (nur eine Adresse zum Kopieren); ein anderes Item schliesst das offene Feld
  GB.SetzeAktion(pr.wowhead, WowheadAdresse(x.id) ~= nil, T("wowhead_tipp"))
  if pr.wowheadFeld:IsShown() and pr.wowheadFeld.adresse ~= WowheadAdresse(x.id) then
    WowheadZu(pr)
  end
  pr.limit.ziel = nil
  if type(kz) == "table" and type(kz.teile) == "table" then
    for _, teil in ipairs(kz.teile) do
      if type(teil) == "table" and teil.l and not pr.limit.ziel then
        local liste = teil.l
        if RH.Kauf and type(RH.Kauf.ListenId) == "function" then
          liste = RH.Kauf.ListenId(liste)   -- Rohdaten des Pakets: Zahl -> "L<id>" wie die Listensicht
        end
        pr.limit.ziel = { liste = liste, item = x.id }
      end
    end
  end
  if not pr.limit.ziel then
    GB.SetzeAktion(pr.limit, false, T("grund_kein_limit"))
  elseif not (RH.Grob and type(RH.Grob.Springe) == "function") then
    GB.SetzeAktion(pr.limit, false, T("grund_kein_springen"))
  else
    GB.SetzeAktion(pr.limit, true, nil)
  end

  -- links: Preisverlauf, Angebot, Tageszeit (immer, mit ruhigem Satz ohne Daten)
  GB.FuelleKarte(pr.verlaufKarte, {})
  GB.FuelleKarte(pr.angebotKarte, {})
  GB.FuelleKarte(pr.zeitKarte, {})
  ZeichneGraph(pr, d, x, kz)
  ZeichneStufen(pr, x, kz, warten)
  ZeichneTageszeit(pr, x.id)
  for _, k in ipairs({ pr.verlaufKarte, pr.angebotKarte, pr.zeitKarte }) do
    k.zeigen = true
  end
  Stapel(pr, 0, { pr.verlaufKarte, pr.angebotKarte, pr.zeitKarte })

  -- rechts: Empfehlungen, Dein Bestand, Einstand, Versorgung, Preislage
  local vorrat = ZeichneVersorgung(pr, x.id)
  local hEmp = ZeichneEmpfehlungen(pr, x.id, vorrat)
  GB.FuelleKarte(pr.empKarte, { hoehe = GB.KartenHoehe(hEmp), tipp = T("emp_tipp") })
  ZeichneBestand(pr, x.id)
  GB.FuelleKarte(pr.bestandKarte, {})
  pr.empKarte.zeigen, pr.bestandKarte.zeigen = true, true
  pr.einstandKarte.zeigen = ZeichneEinstand(pr, x.id)
  if pr.einstandKarte.zeigen then
    GB.FuelleKarte(pr.einstandKarte, {})
  end
  pr.versKarte.zeigen = vorrat
  if vorrat then
    GB.FuelleKarte(pr.versKarte, {})
  end
  ZeichnePreislage(pr, x)
  GB.FuelleKarte(pr.lageKarte, {})
  pr.lageKarte.zeigen = true
  Stapel(pr, pr.rechtsX, { pr.empKarte, pr.bestandKarte, pr.einstandKarte, pr.versKarte, pr.lageKarte })
  return geladen
end

-- Ein Sprung aus einem anderen Bereich (RH.Grob.Springe("markt", "suche", { item = 13510 })): Grob.lua uebergibt den Zustand als
-- dritten Wert an zeichne oder haelt ihn fuer RH.Grob.NimmZustand("markt") bereit. Jeder Sprung zaehlt einmal.
local function NimmSprung(sprung)
  if type(sprung) ~= "table" and RH.Grob and type(RH.Grob.NimmZustand) == "function" then
    local ok, z = pcall(RH.Grob.NimmZustand, "markt")
    if ok then
      sprung = z
    end
  end
  if type(sprung) ~= "table" or sprung == letzterSprung then
    return
  end
  letzterSprung = sprung
  local item = tonumber(sprung.item)
  if type(sprung.suche) == "string" then
    zustand.suche = sprung.suche
  end
  if tonumber(sprung.seite) then
    zustand.seite = tonumber(sprung.seite)
  end
  if item and item > 0 then
    zustand.wahl = item
    zustand.profil = item
    zustand.vonSprung = sprung.zurueck ~= true
  else
    zustand.profil = nil
  end
end

local function ZeichneSuche(p, sprung)
  NimmSprung(sprung)
  local d = Paket()
  local je = Scans()
  if zustand.profil then
    return ZeichneProfil(p, d, Eintrag(d, je, zustand.profil))
  end
  return ZeichneListe(p, d, je)
end

-- Der Bereich hat nur den Reiter "suche".
local function ZeichneMarkt(p, reiter, sprung)
  if GB.Kampf() then
    return true
  end
  return ZeichneSuche(p, sprung)
end

-- Fuer "Zurück" aus einem anderen Bereich: der Zustand dieses Bereichs (Suche, Seite, offenes Profil).
if RH.Grob and type(RH.Grob.MeldeZustand) == "function" then
  pcall(RH.Grob.MeldeZustand, "markt", function()
    return { suche = zustand.suche, seite = zustand.seite, item = zustand.profil, zurueck = true }
  end)
end

if RH.GrobBereich then
  RH.GrobBereich("markt", BaueMarkt, ZeichneMarkt)
end
