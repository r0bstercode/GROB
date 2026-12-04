-- RobsHandel, GROB-Bereich "Am AH" (Ein Fenster EF2, doku\GROB-Ein-Fenster-Plan-2026-12-02.md Abschnitt 3.1, Layout Entwurf A in
-- doku\Ein-Fenster-Layouts-2026-12-02.md Abschnitt 2). Grob.lua oeffnet ihn am Auktionshaus angedockt (360 x 480, Inhalt 316 px)
-- und am Briefkasten (Verkaufen, nur wenn postOeffnen an ist).
--
-- Oben die Besuchszeile wie im alten Fenster: Post · Scan · Einstellen · Abgleich (Text und Zeichen, nicht nur Farbe).
-- Reiter:
--  - Kaufen: die eine Kaufliste (RH.Kauf.Liste, KaufLage.lua; Abschnitt "kaufliste" des Pakets). Je Item eine zweizeilige Zeile:
--    Icon (Platzhalter bis der Cache laedt), Name in Qualitaetsfarbe, Lupe "Im AH suchen", Herkunftsmarken (Klick: Liste bearbeiten);
--    darunter "N fehlen", das Angebot ("ab X · 3 von 10 unter Limit"), mein Limit. Klick auf die Zeile klappt sie auf: echte Kosten
--    der Stuecke unter dem Limit, naechste Stufe, je Herkunft Limit und ok, Quelle und Zeit der Preisstufen, Grund der Engine,
--    Knoepfe "Preisverlauf" (Markt-Itemprofil) und "Limit ändern" (Liste). Oben Filter-Chips (je Liste, "Alle anzeigen"), Kopf mit
--    Posten, Summe bzw. Teilsumme, Gold ueber der Reserve, Zurueckgestellte; Knopf "Liste scannen" (RH.AH.Scanne).
--    Sonderfaelle (Layout 2.2): nur ein Teil unter dem Limit, ein Item aus zwei Herkuenften, Gold knapp (Rang und Grund), alter Stand
--    ("zuletzt vor 6 Std."), fehlende Preisstufen (Teilsumme), Zustand nach bestaetigtem Kauf. AH-Suche, abgebrochener Kauf, Scan und
--    Post zaehlen nichts herunter; nur bestaetigte Kaeufe (KaufLage).
--  - Verkaufen: die Zeilen "einstellen" des Pakets (empfehlungen, nur dieser Charakter), Taschen zuerst. Klick auf eine Zeile:
--    RH.AH.BereiteEinstellen (erster Klick, nichts geht ans AH) und eine Bestaetigungsflaeche mit Item, Taschen/reserviert, Menge,
--    Stueckpreis, Summe, Gebuehr; der zweite, ausdrueckliche Klick ruft RH.AH.Einstellen (genau ein AH-Aufruf).
--  - Meine Auktionen: RH.AH.EigeneAuktionen; "Abbrechen" fragt (RH.AH.Abbrechen, erster Aufruf) und bricht erst nach "Ja, abbrechen" ab.
-- Ruhige Aktualisierung: die Auswahl haengt an der Item-ID; solange die Maus ueber der Liste ist, bleibt die Reihenfolge stehen.
-- Kein OnUpdate, kein eigener AH-Aufruf: alles, was mit dem AH spricht, geht ueber RH.AH (AHAktion.lua). Fehlt RH.AH oder RH.Kauf,
-- steht ein ruhiger Satz da.

local _, RH = ...
local GB = RH.GB
local L = RH.L

-- Raster (Seitenflaeche in Grob.lua am AH: 316 x 380; schmal 256; ausserhalb des AH 544 x 380). Alles haengt links und rechts an.
local HOEHE = 380
local CHIPS_Y = -15
local CHIP_HOCH = 18
local CHIPS = 6
local KOPF_Y = -37
local GOLD_Y = -51
local LISTE_Y = -66
local FUSS_HOCH = 20
local ZEILE_HOCH = 30
local DETAIL_HOCH = 13
local AKTION_HOCH = 18
local ZEILEN = 9
local DETAILS = 6
local MARKEN = 2
local ICON = 26
local NAME_X = 30
local BEDARF_BREITE = 52
local LIMIT_BREITE = 58            -- Limitspalte mindestens; ein genaues Limit mit Kupfer macht sie breiter (bis LIMIT_MAX)
local LIMIT_MAX = 112              -- "≤ 1.234g 56s 78c" mit Muenzbildern (~104 px) endet nie mit "…": am Limit fehlt nie das Kupfer
local LUPE = 16
local MARKE_BREITE = 22
local STATUS_BREITE = 120
local SCAN_BREITE = 80
local V_ZEILEN = 9
local V_HOCH = 20
local V_LISTE_Y = -34
local PANEL_Y = -228
local AUKTION_KNOPF = 66
local SCAN_FRISCH = 15 * 60
local POST_FRISCH = 30 * 60
local ABFRAGE_ABSTAND = 10
local ALT_AB = 2 * 3600
local INHALT_BREITE = 316           -- Inhalt am AH (360 - Rand), wenn der Client die Breite nicht nennt

local ARTEN = { vorrat = true, wagen = true, wunsch = true, wette = true }
local QUELLEN = { scan = true, suche = true, markt = true }

-- ---------------------------------------------------------------------------
-- Eigene Texte (de + en), Muster GrobHandeln.lua. Gemeinsame Aktionswoerter kommen aus GrobSprache (L).
-- ---------------------------------------------------------------------------

local DE = {
  besuch_post_ok = "{ok} Post",
  besuch_post_n = "! Post %d",
  besuch_post_offen = "– Post ?",
  besuch_scan_laeuft = "Scan %d/%d …",
  besuch_scan_ok = "{ok} Scan %s",
  besuch_scan_alt = "{alt} Scan %s",
  besuch_scan_keiner = "– Scan",
  besuch_einstellen_n = "! Einstellen %d",
  besuch_einstellen_ok = "{ok} Einstellen",
  besuch_einstellen_leer = "– Einstellen",
  besuch_abgleich_n = "! Abgleich: /reload",
  besuch_abgleich_ok = "{ok} Abgleich",
  tipp_besuch_post = "Post: Abrechnungen am Briefkasten der letzten 30 Minuten",
  tipp_besuch_scan = "Scan: eigener Scan dieser Sitzung (frisch bis 15 Minuten)",
  tipp_besuch_einstellen = "Einstellen: Zeilen zum Einstellen mit Ware in den Taschen",
  tipp_besuch_abgleich = "Abgleich: %d Änderungen warten auf /reload",

  chip_alle = "Alle anzeigen",
  chip_tipp_liste = "%s: %d offen. Klick: nur diese Liste.",
  chip_tipp_alle = "Alle Herkünfte, auch Wetten der Engine.",
  marke_vorrat = "VR",
  marke_wagen = "EZ",
  marke_wunsch = "PB",
  marke_wette = "WE",
  art_vorrat = "Vorrat",
  art_wagen = "Einkaufszettel",
  art_wunsch = "Preisbeobachtung",
  art_wette = "Wette der Engine",

  kopf_posten = "%d Posten",
  kopf_unter = "%d unter Limit",
  kopf_summe = "Summe %s",
  kopf_teilsumme = "Teilsumme %s",
  kopf_gold = "Gold %s · über Reserve %s",
  kopf_gold_ohne = "Gold %s",
  kopf_zurueck = "%d zurückgestellt (%s)",
  kopf_zurueck_ohne = "%d zurückgestellt",
  tipp_summe = "Kosten bis zu deinem Limit über die Preisstufen (nie Menge × billigster Preis).",
  tipp_teilsumme = "Teilsumme: %d Posten ohne Preisstufen fließen nicht ein.",
  tipp_alt = "%d Posten mit Preisstufen älter als 2 Std.",
  tipp_reserve = "Eiserne Reserve %s bleibt unangetastet (Gold aller Charaktere).",
  tipp_stand = "Kaufliste vom %s",
  tipp_zurueck = "Zurückgestellt: nach der Rangfolge würde der Kauf die eiserne Reserve anbrechen. Ein Hinweis, keine Sperre; nichts wird gestrichen.",
  tipp_zurueck_gold = "Zurückgestellt: das Gold reicht nach der Rangfolge nicht. Ein Hinweis, keine Sperre; nichts wird gestrichen.",
  detail_zurueck = "Hinweis, keine Sperre: Kaufen geht trotzdem.",

  zeile_fehlt = "%d fehlt",
  zeile_fehlen = "%d fehlen",
  zeile_offen = "%d offen",
  zeile_fertig = "{ok} fertig",
  angebot_alle = "alle unter Limit · ab %s",
  angebot_teil = "%d/%d unter Limit · ab %s",
  angebot_teil_einem = "%d/%d unter 1 Limit · ab %s",
  angebot_keins = "{nein} 0 von %d unter Limit",
  angebot_keins_preis = "{nein} 0 von %d unter Limit · ab %s",
  angebot_ohne_stufen = "? keine Preisstufen · ab %s",
  angebot_ohne_preis = "? kein Preis bekannt",
  angebot_kein_angebot = "{nein} kein Angebot im AH",
  angebot_ohne_limit = "kein Limit · ab %s",
  angebot_wartet = "wartet: Preis über Limit · ab %s",
  zusatz_live = "live %s",
  zusatz_alt = "{alt} %s",
  gekauft_kommt = "{ok} %d gekauft %s · kommt per Post",
  zeile_erledigt = "{ok} nichts mehr offen",
  limit_eins = "≤ %s",
  limit_mehrere = "%d Limits",
  limit_keins = "kein Limit",
  status_rang = "Rang %d",
  status_bezahlbar = "bezahlbar",
  status_zurueck = "zurückgestellt",
  status_wartet = "wartet: Preis über Limit",
  status_gekauft = "{ok} %d gekauft",
  zgrund_ohne = "Gold reicht nicht",

  detail_kauf = "Kauf jetzt: %d Stück für %s",
  detail_teil = "diese %d kosten %s · %d bleiben offen",
  detail_naechste = "nächste Stufe %s (+%s)",
  detail_teil_zeile = "%s %s: %d offen · %s · %s",
  detail_stufen = "Preisstufen %s (%s, %d Stufen)",
  detail_gekauft = "{ok} %d gekauft %s · kommt per Post · wartet auf Abgleich",
  teil_ok = "{ok} unter Limit",
  teil_ueber = "{nein} über Limit, wartet",
  teil_unklar = "? ohne Preis",
  quelle_scan = "eigener Scan",
  quelle_suche = "deine Suche",
  quelle_markt = "Orderbuch",
  quelle_unbekannt = "Quelle unbekannt",
  tipp_zeile = "Klick: aufklappen · Name oder Lupe: Im AH suchen (AH zu: Markt) · Rechtsklick: Preisverlauf",
  tipp_marke = "%s (%s). Klick: Liste bearbeiten.",
  tipp_marke_ohne = "%s: keine Liste zum Bearbeiten.",

  leer_kauf = "Nichts zu kaufen: die Kaufliste ist leer.",
  leer_filter = "In dieser Liste ist gerade nichts offen.",
  kauf_kommt = "Die Kaufliste braucht KaufLage.lua (kommt mit dem nächsten Addon-Stand).",
  kauf_ohne_paket = "Noch keine Kaufliste vom Programm. /reload holt neue Daten.",
  scan_kommt = "Scannen braucht AHAktion.lua.",
  scan_zu = "Scannen geht nur am offenen Auktionshaus.",
  scan_start = "Scan läuft: %d Items.",
  scan_fertig = "Scan fertig.",
  scan_leer = "Nichts zu scannen.",

  v_kopf = "%d zum Einstellen · %d in den Taschen",
  v_leer = "Nichts einzustellen. Neues kommt mit dem nächsten Abgleich (/reload).",
  v_taschen = "Taschen %d",
  v_fertig = "{ok} eingestellt",
  v_ort_bank = "Bank",
  v_ort_post = "Post",
  v_ort_nicht = "nicht da",
  v_rahmen = "%d × %s–%s",
  v_wahl = "Zeile anklicken: GROB prüft Preis, Menge und Gebühr. Dabei geht noch nichts ans Auktionshaus.",
  v_bestand = "In den Taschen %d · reserviert %d · schon eingestellt %d",
  v_menge = "Einstellen: %d Stück zu je %s",
  v_summe = "Zusammen %s · Gebühr %s · %d Std.",
  v_fremd = "Billigstes fremdes Angebot %s",
  v_knopf_ansehen = "Einstellen ansehen",
  v_knopf_wirklich = "Wirklich einstellen: %d × %s",
  v_knopf_scan = "Preis prüfen (Scan)",
  v_knopf_nein = "Abbrechen",
  v_hinweis = "Der zweite Klick stellt genau diese Auktion ein (gilt %d s).",
  v_abgelaufen = "Bestätigung abgelaufen oder verbraucht: bitte neu ansehen.",
  v_kommt = "Einstellen braucht AHAktion.lua.",
  v_ah_zu = "Einstellen geht nur am offenen Auktionshaus.",
  v_laeuft = "Läuft: warte auf das Auktionshaus …",

  m_kopf = "%d laufende Auktionen",
  m_leer = "Keine laufenden Auktionen (oder noch nicht abgefragt).",
  m_zeile = "%d × %s · %s",
  m_std = "%d Std.",
  m_min = "%d Min.",
  m_knopf = "Abbrechen",
  m_ja = "Ja, abbrechen",
  m_nein = "Nein",
  m_kommt = "Meine Auktionen braucht AHAktion.lua.",
  m_ah_zu = "Eigene Auktionen sieht GROB nur am offenen Auktionshaus.",
  m_unbekannt = "?",

  seite = "%d / %d",
  vor = "›",
  zurueck = "‹",
}

