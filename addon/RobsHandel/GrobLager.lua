-- RobsHandel, GROB-Bereich "Lager" (GS5a; S2d: gebaut wie die Seite /lager, doku\Gestaltung-Regeln.md Abschnitt 8).
--
-- Aufbau wie die Seite, in der Flaeche RH.Grob.Flaeche() (760 x 500): oben die Kacheln (Lagerwert, davon frei, reserviert | Fuers AH,
-- Fuer den Haendler; alle in EINER Reihe), darunter die Filter (GB.BaueFilterLeiste: Charakter und Ort fuer alle Reiter,
-- dazu je Reiter Empfehlung/reserviert/Sortiert, Grund oder Urteil), darunter eine Karte mit der Tabelle des Reiters (GB.BaueTabelle,
-- Spalten wie die Seite; was nicht passt, steht im Tooltip der Zeile).
--   Bestand     alle Posten aller Charaktere aus RobsHandelDB.bestand (Bestand.lua: Taschen, Bank, Post, laufende Auktionen; wie die Seite
--               zaehlt die Menge laufende Auktionen mit). Wert = Menge x Normalpreis aus dem Paket (tooltip[id].n). Reserviert wie im
--               Reiter Reserviert, frei = Menge ohne Reserviertes und ohne Auktionen. "liegt seit" und Empfehlung aus dem Paket
--               (lagerhueter, nur fuer freie Posten). Sortiert nach Menge oder Wert.
--   Reserviert  was zurueckgehalten wird: Versorgung (Paket: versorgung, Mindestbestand je Item; ohne Paket die eigenen
--               Vorratslisten), Raid (Paket: raid, raidCharakter) und Festlegungen "behalten"/"raid" (Paket: tooltip[id].u, w).
--   Liegt lange  der freie Bestand mit dem Urteil der Lagerhueter-Regel (Paket: lagerhueter, wie /lager?r=lange).
--   Gebundenes Kapital  am AH gekaufte, nicht wieder verkaufte Ware (Paket: kapital, wie /lager?r=kapital): Einstand, Wert heute,
--               Differenz, Urteil, Tage; je Charakter im Tooltip der Kartenzeile.
--   Ohne den Abschnitt im Paket zeigen Liegt lange und Kapital ruhig "kommt".
-- Charakter und Ort zaehlt das Addon selbst (Bestand.lua); Preise und Urteile kommen nur aus dem Paket.
-- Neu gezeichnet wird, wenn Bestand.lua neu gelesen haben kann (Taschen, Bank, Post, eigene Auktionen), einmal NACHLESEN Sekunden
-- nach dem Ereignis und nur, wenn dieser Bereich offen ist. Alle Rahmen entstehen in BaueLager; Zeichnen fuellt nur.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local NACHLESEN = 3.5              -- Bestand.lua liest gedrosselt (bis 2 s, die Bank noch einmal nach 3 s)
local TEILE = { "taschen", "bank", "post", "auktionen" }
local ORT_KURZ = { t = "teil_taschen", b = "teil_bank", p = "teil_post", a = "teil_auktion" }
local ORTE = { "t", "b", "p", "a" }
local KACHEL_HOCH = 42
local ABSTAND = 8                  -- zwischen Kacheln, Reihen und Karten (GB.KARTE_ABSTAND)
local FILTER_HOCH = 16
local FILTER_LUECKE = 4
local ZEILE_HOCH = 24              -- Itemzeile (Bild 20)
local TAB_KOPF, TAB_FUSS = 14, 18
local ZEILEN_MAX = 14              -- gebaute Zeilen je Tabelle; gezeigt wird, was in die Karte passt
local CHARAKTERE_MAX = 4           -- Knoepfe fuer einzelne Charaktere in der Filterleiste
local ITEM_MIN = 180               -- so breit bleibt die Itemspalte, bevor eine weg-Spalte bleibt
local EMPFEHLUNG = { ah = true, ah_pruefen = true, halten = true, haendler = true, haendler_oder_behalten = true, sammeln = true, pruefen = true }
local EMPFEHLUNG_FOLGE = { "ah", "ah_pruefen", "halten", "haendler", "haendler_oder_behalten", "sammeln", "pruefen" }
local URTEIL_FARBE = { lagerhueter = GB.GELB, liegt = GB.GRAU, laeuft = GB.GRUEN,
                       mit_gewinn = GB.GRUEN, deckt = GB.WEISS, unter_einstand = GB.GELB, raus = GB.ROT, behalten = GB.GRAU, pruefen = GB.GRAU }
local LANGE_FOLGE = { "lagerhueter", "liegt", "laeuft" }
local KAPITAL_FOLGE = { "mit_gewinn", "deckt", "unter_einstand", "raus", "behalten", "pruefen" }
local GRUND_FOLGE = { "versorgung", "raid", "behalten" }
local REGEL = { abgelaufen_nach_verkauf = "seitVerkauf", abgelaufen_nie_verkauft = "seitVerkauf", nie_eingestellt_lange = "tage",
                verkauf_kuerzlich = "tageVerkauf", nie_eingestellt = "", kein_verkauf_kuerzlich = "tageVerkauf",
                eingestellt_ohne_verkauf = "eingestellt" }

-- ---------------------------------------------------------------------------
-- Eigene Texte (de + en), Muster wie GrobSprache.lua. Die deutschen Woerter sind die der Seite.
-- ---------------------------------------------------------------------------

