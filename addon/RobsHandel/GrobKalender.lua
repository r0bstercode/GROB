-- RobsHandel, GROB-Bereich "Kalender" (S2d, doku\Gestaltung-Regeln.md Abschnitt 8: Kalender › Woche, Termine, Ziele). Die Wahrheit
-- ist die Seite /kalender (handel\fenster\kalenderseiten.py); der Export steht in handel\grobexport\kalender.py (Abschnitte kalWoche,
-- kalTermine, kalZiele). Flaeche 760 x 500 (RH.Grob.Flaeche), Karten wie die Uebersicht (GB.BaueKarte), Listen als GB.BaueTabelle.
--
--   Woche    Karte "Diese Woche": sieben Zeilen, heute zuerst. Je Tag oben die festen Eintraege (Frist der Versorgung, Kalender:
--            Raidoeffnung, Reset, Raidabend, eigene Fristen der Listen), darunter grau die Preisfenster ("vermutet", sagt nur, was war).
--            Darunter Karte "Danach": die drei Wochen nach den sieben Tagen als Tabelle (Tag, Termin, Art, Uhrzeit, betrifft).
--   Termine  Karte "Alle Termine": Filter Art (alle, Kalender, Fristen, Preisfenster), Tabelle Datum, Uhrzeit, Titel, Art,
--            Sicherheit, betrifft. Countdown und der Satz aus der Datei stehen im Tooltip der Zeile (ersetzt das Aufklappen).
--   Ziele    Karte "Deine Ziele": Ziel, Soll, Ist, fehlt, kostet, bis, Tage; Fortschritt und Notiz im Tooltip. Oben der Mindestbestand
--            der Versorgung (gedeckt von Posten), wenn das Paket ihn kennt.
-- Ohne Companion: Eigene Fristen kennt das Addon selbst (RH.ListenSicht, Feld frist; einkaufFrist aus dem Paket, falls da). Ein
-- Reiter ganz ohne Daten sagt ruhig "kommt". Hier wird nur gezaehlt und nach Datum sortiert; Muster, Kosten, Ist-Staende rechnet
-- der Companion. Der Countdown zaehlt Tage bis zum Datum und wird bei jedem Zeichnen neu gesetzt (Oeffnen, Reiterwechsel und,
-- solange der Bereich sichtbar ist, alle TAKT Sekunden ueber RH.Spaeter, damit "heute" nach Mitternacht stimmt). Kein OnUpdate.

local _, RH = ...
local GB = RH.GB

local BREITE, HOEHE = 760, 500     -- Seitenflaeche ausserhalb des AH (RH.Grob.Flaeche); der Bereich meldet kein schmal
local ABSTAND = GB.KARTE_ABSTAND
local TAKT = 300                   -- Sekunden zwischen zwei Neuzeichnungen, solange der Bereich sichtbar ist
local TAGE = 7
local TAG_HOCH = 36                -- zwei Zeilen Text je Tag
local TAG_BREITE = 84
local ZEILE_HOCH = 18
local FILTER_HOCH = 16
local DANACH_AB, DANACH_BIS = 7, 27   -- "Danach": die drei Wochen nach den sieben Tagen (kalenderseiten.TAGE_DANACH)
local LANG = 26                    -- laengere Kalendertitel stehen in der Woche als ihre Art (wie die Seite)
local KIND_FARBE = { bestaetigt = GB.WEISS, vermutet = GB.GELB, eigen = GB.GRUEN, aktion = GB.GOLD, fenster = GB.GRAU }
local KIND = { bestaetigt = true, vermutet = true, eigen = true, aktion = true, fenster = true }
local ZIELART = { item = true, gold = true, ruf = true, beruf = true, text = true }
local WT = { "so", "mo", "di", "mi", "do", "fr", "sa" }            -- date("*t").wday: 1 = Sonntag
local ART_WORT = { Reset = "art_reset", ["Raidöffnung"] = "art_raidoeffnung", Raidabend = "art_raidabend" }
local BETRIFFT = { Versorgung = "b_versorgung", Lager = "b_lager", Raidkorb = "b_raidkorb", ["Verbrauchsgüter"] = "b_verbrauch",
                   Listen = "b_listen" }
local FILTER = { "alle", "kal", "frist", "fenster" }               -- Filter Art der Seite: alle, Kalender, Fristen, Preisfenster

-- ---------------------------------------------------------------------------
-- Eigene Texte (Deutsch und Englisch, gleiche Schluessel)
-- ---------------------------------------------------------------------------