local EN = {
  besuch_post_ok = "{ok} Mail",
  besuch_post_n = "! Mail %d",
  besuch_post_offen = "– Mail ?",
  besuch_scan_laeuft = "Scan %d/%d …",
  besuch_scan_ok = "{ok} Scan %s",
  besuch_scan_alt = "{alt} Scan %s",
  besuch_scan_keiner = "– Scan",
  besuch_einstellen_n = "! Post %d",
  besuch_einstellen_ok = "{ok} Post",
  besuch_einstellen_leer = "– Post",
  besuch_abgleich_n = "! Sync: /reload",
  besuch_abgleich_ok = "{ok} Sync",
  tipp_besuch_post = "Mail: auction mail at the mailbox in the last 30 minutes",
  tipp_besuch_scan = "Scan: your own scan this session (fresh for 15 minutes)",
  tipp_besuch_einstellen = "Post: rows to post with items in your bags",
  tipp_besuch_abgleich = "Sync: %d changes wait for /reload",

  chip_alle = "Show all",
  chip_tipp_liste = "%s: %d open. Click: this list only.",
  chip_tipp_alle = "All origins, including engine bets.",
  marke_vorrat = "SU",
  marke_wagen = "SL",
  marke_wunsch = "PW",
  marke_wette = "BT",
  art_vorrat = "Supply",
  art_wagen = "Shopping list",
  art_wunsch = "Price watch",
  art_wette = "Engine bet",

  kopf_posten = "%d items",
  kopf_unter = "%d under limit",
  kopf_summe = "total %s",
  kopf_teilsumme = "subtotal %s",
  kopf_gold = "Gold %s · above reserve %s",
  kopf_gold_ohne = "Gold %s",
  kopf_zurueck = "%d deferred (%s)",
  kopf_zurueck_ohne = "%d deferred",
  tipp_summe = "Cost up to your limit across the price levels (never amount × cheapest price).",
  tipp_teilsumme = "Partial sum: %d items without price levels are not included.",
  tipp_alt = "%d items with price levels older than 2 h.",
  tipp_reserve = "Iron reserve %s stays untouched (gold of all characters).",
  tipp_stand = "Buy list as of %s",
  tipp_zurueck = "Deferred: by rank order the purchase would break into the iron reserve. A hint, not a lock; nothing is dropped.",
  tipp_zurueck_gold = "Deferred: by rank order the gold is not enough. A hint, not a lock; nothing is dropped.",
  detail_zurueck = "A hint, not a lock: you can still buy.",

  zeile_fehlt = "%d needed",
  zeile_fehlen = "%d needed",
  zeile_offen = "%d open",
  zeile_fertig = "{ok} done",
  angebot_alle = "all under limit · from %s",
  angebot_teil = "%d/%d under limit · from %s",
  angebot_teil_einem = "%d/%d under a limit · from %s",
  angebot_keins = "{nein} 0 of %d under limit",
  angebot_keins_preis = "{nein} 0 of %d under limit · from %s",
  angebot_ohne_stufen = "? no price levels · from %s",
  angebot_ohne_preis = "? no price known",
  angebot_kein_angebot = "{nein} no offer in the AH",
  angebot_ohne_limit = "no limit · from %s",
  angebot_wartet = "waiting: price above limit · from %s",
  zusatz_live = "live %s",
  zusatz_alt = "{alt} %s",
  gekauft_kommt = "{ok} %d bought %s · coming by mail",
  zeile_erledigt = "{ok} nothing left open",
  limit_eins = "≤ %s",
  limit_mehrere = "%d limits",
  limit_keins = "no limit",
  status_rang = "Rank %d",
  status_bezahlbar = "affordable",
  status_zurueck = "deferred",
  status_wartet = "waiting: price above limit",
  status_gekauft = "{ok} %d bought",
  zgrund_ohne = "Not enough gold",

  detail_kauf = "Buy now: %d for %s",
  detail_teil = "these %d cost %s · %d stay open",
  detail_naechste = "next level %s (+%s)",
  detail_teil_zeile = "%s %s: %d open · %s · %s",
  detail_stufen = "Price levels %s (%s, %d levels)",
  detail_gekauft = "{ok} %d bought %s · coming by mail · waiting for sync",
  teil_ok = "{ok} under limit",
  teil_ueber = "{nein} above limit, waiting",
  teil_unklar = "? no price",
  quelle_scan = "own scan",
  quelle_suche = "your search",
  quelle_markt = "order book",
  quelle_unbekannt = "source unknown",
  tipp_zeile = "Click: expand · Name or magnifier: Search AH (AH closed: Market) · Right-click: Price history",
  tipp_marke = "%s (%s). Click: edit list.",
  tipp_marke_ohne = "%s: no list to edit.",

  leer_kauf = "Nothing to buy: the buy list is empty.",
  leer_filter = "Nothing open in this list right now.",
  kauf_kommt = "The buy list needs KaufLage.lua (comes with the next addon version).",
  kauf_ohne_paket = "No buy list from the program yet. /reload fetches new data.",
  scan_kommt = "Scanning needs AHAktion.lua.",
  scan_zu = "Scanning only works at the open auction house.",
  scan_start = "Scanning: %d items.",
  scan_fertig = "Scan done.",
  scan_leer = "Nothing to scan.",

  v_kopf = "%d to post · %d in bags",
  v_leer = "Nothing to post. New rows come with the next sync (/reload).",
  v_taschen = "Bags %d",
  v_fertig = "{ok} posted",
  v_ort_bank = "Bank",
  v_ort_post = "Mail",
  v_ort_nicht = "not here",
  v_rahmen = "%d × %s–%s",
  v_wahl = "Click a row: GROB checks price, amount and fee. Nothing goes to the auction house yet.",
  v_bestand = "In bags %d · reserved %d · already posted %d",
  v_menge = "Post: %d at %s each",
  v_summe = "Total %s · fee %s · %d h",
  v_fremd = "Cheapest other offer %s",
  v_knopf_ansehen = "Review posting",
  v_knopf_wirklich = "Really post: %d × %s",
  v_knopf_scan = "Check price (scan)",
  v_knopf_nein = "Cancel",
  v_hinweis = "The second click posts exactly this auction (valid %d s).",
  v_abgelaufen = "Confirmation expired or used: please review again.",
  v_kommt = "Posting needs AHAktion.lua.",
  v_ah_zu = "Posting only works at the open auction house.",
  v_laeuft = "Running: waiting for the auction house …",

  m_kopf = "%d running auctions",
  m_leer = "No running auctions (or not queried yet).",
  m_zeile = "%d × %s · %s",
  m_std = "%d h left",
  m_min = "%d min left",
  m_knopf = "Cancel",
  m_ja = "Yes, cancel",
  m_nein = "No",
  m_kommt = "My auctions needs AHAktion.lua.",
  m_ah_zu = "GROB sees your auctions only at the open auction house.",
  m_unbekannt = "?",

  seite = "%d / %d",
  vor = "›",
  zurueck = "‹",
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
  return GB.Symbole(t)        -- "{ok}" usw. werden Texturen (die Spielschrift hat keine Haken); nur fuer Fenstertexte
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
-- Kleine Helfer
-- ---------------------------------------------------------------------------

-- Geld (Geldregel D-G3, GrobBausteine.lua): Wonach Rob am AH handelt, steht bis aufs Kupfer da (GB.GeldGenau: Limit, Preisstufe,
-- Kosten eines Kaufs, Einstellpreis, Gebuehr, Preisrahmen, eigene Auktion). Der guenstigste Preis im Angebot folgt der Regel (GB.Geld,
-- unter 1 g genau); die Summen im Kopf sind Kennzahlen und stehen kurz (GB.Kurz, ab 100 g ganzes Gold).

local function Jetzt()
  if GetTime then
    return GetTime()
  end
  return time()
end

local function Text(v)
  if type(v) == "string" and v ~= "" then
    return v
  end
  return nil
end

local function Offen(r)
  return math.max(0, tonumber(r.offenJetzt) or tonumber(r.bedarf) or 0)
end

local function Unter(r)
  local u = tonumber(r.unterJetzt)
  if u == nil then
    return nil
  end
  return math.max(0, math.min(u, Offen(r)))
end

local function Limit(r)
  return tonumber(r.limitJetzt) or tonumber(r.limit)
end

local function Preis(r)
  return tonumber(r.preisJetzt) or tonumber(r.preis)
end

local function Stufen(r)
  if type(r.stufenJetzt) == "table" then
    return r.stufenJetzt
  end
  if type(r.stufen) == "table" and #r.stufen > 0 then
    return r.stufen
  end
  return nil
end

local function Teile(r)
  if type(r.teile) == "table" then
    return r.teile
  end
  return {}
end

local function Gekauft(r)
  local n = tonumber(r.gekauft)
  if n == nil and RH.Kauf and RH.Kauf.Gekauft then
    local ok, m = pcall(RH.Kauf.Gekauft, r.item)
    if ok then
      n = tonumber(m)
    end
  end
  return math.max(0, n or 0)
end

-- Alter der Preisstufen in Sekunden (nil: unbekannt) und ob es eine Messung dieser Sitzung ist.
local function Alter(r)
  if RH.Kauf and RH.Kauf.Alter then
    local ok, sek, _, live = pcall(RH.Kauf.Alter, r)
    if ok then
      return tonumber(sek), live == true
    end
  end
  local z = tonumber(r.zeitJetzt) or tonumber(r.bz)
  if not z then
    return nil, false
  end
  return math.max(0, time() - z), r.live == true
end

local function AlterText(sek)
  if RH.Kauf and RH.Kauf.AlterText then
    local ok, t = pcall(RH.Kauf.AlterText, sek)
    if ok and type(t) == "string" then
      return t
    end
  end
  return GB.Dauer(sek)
end

local function ZeitDerStufen(r)
  return tonumber(r.zeitJetzt) or tonumber(r.bz)
end

-- Erstes UTF-8-Zeichen eines Worts.
local function Erstes(w)
  return string.match(w, "^[%z\1-\127\194-\244][\128-\191]*") or ""
end

-- Herkunftsmarke aus dem Listennamen ("Rohstoff-Offensive Raidstart" -> "RR", "Raidvorrat" -> "RA"); ohne Namen nach der Art.
local function Marke(t)
  local n = Text(t.n) or ""
  n = string.gsub(n, "^[^:]*:%s*", "")
  local woerter = {}
  for w in string.gmatch(n, "[%w\128-\255]+") do
    table.insert(woerter, w)
  end
  local m = ""
  if #woerter >= 2 then
    m = Erstes(woerter[1]) .. Erstes(woerter[2])
  elseif #woerter == 1 then
    local a = Erstes(woerter[1])
    m = a .. Erstes(string.sub(woerter[1], #a + 1))
  end
  if m == "" then
    if ARTEN[t.art] then
      return T("marke_" .. t.art)
    end
    return "?"
  end
  return string.upper(m)
end

local function ArtName(art)
  if ARTEN[art] then
    return T("art_" .. art)
  end
  return tostring(art or "")
end

-- Die verschiedenen Herkuenfte einer Zeile (je Liste eine, ohne Liste je Art eine), in der Reihenfolge der Teile.
local function Herkuenfte(r)
  local aus, schon = {}, {}
  local teile = Teile(r)
  for i = 1, #teile do
    local t = teile[i]
    if type(t) == "table" then
      local schluessel = t.l
      if schluessel == nil then
        schluessel = "art:" .. tostring(t.art)
      end
      if not schon[schluessel] then
        schon[schluessel] = true
        table.insert(aus, t)
      end
    end
  end
  return aus
end

-- Verschiedene Limits unter den Teilen (fuer "2 Limits").
local function Limits(r)
  local aus, schon = {}, {}
  local teile = Teile(r)
  for i = 1, #teile do
    local l = type(teile[i]) == "table" and tonumber(teile[i].limit)
    if l and not schon[l] then
      schon[l] = true
      table.insert(aus, l)
    end
  end
  return aus
end

-- Breite eines Texts: gemessen vom Client, sonst geschaetzt.
local function Breite(fs, text)
  fs:SetText(text)
  local w = nil
  if fs.GetUnboundedStringWidth then
    w = fs:GetUnboundedStringWidth()
  elseif fs.GetStringWidth then
    w = fs:GetStringWidth()
  end
  w = tonumber(w)
  if not w or w <= 0 then
    w = GB.TextBreite(fs)                  -- geschaetzt: Farbcodes zaehlen nicht, ein Muenzbild wie zwei Zeichen
  end
  return w
end

local function Plane()
  if RH.Grob and RH.Grob.Plane then
    RH.Grob.Plane()
  elseif RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

local function AHOffen()
  if RH.AH and RH.AH.Offen then
    local ok, ja = pcall(RH.AH.Offen)
    return ok and ja == true
  end
  return RH.ahOffen == true
end

local function ItemKlick(k, item)
  if not item then
    return
  end
  k.auswahl = item
  local ok, grund = true, nil
  if RH.Grob and RH.Grob.ItemKlick then
    ok, grund = RH.Grob.ItemKlick(item)
  end
  if ok == false and type(grund) == "string" then
    k.meldungText = grund
  else
    k.meldungText = nil
  end
  Plane()
end

local function Preisverlauf(item)
  if item and RH.Grob and RH.Grob.Springe then
    RH.Grob.Springe("markt", "suche", { item = item })
  end
end

local function ZurListe(t, item)
  if t and t.l ~= nil and RH.Grob and RH.Grob.Springe then
    RH.Grob.Springe("listen", "listen_uebersicht", { liste = t.l, auswahl = item, item = item, bearbeiten = true })
  end
end

-- Tooltip: das Item (wenn es eine Nummer hat), darunter die Zeilen.
local function ZeichneTipp(f, item, zeilen)
  if not GameTooltip then
    return
  end
  GameTooltip:SetOwner(f, "ANCHOR_RIGHT")
  if item then
    if GameTooltip.SetItemByID then
      GameTooltip:SetItemByID(item)
    else
      GameTooltip:SetHyperlink("item:" .. item)
    end
  end
  for i = 1, #(zeilen or {}) do
    if type(zeilen[i]) == "string" and zeilen[i] ~= "" then
      GB.TippZeile(zeilen[i], GB.WEISS, true)
    end
  end
  GameTooltip:Show()
end

local function VersteckeTipp()
  if GameTooltip then
    GameTooltip:Hide()
  end
end

-- ---------------------------------------------------------------------------
-- Besuchszeile (wie Kopfzeile in Fenster.lua): Post · Scan · Einstellen · Abgleich
-- ---------------------------------------------------------------------------

local function TaschenZahl(item)
  local zaehle = (C_Item and C_Item.GetItemCount) or GetItemCount
  if type(zaehle) ~= "function" or not item then
    return nil
  end
  local ok, n = pcall(zaehle, item)
  if ok then
    return tonumber(n)
  end
  return nil
end

local function SchonEingestellt(e)
  local db = RobsHandelDB
  local z = type(db) == "table" and type(db.zustand) == "table" and e.id ~= nil and db.zustand[e.id]
  if type(z) == "table" then
    return tonumber(z.menge) or 0
  end
  return 0
end

-- Zeilen "einstellen" fuer diesen Charakter; Taschen zuerst, dann woanders, dann fertig (wie OrdneNachLage im alten Fenster).
local function EinstellZeilen()
  local liste = GB.Daten("empfehlungen")
  local ich = RH.Name and RH.Name() or nil
  local gruppen = { {}, {}, {} }
  if type(liste) ~= "table" then
    return {}
  end
  for i = 1, #liste do
    local e = liste[i]
    if type(e) == "table" and e.aktion == "einstellen" and tonumber(e.item) and (e.charakter == nil or e.charakter == ich) then
      local schon = SchonEingestellt(e)
      local taschen = TaschenZahl(tonumber(e.item))
      local lage = { e = e, taschen = taschen, schon = schon }
      if schon >= (tonumber(e.menge) or 1) then
        lage.art = "fertig"
        table.insert(gruppen[3], lage)
      elseif taschen == nil or taschen > 0 then
        lage.art = "taschen"
        table.insert(gruppen[1], lage)
      else
        lage.art = "woanders"
        table.insert(gruppen[2], lage)
      end
    end
  end
  local aus = {}
  for g = 1, 3 do
    for i = 1, #gruppen[g] do
      table.insert(aus, gruppen[g][i])
    end
  end
  return aus
end

local function Besuch()
  local marken, tipp = {}, {}
  local jetzt = time()
  local db = RobsHandelDB
  local post = type(db) == "table" and type(db.post) == "table" and RH.Name and db.post[RH.Name() or "?"]
  if type(post) == "table" and jetzt - (tonumber(post.zeit) or 0) < POST_FRISCH then
    local n = (tonumber(post.verkauft) or 0) + (tonumber(post.gekauft) or 0) + (tonumber(post.zurueck) or 0)
    if n == 0 then
      table.insert(marken, GB.Farbig(GB.GRUEN, T("besuch_post_ok")))
    else
      table.insert(marken, GB.Farbig(GB.GELB, TF("besuch_post_n", n)))
    end
  else
    table.insert(marken, GB.Farbig(GB.GRAU, T("besuch_post_offen")))
  end
  table.insert(tipp, T("tipp_besuch_post"))

  local s = RH.scan
  local neueste = nil
  if type(s) == "table" and type(s.ergebnis) == "table" then
    for _, e in pairs(s.ergebnis) do
      local z = type(e) == "table" and tonumber(e.zeit)
      if z and (not neueste or z > neueste) then
        neueste = z
      end
    end
  end
  if type(s) == "table" and s.laeuft then
    table.insert(marken, GB.Farbig(GB.GELB, TF("besuch_scan_laeuft", tonumber(s.fertig) or 0, tonumber(s.gesamt) or 0)))
  elseif neueste and jetzt - neueste <= SCAN_FRISCH then
    table.insert(marken, GB.Farbig(GB.GRUEN, TF("besuch_scan_ok", GB.Wann(neueste))))
  elseif neueste then
    table.insert(marken, GB.Farbig(GB.GELB, TF("besuch_scan_alt", GB.Wann(neueste))))
  else
    table.insert(marken, GB.Farbig(GB.GRAU, T("besuch_scan_keiner")))
  end
  table.insert(tipp, T("tipp_besuch_scan"))

  local zeilen = EinstellZeilen()
  local bereit = 0
  for i = 1, #zeilen do
    if zeilen[i].art == "taschen" and (zeilen[i].taschen or 0) > 0 then
      bereit = bereit + 1
    end
  end
  if bereit > 0 then
    table.insert(marken, GB.Farbig(GB.GELB, TF("besuch_einstellen_n", bereit)))
  elseif #zeilen > 0 then
    table.insert(marken, GB.Farbig(GB.GRUEN, T("besuch_einstellen_ok")))
  else
    table.insert(marken, GB.Farbig(GB.GRAU, T("besuch_einstellen_leer")))
  end
  table.insert(tipp, T("tipp_besuch_einstellen"))

  local neu = (type(db) == "table" and tonumber(db.nr) or 0) - (tonumber(RH.nrBeimLaden) or 0)
  if neu > 0 then
    table.insert(marken, GB.Farbig(GB.GELB, T("besuch_abgleich_n")))
  else
    table.insert(marken, GB.Farbig(GB.GRUEN, T("besuch_abgleich_ok")))
  end
  table.insert(tipp, TF("tipp_besuch_abgleich", math.max(0, neu)))
  return table.concat(marken, "   "), tipp
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal)
-- ---------------------------------------------------------------------------

-- Unsichtbare Flaeche mit Tooltip (Kopfzeilen).
local function BaueTippFlaeche(eltern)
  local f = CreateFrame("Frame", nil, eltern)
  f:EnableMouse(true)
  f:SetScript("OnEnter", function(self)
    RH.Sicher("GROB AH Tooltip", ZeichneTipp, self, nil, self.tipp)
  end)
  f:SetScript("OnLeave", VersteckeTipp)
  return f
end

local function BaueBlaettern(k, y, klick)
  k.vor = GB.BaueKnopf(k, 24, FUSS_HOCH - 2, function()
    klick(1)
  end)
  k.vor:SetPoint("BOTTOMRIGHT", k, "BOTTOMRIGHT", 0, y)
  k.vor.text:SetText(T("vor"))
  k.seiteText = GB.BaueText(k, "GameFontHighlightSmall")
  k.seiteText:SetPoint("RIGHT", k.vor, "LEFT", -4, 0)
  k.zurueckKnopf = GB.BaueKnopf(k, 24, FUSS_HOCH - 2, function()
    klick(-1)
  end)
  k.zurueckKnopf:SetPoint("RIGHT", k.seiteText, "LEFT", -4, 0)
  k.zurueckKnopf.text:SetText(T("zurueck"))
  k.vor:Hide()
  k.zurueckKnopf:Hide()
  k.meldung = GB.BaueLeer(k)
  k.meldung:SetPoint("BOTTOMLEFT", k, "BOTTOMLEFT", 2, y + 4)
  k.meldung:SetPoint("RIGHT", k.zurueckKnopf, "LEFT", -6, 0)
  if k.meldung.SetWordWrap then
    k.meldung:SetWordWrap(false)
  end
end

local function MausDa(k)
  k.maus = true
end

local function MausWeg(k)
  k.maus = false
  RH.Spaeter(0.15, function()
    if not k.maus and k.neuNachMaus then
      k.neuNachMaus = false
      Plane()
    end
  end)
end

local function BaueKaufZeile(k)
  local z = CreateFrame("Button", nil, k)
  z:SetHeight(ZEILE_HOCH)
  if z.RegisterForClicks then
    z:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  end
  z.wahl = z:CreateTexture(nil, "BACKGROUND")
  z.wahl:SetAllPoints(z)
  GB.Faerbe(z.wahl, GB.RGBA(GB.GOLD, 0.12))
  z.wahl:Hide()
  local hell = z:CreateTexture(nil, "HIGHLIGHT")
  hell:SetAllPoints(z)
  GB.Faerbe(hell, GB.RGBA(GB.WEISS, 0.06))
  z.icon = z:CreateTexture(nil, "ARTWORK")
  z.icon:SetSize(ICON, ICON)
  z.icon:SetPoint("TOPLEFT", z, "TOPLEFT", 0, -2)
  z.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)

  z.marken = {}
  for i = 1, MARKEN do
    local m = CreateFrame("Button", nil, z)
    m:SetSize(MARKE_BREITE, 14)
    local grund = m:CreateTexture(nil, "BACKGROUND")
    grund:SetAllPoints(m)
    GB.Faerbe(grund, GB.RGBA(GB.GOLD, 0.15))
    m.text = m:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
    GB.SetzeFarbe(m.text, GB.GOLD)
    m.text:SetPoint("CENTER", m, "CENTER", 0, 0)
    m:SetScript("OnClick", function(self)
      k.auswahl = z.item                -- Zurueck kommt auf diese Zeile
      RH.Sicher("GROB AH Marke", ZurListe, self.teil, z.item)
    end)
    m:SetScript("OnEnter", function(self)
      MausDa(k)
      RH.Sicher("GROB AH Tooltip", ZeichneTipp, self, nil, { self.tipp })
    end)
    m:SetScript("OnLeave", function()
      VersteckeTipp()
      MausWeg(k)
    end)
    m:Hide()
    z.marken[i] = m
  end
  z.lupe = CreateFrame("Button", nil, z)
  z.lupe:SetSize(LUPE, LUPE)
  local glas = z.lupe:CreateTexture(nil, "ARTWORK")
  glas:SetAllPoints(z.lupe)
  glas:SetTexture("Interface\\Common\\UI-Searchbox-Icon")
  z.lupe:SetScript("OnClick", function()
    RH.Sicher("GROB AH Lupe", ItemKlick, k, z.item)
  end)
  z.lupe:SetScript("OnEnter", function(self)
    MausDa(k)
    RH.Sicher("GROB AH Tooltip", ZeichneTipp, self, nil, { L["aktion_im_ah_suchen"] })
  end)
  z.lupe:SetScript("OnLeave", function()
    VersteckeTipp()
    MausWeg(k)
  end)
  z.status = z:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  z.status:SetJustifyH("RIGHT")
  z.status:SetWidth(STATUS_BREITE)
  if z.status.SetWordWrap then
    z.status:SetWordWrap(false)
  end
  z.name = z:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  z.name:SetPoint("TOPLEFT", z, "TOPLEFT", NAME_X, -3)
  z.name:SetPoint("RIGHT", z.status, "LEFT", -4, 0)
  z.name:SetJustifyH("LEFT")
  if z.name.SetWordWrap then
    z.name:SetWordWrap(false)
  end
  -- Klickflaeche ueber Icon und Name: Im AH suchen
  z.namensKnopf = CreateFrame("Button", nil, z)
  z.namensKnopf:SetPoint("TOPLEFT", z, "TOPLEFT", 0, 0)
  z.namensKnopf:SetPoint("BOTTOMRIGHT", z.name, "BOTTOMRIGHT", 0, -2)
  z.namensKnopf:SetScript("OnClick", function()
    RH.Sicher("GROB AH Name", ItemKlick, k, z.item)
  end)
  z.namensKnopf:SetScript("OnEnter", function()
    MausDa(k)
    RH.Sicher("GROB AH Tooltip", ZeichneTipp, z, z.item, z.tipp)
  end)
  z.namensKnopf:SetScript("OnLeave", function()
    VersteckeTipp()
    MausWeg(k)
  end)
  -- kleiner Preisgraph am Ende des Namens, links vom Status (FuelleKaufZeile zeigt ihn nur, wenn der Name daneben ganz Platz hat)
  z.spark = GB.BaueSparkline(z, GB.SPARK_BREITE, GB.SPARK_HOEHE)
  z.spark:SetPoint("TOPRIGHT", z.status, "TOPLEFT", -4, 2)
  z.spark.klickZiel = z.namensKnopf
  z.spark.mausDa = function()
    MausDa(k)
  end
  z.spark.mausWeg = function()
    MausWeg(k)
  end

  z.bedarf = z:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  z.bedarf:SetPoint("TOPLEFT", z, "TOPLEFT", NAME_X, -17)
  z.bedarf:SetWidth(BEDARF_BREITE)
  z.bedarf:SetJustifyH("LEFT")
  z.limit = z:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  z.limit:SetPoint("TOPRIGHT", z, "TOPRIGHT", 0, -17)
  z.limit:SetWidth(LIMIT_BREITE)
  z.limit:SetJustifyH("RIGHT")
  z.angebot = z:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  z.angebot:SetPoint("TOPLEFT", z, "TOPLEFT", NAME_X + BEDARF_BREITE + 4, -17)
  z.angebot:SetPoint("RIGHT", z.limit, "LEFT", -4, 0)
  z.angebot:SetJustifyH("LEFT")
  for _, fs in ipairs({ z.bedarf, z.limit, z.angebot }) do
    if fs.SetWordWrap then
      fs:SetWordWrap(false)
    end
  end

  z.details = {}
  for i = 1, DETAILS do
    local d = z:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    d:SetPoint("TOPLEFT", z, "TOPLEFT", NAME_X + 6, -ZEILE_HOCH - (i - 1) * DETAIL_HOCH)
    d:SetPoint("RIGHT", z, "RIGHT", -2, 0)
    d:SetJustifyH("LEFT")
    if d.SetWordWrap then
      d:SetWordWrap(false)
    end
    d:Hide()
    z.details[i] = d
  end
  z.verlauf = GB.BaueKnopf(z, 96, AKTION_HOCH - 2, function()
    Preisverlauf(z.item)
  end)
  z.verlauf.text:SetText(L["aktion_preisverlauf"])
  z.verlauf:Hide()
  z.limitKnopf = GB.BaueKnopf(z, 96, AKTION_HOCH - 2, function()
    k.auswahl = z.item
    ZurListe(z.listenTeil, z.item)
  end)
  z.limitKnopf.text:SetText(L["aktion_limit_aendern"])
  z.limitKnopf:Hide()

  z:SetScript("OnClick", function(self, taste)
    RH.Sicher("GROB AH Zeile", function()
      if not self.item then
        return
      end
      local strg = IsControlKeyDown and IsControlKeyDown()
      if taste == "RightButton" or strg then
        Preisverlauf(self.item)
        return
      end
      k.auswahl = self.item
      if k.offen == self.item then
        k.offen = nil
      else
        k.offen = self.item
      end
      k.zeigeAuswahl = true
      if RH.GrobZeichne then
        RH.GrobZeichne()
      end
    end)
  end)
  z:SetScript("OnEnter", function(self)
    MausDa(k)
    RH.Sicher("GROB AH Tooltip", ZeichneTipp, self, self.item, self.tipp)
  end)
  z:SetScript("OnLeave", function()
    VersteckeTipp()
    MausWeg(k)
  end)
  z:Hide()
  return z
end

local function BaueKaufen(p)
  local k = CreateFrame("Frame", nil, p)
  k:SetAllPoints(p)
  k:Hide()
  k.chips = {}
  for i = 1, CHIPS do
    local c = GB.BaueKnopf(k, 60, CHIP_HOCH, function(self)
      k.filter = self.filter
      k.seite = 1
      k.zeigeAuswahl = true
      if RH.GrobZeichne then
        RH.GrobZeichne()
      end
    end)
    c:SetScript("OnEnter", function(self)
      RH.Sicher("GROB AH Tooltip", ZeichneTipp, self, nil, { self.tipp })
    end)
    c:SetScript("OnLeave", VersteckeTipp)
    c:Hide()
    k.chips[i] = c
  end
  k.mess = GB.BaueText(k, "GameFontHighlightSmall")        -- nur zum Messen von Chip-Texten
  k.mess:Hide()

  k.scan = GB.BaueKnopf(k, SCAN_BREITE, 16, function()
    RH.Sicher("GROB AH Scan", function()
      k.scanKlick()
    end)
  end)
  k.scan:SetPoint("TOPRIGHT", k, "TOPRIGHT", 0, KOPF_Y + 2)
  k.scan.text:SetText(L["aktion_liste_scannen"])
  local rand = k.scan:CreateTexture(nil, "BACKGROUND")
  rand:SetAllPoints(k.scan)
  GB.Faerbe(rand, GB.RGBA(GB.GOLD, 0.12))

  k.kopf = GB.BaueText(k, "GameFontHighlightSmall")
  k.kopf:SetPoint("TOPLEFT", k, "TOPLEFT", 0, KOPF_Y)
  k.kopf:SetPoint("RIGHT", k.scan, "LEFT", -4, 0)
  k.gold = GB.BaueText(k, "GameFontHighlightSmall")
  k.gold:SetPoint("TOPLEFT", k, "TOPLEFT", 0, GOLD_Y)
  k.gold:SetPoint("RIGHT", k, "RIGHT", 0, 0)
  for _, fs in ipairs({ k.kopf, k.gold }) do
    if fs.SetWordWrap then
      fs:SetWordWrap(false)
    end
  end
  k.kopfTipp = BaueTippFlaeche(k)
  k.kopfTipp:SetPoint("TOPLEFT", k, "TOPLEFT", 0, KOPF_Y + 1)
  k.kopfTipp:SetPoint("BOTTOMRIGHT", k.gold, "BOTTOMRIGHT", -SCAN_BREITE - 4, -1)

  k.zeilen = {}
  for i = 1, ZEILEN do
    local z = BaueKaufZeile(k)
    z:SetPoint("LEFT", k, "LEFT", 0, 0)
    z:SetPoint("RIGHT", k, "RIGHT", 0, 0)
    k.zeilen[i] = z
  end
  k.leer = GB.BaueLeer(k)
  k.leer:SetPoint("TOPLEFT", k, "TOPLEFT", 4, LISTE_Y - 6)
  k.leer:SetPoint("RIGHT", k, "RIGHT", -4, 0)
  BaueBlaettern(k, 0, function(schritt)
    k.blaettern = schritt
    k.zeigeAuswahl = false
    if RH.GrobZeichne then
      RH.GrobZeichne()
    end
  end)
  k.seite = 1
  return k
end

local function BaueListenZeile(eltern, breiteKnopf, klick)
  local z = GB.BaueItemZeile(eltern, 100, V_HOCH)
  z.rechts:ClearAllPoints()
  if breiteKnopf then
    z.knopf = GB.BaueKnopf(z, breiteKnopf, V_HOCH - 4, function()
      klick(z)
    end)
    z.knopf:SetPoint("RIGHT", z, "RIGHT", 0, 0)
    local rand = z.knopf:CreateTexture(nil, "BACKGROUND")
    rand:SetAllPoints(z.knopf)
    GB.Faerbe(rand, GB.RGBA(GB.GOLD, 0.12))
    z.rechts:SetPoint("RIGHT", z.knopf, "LEFT", -6, 0)
  else
    z.rechts:SetPoint("RIGHT", z, "RIGHT", -4, 0)
    z:SetScript("OnClick", function()
      RH.Sicher("GROB AH Zeile", klick, z)
    end)
  end
  return z
end

local function BauePanel(eltern)
  local f = CreateFrame("Frame", nil, eltern)
  f:SetPoint("TOPLEFT", eltern, "TOPLEFT", 0, PANEL_Y)
  f:SetPoint("BOTTOMRIGHT", eltern, "BOTTOMRIGHT", 0, FUSS_HOCH + 2)
  local grund = f:CreateTexture(nil, "BACKGROUND")
  grund:SetAllPoints(f)
  GB.Faerbe(grund, GB.RGBA(GB.WEISS, 0.04))
  f.text = GB.BaueText(f, "GameFontHighlightSmall")
  f.text:SetPoint("TOPLEFT", f, "TOPLEFT", 4, -4)
  f.text:SetPoint("RIGHT", f, "RIGHT", -4, 0)
  f.ja = GB.BaueKnopf(f, 200, 20, function()
    if f.jaKlick then
      RH.Sicher("GROB AH Ja", f.jaKlick)
    end
  end)
  f.ja:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", 4, 4)
  local rand = f.ja:CreateTexture(nil, "BACKGROUND")
  rand:SetAllPoints(f.ja)
  GB.Faerbe(rand, GB.RGBA(GB.GOLD, 0.25))
  f.nein = GB.BaueKnopf(f, 80, 20, function()
    if f.neinKlick then
      RH.Sicher("GROB AH Nein", f.neinKlick)
    end
  end)
  f.nein:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -4, 4)
  f.ja:Hide()
  f.nein:Hide()
  return f
