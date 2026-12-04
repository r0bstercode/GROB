-- RobsHandel, GROB-Bereich "Gilde" (GS11 bis GS14, doku\GROB-Eigenstaendig-Plan-2026-12-02.md Abschnitt 7 und 12 E6,
-- doku\Farmanalyse-Gilde-Plan-2026-12-01.md Abschnitt 6.1). Nur im Spiel (keine Seite im Browser).
--
-- Aufbau in der Flaeche RH.Grob.Flaeche() (760 x 500), Bausteine aus GrobBausteine.lua (Kachelreihe, Karten, Tabellen), wie die anderen
-- Bereiche im neuen Stil (GrobLager.lua): oben eine Reihe Kacheln (Gilde, Online, Deine Freigaben), darunter je Reiter Karten mit
-- Tabellen (Blaettern, Tooltip je Zeile, Klick auf ein Item wie ueberall).
--   g_feed        links "Neues" (Wer, Was, Wann), rechts "Highlights" (die ersten Rekorde) und "Online" (wer mit GROB gerade da ist)
--   g_mitglieder  "Mitglieder mit GROB" (Name, Version, Zustand, Zuletzt gesehen)
--   g_runden      links "Geteilte Runden" (Wer, Taetigkeit, Dauer, Gold je Stunde), rechts "Rekorde"
--   g_preise      "Geteilte Preise" (Item, Gemeldet, Dein Scan, Gegen deinen Scan, Von, Alter); die Preise aus eigenen AH-Scans der
--                 Kollegen, daneben der eigene letzte Scan
--   g_rezepte     Suchfeld (Item, Beruf oder Name; Umlaute egal), darunter "Geteilte Rezepte" (Item, Beruf, Wer)
--   g_bestand     links "Bestand der Gilde" (Item, Menge, Wer), rechts "Wer braucht was" aus offenen Listen (Item, Fehlt, Wer)
--   g_freigabe    die Oberflaeche aus GildeFreigabe.lua (Schalter, Haken "Dübel Counter", Fall fuer Fall), in einer Karte eingebettet
-- Gelesen wird nur ueber die Anzeige-Schnittstellen der Gilden-Module (RH.Gilde, RH.GildeRunden, RH.GildeTeilen, RH.GildeFreigabe),
-- jede defensiv: Fehlt ein Modul oder eine Funktion, steht ein ruhiger Satz da. Hier wird nichts gesendet und nichts gespeichert.
-- Neu gezeichnet wird ueber RH.Gilde.BeiNeu (nur, wenn der Bereich sichtbar ist, nie im Kampf). Alle Rahmen entstehen in Baue...;
-- Zeichnen fuellt nur.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local ABSTAND = 8                  -- zwischen Kacheln und Karten (GB.KARTE_ABSTAND)
local KACHEL_HOCH = 42             -- GB.BaueKachelReihe
local OBEN = KACHEL_HOCH + ABSTAND -- Karten beginnen unter den Kacheln
local LINKS = 444                  -- linke Karte wie die Uebersicht; rechts der Rest (308)
local SUCHE_HOCH = 20
local ZEILE_HOCH = 18              -- Tabellenzeile ohne Bild
local ITEM_HOCH = 24               -- Tabellenzeile mit Item (Bild 20)
local TAB_KOPF, TAB_FUSS = 14, 18  -- wie GB.BaueTabelle
local ZEILEN_MAX = 22              -- gebaute Zeilen einer Tabelle; gezeigt wird, was in die Karte passt
local FEED_HIGHLIGHTS = 4
local NEUES_MAX = 60
local FREIGABE_BREITE = 544        -- GildeFreigabe.lua baut fest auf 544 px

-- ---------------------------------------------------------------------------
-- Eigene Texte (de + en), Muster wie GrobMarkt.lua
-- ---------------------------------------------------------------------------