local DE = {
  woche_titel = "Diese Woche",
  woche_tipp = "Die nächsten sieben Tage, heute zuerst. Hier steht nur, was feststeht: Termine aus deinem Kalender, Fristen und Raidabende; darunter grau die Preisfenster.",
  danach_titel = "Danach",
  danach_tipp = "Die drei Wochen nach diesen sieben Tagen: Fristen, Raidabende und Termine. Preisfenster gibt es nur für die laufende Woche.",
  danach_leer = "In den drei Wochen danach steht noch nichts fest.",
  termine_titel = "Alle Termine",
  termine_tipp = "Ein Termin ist ein unbestätigter Einfluss, kein Signal: Keine Empfehlung stützt sich darauf. Termine trägst du in ereignisse.toml im Projektordner ein.",
  ziele_titel = "Deine Ziele",
  ziele_tipp = "Das Programm trägt in merkliste.toml nichts ein; es zeigt nur, wie weit du bist, soweit es das weiß.",
  stand = "Stand %s",
  woche_kommt = "Die Woche kommt: Fristen, Raidtermine und Preisfenster der nächsten sieben Tage.",
  termine_kommt = "Die Termine kommen: Fristen und Kalender mit Countdown.",
  ziele_kommt = "Die Ziele kommen: deine Ziele aus merkliste.toml mit Fortschritt.",
  kommt_hinweis = "Fristen deiner eigenen Listen stehen hier schon, sobald eine Liste eine Frist hat.",
  heute = "heute",
  morgen = "morgen",
  gestern = "gestern",
  in_tagen = "in %d Tagen",
  vor_tagen = "vor %d Tagen",
  laeuft = "läuft",
  billiger = "%s %d %% billiger",
  teurer = "%s %d %% teurer",
  zeit_fenster = "%d–%d Uhr",
  mehr_fenster = "+%d weitere",
  mehr_fest = "+%d weitere unter Termine",
  fenster_hinweis = "Preisfenster sind Vermutungen aus wenigen Wochen Preisverlauf: Sie sagen, was war, nicht was zu tun ist.",
  vers_frist = "Mindestbestand fällig: %d von %d gedeckt",
  vers_frist_kurz = "Mindestbestand fällig",
  liste_frist = "Frist: %s",
  termine_leer = "Keine kommenden Termine.",
  termine_filter_leer = "Keine Termine dieser Art.",
  termine_mehr = "und %d weitere auf der Seite /kalender",
  f_art = "Art",
  f_alle = "alle",
  f_kal = "Kalender",
  f_frist = "Fristen",
  f_fenster = "Preisfenster",
  sp_tag = "Tag",
  sp_termin = "Termin",
  sp_datum = "Datum",
  sp_uhrzeit = "Uhrzeit",
  sp_titel = "Titel",
  sp_art = "Art",
  sp_sicherheit = "Sicherheit",
  sp_sicherheit_tipp = "bestätigt: Die Quelle nennt den Tag. vermutet: Tag, Uhrzeit oder Wirkung sind nicht belegt. Preisfenster heißen vermutet.",
  sp_betrifft = "betrifft",
  sp_ziel = "Ziel",
  sp_soll = "Soll",
  sp_ist = "Ist",
  sp_fehlt = "fehlt",
  sp_kostet = "kostet",
  sp_kostet_tipp = "Was der Rest heute kostet, Stück für Stück aus der billigsten Quelle.",
  sp_bis = "bis",
  sp_tage = "Tage",
  uhr_offen = "offen",
  art_termin = "Termin",
  art_frist = "Frist",
  art_fenster = "Preisfenster",
  k_bestaetigt = "bestätigt",
  k_vermutet = "vermutet",
  k_eigen = "eigener Termin",
  k_aktion = "geplante Aktion",
  k_fenster = "Preisfenster",
  art_reset = "Raidreset",
  art_raidoeffnung = "Raidöffnung",
  art_raidabend = "Raidabend",
  b_versorgung = "Versorgung",
  b_lager = "Lager",
  b_raidkorb = "Raidkorb",
  b_verbrauch = "Verbrauchsgüter",
  b_listen = "Listen",
  tipp_wochen = "Vermutung aus %d Wochen Daten",
  tipp_uhrzeit = "Uhrzeit: %s",
  tipp_ende = "bis %s",
  tipp_betrifft = "betrifft: %s",
  tipp_rest = "Der Rest kostet heute etwa %s.",
  tipp_mehr = "+%d weitere Preisfenster auf der Seite /kalender",
  ziele_leer = "Noch keine Ziele. Du trägst sie in merkliste.toml im Projektordner ein.",
  ziele_hinweise = "Hinweise zu merkliste.toml: %d (auf der Seite /kalender)",
  ziele_mehr = "und %d weitere auf der Seite /kalender",
  erreicht = "erreicht",
  keine_daten = "keine Daten",
  ziel_vers = "Mindestbestand Versorgung",
  posten = "%d von %d Posten",
  tipp_fortschritt = "Fortschritt %d %%",
  tipp_soll = "Soll %s, Ist %s, fehlt %s",
  tipp_ohne_stand = "Den Stand kennt das Programm nicht; du hakst ihn selbst ab.",
  tipp_notiz = "Notiz: %s",
  tipp_frist = "Frist: %s",
  a_item = "Item",
  a_gold = "Gold",
  a_ruf = "Ruf",
  a_beruf = "Beruf",
  a_text = "Text",
  wt_so = "So",
  wt_mo = "Mo",
  wt_di = "Di",
  wt_mi = "Mi",
  wt_do = "Do",
  wt_fr = "Fr",
  wt_sa = "Sa",
}