end

local function BaueVerkaufen(p)
  local v = CreateFrame("Frame", nil, p)
  v:SetAllPoints(p)
  v:Hide()
  v.kopf = GB.BaueText(v, "GameFontHighlightSmall")
  v.kopf:SetPoint("TOPLEFT", v, "TOPLEFT", 0, -16)
  v.kopf:SetPoint("RIGHT", v, "RIGHT", 0, 0)
  v.zeilen = {}
  for i = 1, V_ZEILEN do
    local z = BaueListenZeile(v, nil, function(zeile)
      v.waehle(zeile)
    end)
    z:SetPoint("TOPLEFT", v, "TOPLEFT", 0, V_LISTE_Y - (i - 1) * V_HOCH)
    z:SetPoint("RIGHT", v, "RIGHT", 0, 0)
    z.wahl = z:CreateTexture(nil, "BACKGROUND")
    z.wahl:SetAllPoints(z)
    GB.Faerbe(z.wahl, GB.RGBA(GB.GOLD, 0.12))
    z.wahl:Hide()
    v.zeilen[i] = z
  end
  v.leer = GB.BaueLeer(v)
  v.leer:SetPoint("TOPLEFT", v, "TOPLEFT", 4, V_LISTE_Y - 4)
  v.leer:SetPoint("RIGHT", v, "RIGHT", -4, 0)
  v.panel = BauePanel(v)
  BaueBlaettern(v, 0, function(schritt)
    v.blaettern = schritt
    if RH.GrobZeichne then
      RH.GrobZeichne()
    end
  end)
  v.ab = 0
  return v