local DE = {
  keine_gilde = "Du bist in keiner Gilde.",
  kein_modul = "Die Gildenfunktionen sind in diesem Addon noch nicht da.",
  niemand = "Noch niemand in deiner Gilde nutzt GROB.",
  suche_hinweis = "Item, Beruf oder Name",
  info_treffer = "Treffer für „%s“: %d",
  k_gilde = "Gilde",
  k_gilde_klein = "%d mit GROB",
  k_gilde_tipp = "Mitglieder deiner Gilde, die GROB nutzen (ohne dich). Nur sie teilen etwas, und nur, was sie freigeben.",
  k_online = "Online",
  k_online_klein = "von %d mit GROB",
  k_online_tipp = "Wer mit GROB gerade eingeloggt ist.",
  k_freigaben = "Deine Freigaben",
  k_freigaben_wert = "%d von %d",
  k_freigaben_klein = "unter „Freigabe“",
  k_freigaben_tipp = "Was du mit der Gilde teilst. Geändert wird es nur im Reiter „Freigabe“.",
  k_freigaben_an = "An: %s",
  k_freigaben_nichts = "Du teilst noch nichts.",
  fr_runden = "Runden",
  fr_rekorde = "Rekorde",
  fr_preise = "Preise",
  fr_rezepte = "Rezepte",
  fr_bestand = "Bestand",
  fr_listen = "Listen",
  fr_gold = "Gold",
  fr_duebel = "Dübel Counter",
  kopf_highlights = "Highlights",
  kopf_neues = "Neues",
  kopf_online = "Online",
  kopf_mitglieder = "Mitglieder mit GROB",
  kopf_rekorde = "Rekorde",
  kopf_runden = "Geteilte Runden",
  kopf_preise = "Geteilte Preise",
  kopf_rezepte = "Geteilte Rezepte",
  kopf_bestand = "Bestand der Gilde",
  kopf_braucht = "Wer braucht was",
  sp_wer = "Wer",
  sp_was = "Was",
  sp_wann = "Wann",
  sp_rekord = "Rekord",
  sp_wert = "Wert",
  sp_name = "Name",
  sp_version = "Version",
  sp_zustand = "Zustand",
  sp_zuletzt = "Zuletzt gesehen",
  sp_taetigkeit = "Tätigkeit",
  sp_dauer = "Dauer",
  sp_je_stunde = "Gold je Stunde",
  sp_item = "Item",
  sp_preis = "Gemeldet",
  sp_preis_tipp = "Preis aus dem eigenen AH-Scan eines Mitglieds",
  sp_eigen = "Dein Scan",
  sp_eigen_tipp = "Billigster fremder Preis in deinem letzten eigenen Scan",
  sp_vergleich = "Gegen deinen Scan",
  sp_von = "Von",
  sp_alter = "Alter",
  sp_beruf = "Beruf",
  sp_menge = "Menge",
  sp_fehlt = "Fehlt",
  leer_neues = "Noch nichts Neues aus der Gilde.",
  leer_highlights = "Noch keine Rekorde.",
  leer_online = "Gerade ist niemand mit GROB online.",
  leer_runden = "Noch keine geteilten Runden. Geteilt wird nur, was jemand unter „Freigabe“ einschaltet.",
  leer_rekorde = "Noch keine Rekorde.",
  leer_preise = "Noch keine geteilten Preise. Geteilt werden nur Preise aus eigenen AH-Scans, und nur, wenn jemand das freigibt.",
  leer_rezepte = "Noch keine geteilten Rezepte.",
  leer_treffer = "Nichts gefunden.",
  leer_bestand = "Niemand teilt Bestand.",
  leer_braucht = "Niemand teilt offene Listen.",
  du = "du",
  online = "online",
  offline = "offline",
  version = "Version %s",
  version_alt = "Version %s (älter als deine)",
  version_neu = "Version %s (neuer als deine)",
  zuletzt = "zuletzt %s",
  runde_tipp = "%s · %s Ertrag in %s",
  runde_items = "%d Items",
  preis_eigen_nie = "nicht gescannt",
  preis_tipp_gilde = "Gemeldet von %s, %s (eigener AH-Scan)",
  preis_tipp_melder = "%d Mitglieder haben dieses Item gemeldet.",
  preis_tipp_eigen = "Dein letzter Scan: %s, %s",
  preis_tipp_vergleich = "Gegen deinen Scan: %s",
  preis_tipp_alt = "Die Meldung ist älter als dein Scan.",
  rezept_wer = "%s und %d weitere",
  rezept_tipp = "Herstellen können: %s",
  bestand_tipp = "%s: %d (%s)",
  braucht_wer = "%s · %s",
  braucht_gilde_hat = "Die Gilde hat %d davon.",
  braucht_tipp_liste = "Liste „%s“ (%s) von %s",
}