local EN = {
  woche_titel = "This week",
  woche_tipp = "The next seven days, today first. Only what is fixed: dates from your calendar, deadlines and raid nights; below in grey the price windows.",
  danach_titel = "After that",
  danach_tipp = "The three weeks after these seven days: deadlines, raid nights and dates. Price windows exist only for the current week.",
  danach_leer = "Nothing is fixed yet for the three weeks after.",
  termine_titel = "All dates",
  termine_tipp = "A date is an unconfirmed influence, not a signal: no recommendation relies on it. You enter dates in ereignisse.toml in the project folder.",
  ziele_titel = "Your goals",
  ziele_tipp = "The program writes nothing into merkliste.toml; it only shows how far you are, as far as it knows.",
  stand = "as of %s",
  woche_kommt = "The week is coming: deadlines, raid dates and price windows for the next seven days.",
  termine_kommt = "Dates are coming: deadlines and calendar with a countdown.",
  ziele_kommt = "Goals are coming: your goals from merkliste.toml with progress.",
  kommt_hinweis = "Deadlines of your own lists show up here as soon as a list has one.",
  heute = "today",
  morgen = "tomorrow",
  gestern = "yesterday",
  in_tagen = "in %d days",
  vor_tagen = "%d days ago",
  laeuft = "running",
  billiger = "%s %d %% cheaper",
  teurer = "%s %d %% pricier",
  zeit_fenster = "%d–%d h",
  mehr_fenster = "+%d more",
  mehr_fest = "+%d more under Dates",
  fenster_hinweis = "Price windows are guesses from a few weeks of price history: they show what was, not what to do.",
  vers_frist = "Minimum stock due: %d of %d covered",
  vers_frist_kurz = "Minimum stock due",
  liste_frist = "Due: %s",
  termine_leer = "No upcoming dates.",
  termine_filter_leer = "No dates of this kind.",
  termine_mehr = "and %d more on the web page",
  f_art = "Kind",
  f_alle = "all",
  f_kal = "Calendar",
  f_frist = "Deadlines",
  f_fenster = "Price windows",
  sp_tag = "Day",
  sp_termin = "Event",
  sp_datum = "Date",
  sp_uhrzeit = "Time",
  sp_titel = "Title",
  sp_art = "Kind",
  sp_sicherheit = "Certainty",
  sp_sicherheit_tipp = "confirmed: the source names the day. guess: day, time or effect are not proven. Price windows count as guesses.",
  sp_betrifft = "Affects",
  sp_ziel = "Goal",
  sp_soll = "Target",
  sp_ist = "Have",
  sp_fehlt = "Missing",
  sp_kostet = "Costs",
  sp_kostet_tipp = "What the rest costs today, piece by piece from the cheapest source.",
  sp_bis = "Due",
  sp_tage = "Days",
  uhr_offen = "open",
  art_termin = "Event",
  art_frist = "Deadline",
  art_fenster = "Price window",
  k_bestaetigt = "confirmed",
  k_vermutet = "guess",
  k_eigen = "own date",
  k_aktion = "planned action",
  k_fenster = "price window",
  art_reset = "Raid reset",
  art_raidoeffnung = "Raid opening",
  art_raidabend = "Raid night",
  b_versorgung = "Supplies",
  b_lager = "Storage",
  b_raidkorb = "Raid basket",
  b_verbrauch = "Consumables",
  b_listen = "Lists",
  tipp_wochen = "Guess from %d weeks of data",
  tipp_uhrzeit = "Time: %s",
  tipp_ende = "until %s",
  tipp_betrifft = "Affects: %s",
  tipp_rest = "The rest costs about %s today.",
  tipp_mehr = "+%d more price windows on the web page",
  ziele_leer = "No goals yet. You enter them in merkliste.toml in the project folder.",
  ziele_hinweise = "Notes about merkliste.toml: %d (see the web page)",
  ziele_mehr = "and %d more on the web page",
  erreicht = "done",
  keine_daten = "no data",
  ziel_vers = "Supplies minimum stock",
  posten = "%d of %d items",
  tipp_fortschritt = "Progress %d %%",
  tipp_soll = "Target %s, have %s, missing %s",
  tipp_ohne_stand = "The program doesn't know the status; tick it off yourself.",
  tipp_notiz = "Note: %s",
  tipp_frist = "Due: %s",
  a_item = "Item",
  a_gold = "Gold",
  a_ruf = "Reputation",
  a_beruf = "Profession",
  a_text = "Text",
  wt_so = "Sun",
  wt_mo = "Mon",
  wt_di = "Tue",
  wt_mi = "Wed",
  wt_do = "Thu",
  wt_fr = "Fri",
  wt_sa = "Sat",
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

-- ---------------------------------------------------------------------------
-- Datum und Woerter (nur zaehlen, nichts rechnen, was der Companion rechnet)
-- ---------------------------------------------------------------------------

local function Mittag(iso)
  if type(iso) ~= "string" then
    return nil
  end
  local j, m, d = string.match(iso, "^(%d%d%d%d)%-(%d%d)%-(%d%d)")
  if not j then
    return nil
  end
  local ok, t = pcall(time, { year = tonumber(j), month = tonumber(m), day = tonumber(d), hour = 12 })
  if ok then
    return t
  end
  return nil
end

local function HeuteMittag()
  local h = date("*t")
  return time({ year = h.year, month = h.month, day = h.day, hour = 12 })
end

-- Tage von heute bis zum Datum (negativ: vorbei), oder nil.
local function TageBis(iso)
  local t = Mittag(iso)
  if not t then
    return nil
  end
  return math.floor((t - HeuteMittag()) / 86400 + 0.5)
end

-- "Mi 09.12."
local function TagText(iso)
  local t = Mittag(iso)
  if not t then
    return tostring(iso or "-")
  end
  local wt = WT[date("*t", t).wday] or "mo"
  return T("wt_" .. wt) .. " " .. date("%d.%m.", t)
end

local function Countdown(tage, laeuft)
  if laeuft then
    return GB.Farbig(GB.GRUEN, T("laeuft"))
  end
  if tage == nil then
    return ""
  end
  if tage == 0 then
    return GB.Farbig(GB.GOLD, T("heute"))
  elseif tage == 1 then
    return T("morgen")
  elseif tage == -1 then
    return GB.Farbig(GB.ROT, T("gestern"))
  elseif tage < 0 then
    return GB.Farbig(GB.ROT, TF("vor_tagen", -tage))
  end
  return TF("in_tagen", tage)
end

-- Betrag nach der Geldregel (GB.Geld); ohne Wert "-".
local function Betrag(k)
  k = tonumber(k)
  if not k then
    return "-"
  end
  return GB.Geld(k)
end

local function KindWort(k)
  if KIND[k] then
    return T("k_" .. k)
  end
  return tostring(k or "")
end

local function BetrifftWort(b)
  if type(b) ~= "string" then
    return ""
  end
  if BETRIFFT[b] then
    return T(BETRIFFT[b])
  end
  return b
end

local function ArtWort(ea)
  if type(ea) == "string" and ART_WORT[ea] then
    return T(ART_WORT[ea])
  end
  return ea
end

-- ---------------------------------------------------------------------------
-- Eintraege: Paket (kalWoche, kalTermine) und eigene Fristen (Listen, einkaufFrist)
-- ---------------------------------------------------------------------------

-- Fristen der eigenen Listen (Paket samt eigener Aenderungen, auch ohne Companion): [{ h = "liste", k = "aktion", n, d }].
local function EigeneFristen()
  local aus = {}
  if not RH.ListenSicht then
    return aus
  end
  local ok, s = pcall(RH.ListenSicht)
  if not ok or type(s) ~= "table" or type(s.folge) ~= "table" or type(s.listen) ~= "table" then
    return aus
  end
  for i = 1, #s.folge do
    local l = s.listen[s.folge[i]]
    if type(l) == "table" and not l.entfernt and type(l.frist) == "string" then
      local iso = string.match(l.frist, "^(%d%d%d%d%-%d%d%-%d%d)")
      if iso then
        table.insert(aus, { h = "liste", k = "aktion", n = tostring(l.name or ""), d = iso, b = "Listen" })
      end
    end
  end
  return aus
end

local function PaketTermine()
  local t = GB.Daten("kalTermine")
  if type(t) == "table" and type(t.z) == "table" then
    return t
  end
  return nil
end

local function PaketWoche()
  local w = GB.Daten("kalWoche")
  if type(w) == "table" then
    return w
  end
  return nil
end

-- Die Frist der Versorgung: aus kalTermine (mit gedeckt/Posten), sonst einkaufFrist aus dem Paket (aelterer Companion).
local function VersorgungsFrist(paket)
  if paket then
    for i = 1, #paket.z do
      local e = paket.z[i]
      if type(e) == "table" and e.h == "vers" then
        return e
      end
    end
  end
  local frist = GB.Daten("einkaufFrist")
  if type(frist) == "string" and string.match(frist, "^%d%d%d%d%-%d%d%-%d%d") then
    return { h = "vers", k = "aktion", d = string.sub(frist, 1, 10), b = "Versorgung" }
  end
  return nil
end

-- Kurzer Titel fuer die Woche und die Termine; zweiter Wert false, wenn ein Itemname noch fehlt.
local function Titel(e, kurz)
  if e.h == "vers" then
    if tonumber(e.po) and tonumber(e.g) and tonumber(e.po) > 0 then
      return TF("vers_frist", tonumber(e.g), tonumber(e.po)), true
    end
    return T("vers_frist_kurz"), true
  elseif e.h == "liste" then
    return TF("liste_frist", tostring(e.n or "")), true
  elseif e.h == "wt" or e.h == "tz" then
    local name, geladen = GB.ItemName(tonumber(e.i))
    if e.h == "tz" and tonumber(e.v) then
      name = name .. " " .. TF("zeit_fenster", tonumber(e.v), tonumber(e.v) + 4)
    end
    local p = tonumber(e.p) or 0
    if p < 0 then
      return GB.Farbig(GB.GRUEN, TF("billiger", name, -p)), geladen
    end
    return GB.Farbig(GB.GELB, TF("teurer", name, p)), geladen
  end
  local n = tostring(e.n or "")
  if (n == "" or (kurz and string.len(n) > LANG)) and type(e.ea) == "string" and e.ea ~= "" then
    n = ArtWort(e.ea)                -- wie die Seite: lange Titel stehen in der Woche als ihre Art (der Export laesst sie dort weg)
  end
  if type(e.u) == "string" and e.u ~= "" then
    n = n .. " " .. e.u
  end
  return n, true
end

-- Tooltipzeilen eines Eintrags: Titel, dann Art, Uhrzeit, Ende, Kosten, betrifft, Satz aus der Datei.
local function TippZeilen(e, zeilen)
  local titel = Titel(e, false)
  if e.k ~= "fenster" then
    titel = GB.Farbig(KIND_FARBE[e.k] or GB.WEISS, titel)
  end
  table.insert(zeilen, titel)
  local teile = { KindWort(e.k) }
  if (e.h == "wt" or e.h == "tz") and tonumber(e.w) then
    teile = { TF("tipp_wochen", tonumber(e.w)) }
  elseif e.h == "kal" and type(e.ea) == "string" and e.ea ~= "" then
    table.insert(teile, ArtWort(e.ea))
  end
  if type(e.b) == "string" and e.b ~= "" then
    table.insert(teile, TF("tipp_betrifft", BetrifftWort(e.b)))
  end
  table.insert(zeilen, "  " .. table.concat(teile, ", "))
  if type(e.e) == "string" and e.e ~= "" then
    table.insert(zeilen, "  " .. TF("tipp_ende", TagText(e.e)))
  end
  if tonumber(e.ko) and tonumber(e.ko) > 0 then
    table.insert(zeilen, "  " .. TF("tipp_rest", Betrag(e.ko)))
  end
  if type(e.kz) == "string" and e.kz ~= "" then
    table.insert(zeilen, "  " .. e.kz)
  end
end

-- Fuer "Diese Woche" und die Kachel "Nächster Termin" der Uebersicht (Grob.lua, GrobKopf.lua): dieselben Woerter wie hier.
RH.GrobKalenderText = { Titel = Titel, TippZeilen = TippZeilen }

-- Spalten der Tabellen: Art des Eintrags (wie die Spalte Art der Seite), Uhrzeit, Titel ohne die Uhrzeit des Preisfensters.
local function Gruppe(e)
  if e.k == "fenster" then
    return "fenster"
  elseif e.h == "vers" or e.h == "liste" or e.k == "aktion" then
    return "frist"
  end
  return "kal"
end

local function ArtSpalte(e)
  local g = Gruppe(e)
  if g == "fenster" then
    return T("art_fenster")
  elseif g == "frist" then
    return T("art_frist")
  elseif type(e.ea) == "string" and e.ea ~= "" then
    return ArtWort(e.ea)
  end
  return T("art_termin")
end

local function Uhrzeit(e)
  if type(e.u) == "string" and e.u ~= "" then
    return e.u
  elseif e.h == "tz" and tonumber(e.v) then
    return TF("zeit_fenster", tonumber(e.v), tonumber(e.v) + 4)
  elseif e.h == "kal" then
    return GB.Farbig(GB.GRAU, T("uhr_offen"))
  end
  return nil
end

-- Titel fuer die Spalte: wie Titel(e), aber ohne Uhrzeit (die hat ihre eigene Spalte). Zweiter Wert wie bei Titel.
local function SpaltenTitel(e)
  if e.h == "tz" or (type(e.u) == "string" and e.u ~= "") then
    local kopie = {}
    for k, v in pairs(e) do
      kopie[k] = v
    end
    kopie.v, kopie.u = nil, nil
    return Titel(kopie, false)
  end
  return Titel(e, false)
end

local function Sicherheit(e)
  local k = e.k
  if k == "fenster" then
    k = "vermutet"                   -- wie die Seite: Preisfenster heissen "vermutet", bis acht Wochen Preisverlauf da sind
  end
  return { text = KindWort(k), farbe = KIND_FARBE[k] or GB.WEISS }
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

local taktGeplant = false
local filterArt = "alle"

local function ZeichneTipp(z)
  if not GameTooltip or type(z.tipp) ~= "table" or #z.tipp == 0 then
    return
  end
  GameTooltip:SetOwner(z, "ANCHOR_RIGHT")
  GameTooltip:AddLine(z.tipp[1])
  for i = 2, #z.tipp do
    GB.TippZeile(z.tipp[i], GB.WEISS, true)
  end
  GameTooltip:Show()
end

-- Ruhiger Satz in einer Karte ("kommt"), darunter der Hinweis auf die eigenen Fristen.
local function BaueKommt(r, karte)
  local x, y, w = GB.KartenInnen(karte)
  r.kommt = GB.BaueText(karte, "GameFontNormal")
  r.kommt:SetPoint("TOPLEFT", karte, "TOPLEFT", x + 4, y - 24)
  r.kommt:SetWidth(w - 8)
  r.hinweis = GB.BaueLeer(karte)
  r.hinweis:SetPoint("TOPLEFT", r.kommt, "BOTTOMLEFT", 0, -8)
  r.hinweis:SetWidth(w - 8)
  r.hinweis:SetText(T("kommt_hinweis"))
  r.kommt:Hide()
  r.hinweis:Hide()
end

local function BaueAnsicht(p)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.karten = {}
  return r
end

local function BaueKalenderKarte(r, titel, breite, hoehe, x, y)
  local k = GB.BaueKarte(r, T(titel), "", { breite = breite, hoehe = hoehe })
  k:SetPoint("TOPLEFT", r, "TOPLEFT", x, y)
  table.insert(r.karten, k)
  return k
end

-- Eine Tageszeile von "Diese Woche": links Tag und "heute"/"morgen", rechts oben die festen Eintraege, darunter die Preisfenster.
local function BaueTagZeile(k, w)
  local z = CreateFrame("Button", nil, k)
  z:SetSize(w, TAG_HOCH)
  local hell = z:CreateTexture(nil, "HIGHLIGHT")
  hell:SetAllPoints(z)
  GB.Faerbe(hell, GB.RGBA(GB.WEISS, 0.08))
  local linie = z:CreateTexture(nil, "BACKGROUND")
  linie:SetHeight(1)
  linie:SetPoint("BOTTOMLEFT", z, "BOTTOMLEFT", 0, 0)
  linie:SetPoint("BOTTOMRIGHT", z, "BOTTOMRIGHT", 0, 0)
  GB.Faerbe(linie, GB.RGBA(GB.WEISS, 0.06))
  z.tag = GB.BaueText(z, "GameFontNormalSmall")
  GB.SetzeFarbe(z.tag, GB.GOLD)
  z.tag:SetPoint("TOPLEFT", z, "TOPLEFT", 2, -4)
  z.tag:SetWidth(TAG_BREITE - 4)
  z.zusatz = GB.BaueText(z, "GameFontHighlightSmall")
  GB.SetzeFarbe(z.zusatz, GB.GRAU)
  z.zusatz:SetPoint("TOPLEFT", z.tag, "BOTTOMLEFT", 0, -3)
  z.zusatz:SetWidth(TAG_BREITE - 4)
  z.fest = GB.BaueText(z, "GameFontHighlightSmall")
  z.fest:SetPoint("TOPLEFT", z, "TOPLEFT", TAG_BREITE, -4)
  z.fest:SetWidth(w - TAG_BREITE)
  z.muster = GB.BaueText(z, "GameFontHighlightSmall")
  z.muster:SetPoint("TOPLEFT", z.fest, "BOTTOMLEFT", 0, -3)
  z.muster:SetWidth(w - TAG_BREITE)
  for _, t in ipairs({ z.tag, z.zusatz, z.fest, z.muster }) do
    if t.SetWordWrap then
      t:SetWordWrap(false)
    end
  end
  z:SetScript("OnEnter", function(self)
    RH.Sicher("GROB Kalender", ZeichneTipp, self)
  end)
  z:SetScript("OnLeave", function()
    if GameTooltip then
      GameTooltip:Hide()
    end
  end)
  z:Hide()
  return z
end

-- Woche: "Diese Woche" (sieben Tageszeilen) und "Danach" (Tabelle) untereinander ueber die ganze Breite.
local function BaueWoche(p, breite, hoehe)
  local r = BaueAnsicht(p)
  local hWoche = GB.KartenHoehe(TAGE * TAG_HOCH)
  r.wocheKarte = BaueKalenderKarte(r, "woche_titel", breite, hWoche, 0, 0)
  local x, y, w = GB.KartenInnen(r.wocheKarte)
  r.tage = {}
  for i = 1, TAGE do
    r.tage[i] = BaueTagZeile(r.wocheKarte, w)
    r.tage[i]:SetPoint("TOPLEFT", r.wocheKarte, "TOPLEFT", x, y - (i - 1) * TAG_HOCH)
  end
  BaueKommt(r, r.wocheKarte)
  local hDanach = hoehe - hWoche - ABSTAND
  r.danachKarte = BaueKalenderKarte(r, "danach_titel", breite, hDanach, 0, -(hWoche + ABSTAND))
  x, y, w = GB.KartenInnen(r.danachKarte)
  local zeilen = math.max(1, math.floor((hDanach - GB.KartenHoehe(0) - 14 - 18) / ZEILE_HOCH))
  r.danach = GB.BaueTabelle(r.danachKarte, {
    { titel = T("sp_tag"), art = "text", breite = 72 },
    { titel = T("sp_termin"), art = "text" },
    { titel = T("sp_art"), art = "zustand", breite = 100, tipp = T("sp_sicherheit_tipp") },
    { titel = T("sp_uhrzeit"), art = "text", breite = 72 },
    { titel = T("sp_betrifft"), art = "text", breite = 100 },
  }, { breite = w, zeilen = zeilen, hoehe = ZEILE_HOCH, fussUnten = true })
  r.danach:SetPoint("TOPLEFT", r.danachKarte, "TOPLEFT", x, y)
  return r
end

local function FilterKlick(_, wahl)
  filterArt = wahl
  if RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

-- Termine: eine Karte ueber die ganze Flaeche, oben der Filter Art, darunter die Tabelle wie die Seite.
local function BaueTermine(p, breite, hoehe)
  local r = BaueAnsicht(p)
  r.karte = BaueKalenderKarte(r, "termine_titel", breite, hoehe, 0, 0)
  local x, y, w = GB.KartenInnen(r.karte)
  local wahl = {}
  for i = 1, #FILTER do
    table.insert(wahl, { schluessel = FILTER[i], text = T("f_" .. FILTER[i]) })
  end
  r.filter = GB.BaueFilterLeiste(r.karte, { { schluessel = "art", titel = T("f_art"), wahl = wahl } }, FilterKlick, { breite = w })
  r.filter:SetPoint("TOPLEFT", r.karte, "TOPLEFT", x, y)
  local ty = y - FILTER_HOCH - ABSTAND
  local zeilen = math.max(1, math.floor((hoehe - GB.KartenHoehe(0) - FILTER_HOCH - ABSTAND - 14 - 18) / ZEILE_HOCH))
  r.tabelle = GB.BaueTabelle(r.karte, {
    { titel = T("sp_datum"), art = "text", breite = 72 },
    { titel = T("sp_uhrzeit"), art = "text", breite = 72 },
    { titel = T("sp_titel"), art = "text" },
    { titel = T("sp_art"), art = "text", breite = 96 },
    { titel = T("sp_sicherheit"), art = "zustand", breite = 100, tipp = T("sp_sicherheit_tipp") },
    { titel = T("sp_betrifft"), art = "text", breite = 100 },
  }, { breite = w, zeilen = zeilen, hoehe = ZEILE_HOCH, fussUnten = true })
  r.tabelle:SetPoint("TOPLEFT", r.karte, "TOPLEFT", x, ty)
  BaueKommt(r, r.karte)
  return r
end

-- Ziele: eine Karte ueber die ganze Flaeche, Tabelle wie die Seite (Ziel, Soll, Ist, fehlt, kostet, bis, Tage).
local function BaueZiele(p, breite, hoehe)
  local r = BaueAnsicht(p)
  r.karte = BaueKalenderKarte(r, "ziele_titel", breite, hoehe, 0, 0)
  local x, y, w = GB.KartenInnen(r.karte)
  local zeilen = math.max(1, math.floor((hoehe - GB.KartenHoehe(0) - 14 - 18) / ZEILE_HOCH))
  r.tabelle = GB.BaueTabelle(r.karte, {
    { titel = T("sp_ziel"), art = "text" },
    { titel = T("sp_soll"), art = "zahl", breite = 84 },
    { titel = T("sp_ist"), art = "zahl", breite = 84 },
    { titel = T("sp_fehlt"), art = "zahl", breite = 84 },
    { titel = T("sp_kostet"), art = "geld", breite = 84, tipp = T("sp_kostet_tipp") },
    { titel = T("sp_bis"), art = "text", breite = 72 },
    { titel = T("sp_tage"), art = "zahl", breite = 40 },
  }, { breite = w, zeilen = zeilen, hoehe = ZEILE_HOCH, fussUnten = true })
  r.tabelle:SetPoint("TOPLEFT", r.karte, "TOPLEFT", x, y)
  BaueKommt(r, r.karte)
  return r
end

local function BaueKalender(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  local breite, hoehe = Flaeche()
  p.breite, p.hoehe = breite, hoehe
  p.woche = BaueWoche(p, breite, hoehe)
  p.termine = BaueTermine(p, breite, hoehe)
  p.ziele = BaueZiele(p, breite, hoehe)
  return p
end

-- ---------------------------------------------------------------------------
-- Zeichnen
-- ---------------------------------------------------------------------------

local function StandText(mitPaket)
  local erzeugt = tonumber(GB.Daten("erzeugt")) or 0
  if mitPaket and erzeugt > 0 then
    return TF("stand", GB.Wann(erzeugt))
  end
  return ""
end

-- "kommt": in der Karte nur der ruhige Satz und der Hinweis auf die eigenen Fristen.
local function ZeichneKommt(r, schluessel)
  r.kommt:SetText(T(schluessel))
  r.kommt:Show()
  r.hinweis:Show()
  return true
end

-- Eine Tabellenzeile fuer einen Eintrag (Termine oder Danach); Tooltip: Datum mit Countdown und die Zeilen von TippZeilen.
local function EintragZeile(e, mitSicherheit)
  local tage = TageBis(e.d)
  local laeuft = tage ~= nil and tage < 0 and e.e ~= nil and (TageBis(e.e) or -1) >= 0
  local titel, geladen = SpaltenTitel(e)
  local tipp = { TagText(e.d) .. "  " .. Countdown(tage, laeuft) }
  TippZeilen(e, tipp)
  local betrifft = nil
  local wort = BetrifftWort(e.b)
  if type(wort) == "string" and wort ~= "" then
    betrifft = { text = wort, farbe = GB.GRAU }
  end
  local uhr = Uhrzeit(e)
  if laeuft then
    uhr = { text = T("laeuft"), farbe = GB.GRUEN }      -- begonnen, noch nicht vorbei: wie die Seite "läuft"
  end
  local zellen
  if mitSicherheit then
    zellen = { TagText(e.d), uhr, titel, ArtSpalte(e), Sicherheit(e), betrifft }
  else
    zellen = { TagText(e.d), titel, Sicherheit(e), uhr, betrifft }
  end
  local zeile = { zellen = zellen, tipp = tipp }
  if Gruppe(e) == "fenster" and tonumber(e.i) and tonumber(e.i) > 0 then
    zeile.item = tonumber(e.i)       -- Klick: das Item im Markt (oder am AH suchen)
  end
  return zeile, geladen
end

local function NachDatum(a, b)
  if a.d ~= b.d then
    return tostring(a.d) < tostring(b.d)
  end
  local ua, ub = tostring(a.u or a.v or ""), tostring(b.u or b.v or "")
  if ua ~= ub then
    return ua < ub
  end
  return tostring(a.n or a.h) < tostring(b.n or b.h)
end

-- Woche: sieben Zeilen ab heute; je Tag die Eintraege des Pakets (nach Datum gesucht, ein alter Stand verschiebt nichts) und die
-- eigenen Fristen dieses Tags. Danach: Termine und eigene Fristen der drei Wochen danach.
local function ZeichneWoche(r)
  local alle = true
  local paket = PaketWoche()
  local termine = PaketTermine()
  local nachTag = {}
  if paket then
    for i = 1, #paket do
      local tag = paket[i]
      if type(tag) == "table" and type(tag.t) == "string" then
        nachTag[tag.t] = tag
      end
    end
  end
  local eigene = EigeneFristen()
  local vers = nil
  if not paket then
    vers = VersorgungsFrist(termine)
  end
  GB.FuelleKarte(r.wocheKarte, { verweis = StandText(paket ~= nil), tipp = T("woche_tipp") .. "\n\n" .. T("fenster_hinweis") })
  if not paket and not termine and #eigene == 0 and not vers then
    for i = 1, TAGE do
      r.tage[i].tipp = nil
      r.tage[i]:Hide()
    end
    GB.FuelleKarte(r.danachKarte, nil)
    return ZeichneKommt(r, "woche_kommt")
  end
  r.kommt:Hide()
  r.hinweis:Hide()
  local heute = HeuteMittag()
  for i = 1, TAGE do
    local z = r.tage[i]
    local iso = date("%Y-%m-%d", heute + (i - 1) * 86400)
    local tag = nachTag[iso]
    local fest, muster, tipp = {}, {}, { TagText(iso) }
    local liste = {}
    if tag and type(tag.e) == "table" then
      for j = 1, #tag.e do
        if type(tag.e[j]) == "table" then
          table.insert(liste, tag.e[j])
        end
      end
    end
    if vers and vers.d == iso then
      table.insert(liste, 1, vers)
    end
    for j = 1, #eigene do
      if eigene[j].d == iso then
        table.insert(liste, eigene[j])
      end
    end
    for j = 1, #liste do
      local e = liste[j]
      local text, geladen = Titel(e, true)
      if not geladen then
        alle = false
      end
      if e.k == "fenster" then
        table.insert(muster, text)
      else
        table.insert(fest, GB.Farbig(KIND_FARBE[e.k] or GB.WEISS, text))
      end
      TippZeilen(e, tipp)
    end
    local mehrFest = tag and tonumber(tag.mf) or 0
    if mehrFest > 0 then
      table.insert(fest, GB.Farbig(GB.GRAU, TF("mehr_fest", mehrFest)))
    end
    local mehr = tag and tonumber(tag.m) or 0
    if mehr > 0 then
      table.insert(muster, GB.Farbig(GB.GRAU, TF("mehr_fenster", mehr)))
      table.insert(tipp, GB.Farbig(GB.GRAU, TF("tipp_mehr", mehr)))
    end
    z.tag:SetText(TagText(iso))
    if i == 1 then
      z.zusatz:SetText(GB.Farbig(GB.GOLD, T("heute")))
    elseif i == 2 then
      z.zusatz:SetText(T("morgen"))
    else
      z.zusatz:SetText("")
    end
    if #fest > 0 then
      z.fest:SetText(table.concat(fest, GB.Farbig(GB.GRAU, " · ")))
    else
      z.fest:SetText(GB.Farbig(GB.GRAU, "–"))
    end
    z.muster:SetText(table.concat(muster, GB.Farbig(GB.GRAU, ", ")))
    if #tipp > 1 then
      z.tipp = tipp
    else
      z.tipp = nil
    end
    z:Show()
  end
  -- Danach: was zwischen Tag 7 und Tag 27 feststeht (kalTermine: bis heute + 20 Tage, hoechstens 30 Eintraege; ab dem 13. ohne kz)
  local danach = {}
  if termine then
    for i = 1, #termine.z do
      local e = termine.z[i]
      local tage = type(e) == "table" and TageBis(e.d)
      if tage and tage >= DANACH_AB and tage <= DANACH_BIS then
        table.insert(danach, e)
      end
    end
  elseif vers then
    local tage = TageBis(vers.d)
    if tage and tage >= DANACH_AB and tage <= DANACH_BIS then
      table.insert(danach, vers)
    end
  end
  for i = 1, #eigene do
    local tage = TageBis(eigene[i].d)
    if tage and tage >= DANACH_AB and tage <= DANACH_BIS then
      table.insert(danach, eigene[i])
    end
  end
  table.sort(danach, NachDatum)
  local zeilen = {}
  for i = 1, #danach do
    local zeile, geladen = EintragZeile(danach[i], false)
    alle = alle and geladen
    table.insert(zeilen, zeile)
  end
  GB.FuelleKarte(r.danachKarte, { tipp = T("danach_tipp") })
  GB.FuelleTabelle(r.danach, zeilen, { leer = T("danach_leer") })
  return alle
end

-- Alle Eintraege fuer Termine: Paket (ohne Vergangenes), eigene Fristen, Preisfenster der Woche (mit dem Datum ihres Tags).
local function TerminListe()
  local paket = PaketTermine()
  local liste = {}
  local mehr = 0
  if paket then
    for i = 1, #paket.z do
      local e = paket.z[i]
      if type(e) == "table" and type(e.d) == "string" then
        local ende = TageBis(e.e or e.d)
        if ende == nil or ende >= 0 then
          table.insert(liste, e)
        end
      end
    end
    if tonumber(paket.alle) then
      mehr = math.max(0, tonumber(paket.alle) - #paket.z)
    end
  else
    local vers = VersorgungsFrist(nil)
    if vers then
      table.insert(liste, vers)
    end
  end
  local eigene = EigeneFristen()
  for i = 1, #eigene do
    table.insert(liste, eigene[i])
  end
  local woche = PaketWoche()
  local fenster = 0
  if woche then
    for i = 1, #woche do
      local tag = woche[i]
      if type(tag) == "table" and type(tag.e) == "table" and type(tag.t) == "string" then
        for j = 1, #tag.e do
          local x = tag.e[j]
          if type(x) == "table" and x.k == "fenster" then
            local kopie = {}
            for k, v in pairs(x) do
              kopie[k] = v
            end
            kopie.d = tag.t
            table.insert(liste, kopie)
          end
        end
        fenster = fenster + (tonumber(tag.m) or 0)
      end
    end
  end
  table.sort(liste, NachDatum)
  return liste, paket, mehr, fenster
end

-- Termine: Filter Art, dann die Tabelle; Countdown und Satz im Tooltip.
local function ZeichneTermine(r)
  local liste, paket, mehr, fenster = TerminListe()
  GB.FuelleKarte(r.karte, { verweis = StandText(paket ~= nil), tipp = T("termine_tipp") })
  if not paket and not PaketWoche() and #liste == 0 then
    r.filter:Hide()
    GB.FuelleTabelle(r.tabelle, {}, { leer = "" })
    r.tabelle:Hide()
    return ZeichneKommt(r, "termine_kommt")
  end
  r.kommt:Hide()
  r.hinweis:Hide()
  GB.FuelleFilterLeiste(r.filter, { art = filterArt })
  r.filter:Show()
  r.tabelle:Show()
  local zeilen = {}
  local alle = true
  for i = 1, #liste do
    local e = liste[i]
    if filterArt == "alle" or Gruppe(e) == filterArt then
      local zeile, geladen = EintragZeile(e, true)
      alle = alle and geladen
      table.insert(zeilen, zeile)
    end
  end
  if filterArt == "fenster" then
    mehr = fenster
  elseif filterArt == "alle" then
    mehr = mehr + fenster
  elseif filterArt == "frist" then
    mehr = 0
  end
  local fuss = ""
  if mehr > 0 then
    fuss = TF("termine_mehr", mehr)
  end
  local leer = T("termine_leer")
  if filterArt ~= "alle" then
    leer = T("termine_filter_leer")
  end
  return GB.FuelleTabelle(r.tabelle, zeilen, { leer = leer, fuss = fuss }) and alle
end

-- Stand eines Ziels als Text; bei Gold Betraege, sonst Stueck.
local function Menge(ziel, wert)
  if wert == nil then
    return nil
  end
  if ziel.a == "gold" then
    return Betrag(wert)
  end
  return GB.Zahl(tonumber(wert) or 0)
end

local function ZielZeilen()
  local aus = {}
  local vers = VersorgungsFrist(PaketTermine())
  if vers and tonumber(vers.po) and tonumber(vers.po) > 0 and tonumber(vers.g) then
    table.insert(aus, { vers = vers })
  end
  local paket = GB.Daten("kalZiele")
  if type(paket) == "table" and type(paket.z) == "table" then
    for i = 1, #paket.z do
      if type(paket.z[i]) == "table" then
        table.insert(aus, paket.z[i])
      end
    end
  end
  return aus, (type(paket) == "table" and paket or nil)
end

-- Spalten bis und Tage: Datum (rot, wenn vorbei) und Tage bis dahin.
local function BisSpalten(iso)
  if type(iso) ~= "string" or iso == "" then
    return nil, nil
  end
  local tage = TageBis(iso)
  if tage and tage < 0 then
    return GB.Farbig(GB.ROT, GB.Datum(iso)), GB.Farbig(GB.ROT, tostring(tage))
  end
  return GB.Datum(iso), tage
end

local function ZielZeile(ziel)
  local tipp = {}
  if ziel.vers then
    local e = ziel.vers
    local g, po = tonumber(e.g), tonumber(e.po)
    local fehlt = math.max(0, po - g)
    table.insert(tipp, T("ziel_vers"))
    table.insert(tipp, TF("posten", g, po))
    table.insert(tipp, TF("tipp_fortschritt", math.floor(100 * g / po)))
    if tonumber(e.ko) and tonumber(e.ko) > 0 then
      table.insert(tipp, TF("tipp_rest", Betrag(e.ko)))
    end
    table.insert(tipp, TF("tipp_frist", TagText(e.d)) .. "  " .. Countdown(TageBis(e.d), false))
    local fehltZelle = fehlt
    if fehlt == 0 then
      fehltZelle = GB.Farbig(GB.GRUEN, T("erreicht"))
    end
    local bis, tage = BisSpalten(e.d)
    return { zellen = { T("ziel_vers"), po, g, fehltZelle, tonumber(e.ko), bis, tage }, tipp = tipp }
  end
  local soll, ist = tonumber(ziel.s), tonumber(ziel.ist)
  local name = tostring(ziel.n or "")
  table.insert(tipp, name)
  if ZIELART[ziel.a] then
    table.insert(tipp, T("a_" .. ziel.a))
  end
  local fehltZelle = Menge(ziel, tonumber(ziel.f))
  local leise = false
  if soll and ist and soll > 0 then
    local fertig = (tonumber(ziel.f) or (soll - ist)) <= 0
    if fertig then
      fehltZelle = GB.Farbig(GB.GRUEN, T("erreicht"))
      leise = true
    end
    table.insert(tipp, TF("tipp_fortschritt", math.floor(100 * math.min(1, ist / soll))))
    table.insert(tipp, TF("tipp_soll", Menge(ziel, soll), Menge(ziel, ist), Menge(ziel, tonumber(ziel.f)) or "-"))
    if tonumber(ziel.ko) and tonumber(ziel.ko) > 0 then
      table.insert(tipp, TF("tipp_rest", Betrag(ziel.ko)))
    end
  else
    table.insert(tipp, T("tipp_ohne_stand"))
  end
  local istZelle = Menge(ziel, ist)
  if istZelle == nil and soll then
    istZelle = GB.Farbig(GB.GRAU, T("keine_daten"))
  end
  local bis, tage = BisSpalten(ziel.bis)
  if bis then
    table.insert(tipp, TF("tipp_frist", TagText(ziel.bis)) .. "  " .. Countdown(TageBis(ziel.bis), false))
  end
  if type(ziel.no) == "string" and ziel.no ~= "" then
    table.insert(tipp, TF("tipp_notiz", ziel.no))
  end
  local zeile = { zellen = { name, Menge(ziel, soll), istZelle, fehltZelle, tonumber(ziel.ko), bis, tage }, tipp = tipp, leise = leise }
  if ziel.a == "item" and tonumber(ziel.i) then
    zeile.item = tonumber(ziel.i)
  end
  return zeile
end

local function ZeichneZiele(r)
  local liste, paket = ZielZeilen()
  local erzeugt = tonumber(GB.Daten("erzeugt")) or 0
  local tipp = T("ziele_tipp")
  if paket and tonumber(paket.fh) and tonumber(paket.fh) > 0 then
    tipp = tipp .. "\n" .. TF("ziele_hinweise", tonumber(paket.fh))
  end
  GB.FuelleKarte(r.karte, { verweis = StandText(erzeugt > 0), tipp = tipp })
  if #liste == 0 and erzeugt <= 0 then
    GB.FuelleTabelle(r.tabelle, {}, { leer = "" })
    r.tabelle:Hide()
    return ZeichneKommt(r, "ziele_kommt")
  end
  r.kommt:Hide()
  r.hinweis:Hide()
  r.tabelle:Show()
  local zeilen = {}
  for i = 1, #liste do
    table.insert(zeilen, ZielZeile(liste[i]))
  end
  local mehr = 0
  if paket and tonumber(paket.alle) and type(paket.z) == "table" then
    mehr = math.max(0, tonumber(paket.alle) - #paket.z)
  end
  local fuss = ""
  if mehr > 0 then
    fuss = TF("ziele_mehr", mehr)
  elseif paket and tonumber(paket.fh) and tonumber(paket.fh) > 0 then
    fuss = TF("ziele_hinweise", tonumber(paket.fh))
  end
  return GB.FuelleTabelle(r.tabelle, zeilen, { leer = T("ziele_leer"), fuss = fuss })
end

-- Solange der Bereich sichtbar ist, alle TAKT Sekunden neu zeichnen (Countdown, "heute" nach Mitternacht). Hoechstens ein Takt.
local function PlaneTakt(p)
  if taktGeplant then
    return
  end
  taktGeplant = true
  RH.Spaeter(TAKT, function()
    taktGeplant = false
    if p:IsVisible() and not GB.Kampf() and RH.GrobZeichne then
      RH.GrobZeichne()
    end
  end)
end

-- Gibt false zurueck, wenn noch Itemnamen fehlen (dann zeichnet Grob.lua nach GET_ITEM_INFO_RECEIVED neu).
local function ZeichneKalender(p, reiter)
  if GB.Kampf() then
    return true
  end
  local seiten = { woche = p.woche, termine = p.termine, ziele = p.ziele }
  if not seiten[reiter] then
    reiter = "woche"
  end
  for name, r in pairs(seiten) do
    if name ~= reiter then
      r:Hide()
    end
  end
  local r = seiten[reiter]
  r:Show()
  PlaneTakt(p)
  if reiter == "termine" then
    return ZeichneTermine(r)
  elseif reiter == "ziele" then
    return ZeichneZiele(r)
  end
  return ZeichneWoche(r)
end

if RH.GrobBereich then
  RH.GrobBereich("kalender", BaueKalender, ZeichneKalender)
end