end

local function BaueAuktionen(p)
  local m = CreateFrame("Frame", nil, p)
  m:SetAllPoints(p)
  m:Hide()
  m.kopf = GB.BaueText(m, "GameFontHighlightSmall")
  m.kopf:SetPoint("TOPLEFT", m, "TOPLEFT", 0, -16)
  m.kopf:SetPoint("RIGHT", m, "RIGHT", 0, 0)
  m.zeilen = {}
  for i = 1, V_ZEILEN do
    local z = BaueListenZeile(m, AUKTION_KNOPF, function(zeile)
      m.frage(zeile)
    end)
    z:SetPoint("TOPLEFT", m, "TOPLEFT", 0, V_LISTE_Y - (i - 1) * V_HOCH)
    z:SetPoint("RIGHT", m, "RIGHT", 0, 0)
    z.knopf.text:SetText(T("m_knopf"))
    m.zeilen[i] = z
  end
  m.leer = GB.BaueLeer(m)
  m.leer:SetPoint("TOPLEFT", m, "TOPLEFT", 4, V_LISTE_Y - 4)
  m.leer:SetPoint("RIGHT", m, "RIGHT", -4, 0)
  m.panel = BauePanel(m)
  BaueBlaettern(m, 0, function(schritt)
    m.blaettern = schritt
    if RH.GrobZeichne then
      RH.GrobZeichne()
    end
  end)
  m.ab = 0
  return m