local EN = {
  keine_gilde = "You are not in a guild.",
  kein_modul = "Guild features are not available in this addon yet.",
  niemand = "Nobody in your guild uses GROB yet.",
  suche_hinweis = "Item, profession or name",
  info_treffer = "Matches for “%s”: %d",
  k_gilde = "Guild",
  k_gilde_klein = "%d with GROB",
  k_gilde_tipp = "Members of your guild who use GROB (without you). Only they share anything, and only what they allow.",
  k_online = "Online",
  k_online_klein = "of %d with GROB",
  k_online_tipp = "Who with GROB is logged in right now.",
  k_freigaben = "Your sharing",
  k_freigaben_wert = "%d of %d",
  k_freigaben_klein = "under “Sharing”",
  k_freigaben_tipp = "What you share with the guild. It only changes on the “Sharing” tab.",
  k_freigaben_an = "On: %s",
  k_freigaben_nichts = "You do not share anything yet.",
  fr_runden = "Runs",
  fr_rekorde = "Records",
  fr_preise = "Prices",
  fr_rezepte = "Recipes",
  fr_bestand = "Stock",
  fr_listen = "Lists",
  fr_gold = "Gold",
  fr_duebel = "Dübel Counter",
  kopf_highlights = "Highlights",
  kopf_neues = "News",
  kopf_online = "Online",
  kopf_mitglieder = "Members with GROB",
  kopf_rekorde = "Records",
  kopf_runden = "Shared runs",
  kopf_preise = "Shared prices",
  kopf_rezepte = "Shared recipes",
  kopf_bestand = "Guild stock",
  kopf_braucht = "Who needs what",
  sp_wer = "Who",
  sp_was = "What",
  sp_wann = "When",
  sp_rekord = "Record",
  sp_wert = "Value",
  sp_name = "Name",
  sp_version = "Version",
  sp_zustand = "Status",
  sp_zuletzt = "Last seen",
  sp_taetigkeit = "Activity",
  sp_dauer = "Duration",
  sp_je_stunde = "Gold per hour",
  sp_item = "Item",
  sp_preis = "Reported",
  sp_preis_tipp = "Price from a member's own AH scan",
  sp_eigen = "Your scan",
  sp_eigen_tipp = "Cheapest price by others in your last own scan",
  sp_vergleich = "vs. your scan",
  sp_von = "By",
  sp_alter = "Age",
  sp_beruf = "Profession",
  sp_menge = "Amount",
  sp_fehlt = "Missing",
  leer_neues = "Nothing new from your guild yet.",
  leer_highlights = "No records yet.",
  leer_online = "Nobody with GROB is online right now.",
  leer_runden = "No shared runs yet. Only what someone switches on under “Sharing” is shared.",
  leer_rekorde = "No records yet.",
  leer_preise = "No shared prices yet. Only prices from people's own AH scans are shared, and only if they allow it.",
  leer_rezepte = "No shared recipes yet.",
  leer_treffer = "Nothing found.",
  leer_bestand = "Nobody shares their stock.",
  leer_braucht = "Nobody shares open lists.",
  du = "you",
  online = "online",
  offline = "offline",
  version = "version %s",
  version_alt = "version %s (older than yours)",
  version_neu = "version %s (newer than yours)",
  zuletzt = "last seen %s",
  runde_tipp = "%s · %s earned in %s",
  runde_items = "%d items",
  preis_eigen_nie = "not scanned",
  preis_tipp_gilde = "Reported by %s, %s (own AH scan)",
  preis_tipp_melder = "%d members reported this item.",
  preis_tipp_eigen = "Your last scan: %s, %s",
  preis_tipp_vergleich = "Against your scan: %s",
  preis_tipp_alt = "The report is older than your scan.",
  rezept_wer = "%s and %d more",
  rezept_tipp = "Can craft it: %s",
  bestand_tipp = "%s: %d (%s)",
  braucht_wer = "%s · %s",
  braucht_gilde_hat = "The guild has %d of these.",
  braucht_tipp_liste = "List “%s” (%s) by %s",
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
-- Zustand (nur fuer diese Sitzung) und Lesen
-- ---------------------------------------------------------------------------

local zustand = { suche = "", seite = {} }
local rahmen = nil
local beiNeuAngemeldet = false
local scans = { nr = nil, je = {} }

-- Ein Wert als Text; geheime Werte (moderner Client) werden nie weiterverarbeitet.
local function Text(v)
  v = GB.Klar(v)
  if v == nil then
    return ""
  end
  return tostring(v)
end

-- Kleinbuchstaben auch fuer deutsche Umlaute (string.lower kennt nur ASCII), wie GrobMarkt.lua.
local function Klein(s)
  return (string.gsub(string.lower(s), "\195([\132\150\156])", function(b)
    return "\195" .. string.char(string.byte(b) + 32)
  end))
end

-- Eine Funktion eines Gilden-Moduls, defensiv: fehlt das Modul, die Funktion oder geht sie schief -> nil.
local function Rufe(modul, name, ...)
  local m = RH[modul]
  if type(m) ~= "table" or type(m[name]) ~= "function" then
    return nil
  end
  local ok, a = pcall(m[name], ...)
  if not ok then
    return nil
  end
  return a
end

-- Wie Rufe, aber immer eine Liste (nur Tabellen-Eintraege).
local function Liste(modul, name, ...)
  local roh = Rufe(modul, name, ...)
  local aus = {}
  if type(roh) == "table" then
    for _, x in ipairs(roh) do
      if type(x) == "table" then
        table.insert(aus, x)
      end
    end
  end
  return aus
end

-- Name zur Anzeige: ueber RH.Gilde.Kurz (eigener Realm ohne "-Realm", fremder Realm bleibt dran), sonst so, wie er kam.
local function Wer(n)
  local s = Text(n)
  if s == "" then
    return s
  end
  local k = Text(Rufe("Gilde", "Kurz", s))
  if k ~= "" then
    return k
  end
  return s
end

-- "Bin ich das?" entscheidet nur RH.Gilde.Ich (kennt Realm und Forever-Eigenheiten); fehlt es, ist es niemand.
local function BinIch(n)
  local s = Text(n)
  return s ~= "" and Rufe("Gilde", "Ich", s) == true
end

-- Lage der Gilde: "fehlt" (kein Gilden-Modul geladen), "keine" (in keiner Gilde), "ok".
local function GildeLage()
  if type(RH.Gilde) ~= "table" then
    return "fehlt"
  end
  local name = Rufe("Gilde", "Name")
  if type(name) ~= "string" or name == "" then
    return "keine"
  end
  if type(RH.Gilde.Aktiv) == "function" and Rufe("Gilde", "Aktiv") == false then
    return "keine"
  end
  return "ok"
end

-- Mitglieder mit Addon: alle (eigener Eintrag markiert), andere, davon online.
local function Mitglieder()
  local alle = Liste("Gilde", "Mitglieder")
  local andere, online = 0, 0
  for _, m in ipairs(alle) do
    m.ich = BinIch(m.name)
    if not m.ich then
      andere = andere + 1
      if m.online then
        online = online + 1
      end
    end
  end
  return alle, andere, online
end

-- Billigster fremder Preis eines Scans (e = 1: nur eigene Stueck; die zaehlen nicht). Wie GrobMarkt.lua.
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

-- item -> { zeit, preis }: der juengste eigene Scan je Item (Eintraege "scan" in RobsHandelDB und Ergebnisse dieser Sitzung).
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
      je[item] = { zeit = zeit, preis = preis }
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

local function Prozent(gilde, eigen)
  gilde, eigen = tonumber(gilde), tonumber(eigen)
  if not gilde or not eigen or eigen <= 0 then
    return nil
  end
  local g = math.floor((gilde - eigen) * 100 / eigen + 0.5)
  if g > 0 then
    return "+" .. g .. " %", g
  end
  return g .. " %", g
end

-- Namen zur Anzeige (sortiert); dritter Wert: die Namen, wie sie kamen (gleiche Reihenfolge), z. B. als Schluessel.
local function Namen(liste, max)
  local paare = {}
  for _, n in ipairs(type(liste) == "table" and liste or {}) do
    local s = Text(type(n) == "table" and n.name or n)
    if s ~= "" then
      table.insert(paare, { Wer(s), s })
    end
  end
  table.sort(paare, function(a, b)
    return a[1] < b[1]
  end)
  local namen, roh = {}, {}
  for i, x in ipairs(paare) do
    namen[i], roh[i] = x[1], x[2]
  end
  if max and #namen > max then
    return TF("rezept_wer", table.concat(namen, ", ", 1, max), #namen - max), namen, roh
  end
  return table.concat(namen, ", "), namen, roh
end

-- Art einer Runde in der Sprache des Clients (art_* aus GrobSprache.lua), sonst so, wie sie kam.
local function ArtName(art)
  art = Text(art)
  local k = "art_" .. art
  local t = L[k]
  if type(t) ~= "string" or t == k then
    return art
  end
  return t
end

local function NachName(a, b)
  if a.name ~= b.name then
    return a.name < b.name
  end
  return (a.item or 0) < (b.item or 0)
end

local function Gold(s)
  return { text = s, farbe = GB.GOLD }
end

-- Namen der eigenen Freigaben (Module und Extra-Angaben aus GildeFreigabe.lua), die an sind, und wie viele es gibt.
local function Freigaben()
  local gf = RH.GildeFreigabe
  if type(gf) ~= "table" or type(gf.An) ~= "function" then
    return nil
  end
  local alle = {}
  for _, liste in ipairs({ gf.MODULE, gf.EXTRA }) do
    for _, m in ipairs(type(liste) == "table" and liste or {}) do
      if type(m) == "string" then
        table.insert(alle, m)
      end
    end
  end
  local an = {}
  for _, m in ipairs(alle) do
    if Rufe("GildeFreigabe", "An", m) == true then
      local name = m
      if texte["fr_" .. m] or DE["fr_" .. m] then
        name = T("fr_" .. m)
      end
      table.insert(an, name)
    end
  end
  return an, #alle
end

-- ---------------------------------------------------------------------------
-- Zeilen je Reiter (Werte fuer GB.FuelleTabelle). Zweiter Wert: false, wenn Itemnamen noch fehlten.
-- ---------------------------------------------------------------------------

local function RekordZeile(r)
  return { zellen = { Gold(Text(r.titel)), Wer(r.wer), Text(r.wert) }, tipp = { Text(r.titel), Wer(r.wer) .. " · " .. Text(r.wert), GB.Alter(r.t) } }
end

local function ZeilenNeues()
  local neues = Liste("GildeRunden", "Neues", NEUES_MAX)
  table.sort(neues, function(a, b)
    return (tonumber(a.t) or 0) > (tonumber(b.t) or 0)
  end)
  local aus = {}
  for _, n in ipairs(neues) do
    table.insert(aus, { zellen = { Gold(Wer(n.wer)), Text(n.text), GB.Alter(n.t) }, tipp = { Wer(n.wer), Text(n.text), GB.Wann(n.t) } })
  end
  return aus
end

local function ZeilenRekorde(max)
  local aus = {}
  for i, r in ipairs(Liste("GildeRunden", "Rekorde")) do
    if not max or i <= max then
      table.insert(aus, RekordZeile(r))
    end
  end
  return aus
end

local function VersionZelle(v)
  local vText = TF("version", v)
  local vergleich = 0
  if v ~= "" and type(RH.VergleicheVersion) == "function" and type(RH.version) == "string" then
    local ok, c = pcall(RH.VergleicheVersion, v, RH.version)
    vergleich = ok and tonumber(c) or 0
  end
  local zelle = v
  if vergleich < 0 then
    vText = GB.Farbig(GB.GELB, TF("version_alt", v))
    zelle = { text = v, farbe = GB.GELB }
  elseif vergleich > 0 then
    vText = TF("version_neu", v)
  end
  if v == "" then
    zelle = false
  end
  return zelle, vText
end

-- Mitglieder: online zuerst, dann nach zuletzt gesehen. nurOnline: nur die anderen, die gerade da sind (Karte "Online" im Feed).
local function ZeilenMitglieder(nurOnline)
  local alle = Mitglieder()
  table.sort(alle, function(a, b)
    if (a.online and true or false) ~= (b.online and true or false) then
      return a.online and true or false
    end
    local za, zb = tonumber(a.zuletzt) or 0, tonumber(b.zuletzt) or 0
    if za ~= zb then
      return za > zb
    end
    return Wer(a.name) < Wer(b.name)
  end)
  local aus = {}
  for _, m in ipairs(alle) do
    if not nurOnline or (m.online and not m.ich) then
      local name = Wer(m.name)
      if m.ich then
        name = name .. " (" .. T("du") .. ")"
      end
      local zelle, vText = VersionZelle(Text(m.version))
      local status = { status = "fehlt", text = T("offline") }
      if m.online then
        status = { status = "live", text = T("online") }
      end
      local tipp = { name, vText }
      if tonumber(m.zuletzt) then
        table.insert(tipp, TF("zuletzt", GB.Wann(m.zuletzt)))
      end
      if nurOnline then
        table.insert(aus, { zellen = { name, zelle }, tipp = tipp })
      else
        table.insert(aus, { zellen = { name, zelle, status, (tonumber(m.zuletzt) and GB.Alter(m.zuletzt)) or false }, tipp = tipp })
      end
    end
  end
  return aus
end

local function ZeilenRunden()
  local aus = {}
  for _, r in ipairs(Liste("GildeRunden", "Runden")) do
    local art = ArtName(r.art)
    if Text(r.zone) ~= "" then
      art = art .. " · " .. Text(r.zone)
    end
    local tipp = { Wer(r.wer) .. " · " .. art, TF("runde_tipp", GB.Wann(r.t), GB.Geld(r.gold), GB.Dauer(r.dauer)) }
    if type(r.items) == "table" then
      for i, it in ipairs(r.items) do
        if i <= 6 and type(it) == "table" and tonumber(it.item) then
          table.insert(tipp, tostring(tonumber(it.menge) or 1) .. "x " .. (GB.ItemName(tonumber(it.item))))
        end
      end
      if #r.items > 6 then
        table.insert(tipp, TF("runde_items", #r.items))
      end
    elseif tonumber(r.items) then
      table.insert(tipp, TF("runde_items", tonumber(r.items)))
    end
    table.insert(aus, { zellen = { Gold(Wer(r.wer)), art, (tonumber(r.dauer) and GB.Dauer(r.dauer)) or false, tonumber(r.jeStunde) or false },
                        tipp = tipp })
  end
  return aus
end

local function ZeilenPreise()
  local aus, alle = {}, true
  local je = Scans()
  for _, x in ipairs(Liste("GildeTeilen", "Preise")) do
    local item, preis = tonumber(x.item), tonumber(x.preis)
    if item and item > 0 and preis and preis > 0 then
      local name, geladen = GB.ItemName(item)
      if not geladen then
        alle = false
      end
      local eigen = je[item]
      local tipp = { TF("preis_tipp_gilde", Wer(x.wer), GB.Alter(x.t)) }
      if (tonumber(x.n) or 0) > 1 then
        table.insert(tipp, TF("preis_tipp_melder", tonumber(x.n)))
      end
      local vergleich, eigenPreis = false, false
      if eigen then
        eigenPreis = eigen.preis
        table.insert(tipp, TF("preis_tipp_eigen", GB.GeldGenau(eigen.preis), GB.Alter(eigen.zeit)))
        local p, g = Prozent(preis, eigen.preis)
        if p then
          table.insert(tipp, TF("preis_tipp_vergleich", p))
          local farbe = GB.WEISS
          if g <= -5 then
            farbe = GB.GRUEN
          elseif g >= 5 then
            farbe = GB.GELB
          end
          vergleich = { text = p, farbe = farbe }
        end
        if (tonumber(x.t) or 0) < eigen.zeit then
          table.insert(tipp, T("preis_tipp_alt"))
        end
      else
        table.insert(tipp, T("preis_eigen_nie"))
      end
      table.insert(aus, { zellen = { { item = item }, preis, eigenPreis, vergleich, Wer(x.wer), GB.Alter(x.t) }, tipp = tipp, item = item,
                          name = name })
    end
  end
  table.sort(aus, NachName)
  return aus, alle
end

local function ZeilenRezepte()
  local aus, alle = {}, true
  local suche = Klein(zustand.suche or "")
  for _, x in ipairs(Liste("GildeTeilen", "Rezepte")) do
    local item = tonumber(x.item)
    if item and item > 0 then
      local name, geladen = GB.ItemName(item)
      if not geladen then
        alle = false
      end
      local kurz, namen, roh = Namen(x.wer, 3)
      local beruf = Text(x.beruf)
      local tipp = { beruf }
      local chars = type(x.chars) == "table" and x.chars or {}
      for i, n in ipairs(namen) do
        local c = Text(chars[roh[i]])
        if c == "" then
          c = Text(chars[n])
        end
        if c ~= "" then
          table.insert(tipp, n .. ": " .. c)
        end
      end
      if #tipp == 1 then
        table.insert(tipp, TF("rezept_tipp", table.concat(namen, ", ")))
      end
      local passt = suche == ""
      if not passt then
        passt = string.find(Klein(name), suche, 1, true) ~= nil or string.find(Klein(beruf), suche, 1, true) ~= nil
                or string.find(Klein(table.concat(namen, " ")), suche, 1, true) ~= nil
      end
      if passt then
        table.insert(aus, { zellen = { { item = item }, beruf, kurz }, tipp = tipp, item = item, name = name })
      end
    end
  end
  table.sort(aus, NachName)
  return aus, alle
end

local function ZeilenBestand()
  local alle = true
  local bestand, gesamt = {}, {}
  for _, x in ipairs(Liste("GildeTeilen", "Bestand")) do
    local item = tonumber(x.item)
    if item and item > 0 then
      local name, geladen = GB.ItemName(item)
      if not geladen then
        alle = false
      end
      local n = tonumber(x.gesamt) or 0
      local wer, tipp = {}, {}
      for _, w in ipairs(type(x.wer) == "table" and x.wer or {}) do
        if type(w) == "table" then
          table.insert(wer, { name = Wer(w.name), menge = tonumber(w.menge) or 0, t = w.t })
        end
      end
      table.sort(wer, function(a, b)
        return a.menge > b.menge
      end)
      local kurz = {}
      for i, w in ipairs(wer) do
        if i <= 3 then
          table.insert(kurz, w.name .. " " .. w.menge)
        end
        table.insert(tipp, TF("bestand_tipp", w.name, w.menge, GB.Alter(w.t)))
      end
      if #wer > 3 then
        table.insert(kurz, "…")
      end
      gesamt[item] = (gesamt[item] or 0) + n
      table.insert(bestand, { zellen = { { item = item }, n, table.concat(kurz, ", ") }, tipp = tipp, item = item, name = name })
    end
  end
  table.sort(bestand, NachName)
  local braucht = {}
  for _, l in ipairs(Liste("GildeTeilen", "Listen")) do
    local wer, liste, art = Wer(l.wer), Text(l.name), Text(l.art)
    for _, p in ipairs(type(l.posten) == "table" and l.posten or {}) do
      local item = type(p) == "table" and tonumber(p.item)
      local fehlt = type(p) == "table" and tonumber(p.fehlt) or 0
      if item and item > 0 and fehlt > 0 then
        local name, geladen = GB.ItemName(item)
        if not geladen then
          alle = false
        end
        local tipp = { TF("braucht_tipp_liste", liste, art, wer) }
        local zelle = tostring(fehlt)
        if (gesamt[item] or 0) > 0 then
          table.insert(tipp, TF("braucht_gilde_hat", gesamt[item]))
          zelle = { status = "ok", text = tostring(fehlt) }
        end
        table.insert(braucht, { zellen = { { item = item }, zelle, TF("braucht_wer", wer, liste) }, tipp = tipp, item = item, name = name })
      end
    end
  end
  table.sort(braucht, NachName)
  return bestand, braucht, alle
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

-- Neue Gildendaten: nur neu zeichnen, wenn der Bereich sichtbar ist und kein Kampf laeuft (RH.Gilde.BeiNeu drosselt schon).
local function GildeNeu()
  if not rahmen or not rahmen:IsVisible() or GB.Kampf() then
    return
  end
  if RH.Grob and type(RH.Grob.Plane) == "function" then
    RH.Grob.Plane()
  elseif RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

local function MeldeBeiNeu()
  if beiNeuAngemeldet or type(RH.Gilde) ~= "table" or type(RH.Gilde.BeiNeu) ~= "function" then
    return
  end
  local ok = pcall(RH.Gilde.BeiNeu, function()
    RH.Sicher("GROB Gilde neu", GildeNeu)
  end)
  beiNeuAngemeldet = ok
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
  zustand.seite.rezepte = 1
  if vonHand ~= false then
    Neu()
  end
end

local function BaueSuchfeld(p)
  local feld = CreateFrame("EditBox", nil, p, "InputBoxTemplate")
  feld:SetSize(180, SUCHE_HOCH)
  feld:SetPoint("TOPLEFT", p, "TOPLEFT", 6, -OBEN)
  feld:SetAutoFocus(false)
  feld:SetMaxLetters(80)
  feld.platzhalter = feld:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  feld.platzhalter:SetPoint("LEFT", feld, "LEFT", 2, 0)
  feld.platzhalter:SetText(T("suche_hinweis"))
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
    RH.Sicher("GROB Gilde Suche", SucheGeaendert, self)
  end)
  feld:HookScript("OnEditFocusGained", function(self)
    RH.Sicher("GROB Gilde Suche", SucheGeaendert, self, false)
  end)
  feld:HookScript("OnEditFocusLost", function(self)
    RH.Sicher("GROB Gilde Suche", SucheGeaendert, self, false)
  end)
  return feld
end

local function Flaeche()
  if RH.Grob and type(RH.Grob.Flaeche) == "function" then
    local ok, w, h = pcall(RH.Grob.Flaeche)
    if ok and tonumber(w) and tonumber(h) then
      return tonumber(w), tonumber(h)
    end
  end
  return 760, 500
end

-- Eine Karte mit einer Tabelle darin, so viele Zeilen, wie in die Hoehe passen; die Seite merkt sich zustand.seite[schluessel].
local function BaueTabellenKarte(eltern, schluessel, titel, breite, hoehe, spalten, zeilenHoch, o)
  local k = GB.BaueKarte(eltern, titel, "", { breite = breite, hoehe = hoehe })
  local x, y, w = GB.KartenInnen(k)
  local n = math.floor((hoehe - GB.KartenHoehe(0) - TAB_KOPF - TAB_FUSS) / zeilenHoch)
  n = math.max(1, math.min(ZEILEN_MAX, n))
  local opt = { breite = w, zeilen = n, hoehe = zeilenHoch, fussUnten = true, beimBlaettern = function(seite)
    zustand.seite[schluessel] = seite
  end }
  for name, wert in pairs(o or {}) do
    opt[name] = wert
  end
  k.tabelle = GB.BaueTabelle(k, spalten, opt)
  k.tabelle:SetPoint("TOPLEFT", k, "TOPLEFT", x, y)
  k.zeilen = n
  k.schluessel = schluessel
  return k
end

-- Eine Ansicht (ein Reiter): ein Rahmen ueber der ganzen Flaeche, die Karten darin.
local function BaueAnsicht(p)
  local a = CreateFrame("Frame", nil, p)
  a:SetAllPoints(p)
  a:Hide()
  return a
end

local function BaueGilde(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  rahmen = p
  local w, h = Flaeche()
  local rechts = w - LINKS - ABSTAND
  local unten = h - OBEN
  p.breite, p.hoehe = w, h

  p.kacheln = GB.BaueKachelReihe(p, 3, w, { bezug = p, punkt = "TOPLEFT", x = 0, y = 0 })
  -- ruhiger Satz (kein Modul, keine Gilde, Freigabe fehlt) in einer Karte ohne Titel
  p.hinweis = GB.BaueKarte(p, nil, nil, { breite = w, hoehe = GB.KartenHoehe(32, false) })
  p.hinweis:SetPoint("TOPLEFT", p, "TOPLEFT", 0, 0)
  local x, y, iw = GB.KartenInnen(p.hinweis)
  p.hinweis.satz = GB.BaueLeer(p.hinweis)
  p.hinweis.satz:SetPoint("TOPLEFT", p.hinweis, "TOPLEFT", x, y)
  p.hinweis.satz:SetWidth(iw)

  p.ansicht = {}
  -- Neues
  local a = BaueAnsicht(p)
  p.ansicht.g_feed = a
  a.neues = BaueTabellenKarte(a, "neues", T("kopf_neues"), LINKS, unten, {
    { titel = T("sp_wer"), art = "text", breite = 84 },
    { titel = T("sp_was"), art = "text" },
    { titel = T("sp_wann"), art = "text", breite = 64 },
  }, ZEILE_HOCH)
  a.neues:SetPoint("TOPLEFT", a, "TOPLEFT", 0, -OBEN)
  local hHigh = GB.KartenHoehe(TAB_KOPF + FEED_HIGHLIGHTS * ZEILE_HOCH + TAB_FUSS)
  a.highlights = BaueTabellenKarte(a, "highlights", T("kopf_highlights"), rechts, hHigh, {
    { titel = T("sp_rekord"), art = "text" },
    { titel = T("sp_wer"), art = "text", breite = 64, weg = true },
    { titel = T("sp_wert"), art = "text", breite = 80 },
  }, ZEILE_HOCH)
  a.highlights:SetPoint("TOPLEFT", a, "TOPLEFT", LINKS + ABSTAND, -OBEN)
  a.online = BaueTabellenKarte(a, "online", T("kopf_online"), rechts, unten - hHigh - ABSTAND, {
    { titel = T("sp_name"), art = "text" },
    { titel = T("sp_version"), art = "text", breite = 70 },
  }, ZEILE_HOCH)
  a.online:SetPoint("TOPLEFT", a, "TOPLEFT", LINKS + ABSTAND, -OBEN - hHigh - ABSTAND)
  -- Mitglieder
  a = BaueAnsicht(p)
  p.ansicht.g_mitglieder = a
  a.mitglieder = BaueTabellenKarte(a, "mitglieder", T("kopf_mitglieder"), w, unten, {
    { titel = T("sp_name"), art = "text" },
    { titel = T("sp_version"), art = "text", breite = 90 },
    { titel = T("sp_zustand"), art = "zustand", breite = 100 },
    { titel = T("sp_zuletzt"), art = "text", breite = 110 },
  }, ZEILE_HOCH)
  a.mitglieder:SetPoint("TOPLEFT", a, "TOPLEFT", 0, -OBEN)
  -- Runden
  a = BaueAnsicht(p)
  p.ansicht.g_runden = a
  a.runden = BaueTabellenKarte(a, "runden", T("kopf_runden"), LINKS, unten, {
    { titel = T("sp_wer"), art = "text", breite = 70 },
    { titel = T("sp_taetigkeit"), art = "text" },
    { titel = T("sp_dauer"), art = "text", breite = 76, weg = true },
    { titel = T("sp_je_stunde"), art = "geld", breite = 96 },
  }, ZEILE_HOCH)
  a.runden:SetPoint("TOPLEFT", a, "TOPLEFT", 0, -OBEN)
  a.rekorde = BaueTabellenKarte(a, "rekorde", T("kopf_rekorde"), rechts, unten, {
    { titel = T("sp_rekord"), art = "text" },
    { titel = T("sp_wer"), art = "text", breite = 64, weg = true },
    { titel = T("sp_wert"), art = "text", breite = 80 },
  }, ZEILE_HOCH)
  a.rekorde:SetPoint("TOPLEFT", a, "TOPLEFT", LINKS + ABSTAND, -OBEN)
  -- Preise (Preise, nach denen man handelt: genau)
  a = BaueAnsicht(p)
  p.ansicht.g_preise = a
  a.preise = BaueTabellenKarte(a, "preise", T("kopf_preise"), w, unten, {
    { titel = T("sp_item"), art = "item" },
    { titel = T("sp_preis"), art = "geld", geldart = "genau", breite = 96, tipp = T("sp_preis_tipp") },
    { titel = T("sp_eigen"), art = "geld", geldart = "genau", breite = 96, tipp = T("sp_eigen_tipp") },
    { titel = T("sp_vergleich"), art = "text", breite = 116 },
    { titel = T("sp_von"), art = "text", breite = 84, weg = true },
    { titel = T("sp_alter"), art = "text", breite = 64, weg = true },
  }, ITEM_HOCH, { itemMin = 180 })
  a.preise:SetPoint("TOPLEFT", a, "TOPLEFT", 0, -OBEN)
  -- Rezepte: Suchfeld ueber der Karte
  a = BaueAnsicht(p)
  p.ansicht.g_rezepte = a
  p.feld = BaueSuchfeld(a)
  p.treffer = GB.BaueText(a, "GameFontHighlightSmall")
  p.treffer:SetPoint("LEFT", p.feld, "RIGHT", 12, 0)
  p.treffer:SetWidth(w - 210)
  local yRezepte = OBEN + SUCHE_HOCH + ABSTAND
  a.rezepte = BaueTabellenKarte(a, "rezepte", T("kopf_rezepte"), w, h - yRezepte, {
    { titel = T("sp_item"), art = "item" },
    { titel = T("sp_beruf"), art = "text", breite = 120 },
    { titel = T("sp_wer"), art = "text", breite = 240, weg = true },
  }, ITEM_HOCH, { itemMin = 180 })
  a.rezepte:SetPoint("TOPLEFT", a, "TOPLEFT", 0, -yRezepte)
  -- Bestand
  a = BaueAnsicht(p)
  p.ansicht.g_bestand = a
  a.bestand = BaueTabellenKarte(a, "bestand", T("kopf_bestand"), LINKS, unten, {
    { titel = T("sp_item"), art = "item" },
    { titel = T("sp_menge"), art = "zahl", breite = 56 },
    { titel = T("sp_wer"), art = "text", breite = 150, weg = true },
  }, ITEM_HOCH)
  a.bestand:SetPoint("TOPLEFT", a, "TOPLEFT", 0, -OBEN)
  a.braucht = BaueTabellenKarte(a, "braucht", T("kopf_braucht"), rechts, unten, {
    { titel = T("sp_item"), art = "item" },
    { titel = T("sp_fehlt"), art = "zustand", breite = 56 },
    { titel = T("sp_wer"), art = "text", breite = 110, weg = true },
  }, ITEM_HOCH)
  a.braucht:SetPoint("TOPLEFT", a, "TOPLEFT", LINKS + ABSTAND, -OBEN)
  -- Freigabe: Karte ohne Titel, darin ein Halter in der Breite, fuer die GildeFreigabe.lua baut
  a = BaueAnsicht(p)
  p.ansicht.g_freigabe = a
  a.karte = GB.BaueKarte(a, nil, nil, { breite = w, hoehe = unten })
  x, y = GB.KartenInnen(a.karte)
  local halter = CreateFrame("Frame", nil, a.karte)
  halter:SetSize(FREIGABE_BREITE, unten - 2 * GB.KARTE_INNEN_Y)
  halter:SetPoint("TOPLEFT", a.karte, "TOPLEFT", x, y)
  p.freigabeHalter = halter

  MeldeBeiNeu()
  return p
end

-- Die Freigabe-Oberflaeche aus GildeFreigabe.lua: einmal gebaut, beim ersten Oeffnen des Reiters (nie im Kampf; Zeichnen fragt vorher).
local function BaueFreigabe(p)
  if p.freigabe ~= nil then
    return p.freigabe
  end
  if not (RH.GildeFreigabe and type(RH.GildeFreigabe.Baue) == "function") then
    return nil
  end
  local ok, f = pcall(RH.GildeFreigabe.Baue, p.freigabeHalter)
  if not ok or type(f) ~= "table" then
    if not ok then
      RH.Fehler("GROB Gilde Freigabe", f)
    end
    p.freigabe = false
    return false
  end
  if f.GetNumPoints and f.SetAllPoints then
    local okP, n = pcall(f.GetNumPoints, f)
    if okP and (tonumber(n) or 0) == 0 then
      f:SetAllPoints(p.freigabeHalter)
    end
  end
  p.freigabe = f
  return f
end

-- ---------------------------------------------------------------------------
-- Zeichnen
-- ---------------------------------------------------------------------------

local function Fuelle(k, zeilen, leer, fuss)
  GB.FuelleKarte(k, { verweis = "" })
  return GB.FuelleTabelle(k.tabelle, zeilen, { zeilen = k.zeilen, seite = zustand.seite[k.schluessel] or 1, leer = leer, fuss = fuss or "" })
end

local function ZeichneKacheln(p, andere, online)
  local k = {
    { titel = T("k_gilde"), wert = Text(Rufe("Gilde", "Name")), klein = TF("k_gilde_klein", andere), symbol = "bereich_gilde",
      tipp = T("k_gilde_tipp") },
    { titel = T("k_online"), wert = tostring(online), klein = TF("k_online_klein", andere), farbe = (online > 0 and "gruen") or nil,
      tipp = T("k_online_tipp") },
  }
  local an, n = Freigaben()
  if an then
    local tipp = T("k_freigaben_tipp") .. "\n" .. T("k_freigaben_nichts")
    if #an > 0 then
      tipp = T("k_freigaben_tipp") .. "\n" .. TF("k_freigaben_an", table.concat(an, ", "))
    end
    table.insert(k, { titel = T("k_freigaben"), wert = TF("k_freigaben_wert", #an, n), klein = T("k_freigaben_klein"), tipp = tipp })
  end
  GB.FuelleKachelReihe(p.kacheln, k, { breite = p.breite })
end

local function Hinweis(p, satz)
  GB.FuelleKachelReihe(p.kacheln, {}, { breite = p.breite })
  p.hinweis.satz:SetText(satz or "")
  p.hinweis.satz:Show()
  GB.FuelleKarte(p.hinweis, {})
end

local function ZeichneFeed(a, andere)
  local niemand = (andere == 0 and T("niemand")) or nil
  local alle = Fuelle(a.neues, ZeilenNeues(), niemand or T("leer_neues"))
  Fuelle(a.highlights, ZeilenRekorde(FEED_HIGHLIGHTS), niemand or T("leer_highlights"))
  Fuelle(a.online, ZeilenMitglieder(true), niemand or T("leer_online"))
  return alle
end

local function ZeichneMitglieder(a, andere)
  local fuss = ""
  if andere == 0 then
    fuss = T("niemand")
  end
  return Fuelle(a.mitglieder, ZeilenMitglieder(false), T("niemand"), fuss)
end

local function ZeichneRunden(a, andere)
  local niemand = (andere == 0 and T("niemand")) or nil
  local alle = Fuelle(a.runden, ZeilenRunden(), niemand or T("leer_runden"))
  Fuelle(a.rekorde, ZeilenRekorde(nil), niemand or T("leer_rekorde"))
  return alle
end

local function ZeichnePreise(a, andere)
  local zeilen, alle = ZeilenPreise()
  local niemand = (andere == 0 and T("niemand")) or nil
  if not Fuelle(a.preise, zeilen, niemand or T("leer_preise")) then
    alle = false
  end
  return alle
end

local function ZeichneRezepte(a, andere, p)
  local zeilen, alle = ZeilenRezepte()
  local leer = (andere == 0 and T("niemand")) or T("leer_rezepte")
  if zustand.suche ~= "" then
    leer = T("leer_treffer")
    p.treffer:SetText(TF("info_treffer", zustand.suche, #zeilen))
  else
    p.treffer:SetText("")
  end
  if not Fuelle(a.rezepte, zeilen, leer) then
    alle = false
  end
  return alle
end

local function ZeichneBestand(a, andere)
  local bestand, braucht, alle = ZeilenBestand()
  local niemand = (andere == 0 and T("niemand")) or nil
  if not Fuelle(a.bestand, bestand, niemand or T("leer_bestand")) then
    alle = false
  end
  if not Fuelle(a.braucht, braucht, niemand or T("leer_braucht")) then
    alle = false
  end
  return alle
end

local ZEICHNE = {
  g_feed = ZeichneFeed,
  g_mitglieder = ZeichneMitglieder,
  g_runden = ZeichneRunden,
  g_preise = ZeichnePreise,
  g_rezepte = ZeichneRezepte,
  g_bestand = ZeichneBestand,
}

local function ZeichneFreigabe(p, a)
  local fr = BaueFreigabe(p)
  if not fr then
    Hinweis(p, T("kein_modul"))
    return true
  end
  -- Kacheln nur mit Gilde; die Karte beginnt sonst oben
  local y, hoehe = 0, p.hoehe
  if GildeLage() == "ok" then
    local _, andere, online = Mitglieder()
    ZeichneKacheln(p, andere, online)
    y, hoehe = -OBEN, p.hoehe - OBEN
  else
    GB.FuelleKachelReihe(p.kacheln, {}, { breite = p.breite })
  end
  GB.FuelleKarte(p.hinweis, nil)
  a.karte:ClearAllPoints()
  a.karte:SetPoint("TOPLEFT", a, "TOPLEFT", 0, y)
  GB.FuelleKarte(a.karte, { hoehe = hoehe })
  a:Show()
  fr:Show()
  if type(RH.GildeFreigabe.Zeichne) == "function" then
    local ok, err = pcall(RH.GildeFreigabe.Zeichne, fr)
    if not ok then
      RH.Fehler("GROB Gilde Freigabe", err)
    end
  end
  return true
end

local function ZeichneGilde(p, reiter)
  if GB.Kampf() then
    return true
  end
  MeldeBeiNeu()
  p.reiter = reiter
  for _, a in pairs(p.ansicht) do
    a:Hide()
  end
  if p.freigabe then
    p.freigabe:Hide()
  end
  if reiter == "g_freigabe" then
    return ZeichneFreigabe(p, p.ansicht.g_freigabe)
  end
  local lage = GildeLage()
  if lage ~= "ok" then
    Hinweis(p, T((lage == "fehlt" and "kein_modul") or "keine_gilde"))
    return true
  end
  local a = p.ansicht[reiter]
  if not a or not ZEICHNE[reiter] then
    Hinweis(p, RH.LF("kommt", L["reiter_" .. tostring(reiter)] or tostring(reiter)))
    return true
  end
  GB.FuelleKarte(p.hinweis, nil)
  local _, andere, online = Mitglieder()
  ZeichneKacheln(p, andere, online)
  local alle = ZEICHNE[reiter](a, andere, p)
  a:Show()
  return alle
end

if RH.GrobBereich then
  RH.GrobBereich("gilde", BaueGilde, ZeichneGilde, { "PLAYER_GUILD_UPDATE", "GUILD_ROSTER_UPDATE" })
end