local DE = {
  k_lagerwert = "Lagerwert",
  k_lagerwert_klein = "%d Posten, %s in Auktion",
  k_lagerwert_klein_ohne = "%d Posten",
  k_frei = "davon frei",
  k_frei_klein = "%d Posten",
  k_res = "reserviert",
  k_res_klein = "%d Posten zurückgehalten",
  k_res_tipp = "Stück × Normalpreis aus dem Paket, gezählt vom Addon. Ohne Normalpreis zählt ein Posten nicht mit.",
  k_ah = "Fürs AH",
  k_ah_klein = "%d Posten, erwartet nach Gebühren",
  k_haendler = "Für den Händler",
  k_haendler_klein = "%d Posten",
  k_auktion_tipp = "In Auktion (Stück × Normalpreis, vom Addon gezählt): %s",
  k_auktion_tipp_genau = "In Auktion: %s",
  k_res_tipp_genau = "Wert der reservierten Stück, gerechnet wie die Seite Lager.",
  f_charakter = "Charakter",
  f_ort = "Ort",
  f_alle = "alle",
  f_empfehlung = "Empfehlung",
  f_reserviert = "reserviert",
  f_ja = "ja",
  f_nein = "nein",
  f_sortiert = "Sortiert",
  f_grund = "Grund",
  f_urteil = "Urteil",
  f_zahl = "%s %d",
  sort_menge = "Menge",
  sort_wert = "Wert",
  sp_charakter = "Charakter",
  sp_ort = "Ort",
  sp_frei = "frei",
  sp_reserviert = "reserviert",
  sp_wert = "Wert",
  sp_liegt_seit = "liegt seit",
  sp_empfehlung = "Empfehlung",
  sp_grund = "Grund",
  sp_eingestellt = "eingestellt",
  sp_verkauft = "verkauft",
  sp_abgelaufen = "abgelaufen",
  sp_gebuehren = "Gebühren",
  sp_urteil = "Urteil",
  sp_einstand = "Einstand",
  sp_wert_heute = "Wert heute",
  sp_differenz = "Differenz",
  f_zweck = "Zweck",
  z_eigen = "Eigenbedarf",
  z_handel = "Handelsware",
  z_unbekannt = "unbekannt",
  tipp_zweck = "Zweck: %s",
  tipp_zweck_gebunden = "Zweck: %s (gebunden, nicht handelbar)",
  sp_tage = "Tage",
  sp_liegt_tipp = "In Tagen. ≥ heißt: Es lag schon in der ersten Aufnahme.",
  sp_differenz_tipp = "Wert heute minus Einstand.",
  sp_tage_tipp = "Tage seit dem ältesten der verbliebenen Einkäufe.",
  b_titel = "%d Posten, %d Stück",
  b_titel_wert = "%d Posten, %d Stück · Wert %s",
  stand_paket = "Stand %s",
  stand_titel = "Stand der Erfassung je Charakter",
  stand_hinweis = "Bank und Post werden gelesen, solange sie offen sind.",
  stand_wert = "Wert: Normalpreis für %d von %d Posten",
  nie = "nie",
  teil_taschen = "Taschen",
  teil_bank = "Bank",
  teil_post = "Post",
  teil_auktionen = "AH",
  teil_auktion = "Auktion",
  menge_ort = "%d %s",
  orte_zahl = "%d Orte",
  tipp_preis = "Normalpreis %s je Stück (Stand %s)",
  tipp_ah = "Davon in Auktionen: %d (nicht frei).",
  tipp_reserviert = "Reserviert: %d",
  tipp_ganz = "Empfehlung: keine, ganz zurückgehalten",
  tipp_grund = "Grund der Lagerliste: %s",
  leer = "Noch kein Bestand erfasst. Öffne einmal Taschen, Bank und Post; das Addon merkt sich den Stand je Charakter.",
  leer_filter = "Für diese Auswahl ist nichts erfasst.",
  res_titel = "%d Posten reserviert",
  res_raid = "Raid: %d je Abend",
  res_raid_wer = "Raid (%s): %d je Abend",
  res_versorgung = "Mindestbestand der Versorgung: %d Stück",
  res_vorrat = "Liste „%s“: Mindestbestand %d",
  res_vorrat_ziel = "Liste „%s“: Ziel %d",
  res_fest = "Festgelegt: %s",
  res_hast = "Du hast %d (alle Charaktere)",
  res_frei = "Frei: %d",
  res_fehlt = "Fehlen: %d",
  res_hinweis = "Reserviertes wird weder verkauft noch verarbeitet. Die Mengen zählen alle Charaktere.",
  res_leer = "Nichts reserviert: Alles im Lager ist frei.",
  g_versorgung = "Versorgung",
  g_raid = "Raid",
  g_behalten = "behalten",
  wort_fest = "behalten",
  lange_titel = "%d freie Posten · Wert %s · verlorene Gebühren %s",
  gezeigt = "gezeigt: die ersten %d von %d",
  tage_mind = "≥ %d",
  tage_unter_eins = "< 1",
  u_lagerhueter = "Lagerhüter",
  u_liegt = "liegt",
  u_laeuft = "läuft",
  r_abgelaufen_nach_verkauf = "Seit dem letzten Verkauf %d Mal eingestellt und abgelaufen.",
  r_abgelaufen_nie_verkauft = "%d Mal eingestellt und abgelaufen, nie verkauft.",
  r_nie_eingestellt_lange = "Liegt seit %d Tagen im Lager und war nie eingestellt.",
  r_verkauf_kuerzlich = "Zuletzt am AH verkauft vor %d Tagen.",
  r_verkauf_heute = "Zuletzt heute am AH verkauft.",
  r_nie_eingestellt = "Nie eingestellt.",
  r_kein_verkauf_kuerzlich = "Kein eigener Verkauf seit %d Tagen.",
  r_eingestellt_ohne_verkauf = "%d Mal eingestellt, noch kein Verkauf.",
  tipp_tage = "Liegt seit %d Tagen im Lager.",
  tipp_tage_mind = "Liegt seit mindestens %d Tagen im Lager (schon in der ersten Aufnahme).",
  tipp_eingestellt = "Eingestellt %d · verkauft %d · abgelaufen %d",
  tipp_gebuehren = "Verlorene Gebühren %s (geschätzt, 24 Std. Laufzeit)",
  tipp_bezahlt = "Bezahlt %s",
  tipp_empfehlung = "Lagerliste: %s",
  e_ah = "Einstellen",
  e_ah_pruefen = "Prüfen",
  e_halten = "Halten",
  e_haendler = "Händler",
  e_haendler_oder_behalten = "Händler/behalten",
  e_sammeln = "Sammeln",
  e_pruefen = "kein Preis",
  lange_leer = "Im freien Lager liegt nichts.",
  kap_titel = "%d Posten am AH gekauft · Einstand %s · Wert heute %s",
  kap_char = "Je Charakter (Einstand / heute):",
  kap_char_eintrag = "%s: %s / %s",
  kap_char_kurz = "Je Charakter (Einstand / heute): %s",
  kap_hinweis = "Ob ein Kauf für den Handel oder für dich war, weiß das Programm nicht.",
  u_mit_gewinn = "über Einstand",
  u_deckt = "deckt",
  u_unter_einstand = "unter Einstand",
  u_raus = "alt, unter Einstand",
  u_behalten = "behalten",
  u_pruefen = "kein Preis",
  k_mit_gewinn = "Zum heutigen Preis deckt ein Verkauf Einstand, Provision und Gebühren mit mindestens 5 %% Abstand (geschätzt, noch kein Gewinn).",
  k_deckt = "Zum heutigen Preis kommt der Einstand gerade wieder herein.",
  k_unter_einstand = "Zum heutigen Preis läge ein Verkauf unter dem Einstand.",
  k_raus = "Lange im Bestand und unter Einstand: als Handelsposten ein Fall für „raus zum besten Preis“.",
  k_behalten = "Für einen Raid vorgesehen oder von dir festgelegt: kein Handelsposten.",
  k_pruefen = "Kein Preis in der Preisdatei.",
  tipp_einstand = "Einstand %s, je Stück %s",
  tipp_preis_heute = "Preis heute je Stück %s",
  tipp_deckung = "Nötig für die Deckung %s, zum heutigen Preis %d %%",
  tipp_lager_ah = "Im Lager %d · in Auktionen %d",
  tipp_seit_kauf = "Ältester verbliebener Einkauf vor %d Tagen",
  kap_leer = "Keine offenen Einkäufe im Lager.",
}