end

-- ---------------------------------------------------------------------------
-- Kaufen zeichnen
-- ---------------------------------------------------------------------------

-- Liste holen: Zeilen (offen zuerst in der Reihenfolge der Engine, Erledigtes unten, dann die Wartenden) und Kopf.
local function KaufDaten(filter)
  if not (RH.Kauf and RH.Kauf.Liste) then
    return nil, nil
  end
  local f = nil
  if type(filter) == "table" then
    f = filter                       -- { art = "vorrat" } aus einem Sprung (Versorgung > Einkauf)
  elseif filter ~= nil then
    f = { liste = filter }
  end
  local ok, zeilen, kopf = pcall(RH.Kauf.Liste, f)
  if not ok or type(zeilen) ~= "table" then
    if not ok then
      RH.Fehler("GROB AH Kaufliste", zeilen)
    end
    return nil, nil
  end
  kopf = type(kopf) == "table" and kopf or {}
  local offen, fertig = {}, {}
  for i = 1, #zeilen do
    local r = zeilen[i]
    if type(r) == "table" and tonumber(r.item) then
      if Offen(r) > 0 then
        table.insert(offen, r)
      else
        table.insert(fertig, r)
      end
    end
  end
  for i = 1, #fertig do
    table.insert(offen, fertig[i])
  end
  if type(kopf.warten) == "table" then
    for i = 1, #kopf.warten do
      local r = kopf.warten[i]
      if type(r) == "table" and tonumber(r.item) then
        r.wartet = true
        table.insert(offen, r)
      end
    end
  end
  return offen, kopf
end

-- Chips: je Liste, die in den offenen Zeilen vorkommt (Reihenfolge nach Rang), dann "Alle anzeigen".
local function ChipDaten(alle)
  local listen, folge, gesamt = {}, {}, 0
  for i = 1, #alle do
    local r = alle[i]
    if not r.wartet and Offen(r) > 0 then
      gesamt = gesamt + 1
      local schon = {}
      local teile = Teile(r)
      for j = 1, #teile do
        local t = teile[j]
        if type(t) == "table" and t.l ~= nil and not schon[t.l] then
          schon[t.l] = true
          local c = listen[t.l]
          if not c then
            c = { filter = t.l, name = Text(t.n) or tostring(t.l), marke = Marke(t), art = t.art, zahl = 0 }
            listen[t.l] = c
            table.insert(folge, c)
          end
          c.zahl = c.zahl + 1
        end
      end
    end
  end
  return folge, gesamt
end