local EN = {
  k_lagerwert = "Storage value",
  k_lagerwert_klein = "%d items, %s on the AH",
  k_lagerwert_klein_ohne = "%d items",
  k_frei = "of which free",
  k_frei_klein = "%d items",
  k_res = "reserved",
  k_res_klein = "%d items held back",
  k_res_tipp = "Pieces × market value from the data file, counted by the addon. Items without a market value do not count.",
  k_ah = "For the AH",
  k_ah_klein = "%d items, expected after fees",
  k_haendler = "For the vendor",
  k_haendler_klein = "%d items",
  k_auktion_tipp = "On the AH (pieces × market value, counted by the addon): %s",
  k_auktion_tipp_genau = "On the AH: %s",
  k_res_tipp_genau = "Value of the reserved pieces, calculated like the Storage page.",
  f_charakter = "Character",
  f_ort = "Place",
  f_alle = "all",
  f_empfehlung = "Advice",
  f_reserviert = "reserved",
  f_ja = "yes",
  f_nein = "no",
  f_sortiert = "Sorted",
  f_grund = "Reason",
  f_urteil = "Verdict",
  f_zahl = "%s %d",
  sort_menge = "Qty",
  sort_wert = "Value",
  sp_charakter = "Character",
  sp_ort = "Place",
  sp_frei = "free",
  sp_reserviert = "reserved",
  sp_wert = "Value",
  sp_liegt_seit = "held for",
  sp_empfehlung = "Advice",
  sp_grund = "Reason",
  sp_eingestellt = "listed",
  sp_verkauft = "sold",
  sp_abgelaufen = "expired",
  sp_gebuehren = "Lost fees",
  sp_urteil = "Verdict",
  sp_einstand = "Cost",
  sp_wert_heute = "Value today",
  sp_differenz = "Difference",
  f_zweck = "Purpose",
  z_eigen = "Own use",
  z_handel = "Trade goods",
  z_unbekannt = "unknown",
  tipp_zweck = "Purpose: %s",
  tipp_zweck_gebunden = "Purpose: %s (soulbound, not tradeable)",
  sp_tage = "Days",
  sp_liegt_tipp = "In days. ≥ means: it was already in the first record.",
  sp_differenz_tipp = "Value today minus cost.",
  sp_tage_tipp = "Days since the oldest remaining purchase.",
  b_titel = "%d items, %d pieces",
  b_titel_wert = "%d items, %d pieces · value %s",
  stand_paket = "as of %s",
  stand_titel = "Last record per character",
  stand_hinweis = "Bank and mail are read while they are open.",
  stand_wert = "Value: market value for %d of %d items",
  nie = "never",
  teil_taschen = "Bags",
  teil_bank = "Bank",
  teil_post = "Mail",
  teil_auktionen = "AH",
  teil_auktion = "Auction",
  menge_ort = "%d %s",
  orte_zahl = "%d places",
  tipp_preis = "Market value %s each (as of %s)",
  tipp_ah = "Of these on the AH: %d (not free).",
  tipp_reserviert = "Reserved: %d",
  tipp_ganz = "Advice: none, all held back",
  tipp_grund = "Reason from the storage list: %s",
  leer = "No stock recorded yet. Open your bags, bank and mail once; the addon remembers them per character.",
  leer_filter = "Nothing recorded for this selection.",
  res_titel = "%d items reserved",
  res_raid = "Raid: %d per evening",
  res_raid_wer = "Raid (%s): %d per evening",
  res_versorgung = "Minimum stock of your supplies: %d pieces",
  res_vorrat = "List “%s”: minimum %d",
  res_vorrat_ziel = "List “%s”: target %d",
  res_fest = "Set by you: %s",
  res_hast = "You have %d (all characters)",
  res_frei = "Free: %d",
  res_fehlt = "Missing: %d",
  res_hinweis = "Reserved items are neither sold nor processed. Amounts count all characters.",
  res_leer = "Nothing reserved: everything in storage is free.",
  g_versorgung = "Supplies",
  g_raid = "Raid",
  g_behalten = "kept",
  wort_fest = "kept",
  lange_titel = "%d free items · value %s · lost fees %s",
  gezeigt = "showing the first %d of %d",
  tage_mind = "≥ %d",
  tage_unter_eins = "< 1",
  u_lagerhueter = "slow mover",
  u_liegt = "sitting",
  u_laeuft = "selling",
  r_abgelaufen_nach_verkauf = "Listed and expired %d times since your last sale.",
  r_abgelaufen_nie_verkauft = "Listed and expired %d times, never sold.",
  r_nie_eingestellt_lange = "In storage for %d days and never listed.",
  r_verkauf_kuerzlich = "Last sold at the AH %d days ago.",
  r_verkauf_heute = "Last sold at the AH today.",
  r_nie_eingestellt = "Never listed.",
  r_kein_verkauf_kuerzlich = "No sale of yours for %d days.",
  r_eingestellt_ohne_verkauf = "Listed %d times, no sale yet.",
  tipp_tage = "In storage for %d days.",
  tipp_tage_mind = "In storage for at least %d days (already in the first record).",
  tipp_eingestellt = "Listed %d · sold %d · expired %d",
  tipp_gebuehren = "Lost fees %s (estimated, 24 h duration)",
  tipp_bezahlt = "Paid %s",
  tipp_empfehlung = "Storage list: %s",
  e_ah = "Post",
  e_ah_pruefen = "Check",
  e_halten = "Hold",
  e_haendler = "Vendor",
  e_haendler_oder_behalten = "Vendor/keep",
  e_sammeln = "Collect",
  e_pruefen = "no price",
  lange_leer = "Nothing in free storage.",
  kap_titel = "%d items bought at the AH · cost %s · value today %s",
  kap_char = "Per character (cost / today):",
  kap_char_eintrag = "%s: %s / %s",
  kap_char_kurz = "Per character (cost / today): %s",
  kap_hinweis = "The program cannot tell whether you bought for trading or for yourself.",
  u_mit_gewinn = "above cost",
  u_deckt = "covers cost",
  u_unter_einstand = "below cost",
  u_raus = "old, below cost",
  u_behalten = "kept",
  u_pruefen = "no price",
  k_mit_gewinn = "At today's price a sale covers cost, AH cut and fees with at least 5 %% to spare (estimated, not yet a profit).",
  k_deckt = "At today's price you just about get your cost back.",
  k_unter_einstand = "At today's price a sale would stay below cost.",
  k_raus = "Held for long and below cost: as a trade item, a case for selling at the best price.",
  k_behalten = "Set aside for a raid or kept by you: not a trade item.",
  k_pruefen = "No price in the price file.",
  tipp_einstand = "Cost %s, %s each",
  tipp_preis_heute = "Price today %s each",
  tipp_deckung = "Needed to cover %s, at today's price %d %%",
  tipp_lager_ah = "In storage %d · on the AH %d",
  tipp_seit_kauf = "Oldest remaining purchase %d days ago",
  kap_leer = "No open purchases in storage.",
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
-- Zustand der Ansicht (nur fuer diese Sitzung) und gezaehlter Bestand
-- ---------------------------------------------------------------------------

local rahmen = nil                 -- der gebaute Rahmen des Bereichs
local letzterReiter = nil
local nachlesenGeplant = false
local zustand = { filter = nil, ort = nil, sortierung = "menge", res = "alle", empfehlung = "alle", grund = "alle", urteil = "alle",
                  kurteil = "alle", zweck = "alle", seite = { bestand = 1, reserviert = 1, liegt_lange = 1, kapital = 1 } }
local cache = { zeichen = nil }

local function Teil(z, name)
  local t = z[name]
  if type(t) == "table" then
    return t
  end
  return nil
end

-- Plaetze "platz;item;menge;..." in ziel[item][ort] zaehlen.
local function Zaehle(plaetze, ziel, ort)
  if type(plaetze) ~= "table" then
    return
  end
  for i = 1, #plaetze do
    local s = plaetze[i]
    if type(s) == "string" then
      local id, menge = string.match(s, "^[^;]*;(%d+);(%d+)")
      id, menge = tonumber(id), tonumber(menge)
      if id and menge and menge > 0 then
        local e = ziel[id]
        if not e then
          e = { t = 0, b = 0, p = 0, a = 0 }
          ziel[id] = e
        end
        e[ort] = e[ort] + menge
      end
    end
  end
end

-- Der Bestand aller Charaktere: { namen, chars[name] = { zeiten }, items[id] = { id, ges, ah, je[name] }, liste }.
-- Neu gezaehlt nur, wenn sich eine Lesezeit geaendert hat.
local function Alle()
  local db = RobsHandelDB
  local roh = {}
  if type(db) == "table" and type(db.bestand) == "table" then
    roh = db.bestand
  end
  local namen, zeichen = {}, {}
  for name, z in pairs(roh) do
    if type(name) == "string" and type(z) == "table" then
      table.insert(namen, name)
    end
  end
  table.sort(namen)
  for i = 1, #namen do
    local z = roh[namen[i]]
    table.insert(zeichen, namen[i])
    for j = 1, #TEILE do
      local t = Teil(z, TEILE[j])
      local n = t and ((type(t.p) == "table" and #t.p) or (type(t.b) == "table" and #t.b)) or 0
      table.insert(zeichen, tostring(t and tonumber(t.zeit) or "-") .. "/" .. tostring(n))
    end
  end
  local s = table.concat(zeichen, "|")
  if cache.zeichen == s and cache.liste then
    return cache
  end
  local items, liste, chars = {}, {}, {}
  for i = 1, #namen do
    local name = namen[i]
    local z = roh[name]
    local zeiten = {}
    for j = 1, #TEILE do
      local t = Teil(z, TEILE[j])
      zeiten[TEILE[j]] = t and tonumber(t.zeit) or nil
    end
    chars[name] = { zeiten = zeiten }
    local je = {}
    local t = Teil(z, "taschen")
    Zaehle(t and t.p, je, "t")
    t = Teil(z, "bank")
    Zaehle(t and t.p, je, "b")
    t = Teil(z, "post")
    if t and type(t.b) == "table" then
      for k = 1, #t.b do
        local brief = t.b[k]
        if type(brief) == "table" then
          Zaehle(brief.p, je, "p")
        end
      end
    end
    t = Teil(z, "auktionen")
    Zaehle(t and t.p, je, "a")
    for id, e in pairs(je) do
      local x = items[id]
      if not x then
        x = { id = id, ges = 0, ah = 0, je = {} }
        items[id] = x
        table.insert(liste, x)
      end
      x.je[name] = e
      x.ges = x.ges + e.t + e.b + e.p
      x.ah = x.ah + e.a
    end
  end
  cache = { zeichen = s, namen = namen, chars = chars, items = items, liste = liste }
  return cache
end

-- Normalpreis aus dem Paket (Tooltip-Abschnitt), sonst nil. Kein eigener Preis.
local function Preis(tt, id)
  if type(tt) ~= "table" then
    return nil
  end
  local e = tt[id]
  if type(e) ~= "table" then
    return nil
  end
  local n = tonumber(e.n)
  if n and n > 0 then
    return n
  end
  return nil
end

local function TeileText(zeiten)
  local z = {}
  for j = 1, #TEILE do
    local t = zeiten[TEILE[j]]
    local wann = T("nie")
    if t then
      wann = GB.Wann(t)
    end
    table.insert(z, T("teil_" .. TEILE[j]) .. " " .. wann)
  end
  return table.concat(z, " · ")
end

-- Was die Filter Charakter und Ort von einem Posten sehen: Menge (mit Auktionen), davon in Auktion, Charaktere und Orte mit Menge.
local function ImFilter(x)
  local menge, ah, namen, orte = 0, 0, {}, {}
  if not x then
    return menge, ah, namen, orte
  end
  for i = 1, #(cache.namen or {}) do
    local name = cache.namen[i]
    local e = x.je[name]
    if e and (zustand.filter == nil or zustand.filter == name) then
      local hier = 0
      for _, o in ipairs(ORTE) do
        if (zustand.ort == nil or zustand.ort == o) and e[o] > 0 then
          hier = hier + e[o]
          orte[o] = true
          if o == "a" then
            ah = ah + e[o]
          end
        end
      end
      if hier > 0 then
        menge = menge + hier
        table.insert(namen, name)
      end
    end
  end
  return menge, ah, namen, orte
end

local function FilterAn()
  return zustand.filter ~= nil or zustand.ort ~= nil
end

-- Spalten Charakter und Ort: ein Name oder die Zahl, ein Ort oder die Zahl.
local function CharText(namen)
  if #namen == 0 then
    return nil
  elseif #namen == 1 then
    return namen[1]
  end
  return #namen
end

local function OrtText(orte)
  local liste = {}
  for _, o in ipairs(ORTE) do
    if orte[o] then
      table.insert(liste, T(ORT_KURZ[o]))
    end
  end
  if #liste == 0 then
    return nil
  elseif #liste == 1 then
    return liste[1]
  end
  return TF("orte_zahl", #liste)
end

-- Wo ein Item liegt, je Charakter: "Rob: 20 Taschen, 5 Bank".
local function OrteZeilen(x, zeilen)
  local a = cache
  for i = 1, #(a.namen or {}) do
    local name = a.namen[i]
    local e = x.je[name]
    if e then
      local teile = {}
      if e.t > 0 then
        table.insert(teile, TF("menge_ort", e.t, T("teil_taschen")))
      end
      if e.b > 0 then
        table.insert(teile, TF("menge_ort", e.b, T("teil_bank")))
      end
      if e.p > 0 then
        table.insert(teile, TF("menge_ort", e.p, T("teil_post")))
      end
      if e.a > 0 then
        table.insert(teile, TF("menge_ort", e.a, T("teil_auktionen")))
      end
      if #teile > 0 then
        table.insert(zeilen, name .. ": " .. table.concat(teile, ", "))
      end
    end
  end
end

-- Wo es liegt, aus dem eigenen Bestand (Bestand.lua).
local function OrteDazu(id, zeilen)
  local x = Alle().items[id]
  if x then
    OrteZeilen(x, zeilen)
  end
end

-- "liegt seit": Tage im Lager aus dem Paket (lagerhueter); "≥ n", wenn es schon in der ersten Aufnahme lag; "< 1" am ersten Tag.
local function LiegtSeit(tage, seitBeginn)
  tage = tonumber(tage)
  if not tage then
    return nil
  end
  if seitBeginn then
    return TF("tage_mind", tage)
  elseif tage < 1 then
    return T("tage_unter_eins")
  end
  return tostring(tage)
end

-- Betrag mit Vorzeichen (Geldregel; "-" und "+" in ASCII, nie "-0").
local function MitVorzeichen(k)
  k = tonumber(k)
  if not k then
    return nil
  end
  k = math.floor(k + 0.5)
  if k > 0 then
    return GB.Farbig(GB.GRUEN, "+" .. GB.Geld(k))
  elseif k < 0 then
    return GB.Farbig(GB.ROT, "-" .. GB.Geld(-k))
  end
  return GB.Geld(0)
end

local function Urteil(schluessel)
  schluessel = tostring(schluessel or "")
  local wort = texte["u_" .. schluessel] or DE["u_" .. schluessel] or schluessel
  return { text = wort, farbe = URTEIL_FARBE[schluessel] or GB.WEISS }
end

local function Empfehlung(e)
  e = tostring(e or "")
  if not EMPFEHLUNG[e] then
    return nil
  end
  return { wort = T("e_" .. e), symbol = "aktion_" .. e }
end

-- Die Posten des Pakets nach Item-ID (lagerhueter.items: Tage im Lager und Empfehlung des freien Teils).
local function LangeNachItem()
  local d = GB.Daten("lagerhueter")
  local aus = {}
  if type(d) == "table" and type(d.items) == "table" then
    for i = 1, #d.items do
      local e = d.items[i]
      if type(e) == "table" and tonumber(e.id) then
        aus[tonumber(e.id)] = e
      end
    end
  end
  return aus
end

-- Reserviert: Versorgung (Paket: Mindestbestand je Item; ohne Paket die eigenen Vorratslisten), Raid (Paket) und Festlegungen
-- (Tooltip-Urteil im Paket). Je Posten die Gruende, die noetige Menge und was fehlt.
local function Reserven(a, tt)
  local res, liste = {}, {}
  local function Eintrag(id)
    local e = res[id]
    if not e then
      e = { id = id, gruende = {}, arten = {} }
      res[id] = e
      table.insert(liste, e)
    end
    return e
  end
  local vers = GB.Daten("versorgung")
  local mitVersorgung = false
  if type(vers) == "table" and type(vers.items) == "table" then
    for i = 1, #vers.items do
      local v = vers.items[i]
      local id = type(v) == "table" and tonumber(v.id)
      local m = type(v) == "table" and tonumber(v.min) or 0
      if id and m > 0 then
        mitVersorgung = true
        local e = Eintrag(id)
        e.vorrat = math.max(e.vorrat or 0, m)
        e.arten.versorgung = true
        if type(v.name) == "string" and v.name ~= "" then
          e.name = v.name
        end
        table.insert(e.gruende, TF("res_versorgung", m))
      end
    end
  end
  local raid = GB.Daten("raid")
  local wer = GB.Daten("raidCharakter")
  if type(raid) == "table" then
    for i = 1, #raid do
      local r = raid[i]
      local id = type(r) == "table" and tonumber(r.id)
      local je = type(r) == "table" and tonumber(r.je) or 0
      if id and je > 0 then
        local e = Eintrag(id)
        e.raid = math.max(e.raid or 0, je)
        e.arten.raid = true
        if type(r.name) == "string" and r.name ~= "" then
          e.name = r.name
        end
        if type(wer) == "string" and wer ~= "" then
          table.insert(e.gruende, TF("res_raid_wer", wer, je))
        else
          table.insert(e.gruende, TF("res_raid", je))
        end
      end
    end
  end
  if not mitVersorgung and RH.ListenSicht then
    local ok, sicht = pcall(RH.ListenSicht)
    if ok and type(sicht) == "table" and type(sicht.zeilen) == "table" and type(sicht.listen) == "table" then
      for i = 1, #sicht.zeilen do
        local z = sicht.zeilen[i]
        local l = type(z) == "table" and sicht.listen[z.liste]
        local id = type(z) == "table" and tonumber(z.item)
        if id and type(l) == "table" and l.art == "vorrat" and not z.entfernt then
          local m, schluessel = tonumber(z.min), "res_vorrat"
          if not m or m <= 0 then
            m, schluessel = tonumber(z.ziel), "res_vorrat_ziel"
          end
          if m and m > 0 then
            local e = Eintrag(id)
            e.vorrat = math.max(e.vorrat or 0, m)
            e.arten.versorgung = true
            table.insert(e.gruende, TF(schluessel, tostring(l.name or l.id or ""), m))
          end
        end
      end
    end
  end
  if type(tt) == "table" then
    for k, d in pairs(tt) do
      local id = tonumber(k)
      if id and type(d) == "table" and (d.u == "behalten" or (d.u == "raid" and not (res[id] and res[id].raid))) then
        local e = Eintrag(id)
        e.fest = true
        e.arten.behalten = true
        table.insert(e.gruende, TF("res_fest", tostring(d.w or T("wort_fest"))))
      end
    end
  end
  for i = 1, #liste do
    local e = liste[i]
    local x = a.items[e.id]
    e.x = x
    e.menge = x and (x.ges + x.ah) or 0
    e.noetig = math.max(e.raid or 0, e.vorrat or 0)
    if e.fest then
      e.noetig = math.max(e.noetig, e.menge)               -- "behalten" ohne Zahl: alles ist reserviert (wie die Seite)
    end
    e.fehlt = math.max(0, e.noetig - e.menge)
    e.reserviert = math.min(e.menge, e.noetig)
  end
  table.sort(liste, function(u, v)
    if u.fehlt ~= v.fehlt then
      return u.fehlt > v.fehlt
    end
    if u.noetig ~= v.noetig then
      return u.noetig > v.noetig
    end
    return u.id < v.id
  end)
  return liste, res
end

local function ReservenNachItem()
  local a = Alle()
  local _, nachItem = Reserven(a, GB.Daten("tooltip"))
  return nachItem
end

-- ---------------------------------------------------------------------------
-- Flaeche, Tabellen und Filter (Spalten wie die Seite; weg-Spalten fallen bei Platzmangel in den Tooltip)
-- ---------------------------------------------------------------------------

local function Flaeche()
  if RH.Grob and type(RH.Grob.Flaeche) == "function" then
    local ok, w, h = pcall(RH.Grob.Flaeche)
    if ok and tonumber(w) and tonumber(h) then
      return tonumber(w), tonumber(h)
    end
  end
  return 760, 500
end

local function Spalten(reiter)
  local item = { titel = L["sp_item"], art = "item" }
  local menge = { titel = L["sp_menge"], art = "zahl", breite = 48 }
  local charakter = { titel = T("sp_charakter"), art = "text", breite = 84, weg = 2 }
  local ort = { titel = T("sp_ort"), art = "text", breite = 64, weg = 3 }
  local liegt = { titel = T("sp_liegt_seit"), art = "zahl", breite = 68, tipp = T("sp_liegt_tipp") }
  if reiter == "bestand" then
    return { item, menge, charakter, ort, { titel = T("sp_frei"), art = "zahl", breite = 48, weg = 1 },
             { titel = T("sp_reserviert"), art = "zahl", breite = 68 }, { titel = T("sp_wert"), art = "geld", breite = 84 },
             { titel = liegt.titel, art = "zahl", breite = 68, weg = 1, tipp = liegt.tipp },
             { titel = T("sp_empfehlung"), art = "aktion", breite = 108 } }
  elseif reiter == "reserviert" then
    return { item, menge, charakter, ort, { titel = T("sp_frei"), art = "zahl", breite = 48, weg = 1 },
             { titel = T("sp_reserviert"), art = "zahl", breite = 68 }, { titel = T("sp_grund"), art = "text", breite = 104 },
             { titel = T("sp_wert"), art = "geld", breite = 84 }, { titel = liegt.titel, art = "zahl", breite = 68, weg = 1, tipp = liegt.tipp } }
  elseif reiter == "liegt_lange" then
    return { item, menge, charakter, ort, { titel = T("sp_wert"), art = "geld", breite = 84 },
             { titel = T("sp_eingestellt"), art = "zahl", breite = 64, weg = 4 }, { titel = T("sp_verkauft"), art = "zahl", breite = 52, weg = 4 },
             { titel = T("sp_abgelaufen"), art = "zahl", breite = 64, weg = 4 }, { titel = T("sp_gebuehren"), art = "geld", breite = 72 },
             liegt, { titel = T("sp_urteil"), art = "zustand", breite = 76 }, { titel = T("sp_empfehlung"), art = "aktion", breite = 108 } }
  end
  return { item, menge, charakter, ort, { titel = T("sp_einstand"), art = "geld", breite = 84 },
           { titel = T("sp_wert_heute"), art = "geld", breite = 84 },
           { titel = T("sp_differenz"), art = "geld", breite = 88, tipp = T("sp_differenz_tipp") },
           { titel = T("sp_urteil"), art = "zustand", breite = 124 }, { titel = T("sp_tage"), art = "zahl", breite = 40, tipp = T("sp_tage_tipp") } }
end

local REITER = { "bestand", "reserviert", "liegt_lange", "kapital" }
local ZWECK_FOLGE = { "eigen", "handel", "unbekannt" }

-- Zweck je Item wie die Seite /lager (Paket: lagerZweck, e/h/g): Handelsware, Eigenbedarf (auch ganz gebunden) oder unbekannt.
-- nil, wenn der Abschnitt fehlt (dann gibt es keinen Zweck-Filter). Gibt (zweck, gebunden) zurueck.
local zweckCache = { quelle = nil }
local function Zweck(id)
  local lz = GB.Daten("lagerZweck")
  if type(lz) ~= "table" then
    return nil
  end
  if zweckCache.quelle ~= lz then
    zweckCache = { quelle = lz, e = {}, h = {}, g = {} }
    for _, k in ipairs({ "e", "h", "g" }) do
      for _, nr in ipairs(type(lz[k]) == "table" and lz[k] or {}) do
        if tonumber(nr) then
          zweckCache[k][tonumber(nr)] = true
        end
      end
    end
  end
  local c = zweckCache
  if c.h[id] then
    return "handel", c.g[id]
  elseif c.e[id] or c.g[id] then
    return "eigen", c.g[id]
  end
  return "unbekannt", nil
end

-- Gruppen der Filterleisten. Die Charakterknoepfe sind Plaetze (c1 ...), die beim Zeichnen ihre Namen bekommen.
local function Gruppen(welche)
  local alle = { "alle", T("f_alle") }
  if welche == "basis" then
    local chars = { alle }
    for i = 1, CHARAKTERE_MAX do
      table.insert(chars, { "c" .. i, "" })
    end
    local orte = { alle }
    for _, o in ipairs(ORTE) do
      table.insert(orte, { o, T(ORT_KURZ[o]) })
    end
    return { { schluessel = "charakter", titel = T("f_charakter"), wahl = chars }, { schluessel = "ort", titel = T("f_ort"), wahl = orte } }
  elseif welche == "empfehlung" then
    local w = { alle }
    for _, e in ipairs(EMPFEHLUNG_FOLGE) do
      table.insert(w, { e, T("e_" .. e) })
    end
    return { { schluessel = "empfehlung", titel = T("f_empfehlung"), wahl = w } }
  elseif welche == "bestand2" then
    return { { schluessel = "res", titel = T("f_reserviert"), wahl = { alle, { "ja", T("f_ja") }, { "nein", T("f_nein") } } },
             { schluessel = "sortierung", titel = T("f_sortiert"), wahl = { { "menge", T("sort_menge") }, { "wert", T("sort_wert") } } } }
  elseif welche == "zweck" then
    local w = { alle }
    for _, z in ipairs(ZWECK_FOLGE) do
      table.insert(w, { z, T("z_" .. z) })
    end
    return { { schluessel = "zweck", titel = T("f_zweck"), wahl = w } }
  elseif welche == "grund" then
    local w = { alle }
    for _, g in ipairs(GRUND_FOLGE) do
      table.insert(w, { g, T("g_" .. g) })
    end
    return { { schluessel = "grund", titel = T("f_grund"), wahl = w } }
  elseif welche == "urteil" then
    local w = { alle }
    for _, u in ipairs(LANGE_FOLGE) do
      table.insert(w, { u, T("u_" .. u) })
    end
    return { { schluessel = "urteil", titel = T("f_urteil"), wahl = w } }
  end
  local w = { alle }
  for _, u in ipairs(KAPITAL_FOLGE) do
    table.insert(w, { u, T("u_" .. u) })
  end
  return { { schluessel = "kurteil", titel = T("f_urteil"), wahl = w } }
end

-- Welche Filterleisten ein Reiter zeigt (unter der gemeinsamen Leiste Charakter und Ort).
local LEISTEN = { bestand = { "basis", "empfehlung", "bestand2", "zweck" }, reserviert = { "basis", "grund" }, liegt_lange = { "basis", "urteil" },
                  kapital = { "basis", "kurteil" } }

local function FilterKlick(gruppe, wahl)
  if gruppe == "charakter" then
    local name = nil
    local nr = tonumber(string.match(tostring(wahl), "^c(%d+)$"))
    if nr and rahmen and rahmen.slotName then
      name = rahmen.slotName[nr]
    end
    zustand.filter = name
  elseif gruppe == "ort" then
    if wahl == "alle" then
      zustand.ort = nil
    else
      zustand.ort = wahl
    end
  else
    zustand[gruppe] = wahl
  end
  for _, r in ipairs(REITER) do
    zustand.seite[r] = 1
  end
  RH.GrobZeichne()
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal)
-- ---------------------------------------------------------------------------

local function BaueLager(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  local w, h = Flaeche()
  p.breite, p.hoehe = w, h
  -- Kacheln wie die Seite: Lagerwert, davon frei, reserviert | Fuers AH, Fuer den Haendler
  p.reihe1 = GB.BaueKachelReihe(p, 5, w, { bezug = p, punkt = "TOPLEFT", x = 0, y = 0 })   -- eine Reihe (kein Mauerstein)
  p.filterOben = -(KACHEL_HOCH + ABSTAND)
  p.leisten = {}
  for _, name in ipairs({ "basis", "empfehlung", "bestand2", "zweck", "grund", "urteil", "kurteil" }) do
    local f = GB.BaueFilterLeiste(p, Gruppen(name), FilterKlick, { breite = w })
    f:Hide()
    p.leisten[name] = f
  end
  -- Eine Karte, darin je Reiter eine Tabelle (nur eine sichtbar)
  p.karte = GB.BaueKarte(p, "", "", { breite = w, hoehe = 200 })
  local x, y, innen = GB.KartenInnen(p.karte)
  p.tabellen = {}
  for _, r in ipairs(REITER) do
    local reiter = r
    local t = GB.BaueTabelle(p.karte, Spalten(reiter), { breite = innen, zeilen = ZEILEN_MAX, hoehe = ZEILE_HOCH, itemMin = ITEM_MIN,
      fussUnten = true, beimBlaettern = function(seite)
        zustand.seite[reiter] = seite
      end })
    t:SetPoint("TOPLEFT", p.karte, "TOPLEFT", x, y)
    t:Hide()
    p.tabellen[reiter] = t
  end
  p.slotName = {}
  rahmen = p
  return p
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Kacheln, Filter, Karte
-- ---------------------------------------------------------------------------

-- Kacheln aus dem Paket (kopf, uebersicht) und was das Addon selbst zaehlt (reserviert, in Auktion).
local function ZeichneKacheln(p)
  local kopf = GB.Daten("kopf")
  local u = GB.Daten("uebersicht")
  local tt = GB.Daten("tooltip")
  local a = Alle()
  local auktion, resWert, resPosten = 0, 0, 0
  for i = 1, #a.liste do
    local x = a.liste[i]
    local n = Preis(tt, x.id)
    if n and x.ah > 0 then
      auktion = auktion + n * x.ah
    end
  end
  local liste, _ = Reserven(a, tt)
  for i = 1, #liste do
    local e = liste[i]
    if e.reserviert > 0 then
      resPosten = resPosten + 1
      local n = Preis(tt, e.id)
      if n then
        resWert = resWert + n * e.reserviert
      end
    end
  end
  -- Genau aus dem Paket (kopf.lwAuktion, lwRes, lwResPosten, lwFreiPosten wie die Seite); -1 oder fehlend: die eigene Rechnung oben.
  local function Genau(feld)
    local w = type(kopf) == "table" and tonumber(kopf[feld])
    if w and w >= 0 then
      return w
    end
    return nil
  end
  local resTipp, auktionTipp = T("k_res_tipp"), "k_auktion_tipp"
  if Genau("lwAuktion") then
    auktion, auktionTipp = Genau("lwAuktion"), "k_auktion_tipp_genau"
  end
  if Genau("lwRes") and Genau("lwResPosten") then
    resWert, resPosten, resTipp = Genau("lwRes"), Genau("lwResPosten"), T("k_res_tipp_genau")
  end
  local eins, zwei = {}, {}
  if type(kopf) == "table" and tonumber(kopf.lw) then
    local posten = tonumber(kopf.lwPosten) or 0
    local klein = TF("k_lagerwert_klein_ohne", posten)
    if auktion > 0 then
      klein = TF("k_lagerwert_klein", posten, GB.Kurz(auktion))
    end
    table.insert(eins, { titel = T("k_lagerwert"), wert = GB.Geld(tonumber(kopf.lw)), klein = klein, symbol = "bereich_lager",
                         tipp = TF(auktionTipp, GB.Geld(auktion)) })
    if tonumber(kopf.lwFrei) then
      local lange = GB.Daten("lagerhueter")
      local frei = Genau("lwFreiPosten") or (type(lange) == "table" and tonumber(lange.anzahl))
      local k = { titel = T("k_frei"), wert = GB.Geld(tonumber(kopf.lwFrei)) }
      if frei then
        k.klein = TF("k_frei_klein", frei)
      end
      table.insert(eins, k)
    end
  end
  if resPosten > 0 or #eins > 0 then
    table.insert(eins, { titel = T("k_res"), wert = GB.Geld(resWert), klein = TF("k_res_klein", resPosten), symbol = "zustand_reserviert",
                         tipp = resTipp })
  end
  local leiste = type(u) == "table" and u.leiste
  if type(leiste) == "table" then
    if tonumber(leiste.ah) then
      table.insert(zwei, { titel = T("k_ah"), wert = GB.Geld(tonumber(leiste.ah)), klein = TF("k_ah_klein", tonumber(leiste.ahn) or 0),
                           symbol = "aktion_ah" })
    end
    if tonumber(leiste.hd) then
      table.insert(zwei, { titel = T("k_haendler"), wert = GB.Geld(tonumber(leiste.hd)), klein = TF("k_haendler_klein", tonumber(leiste.hdn) or 0),
                           symbol = "aktion_haendler" })
    end
  end
  for _, k in ipairs(zwei) do
    table.insert(eins, k)
  end
  GB.FuelleKachelReihe(p.reihe1, eins, { breite = p.breite })
end

-- Knoepfe einer Leiste zeigen oder verstecken: sichtbar[gruppe][wahl] = Text (nil: versteckt). Die Bausteinleiste kennt nur feste
-- Knoepfe; hier wird ihre Liste je Gruppe auf die sichtbaren gekuerzt (die volle Liste bleibt in g.alleKnoepfe).
local function Waehlbar(f, sichtbar)
  for _, g in ipairs(f.gruppen) do
    if not g.alleKnoepfe then
      g.alleKnoepfe = g.knoepfe
    end
    local liste = {}
    for _, k in ipairs(g.alleKnoepfe) do
      local text = sichtbar[g.schluessel] and sichtbar[g.schluessel][k.wahlSchluessel]
      if text then
        k.inhalt = text
        k:Show()
        table.insert(liste, k)
      else
        k:Hide()
      end
    end
    g.knoepfe = liste
  end
end

-- Eine Gruppe mit Zahlen ("Einstellen 35"); ohne Zahlen, wenn die Leiste sonst zu breit wird. Gibt die Breite zurueck.
local function FuelleMitZahlen(p, f, gruppe, folge, wort, zahlen, gewaehlt, mehr)
  local function Sichtbar(mitZahl)
    local s = { [gruppe] = { alle = T("f_alle") } }
    for _, k in ipairs(folge) do
      local n = zahlen[k] or 0
      if n > 0 or gewaehlt[gruppe] == k then
        if mitZahl then
          s[gruppe][k] = TF("f_zahl", wort(k), n)
        else
          s[gruppe][k] = wort(k)
        end
      end
    end
    for name, w in pairs(mehr or {}) do
      s[name] = w
    end
    return s
  end
  Waehlbar(f, Sichtbar(true))
  local breite = GB.FuelleFilterLeiste(f, gewaehlt)
  if breite > p.breite then
    Waehlbar(f, Sichtbar(false))
    breite = GB.FuelleFilterLeiste(f, gewaehlt)
  end
  return breite
end

-- Die gemeinsame Leiste: Charakter (alle, die Namen) und Ort. Zu viele Namen fuer die Breite: die letzten fallen weg.
local function ZeichneBasis(p)
  local a = Alle()
  local f = p.leisten.basis
  if zustand.filter and not a.chars[zustand.filter] then
    zustand.filter = nil
  end
  local namen = {}
  for i = 1, math.min(CHARAKTERE_MAX, #a.namen) do
    namen[i] = a.namen[i]
  end
  if zustand.filter then
    local da = false
    for i = 1, #namen do
      da = da or namen[i] == zustand.filter
    end
    if not da and #namen > 0 then
      namen[#namen] = zustand.filter                         -- der gewaehlte Charakter bleibt immer sichtbar
    end
  end
  local breite = p.breite + 1
  while true do
    local s = { charakter = { alle = T("f_alle") }, ort = { alle = T("f_alle") } }
    p.slotName = {}
    local wahl = "alle"
    for i = 1, #namen do
      s.charakter["c" .. i] = namen[i]
      p.slotName[i] = namen[i]
      if namen[i] == zustand.filter then
        wahl = "c" .. i
      end
    end
    for _, o in ipairs(ORTE) do
      s.ort[o] = T(ORT_KURZ[o])
    end
    Waehlbar(f, s)
    breite = GB.FuelleFilterLeiste(f, { charakter = wahl, ort = zustand.ort or "alle" })
    if breite <= p.breite or #namen <= 1 then
      break
    end
    table.remove(namen)
  end
  return breite
end

-- Leisten des Reiters zeigen; gibt die Oberkante der Karte zurueck.
local function ZeigeLeisten(p, reiter, zahlen)
  local folge = LEISTEN[reiter] or { "basis" }
  for name, f in pairs(p.leisten) do
    f:Hide()
  end
  local y = p.filterOben
  for _, name in ipairs(folge) do
    local f = p.leisten[name]
    if name == "zweck" and type(GB.Daten("lagerZweck")) ~= "table" then
      f = nil
    end
    if f then
      f:ClearAllPoints()
      f:SetPoint("TOPLEFT", p, "TOPLEFT", 0, y)
      if name == "basis" then
        ZeichneBasis(p)
      elseif name == "empfehlung" then
        FuelleMitZahlen(p, f, "empfehlung", EMPFEHLUNG_FOLGE, function(k) return T("e_" .. k) end, zahlen or {},
                        { empfehlung = zustand.empfehlung })
      elseif name == "bestand2" then
        Waehlbar(f, { res = { alle = T("f_alle"), ja = T("f_ja"), nein = T("f_nein") }, sortierung = { menge = T("sort_menge"), wert = T("sort_wert") } })
        GB.FuelleFilterLeiste(f, { res = zustand.res, sortierung = zustand.sortierung })
      elseif name == "zweck" then
        FuelleMitZahlen(p, f, "zweck", ZWECK_FOLGE, function(k) return T("z_" .. k) end, zahlen and zahlen.zweck or {}, { zweck = zustand.zweck })
      elseif name == "grund" then
        FuelleMitZahlen(p, f, "grund", GRUND_FOLGE, function(k) return T("g_" .. k) end, zahlen or {}, { grund = zustand.grund })
      elseif name == "urteil" then
        FuelleMitZahlen(p, f, "urteil", LANGE_FOLGE, function(k) return T("u_" .. k) end, zahlen or {}, { urteil = zustand.urteil })
      else
        FuelleMitZahlen(p, f, "kurteil", KAPITAL_FOLGE, function(k) return T("u_" .. k) end, zahlen or {}, { kurteil = zustand.kurteil })
      end
      f:Show()
      y = y - FILTER_HOCH - FILTER_LUECKE
    end
  end
  return y - (ABSTAND - FILTER_LUECKE)
end

-- Karte unter den Filtern bis zum unteren Rand; zeigt die Tabelle des Reiters mit so vielen Zeilen, wie hineinpassen.
local function ZeigeKarte(p, reiter, oben, titel, verweis, tipp, zeilen, leer, fuss)
  local hoehe = p.hoehe + oben
  GB.FuelleKarte(p.karte, { titel = titel, verweis = verweis or "", tipp = tipp, hoehe = hoehe })
  p.karte:ClearAllPoints()
  p.karte:SetPoint("TOPLEFT", p, "TOPLEFT", 0, oben)
  local sichtbar = math.floor((hoehe - GB.KartenHoehe(0) - TAB_KOPF - TAB_FUSS) / ZEILE_HOCH)
  sichtbar = math.max(1, math.min(ZEILEN_MAX, sichtbar))
  for _, r in ipairs(REITER) do
    if r ~= reiter then
      p.tabellen[r]:Hide()
    end
  end
  local t = p.tabellen[reiter]
  t:Show()
  return GB.FuelleTabelle(t, zeilen, { zeilen = sichtbar, seite = zustand.seite[reiter] or 1, leer = leer, fuss = fuss })
end

local function StandTipp(a, mitPreis, posten)
  local z = { T("stand_titel") }
  for i = 1, #a.namen do
    local name = a.namen[i]
    table.insert(z, name .. ": " .. TeileText(a.chars[name].zeiten))
  end
  table.insert(z, T("stand_hinweis"))
  if posten and posten > 0 then
    table.insert(z, TF("stand_wert", mitPreis or 0, posten))
  end
  return table.concat(z, "\n")
end

local function StandVerweis()
  local erzeugt = tonumber(GB.Daten("erzeugt")) or 0
  if erzeugt > 0 then
    return TF("stand_paket", GB.Wann(erzeugt))
  end
  return ""
end

local function NachMenge(a, b)
  if a.menge ~= b.menge then
    return a.menge > b.menge
  end
  return a.id < b.id
end

local function NachWert(a, b)
  local wa, wb = a.wert or -1, b.wert or -1
  if wa ~= wb then
    return wa > wb
  end
  return NachMenge(a, b)
end

local function ZeichneBestand(p)
  local a = Alle()
  local tt = GB.Daten("tooltip")
  local erzeugt = tonumber(GB.Daten("erzeugt")) or 0
  local lange = LangeNachItem()
  local res = ReservenNachItem()
  local posten, stueck, summe, mitPreis = {}, 0, 0, 0
  local zahlen = { zweck = {} }
  for i = 1, #a.liste do
    local x = a.liste[i]
    local menge, ah, namen, orte = ImFilter(x)
    if menge > 0 then
      local e = res[x.id]
      local reserviert = 0
      if e then
        reserviert = math.min(menge, e.reserviert or 0)
      end
      local frei = math.max(0, menge - reserviert - ah)
      local l = lange[x.id]
      local empf = nil
      if l and frei > 0 and EMPFEHLUNG[tostring(l.empfehlung or "")] then
        empf = tostring(l.empfehlung)
      end
      local passt = (zustand.res == "alle" or (zustand.res == "ja") == (reserviert > 0))
      local zweck, gebunden = Zweck(x.id)
      if passt and zweck then
        zahlen.zweck[zweck] = (zahlen.zweck[zweck] or 0) + 1
      end
      passt = passt and (not zweck or zustand.zweck == "alle" or zustand.zweck == zweck)
      if passt and empf then
        zahlen[empf] = (zahlen[empf] or 0) + 1
      end
      if passt and (zustand.empfehlung == "alle" or zustand.empfehlung == empf) then
        local n = Preis(tt, x.id)
        local wert = nil
        if n then
          wert = n * menge
          summe = summe + wert
          mitPreis = mitPreis + 1
        end
        stueck = stueck + menge
        table.insert(posten, { x = x, id = x.id, menge = menge, ah = ah, n = n, wert = wert, namen = namen, orte = orte, frei = frei,
                               reserviert = reserviert, lange = l, empf = empf, res = e, zweck = zweck, gebunden = gebunden })
      end
    end
  end
  if zustand.sortierung == "wert" then
    table.sort(posten, NachWert)
  else
    table.sort(posten, NachMenge)
  end
  local oben = ZeigeLeisten(p, "bestand", zahlen)
  local zeilen = {}
  for _, v in ipairs(posten) do
    local tipp = {}
    OrteZeilen(v.x, tipp)
    if v.n and erzeugt > 0 then
      table.insert(tipp, TF("tipp_preis", GB.Geld(v.n), GB.Wann(erzeugt)))
    end
    if v.ah > 0 then
      table.insert(tipp, TF("tipp_ah", v.ah))
    end
    if v.res then
      for _, g in ipairs(v.res.gruende) do
        table.insert(tipp, g)
      end
      if v.frei <= 0 then
        table.insert(tipp, T("tipp_ganz"))
      end
    end
    local liegt = nil
    if v.lange then
      liegt = LiegtSeit(v.lange.tage, v.lange.seitBeginn)
      if v.empf then
        table.insert(tipp, TF("tipp_empfehlung", T("e_" .. v.empf)))
      end
    end
    if v.zweck and v.gebunden then
      table.insert(tipp, TF("tipp_zweck_gebunden", T("z_" .. v.zweck)))
    elseif v.zweck then
      table.insert(tipp, TF("tipp_zweck", T("z_" .. v.zweck)))
    end
    local urteil = type(tt) == "table" and type(tt[v.id]) == "table" and tt[v.id].w
    if type(urteil) == "string" and urteil ~= "" then
      table.insert(tipp, TF("tipp_grund", urteil))
    end
    table.insert(zeilen, { zellen = { { item = v.id }, v.menge, CharText(v.namen), OrtText(v.orte), v.frei, v.reserviert, v.wert, liegt,
                                      Empfehlung(v.empf) }, tipp = tipp })
  end
  local titel = TF("b_titel", #posten, stueck)
  if mitPreis > 0 then
    titel = TF("b_titel_wert", #posten, stueck, GB.Geld(summe))
  end
  local leer = T("leer")
  if FilterAn() or zustand.res ~= "alle" or zustand.empfehlung ~= "alle" then
    leer = T("leer_filter")
  end
  return ZeigeKarte(p, "bestand", oben, titel, StandVerweis(), StandTipp(a, mitPreis, #posten), zeilen, leer)
end

local function ZeichneReserviert(p)
  local a = Alle()
  local tt = GB.Daten("tooltip")
  local liste = Reserven(a, tt)
  local lange = LangeNachItem()
  local zahlen, zeilen = {}, {}
  for _, e in ipairs(liste) do
    local menge, ah, namen, orte = ImFilter(e.x)
    if not FilterAn() then
      menge = e.menge
    end
    if menge > 0 or not FilterAn() then
      for _, g in ipairs(GRUND_FOLGE) do
        if e.arten[g] then
          zahlen[g] = (zahlen[g] or 0) + 1
        end
      end
      if zustand.grund == "alle" or e.arten[zustand.grund] then
        local tipp = {}
        for i = 1, #e.gruende do
          table.insert(tipp, e.gruende[i])
        end
        table.insert(tipp, TF("res_hast", e.menge))
        if e.fehlt > 0 then
          table.insert(tipp, GB.Farbig(GB.ROT, TF("res_fehlt", e.fehlt)))
        elseif e.noetig > 0 then
          table.insert(tipp, TF("res_frei", e.menge - e.noetig))
        end
        if e.x then
          OrteZeilen(e.x, tipp)
        end
        local gruende = {}
        for _, g in ipairs(GRUND_FOLGE) do
          if e.arten[g] then
            table.insert(gruende, T("g_" .. g))
          end
        end
        local reserviert = math.min(menge, e.reserviert)
        local n = Preis(tt, e.id)
        local wert = nil
        if n then
          wert = n * reserviert
        end
        local l = lange[e.id]
        local liegt = nil
        if l then
          liegt = LiegtSeit(l.tage, l.seitBeginn)
        end
        local grund = table.concat(gruende, ", ")
        if e.fehlt > 0 then
          grund = { text = grund, farbe = GB.ROT }
        end
        table.insert(zeilen, { zellen = { { item = e.id, name = e.name }, menge, CharText(namen), OrtText(orte),
                                          math.max(0, menge - reserviert - ah), reserviert, grund, wert, liegt }, tipp = tipp })
      end
    end
  end
  local oben = ZeigeLeisten(p, "reserviert", zahlen)
  local leer = T("res_leer")
  if FilterAn() or zustand.grund ~= "alle" then
    leer = T("leer_filter")
  end
  return ZeigeKarte(p, "reserviert", oben, TF("res_titel", #zeilen), StandVerweis(), T("res_hinweis"), zeilen, leer)
end

-- ---------------------------------------------------------------------------
-- Liegt lange und Gebundenes Kapital (Paket: lagerhueter, kapital)
-- ---------------------------------------------------------------------------

-- Betrag fuer Kopfzeilen: 0 oder unbekannt als Strich.
local function KopfBetrag(k)
  k = tonumber(k)
  if not k or k <= 0 then
    return "-"
  end
  return GB.Geld(k)
end

local function LangeTipp(x)
  local z = {}
  local regel = tostring(x.regel or "")
  local zahl = REGEL[regel]
  if zahl == "" then
    table.insert(z, T("r_" .. regel))
  elseif zahl and tonumber(x[zahl]) == 0 and regel == "verkauf_kuerzlich" then
    table.insert(z, T("r_verkauf_heute"))
  elseif zahl and tonumber(x[zahl]) then
    table.insert(z, TF("r_" .. regel, tonumber(x[zahl])))
  end
  if tonumber(x.tage) then
    if x.seitBeginn then
      table.insert(z, TF("tipp_tage_mind", tonumber(x.tage)))
    else
      table.insert(z, TF("tipp_tage", tonumber(x.tage)))
    end
  end
  table.insert(z, TF("tipp_eingestellt", tonumber(x.eingestellt) or 0, tonumber(x.verkauft) or 0, tonumber(x.abgelaufen) or 0))
  if (tonumber(x.gebuehren) or 0) > 0 then
    table.insert(z, TF("tipp_gebuehren", GB.Geld(x.gebuehren)))
  end
  if tonumber(x.einstand) then
    table.insert(z, TF("tipp_bezahlt", GB.GeldGenau(x.einstand)))              -- Kosten eines Kaufs: genau
  end
  local e = tostring(x.empfehlung or "")
  if EMPFEHLUNG[e] then
    table.insert(z, TF("tipp_empfehlung", T("e_" .. e)))
  end
  OrteDazu(tonumber(x.id), z)
  return table.concat(z, "\n")
end

local function ZeichneLange(p, d)
  local items = type(d.items) == "table" and d.items or {}
  local anzahl = tonumber(d.anzahl) or #items
  Alle()
  local zahlen, zeilen = {}, {}
  for i = 1, #items do
    local x = items[i]
    if type(x) == "table" and tonumber(x.id) then
      local id = tonumber(x.id)
      local _, _, namen, orte = ImFilter(cache.items[id])
      if not FilterAn() or #namen > 0 then
        local u = tostring(x.urteil or "")
        zahlen[u] = (zahlen[u] or 0) + 1
        if zustand.urteil == "alle" or zustand.urteil == u then
          table.insert(zeilen, { zellen = { { item = id, name = x.name, q = x.q }, tonumber(x.menge) or 0, CharText(namen), OrtText(orte),
                                            tonumber(x.wert), tonumber(x.eingestellt), tonumber(x.verkauft), tonumber(x.abgelaufen),
                                            tonumber(x.gebuehren), LiegtSeit(x.tage, x.seitBeginn), Urteil(x.urteil), Empfehlung(x.empfehlung) },
                                 tipp = LangeTipp(x) })
        end
      end
    end
  end
  local oben = ZeigeLeisten(p, "liegt_lange", zahlen)
  local titel = TF("lange_titel", anzahl, KopfBetrag(d.wert), GB.Geld(tonumber(d.gebuehren) or 0))
  local fuss = nil
  if #items < anzahl then
    fuss = TF("gezeigt", #items, anzahl)
  end
  local leer = T("lange_leer")
  if FilterAn() or zustand.urteil ~= "alle" then
    leer = T("leer_filter")
  end
  return ZeigeKarte(p, "liegt_lange", oben, titel, StandVerweis(), nil, zeilen, leer, fuss)
end

local function KapitalTipp(x)
  local z = {}
  local u = tostring(x.urteil or "")
  if texte["k_" .. u] then
    table.insert(z, TF("k_" .. u))
  end
  local menge = math.max(1, tonumber(x.menge) or 1)
  -- Einstand = Kosten der Kaeufe (genau); je Stueck die Grenze, unter der ein Verkauf Verlust macht (Rob handelt danach)
  table.insert(z, TF("tipp_einstand", GB.GeldGenau(tonumber(x.einstand) or 0), GB.GeldGenau(math.floor((tonumber(x.einstand) or 0) / menge))))
  if tonumber(x.preis) then
    table.insert(z, TF("tipp_preis_heute", GB.Geld(x.preis)))
  end
  if tonumber(x.deckung) and tonumber(x.quote) then
    table.insert(z, TF("tipp_deckung", GB.Geld(x.deckung), tonumber(x.quote)))
  end
  table.insert(z, TF("tipp_lager_ah", tonumber(x.lager) or 0, tonumber(x.ah) or 0))
  if (tonumber(x.tage) or 0) > 0 then
    table.insert(z, TF("tipp_seit_kauf", tonumber(x.tage)))
  end
  OrteDazu(tonumber(x.id), z)
  return table.concat(z, "\n")
end

local function ZeichneKapital(p, d)
  local items = type(d.items) == "table" and d.items or {}
  Alle()
  -- je Charakter: kurz in der Fusszeile (hoechstens zwei, der Rest als "+n"), alle im Tooltip der Kartenzeile
  local je, kurz = { T("kap_char") }, {}
  if type(d.jeCharakter) == "table" then
    for i = 1, #d.jeCharakter do
      local c = d.jeCharakter[i]
      if type(c) == "table" and type(c.n) == "string" then
        local eintrag = TF("kap_char_eintrag", c.n, GB.Geld(tonumber(c.einstand) or 0), GB.Geld(tonumber(c.wert) or 0))
        table.insert(je, eintrag)
        if #kurz < 2 then
          table.insert(kurz, eintrag)
        end
      end
    end
    if #d.jeCharakter > 2 then
      table.insert(kurz, "+" .. tostring(#d.jeCharakter - 2))
    end
  end
  table.insert(je, T("kap_hinweis"))
  local zahlen, zeilen = {}, {}
  for i = 1, #items do
    local x = items[i]
    if type(x) == "table" and tonumber(x.id) then
      local id = tonumber(x.id)
      local _, _, namen, orte = ImFilter(cache.items[id])
      if not FilterAn() or #namen > 0 then
        local u = tostring(x.urteil or "")
        zahlen[u] = (zahlen[u] or 0) + 1
        if zustand.kurteil == "alle" or zustand.kurteil == u then
          local wert = tonumber(x.wert)
          local differenz = nil
          if wert and tonumber(x.einstand) then
            differenz = MitVorzeichen(wert - tonumber(x.einstand))
          end
          if not wert then
            wert = GB.Farbig(GB.GRAU, "?")
          end
          local tage = nil
          if tonumber(x.tage) then
            tage = tonumber(x.tage)
          end
          table.insert(zeilen, { zellen = { { item = id, name = x.name, q = x.q }, tonumber(x.menge) or 0, CharText(namen), OrtText(orte),
                                            tonumber(x.einstand), wert, differenz, Urteil(x.urteil), tage }, tipp = KapitalTipp(x) })
        end
      end
    end
  end
  local oben = ZeigeLeisten(p, "kapital", zahlen)
  local titel = TF("kap_titel", tonumber(d.anzahl) or #items, KopfBetrag(d.einstand), KopfBetrag(d.wert))
  local fuss = nil
  if #kurz > 0 then
    fuss = TF("kap_char_kurz", table.concat(kurz, ", "))
  end
  local leer = T("kap_leer")
  if FilterAn() or zustand.kurteil ~= "alle" then
    leer = T("leer_filter")
  end
  return ZeigeKarte(p, "kapital", oben, titel, StandVerweis(), table.concat(je, "\n"), zeilen, leer, fuss)
end

local function ZeichneKommt(p, reiter)
  local oben = ZeigeLeisten(p, "basis")
  return ZeigeKarte(p, reiter, oben, L["reiter_" .. tostring(reiter)], "", nil, {}, RH.LF("kommt", L["reiter_" .. tostring(reiter)]))
end

local function ZeichneLager(p, reiter)
  if GB.Kampf() then
    return true                    -- Kampfregel: nichts zeichnen; das naechste Zeichnen holt es nach
  end
  letzterReiter = reiter
  ZeichneKacheln(p)
  if reiter == "bestand" then
    return ZeichneBestand(p)
  elseif reiter == "reserviert" then
    return ZeichneReserviert(p)
  end
  local d = nil
  if reiter == "liegt_lange" then
    d = GB.Daten("lagerhueter")
    if type(d) == "table" then
      return ZeichneLange(p, d)
    end
  elseif reiter == "kapital" then
    d = GB.Daten("kapital")
    if type(d) == "table" then
      return ZeichneKapital(p, d)
    end
  end
  return ZeichneKommt(p, reiter)
end

-- ---------------------------------------------------------------------------
-- Neu zeichnen, wenn Bestand.lua neu gelesen haben kann (nur wenn dieser Bereich offen ist, einmal je NACHLESEN Sekunden)
-- ---------------------------------------------------------------------------

local function NachLesung()
  nachlesenGeplant = false
  if rahmen and rahmen:IsVisible() and (letzterReiter == "bestand" or letzterReiter == "reserviert") and not GB.Kampf() and RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

local function Geaendert()
  if nachlesenGeplant or not rahmen or not rahmen:IsVisible() then
    return
  end
  nachlesenGeplant = true
  RH.Spaeter(NACHLESEN, NachLesung)
end

RH.Bei("BAG_UPDATE_DELAYED", Geaendert)
RH.Bei("PLAYERBANKSLOTS_CHANGED", Geaendert)
RH.Bei("BANKFRAME_OPENED", Geaendert)
RH.Bei("MAIL_INBOX_UPDATE", Geaendert)
RH.Bei("OWNED_AUCTIONS_UPDATED", Geaendert)

if RH.GrobBereich then
  RH.GrobBereich("lager", BaueLager, ZeichneLager)
end