local function ZeichneChips(k, folge, gesamt)
  local platz = (k.GetWidth and tonumber(k:GetWidth()) or 0)
  if platz <= 0 then
    platz = 316
  end
  local chips = {}
  for i = 1, math.min(#folge, CHIPS - 1) do
    table.insert(chips, folge[i])
  end
  table.insert(chips, { filter = nil, alle = true, zahl = gesamt })
  -- Erst mit Namen versuchen; passt es nicht, nur Marke und Zahl.
  local function Beschrift(c, lang)
    if c.alle then
      local t = T("chip_alle") .. " " .. c.zahl
      if k.filter == nil then
        t = GB.SYM_OK .. " " .. t
      end
      return t
    end
    if lang then
      return c.marke .. " " .. c.name .. " " .. c.zahl
    end
    return c.marke .. " " .. c.zahl
  end
  local lang = true
  local summe = 0
  for i = 1, #chips do
    summe = summe + Breite(k.mess, Beschrift(chips[i], true)) + 16 + 4
  end
  if summe > platz then
    lang = false
  end
  local x = 0
  for i = 1, CHIPS do
    local c = chips[i]
    local knopf = k.chips[i]
    if c then
      local text = Beschrift(c, lang)
      local w = math.floor(Breite(k.mess, text) + 16)
      knopf.filter = c.filter
      knopf.text:SetText(text)
      knopf:SetWidth(w)
      knopf:ClearAllPoints()
      knopf:SetPoint("TOPLEFT", k, "TOPLEFT", x, CHIPS_Y)
      x = x + w + 4
      if c.alle then
        knopf.tipp = T("chip_tipp_alle")
      else
        knopf.tipp = TF("chip_tipp_liste", c.name .. " (" .. ArtName(c.art) .. ")", c.zahl)
      end
      GB.WaehleKnopf(knopf, c.filter == k.filter)
      knopf:Show()
    else
      knopf.filter = nil
      knopf:Hide()
    end
  end
end

-- Kopf: Posten, unter Limit, Summe/Teilsumme; Gold ueber Reserve, Zurueckgestellte. Gibt zurueck, ob das Gold knapp ist.
local function ZeichneKopf(k, zeilen, kopf)
  local posten, unter, zurueck, zurueckKosten = 0, 0, 0, 0
  for i = 1, #zeilen do
    local r = zeilen[i]
    if not r.wartet and Offen(r) > 0 then
      posten = posten + 1
      if (Unter(r) or 0) > 0 then
        unter = unter + 1
      end
      if r.bez == false then
        zurueck = zurueck + 1
        zurueckKosten = zurueckKosten + (tonumber(r.kostenJetzt) or 0)
      end
    end
  end
  local summe = tonumber(kopf.summe) or 0
  local teile = { TF("kopf_posten", posten), TF("kopf_unter", unter) }
  local tipp = { T("tipp_summe") }
  if kopf.teil then
    table.insert(teile, GB.Farbig(GB.GELB, TF("kopf_teilsumme", GB.Kurz(summe))))
    table.insert(tipp, TF("tipp_teilsumme", tonumber(kopf.ohnePreis) or 0))
  else
    table.insert(teile, TF("kopf_summe", GB.Kurz(summe)))
  end
  if (tonumber(kopf.alt) or 0) > 0 then
    table.insert(tipp, TF("tipp_alt", tonumber(kopf.alt)))
  end
  k.kopf:SetText(table.concat(teile, " · "))

  local geld = nil
  if GetMoney then
    local ok, g = pcall(GetMoney)
    if ok then
      geld = tonumber(GB.Klar(g))
    end
  end
  local frei = tonumber(kopf.goldJetzt)
  local reserve = tonumber(kopf.reserve)
  local gold = {}
  if geld and frei and reserve then
    table.insert(gold, TF("kopf_gold", GB.Kurz(geld), GB.Kurz(frei)))
    table.insert(tipp, TF("tipp_reserve", GB.Geld(reserve)))
  elseif geld then
    table.insert(gold, TF("kopf_gold_ohne", GB.Kurz(geld)))
  end
  if zurueck > 0 then
    if zurueckKosten > 0 then
      table.insert(gold, GB.Farbig(GB.GELB, TF("kopf_zurueck", zurueck, GB.Kurz(zurueckKosten))))
    else
      table.insert(gold, GB.Farbig(GB.GELB, TF("kopf_zurueck_ohne", zurueck)))
    end
    if (reserve or 0) > 0 then
      table.insert(tipp, T("tipp_zurueck"))
    else
      table.insert(tipp, T("tipp_zurueck_gold"))
    end
  end
  if tonumber(kopf.stand) then
    table.insert(tipp, GB.Farbig(GB.GRAU, TF("tipp_stand", GB.Wann(tonumber(kopf.stand)))))
  end
  k.gold:SetText(table.concat(gold, " · "))
  k.kopfTipp.tipp = tipp
  return zurueck > 0 or (frei ~= nil and summe > frei)
end

local function QuellenText(q)
  if QUELLEN[q] then
    return T("quelle_" .. q)
  end
  return T("quelle_unbekannt")
end

local function TeilStatus(t)
  if t.ok == true then
    return GB.Farbig(GB.GRUEN, T("teil_ok"))
  elseif t.ok == false then
    return GB.Farbig(GB.ROT, T("teil_ueber"))
  end
  return GB.Farbig(GB.GRAU, T("teil_unklar"))
end

-- Die Texte einer Kaufzeile (ohne Rahmen). Gibt eine Tabelle mit den Feldern der Zeile zurueck.
local function KaufTexte(r, knapp)
  local offen = Offen(r)
  local unter = Unter(r)
  local limit = Limit(r)
  local preis = Preis(r)
  local gekauft = Gekauft(r)
  local herkunft = Herkuenfte(r)
  local limits = Limits(r)
  local alter, live = Alter(r)
  local aus = { grau = false, details = {}, status = "" }

  -- Bedarf: Vorrat und Einkaufszettel "fehlen", Preisbeobachtung und Wette "offen"
  local fehlt = false
  for i = 1, #herkunft do
    if herkunft[i].art == "vorrat" or herkunft[i].art == "wagen" then
      fehlt = true
    end
  end
  if offen <= 0 then
    aus.bedarf = GB.Farbig(GB.GRUEN, T("zeile_fertig"))
  elseif not fehlt then
    aus.bedarf = TF("zeile_offen", offen)
  elseif offen == 1 then
    aus.bedarf = TF("zeile_fehlt", offen)
  else
    aus.bedarf = TF("zeile_fehlen", offen)
  end

  -- Status in Zeile 1 (Rang nur, wenn das Gold knapp ist)
  local status = {}
  if r.wartet then
    table.insert(status, T("status_wartet"))
  elseif offen > 0 then
    if knapp and tonumber(r.rang) then
      table.insert(status, TF("status_rang", tonumber(r.rang)))
    end
    if r.bez == false then
      table.insert(status, GB.Farbig(GB.GELB, T("status_zurueck")))
    elseif knapp then
      table.insert(status, GB.Farbig(GB.GRUEN, T("status_bezahlbar")))
    end
    if gekauft > 0 then
      table.insert(status, GB.Farbig(GB.GRUEN, TF("status_gekauft", gekauft)))
    end
  end
  aus.status = table.concat(status, " ")

  -- Angebot (Zeile 2): der billigste Preis steht genau (danach kauft Rob). Die Zahl unter dem Limit steht vorn, damit sie sichtbar
  -- bleibt, wenn das genaue Limit rechts die Zeile schmal macht; gekuerzt wird hinten am Preis (Review 03.12.2026).
  local angebot
  local p = GB.GeldGenau(preis)
  if r.wartet then
    aus.grau = true
    if preis then
      angebot = TF("angebot_wartet", p)
    else
      angebot = T("status_wartet")
    end
  elseif offen <= 0 and gekauft > 0 then
    aus.grau = true
    angebot = GB.Farbig(GB.GRUEN, TF("gekauft_kommt", gekauft, GB.Wann(r.gekauftUm)))
  elseif offen <= 0 then
    aus.grau = true
    angebot = GB.Farbig(GB.GRUEN, T("zeile_erledigt"))
  elseif r.bez == false then
    aus.grau = true
    angebot = GB.Farbig(GB.GELB, Text(r.zgrund) or T("zgrund_ohne"))
  elseif r.keinAngebot then
    angebot = GB.Farbig(GB.ROT, T("angebot_kein_angebot"))
  elseif unter == nil then
    if preis then
      angebot = GB.Farbig(GB.GELB, TF("angebot_ohne_stufen", p))
    else
      angebot = GB.Farbig(GB.GELB, T("angebot_ohne_preis"))
    end
  elseif r.ohneLimit then
    angebot = TF("angebot_ohne_limit", p)
  elseif unter == 0 then
    if preis then
      angebot = GB.Farbig(GB.ROT, TF("angebot_keins_preis", offen, p))
    else
      angebot = GB.Farbig(GB.ROT, TF("angebot_keins", offen))
    end
  elseif unter >= offen then
    angebot = GB.Farbig(GB.GRUEN, TF("angebot_alle", p))
  elseif #limits > 1 then
    angebot = TF("angebot_teil_einem", unter, offen, p)
  else
    angebot = TF("angebot_teil", unter, offen, p)
  end
  if offen > 0 and not r.wartet and r.bez ~= false then
    if live and ZeitDerStufen(r) then
      angebot = angebot .. GB.Farbig(GB.GRUEN, " · " .. TF("zusatz_live", GB.Wann(ZeitDerStufen(r))))
    elseif alter and alter > ALT_AB then
      angebot = angebot .. GB.Farbig(GB.GELB, " · " .. TF("zusatz_alt", AlterText(alter)))
    end
  end
  aus.angebot = angebot

  -- Limit (rechts)
  if #limits > 1 then
    aus.limit = TF("limit_mehrere", #limits)
  elseif limit then
    aus.limit = TF("limit_eins", GB.GeldGenau(limit))
  else
    aus.limit = GB.Farbig(GB.GRAU, T("limit_keins"))
  end

  -- Aufgeklappt: Kosten, naechste Stufe, Herkuenfte, Quelle, Grund
  local d = aus.details
  if gekauft > 0 then
    table.insert(d, GB.Farbig(GB.GRUEN, TF("detail_gekauft", gekauft, GB.Wann(r.gekauftUm))))
  end
  local kosten = tonumber(r.kostenJetzt) or tonumber(r.kosten)
  if offen > 0 and unter and unter > 0 and kosten then
    if unter >= offen then
      table.insert(d, TF("detail_kauf", unter, GB.GeldGenau(kosten)))
    else
      local zeile = TF("detail_teil", unter, GB.GeldGenau(kosten), offen - unter)
      local stufen = Stufen(r)
      if stufen and limit then
        for i = 1, #stufen do
          local sp = tonumber(stufen[i].p)
          if sp and sp > limit then
            zeile = zeile .. " · " .. TF("detail_naechste", GB.GeldGenau(sp), GB.GeldGenau(sp - limit))
            break
          end
        end
      end
      table.insert(d, zeile)
    end
  end
  local teile = Teile(r)
  if #teile > 1 then
    for i = 1, #teile do
      local t = teile[i]
      if type(t) == "table" then
        local lt = T("limit_keins")
        if tonumber(t.limit) then
          lt = TF("limit_eins", GB.GeldGenau(tonumber(t.limit)))
        end
        local to = tonumber(t.offenJetzt) or tonumber(t.offen) or 0
        table.insert(d, "• " .. TF("detail_teil_zeile", Marke(t), Text(t.n) or ArtName(t.art), to, lt, TeilStatus(t)))
      end
    end
  end
  local stufen = Stufen(r)
  if stufen and ZeitDerStufen(r) then
    table.insert(d, GB.Farbig(GB.GRAU, TF("detail_stufen", GB.Wann(ZeitDerStufen(r)), QuellenText(r.quelleJetzt or r.bq), #stufen)))
  end
  -- Zurueckgestellt (Companion oder live nachgerechnet, KaufLage.lua): Grund steht im Angebot und im Tooltip; hier, was fehlt, und
  -- dass es nur ein Hinweis ist (S21).
  if offen > 0 and not r.wartet and r.bez == false then
    table.insert(d, GB.Farbig(GB.GELB, T("detail_zurueck")))      -- der fehlende Betrag steht schon im Grund (zgrund)
  end
  if Text(r.warum) then
    table.insert(d, GB.Farbig(GB.GRAU, r.warum))
  end
  aus.herkunft = herkunft
  return aus
end

-- Eine Kaufzeile fuellen; gibt die Hoehe zurueck und ob der Itemname schon da war.
local function FuelleKaufZeile(k, z, r, knapp)
  local item = tonumber(r.item)
  z.item = item
  local t = KaufTexte(r, knapp)
  z.icon:SetTexture(GB.ItemIcon(item))
  local name, geladen = GB.ItemName(item, Text(r.name))
  if t.grau then
    z.name:SetText(GB.Farbig(GB.GRAU, name))
  else
    z.name:SetText(GB.Farbig(GB.ItemFarbe(item, r.q), name))
  end
  -- Status nur so breit wie sein Text, damit der Name ohne Status die ganze Breite hat (Layouts 1.4: 242 px bei 360).
  local statusBreite = 1
  if t.status == "" then
    z.status:SetText("")
    z.status:SetWidth(1)
  else
    statusBreite = math.min(STATUS_BREITE, math.floor(Breite(z.status, t.status) + 2))
    z.status:SetWidth(statusBreite)
  end
  z.bedarf:SetText(t.bedarf)
  z.angebot:SetText(t.angebot)
  -- Das Limit steht genau (mit Kupfer): die Spalte waechst dafuer, das Angebot links daneben wird schmaler.
  z.limit:SetWidth(math.max(LIMIT_BREITE, math.min(LIMIT_MAX, math.floor(Breite(z.limit, t.limit) + 2))))

  -- Marken rechts, Lupe links daneben, Status links von der Lupe
  local rechts = 0
  z.listenTeil = nil
  for i = 1, MARKEN do
    local m = z.marken[i]
    local h = t.herkunft[i]
    if h then
      m.teil = h
      m.text:SetText(Marke(h))
      local name2 = Text(h.n) or ArtName(h.art)
      if h.l ~= nil then
        m.tipp = TF("tipp_marke", name2, ArtName(h.art))
        if not z.listenTeil then
          z.listenTeil = h
        end
      else
        m.tipp = TF("tipp_marke_ohne", name2)
      end
      m:ClearAllPoints()
      m:SetPoint("TOPRIGHT", z, "TOPRIGHT", -rechts, -2)
      rechts = rechts + MARKE_BREITE + 2
      m:Show()
    else
      m.teil = nil
      m:Hide()
    end
  end
  z.lupe:ClearAllPoints()
  z.lupe:SetPoint("TOPRIGHT", z, "TOPRIGHT", -rechts - 2, -1)
  z.status:ClearAllPoints()
  z.status:SetPoint("TOPRIGHT", z, "TOPRIGHT", -rechts - LUPE - 6, -3)
  -- Preisgraph: Feld des Namens = Zeile - Icon - Marken, Lupe und Status
  local zeile = INHALT_BREITE
  if k.GetWidth then
    local ok, w = pcall(k.GetWidth, k)
    if ok and tonumber(w) and tonumber(w) > 0 then
      zeile = tonumber(w)
    end
  end
  GB.FuelleSparkNeben(z.spark, GB.Verlauf(item), z.name, zeile - NAME_X - rechts - LUPE - 6 - statusBreite - 4)

  local tipp = { t.angebot }
  for i = 1, #t.details do
    table.insert(tipp, t.details[i])
  end
  if z.spark.tippOhneBild then
    table.insert(tipp, z.spark.tippOhneBild)
  end
  table.insert(tipp, GB.Farbig(GB.GRAU, T("tipp_zeile")))
  z.tipp = tipp

  local hoehe = ZEILE_HOCH
  local auf = (k.offen == item)
  for i = 1, DETAILS do
    local d = z.details[i]
    if auf and t.details[i] then
      d:SetText(t.details[i])
      d:Show()
    else
      d:Hide()
    end
  end
  if auf then
    local n = math.min(#t.details, DETAILS)
    local y = -ZEILE_HOCH - n * DETAIL_HOCH - 1
    z.verlauf:ClearAllPoints()
    z.verlauf:SetPoint("TOPLEFT", z, "TOPLEFT", NAME_X + 2, y)
    z.verlauf:Show()
    if z.listenTeil then
      z.limitKnopf:ClearAllPoints()
      z.limitKnopf:SetPoint("LEFT", z.verlauf, "RIGHT", 6, 0)
      z.limitKnopf:Show()
    else
      z.limitKnopf:Hide()
    end
    hoehe = ZEILE_HOCH + n * DETAIL_HOCH + AKTION_HOCH + 2
  else
    z.verlauf:Hide()
    z.limitKnopf:Hide()
  end
  z:SetHeight(hoehe)
  if k.auswahl == item then
    z.wahl:Show()
  else
    z.wahl:Hide()
  end
  return hoehe, geladen
end

-- Hoehe einer Zeile ohne sie zu fuellen (fuer die Seiteneinteilung).
local function KaufHoehe(k, r, knapp)
  if k.offen ~= tonumber(r.item) then
    return ZEILE_HOCH
  end
  local t = KaufTexte(r, knapp)
  return ZEILE_HOCH + math.min(#t.details, DETAILS) * DETAIL_HOCH + AKTION_HOCH + 2
end

-- Seiten nach Hoehe: Anfangsindex jeder Seite (hoechstens ZEILEN Zeilen je Seite).
local function Seiten(hoehen, platz)
  local anfaenge = { 1 }
  local h, n = 0, 0
  for i = 1, #hoehen do
    if n > 0 and (h + hoehen[i] > platz or n >= ZEILEN) then
      table.insert(anfaenge, i)
      h, n = 0, 0
    end
    h = h + hoehen[i]
    n = n + 1
  end
  return anfaenge
end

-- Solange die Maus ueber der Liste ist, bleibt die Reihenfolge der letzten Zeichnung (neue Zeilen hinten).
local function HalteReihenfolge(k, zeilen)
  if not (k.maus and type(k.folge) == "table") then
    return zeilen
  end
  local stelle = {}
  for i = 1, #k.folge do
    stelle[k.folge[i]] = i
  end
  local nummer = {}
  for i = 1, #zeilen do
    nummer[zeilen[i]] = i
  end
  local aus = {}
  for i = 1, #zeilen do
    aus[i] = zeilen[i]
  end
  table.sort(aus, function(a, b)
    local sa, sb = stelle[tonumber(a.item)], stelle[tonumber(b.item)]
    if sa and sb then
      return sa < sb
    elseif sa or sb then
      return sa ~= nil
    end
    return nummer[a] < nummer[b]
  end)
  k.neuNachMaus = true
  return aus
end

local function ZeigeBlaettern(k, seite, seiten)
  if seiten > 1 then
    k.seiteText:SetText(TF("seite", seite, seiten))
    k.seiteText:Show()
    k.vor:Show()
    k.zurueckKnopf:Show()
  else
    k.seiteText:Hide()
    k.vor:Hide()
    k.zurueckKnopf:Hide()
  end
end

local function ZeichneKaufen(k)
  k.meldung:SetText(k.meldungText or "")
  if not (RH.Kauf and RH.Kauf.Liste) then
    for i = 1, CHIPS do
      k.chips[i]:Hide()
    end
    for i = 1, ZEILEN do
      k.zeilen[i]:Hide()
    end
    k.kopf:SetText("")
    k.gold:SetText("")
    k.leer:SetText(T("kauf_kommt"))
    k.leer:Show()
    ZeigeBlaettern(k, 1, 1)
    return true
  end
  local alle, kopfAlle = KaufDaten(nil)
  alle = alle or {}
  local folge, gesamt = ChipDaten(alle)
  -- Ein Filter auf eine Liste, die es nicht mehr gibt, faellt auf "Alle" zurueck (ein Art-Filter aus einem Sprung bleibt).
  if k.filter ~= nil and type(k.filter) ~= "table" then
    local da = false
    for i = 1, #folge do
      if folge[i].filter == k.filter then
        da = true
      end
    end
    if not da then
      k.filter = nil
    end
  end
  ZeichneChips(k, folge, gesamt)
  local zeilen, kopf = alle, kopfAlle
  if k.filter ~= nil then
    zeilen, kopf = KaufDaten(k.filter)
    zeilen = zeilen or {}
  end
  kopf = kopf or {}
  local knapp = ZeichneKopf(k, zeilen, kopf)
  zeilen = HalteReihenfolge(k, zeilen)
  k.folge = {}
  for i = 1, #zeilen do
    k.folge[i] = tonumber(zeilen[i].item)
  end

  if #zeilen == 0 then
    for i = 1, ZEILEN do
      k.zeilen[i].item = nil
      k.zeilen[i]:Hide()
    end
    if kopf.leer then
      k.leer:SetText(T("kauf_ohne_paket"))
    elseif k.filter ~= nil then
      k.leer:SetText(T("leer_filter"))
    else
      k.leer:SetText(T("leer_kauf"))
    end
    k.leer:Show()
    ZeigeBlaettern(k, 1, 1)
    return true
  end
  k.leer:Hide()

  local platz = HOEHE + LISTE_Y - FUSS_HOCH - 2
  local hoehen = {}
  local stelleAuswahl = nil
  for i = 1, #zeilen do
    hoehen[i] = KaufHoehe(k, zeilen[i], knapp)
    if k.auswahl and tonumber(zeilen[i].item) == k.auswahl then
      stelleAuswahl = i
    end
  end
  local anfaenge = Seiten(hoehen, platz)
  local seite = k.seite or 1
  if k.zeigeAuswahl and stelleAuswahl then
    for s = 1, #anfaenge do
      if anfaenge[s] <= stelleAuswahl then
        seite = s
      end
    end
  end
  k.zeigeAuswahl = false
  if k.blaettern then
    seite = seite + k.blaettern
    k.blaettern = nil
  end
  seite = math.max(1, math.min(seite, #anfaenge))
  k.seite = seite

  local von = anfaenge[seite]
  local bis = (anfaenge[seite + 1] or (#zeilen + 1)) - 1
  local alleGeladen = true
  local y = LISTE_Y
  for i = 1, ZEILEN do
    local z = k.zeilen[i]
    local r = zeilen[von + i - 1]
    if r and von + i - 1 <= bis then
      local h, geladen = FuelleKaufZeile(k, z, r, knapp)
      if not geladen then
        alleGeladen = false
      end
      z:ClearAllPoints()
      z:SetPoint("TOPLEFT", k, "TOPLEFT", 0, y)
      z:SetPoint("RIGHT", k, "RIGHT", 0, 0)
      y = y - h
      z:Show()
    else
      z.item = nil
      z:Hide()
    end
  end
  ZeigeBlaettern(k, seite, #anfaenge)
  return alleGeladen
end

-- Klick auf "Liste scannen": die offenen Items des gewaehlten Filters (RH.AH.Scanne).
local function ScanKlick(k)
  if not (RH.AH and RH.AH.Scanne) then
    k.meldungText = T("scan_kommt")
  elseif not AHOffen() then
    k.meldungText = T("scan_zu")
  else
    local zeilen = KaufDaten(k.filter) or {}
    local items, schon = {}, {}
    for i = 1, #zeilen do
      local item = tonumber(zeilen[i].item)
      if item and not zeilen[i].wartet and Offen(zeilen[i]) > 0 and not schon[item] then
        schon[item] = true
        table.insert(items, item)
      end
    end
    if #items == 0 then
      k.meldungText = T("scan_leer")
    else
      local ok, n = RH.AH.Scanne(items, function()
        k.meldungText = T("scan_fertig")
        Plane()
      end)
      if ok then
        k.meldungText = TF("scan_start", tonumber(n) or #items)
      else
        k.meldungText = tostring(n or T("scan_kommt"))
      end
    end
  end
  if RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

-- ---------------------------------------------------------------------------
-- Verkaufen zeichnen
-- ---------------------------------------------------------------------------

local function Bestaetigt(plan)
  if not plan or not (RH.AH and RH.AH.Bestaetigung) then
    return false
  end
  local ok, b = pcall(RH.AH.Bestaetigung)
  return ok and b == plan
end

local function AHMeldung()
  if RH.AH and RH.AH.Meldung then
    local ok, m = pcall(RH.AH.Meldung)
    if ok and type(m) == "string" then
      return m
    end
  end
  return nil
end

local function Laeuft()
  if RH.AH and RH.AH.Laeuft then
    local ok, l = pcall(RH.AH.Laeuft)
    return ok and l ~= nil and l ~= false
  end
  return false
end

-- Erster Klick: rechnen und pruefen (RH.AH.BereiteEinstellen). Nichts geht ans AH.
local function Bereite(v, e)
  v.plan, v.grund = nil, nil
  if not (RH.AH and RH.AH.BereiteEinstellen) then
    v.grund = T("v_kommt")
    return
  end
  local plan, grund = RH.AH.BereiteEinstellen(e)
  v.plan, v.grund = plan, grund
  if plan then
    -- Ablauf der Bestaetigung sichtbar machen (AHAktion verwirft sie selbst nach AH.BESTAETIGUNG Sekunden)
    RH.Spaeter((tonumber(RH.AH.BESTAETIGUNG) or 6) + 0.3, Plane)
  end
end

local function ZeichnePanelVerkauf(v, gewaehlt)
  local f = v.panel
  local zeilen = {}
  f.jaKlick, f.neinKlick = nil, nil
  f.ja:Hide()
  f.nein:Hide()
  if not (RH.AH and RH.AH.BereiteEinstellen and RH.AH.Einstellen) then
    f.text:SetText(T("v_kommt"))
    return
  end
  if not AHOffen() then
    table.insert(zeilen, GB.Farbig(GB.GELB, T("v_ah_zu")))
  end
  if not gewaehlt then
    table.insert(zeilen, T("v_wahl"))
  else
    local e = gewaehlt.e
    local item = tonumber(e.item)
    local plan = v.plan
    if plan and tonumber(plan.item) == item then
      table.insert(zeilen, GB.Farbig(GB.ItemFarbe(item, e.q), Text(plan.name) or GB.ItemName(item, Text(e.name))))
      table.insert(zeilen, TF("v_bestand", tonumber(plan.vorhanden) or gewaehlt.taschen or 0, tonumber(plan.reserviert) or 0,
                              tonumber(plan.eingestellt) or gewaehlt.schon or 0))
      table.insert(zeilen, TF("v_menge", tonumber(plan.menge) or 0, GB.GeldGenau(plan.preis)))
      table.insert(zeilen, TF("v_summe", GB.GeldGenau(tonumber(plan.summe) or (tonumber(plan.preis) or 0) * (tonumber(plan.menge) or 0)),
                              GB.GeldGenau(plan.gebuehr), tonumber(plan.stunden) or tonumber(e.stunden) or 0))
      if tonumber(plan.fremd) then
        table.insert(zeilen, GB.Farbig(GB.GRAU, TF("v_fremd", GB.GeldGenau(plan.fremd))))
      end
      if Laeuft() then
        table.insert(zeilen, GB.Farbig(GB.GELB, T("v_laeuft")))
      elseif Bestaetigt(plan) then
        table.insert(zeilen, GB.Farbig(GB.GELB, TF("v_hinweis", tonumber(RH.AH.BESTAETIGUNG) or 6)))
        f.ja.text:SetText(TF("v_knopf_wirklich", tonumber(plan.menge) or 0, GB.GeldGenau(plan.preis)))
        f.jaKlick = function()
          -- Zweiter, ausdruecklicher Klick: genau ein Aufruf; der Plan ist danach verbraucht.
          local p = v.plan
          v.plan = nil
          if p and Bestaetigt(p) then
            local ok, x = RH.AH.Einstellen(p)
            if not ok then
              v.grund = tostring(x or "")
            end
          else
            v.grund = T("v_abgelaufen")
          end
          if RH.GrobZeichne then
            RH.GrobZeichne()
          end
        end
        f.ja:Show()
        f.nein.text:SetText(T("v_knopf_nein"))
        f.neinKlick = function()
          v.plan = nil
          if RH.AH and RH.AH.Verwirf then
            RH.AH.Verwirf()
          end
          if RH.GrobZeichne then
            RH.GrobZeichne()
          end
        end
        f.nein:Show()
      else
        table.insert(zeilen, GB.Farbig(GB.GRAU, T("v_abgelaufen")))
      end
    elseif v.grund then
      table.insert(zeilen, GB.Farbig(GB.ItemFarbe(item, e.q), GB.ItemName(item, Text(e.name))))
      table.insert(zeilen, GB.Farbig(GB.GELB, v.grund))
    end
    if not f.ja:IsShown() and not Laeuft() then
      f.ja.text:SetText(T("v_knopf_ansehen"))
      f.jaKlick = function()
        Bereite(v, e)
        if RH.GrobZeichne then
          RH.GrobZeichne()
        end
      end
      f.ja:Show()
      if RH.AH.Scanne then
        f.nein.text:SetText(T("v_knopf_scan"))
        f.neinKlick = function()
          local ok, n = RH.AH.Scanne({ item }, Plane)
          if not ok then
            v.grund = tostring(n or "")
          end
          if RH.GrobZeichne then
            RH.GrobZeichne()
          end
        end
        f.nein:Show()
      end
    end
  end
  local m = AHMeldung()
  if m then
    table.insert(zeilen, GB.Farbig(GB.GRAU, m))
  end
  f.text:SetText(table.concat(zeilen, "\n"))
end

local function ZeichneVerkaufen(v)
  local liste = EinstellZeilen()
  local taschen = 0
  local gewaehlt = nil
  for i = 1, #liste do
    if liste[i].art == "taschen" and (liste[i].taschen or 0) > 0 then
      taschen = taschen + 1
    end
    if v.wahl ~= nil and liste[i].e.id == v.wahl then
      gewaehlt = liste[i]
    end
  end
  if not gewaehlt then
    v.wahl = nil
  end
  v.kopf:SetText(TF("v_kopf", #liste, taschen))
  local ab = v.ab or 0
  if v.blaettern then
    ab = ab + v.blaettern * V_ZEILEN
    v.blaettern = nil
  end
  local seiten = math.max(1, math.ceil(#liste / V_ZEILEN))
  ab = math.max(0, math.min(ab, (seiten - 1) * V_ZEILEN))
  v.ab = ab
  local alle = true
  for i = 1, V_ZEILEN do
    local z = v.zeilen[i]
    local l = liste[ab + i]
    if l then
      local e = l.e
      local geladen = GB.FuelleItemZeile(z, { item = e.item, name = e.name, q = e.q, tipp = Text(e.grund) })
      if not geladen then
        alle = false
      end
      z.lage = l
      local lageText
      if l.art == "fertig" then
        lageText = GB.Farbig(GB.GRUEN, T("v_fertig"))
      elseif l.art == "taschen" then
        lageText = TF("v_taschen", l.taschen or 0)
      elseif (tonumber(e.b) or 0) > 0 then
        lageText = GB.Farbig(GB.GRAU, T("v_ort_bank"))
      elseif (tonumber(e.p) or 0) > 0 then
        lageText = GB.Farbig(GB.GRAU, T("v_ort_post"))
      else
        lageText = GB.Farbig(GB.GRAU, Text(e.bei) or T("v_ort_nicht"))
      end
      local rahmen = ""
      if tonumber(e.ab) and tonumber(e.hoch) then
        rahmen = TF("v_rahmen", tonumber(e.menge) or 0, GB.GeldGenau(e.ab), GB.GeldGenau(e.hoch))
      end
      z.rechts:SetText(rahmen .. "  " .. lageText)
      if l.art ~= "taschen" then
        z.name:SetText(GB.Farbig(GB.GRAU, GB.ItemName(tonumber(e.item), Text(e.name))))
      end
      if v.wahl ~= nil and e.id == v.wahl then
        z.wahl:Show()
      else
        z.wahl:Hide()
      end
    else
      z.lage = nil
      GB.FuelleItemZeile(z, nil)
    end
  end
  if #liste == 0 then
    v.leer:SetText(T("v_leer"))
    v.leer:Show()
  else
    v.leer:Hide()
  end
  ZeigeBlaettern(v, math.floor(ab / V_ZEILEN) + 1, seiten)
  v.meldung:SetText("")
  ZeichnePanelVerkauf(v, gewaehlt)
  return alle
end

-- ---------------------------------------------------------------------------
-- Meine Auktionen zeichnen
-- ---------------------------------------------------------------------------

local function Auktionen()
  if RH.AH and RH.AH.EigeneAuktionen then
    local ok, liste = pcall(RH.AH.EigeneAuktionen)
    if ok and type(liste) == "table" then
      return liste
    end
  end
  return {}
end

local function ZeichnePanelAuktion(m)
  local f = m.panel
  f.jaKlick, f.neinKlick = nil, nil
  f.ja:Hide()
  f.nein:Hide()
  local zeilen = {}
  local frage = m.offeneFrage
  local frist = tonumber(RH.AH and RH.AH.BESTAETIGUNG) or 6
  if frage and Jetzt() - frage.um <= frist and not Laeuft() then
    table.insert(zeilen, GB.Farbig(GB.GELB, frage.text))
    f.ja.text:SetText(T("m_ja"))
    f.jaKlick = function()
      -- Zweiter, ausdruecklicher Klick: dieselbe Auktion, genau ein CancelAuction in RH.AH.Abbrechen.
      local a = frage.auktion
      m.offeneFrage = nil
      local ok, text = RH.AH.Abbrechen(a)
      m.meldungText = type(text) == "string" and text or nil
      if ok == "frage" then
        m.meldungText = T("v_abgelaufen")
      end
      if RH.GrobZeichne then
        RH.GrobZeichne()
      end
    end
    f.ja:Show()
    f.nein.text:SetText(T("m_nein"))
    f.neinKlick = function()
      m.offeneFrage = nil
      if RH.AH and RH.AH.Verwirf then
        RH.AH.Verwirf()
      end
      if RH.GrobZeichne then
        RH.GrobZeichne()
      end
    end
    f.nein:Show()
  else
    m.offeneFrage = nil
  end
  if Laeuft() then
    table.insert(zeilen, GB.Farbig(GB.GELB, T("v_laeuft")))
  end
  if m.meldungText then
    table.insert(zeilen, m.meldungText)
  end
  local meldung = AHMeldung()
  if meldung and meldung ~= m.meldungText then
    table.insert(zeilen, GB.Farbig(GB.GRAU, meldung))
  end
  f.text:SetText(table.concat(zeilen, "\n"))
end

local function ZeichneAuktionen(m)
  if not (RH.AH and RH.AH.EigeneAuktionen and RH.AH.Abbrechen) then
    m.kopf:SetText("")
    for i = 1, V_ZEILEN do
      GB.FuelleItemZeile(m.zeilen[i], nil)
    end
    m.leer:SetText(T("m_kommt"))
    m.leer:Show()
    m.panel:Hide()
    ZeigeBlaettern(m, 1, 1)
    m.meldung:SetText("")
    return true
  end
  m.panel:Show()
  local offen = AHOffen()
  -- Beim Oeffnen des Reiters (hoechstens alle 10 s) die eigenen Auktionen neu abfragen lassen.
  if offen and RH.AH.FrageEigeneAb and (not m.abgefragt or Jetzt() - m.abgefragt > ABFRAGE_ABSTAND) then
    m.abgefragt = Jetzt()
    pcall(RH.AH.FrageEigeneAb)
  end
  local liste = Auktionen()
  m.kopf:SetText(TF("m_kopf", #liste))
  local ab = m.ab or 0
  if m.blaettern then
    ab = ab + m.blaettern * V_ZEILEN
    m.blaettern = nil
  end
  local seiten = math.max(1, math.ceil(#liste / V_ZEILEN))
  ab = math.max(0, math.min(ab, (seiten - 1) * V_ZEILEN))
  m.ab = ab
  local alle = true
  for i = 1, V_ZEILEN do
    local z = m.zeilen[i]
    local a = liste[ab + i]
    if type(a) == "table" then
      local geladen = GB.FuelleItemZeile(z, { item = a.item })
      if not geladen then
        alle = false
      end
      z.auktion = a
      local rest = T("m_unbekannt")
      local sek = tonumber(a.rest) or -1
      if sek >= 3600 then
        rest = TF("m_std", math.floor(sek / 3600))
      elseif sek >= 0 then
        rest = TF("m_min", math.ceil(sek / 60))
      end
      z.rechts:SetText(TF("m_zeile", tonumber(a.m) or 1, GB.GeldGenau(a.p), rest))
      if offen and not Laeuft() then
        z.knopf:Show()
      else
        z.knopf:Hide()
      end
    else
      z.auktion = nil
      GB.FuelleItemZeile(z, nil)
    end
  end
  if #liste == 0 then
    if offen then
      m.leer:SetText(T("m_leer"))
    else
      m.leer:SetText(T("m_ah_zu"))
    end
    m.leer:Show()
  else
    m.leer:Hide()
  end
  ZeigeBlaettern(m, math.floor(ab / V_ZEILEN) + 1, seiten)
  m.meldung:SetText("")
  ZeichnePanelAuktion(m)
  return alle
end

-- ---------------------------------------------------------------------------
-- Seite "Am AH"
-- ---------------------------------------------------------------------------

local function Zustand(p)
  local k = p.kauf
  return { filter = k.filter, auswahl = k.auswahl, offen = k.offen, seite = k.seite, verkauf = p.verkauf.wahl }
end

local function UebernimmZustand(p, z)
  if type(z) ~= "table" then
    return
  end
  local k = p.kauf
  if z.liste ~= nil then
    k.filter = z.liste
  elseif z.art ~= nil and z.filter == nil then
    k.filter = { art = z.art }       -- RH.Kauf.Liste filtert nach Art (Versorgung: { art = "vorrat" })
  else
    k.filter = z.filter
  end
  if z.auswahl ~= nil then
    k.auswahl = tonumber(z.auswahl)
  end
  k.offen = tonumber(z.offen)
  if tonumber(z.seite) and z.auswahl == nil then
    k.seite = tonumber(z.seite)
  else
    k.seite = tonumber(z.seite) or 1
    k.zeigeAuswahl = z.auswahl ~= nil
  end
  if z.verkauf ~= nil then
    p.verkauf.wahl = z.verkauf
  end
end

local function BaueAH(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  p.besuch = GB.BaueText(p, "GameFontHighlightSmall")
  p.besuch:SetPoint("TOPLEFT", p, "TOPLEFT", 0, 0)
  p.besuch:SetPoint("RIGHT", p, "RIGHT", 0, 0)
  if p.besuch.SetWordWrap then
    p.besuch:SetWordWrap(false)
  end
  p.besuchTipp = BaueTippFlaeche(p)
  p.besuchTipp:SetPoint("TOPLEFT", p, "TOPLEFT", 0, 0)
  p.besuchTipp:SetPoint("RIGHT", p, "RIGHT", 0, 0)
  p.besuchTipp:SetHeight(13)
  p.kauf = BaueKaufen(p)
  p.kauf.scanKlick = function()
    ScanKlick(p.kauf)
  end
  p.verkauf = BaueVerkaufen(p)
  p.verkauf.waehle = function(z)
    if z.lage then
      p.verkauf.wahl = z.lage.e.id
      Bereite(p.verkauf, z.lage.e)
      if RH.GrobZeichne then
        RH.GrobZeichne()
      end
    end
  end
  p.auktionen = BaueAuktionen(p)
  p.auktionen.frage = function(z)
    local a = z.auktion
    if not a or not RH.AH or not RH.AH.Abbrechen then
      return
    end
    -- Erster Klick: RH.AH.Abbrechen fragt nur ("frage", Text); abgebrochen wird erst mit "Ja, abbrechen".
    local antwort, text = RH.AH.Abbrechen(a)
    if antwort == "frage" then
      p.auktionen.offeneFrage = { auktion = a, text = tostring(text or ""), um = Jetzt() }
      p.auktionen.meldungText = nil
      RH.Spaeter((tonumber(RH.AH.BESTAETIGUNG) or 6) + 0.3, Plane)
    else
      p.auktionen.offeneFrage = nil
      p.auktionen.meldungText = type(text) == "string" and text or nil
    end
    if RH.GrobZeichne then
      RH.GrobZeichne()
    end
  end
  if RH.AH and RH.AH.Beobachte then
    RH.AH.Beobachte(Plane)
  end
  if RH.Grob and RH.Grob.MeldeZustand then
    RH.Grob.MeldeZustand("am_ah", function()
      return Zustand(p)
    end)
  end
  return p
end

local function ZeichneAH(p, reiter)
  if GB.Kampf() then
    return true
  end
  if RH.Grob and RH.Grob.NimmZustand then
    UebernimmZustand(p, RH.Grob.NimmZustand("am_ah"))
  end
  local text, tipp = Besuch()
  p.besuch:SetText(text)
  p.besuchTipp.tipp = tipp
  if reiter == "verkaufen" then
    p.kauf:Hide()
    p.auktionen:Hide()
    p.verkauf:Show()
    return ZeichneVerkaufen(p.verkauf)
  elseif reiter == "meine_auktionen" then
    p.kauf:Hide()
    p.verkauf:Hide()
    p.auktionen:Show()
    return ZeichneAuktionen(p.auktionen)
  end
  p.verkauf:Hide()
  p.auktionen:Hide()
  p.kauf:Show()
  return ZeichneKaufen(p.kauf)
end

if RH.GrobBereich then
  RH.GrobBereich("am_ah", BaueAH, ZeichneAH, { "BAG_UPDATE_DELAYED", "OWNED_AUCTIONS_UPDATED", "AUCTION_HOUSE_AUCTION_CREATED",
                                              "AUCTION_CANCELED", "COMMODITY_PURCHASE_SUCCEEDED", "MAIL_INBOX_UPDATE",
                                              "PLAYER_MONEY", "AUCTION_HOUSE_SHOW", "AUCTION_HOUSE_CLOSED" }, { schmal = true })
end
