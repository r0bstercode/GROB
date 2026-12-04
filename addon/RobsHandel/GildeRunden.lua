-- RobsHandel, Gilde: Module "runden" und "rekorde" und der Feed "Neues" (doku\GROB-Eigenstaendig-Plan-2026-12-02.md Abschnitt 7
-- und E6, doku\Farmanalyse-Gilde-Plan-2026-12-01.md Abschnitt 6.1).
--
-- Was geteilt wird: abgeschlossene eigene Runden aus Journal.lua (RH.runde) als kompakte Zusammenfassung, nur die freigegebenen
-- Angaben (RH.GildeFreigabe.Angabe "runden": gold_h, ertrag, dauer, items, gebiet), nur wenn RH.GildeFreigabe.Darf("runden", k)
-- es erlaubt. Dazu (Modul "rekorde") die eigenen Bestwerte je Taetigkeit.
--
-- Wert der Beute: NUR eigene Daten. Je Item der bessere von Haendlerpreis (Client) und billigstem fremden Preis aus dem eigenen
-- juengsten AH-Scan (RobsHandelDB.eintraege "scan", RH.scan.ergebnis; nicht aelter als 14 Tage) abzueglich 5 % Gebuehr. Werte aus
-- RH.daten (Companion, forever-ah.com, TSM) werden nie benutzt. wb = "s": mindestens ein Item mit eigenem Scanpreis, "v": nur
-- Haendlerpreise; o = Stueck ohne jeden eigenen Preis (zaehlen 0). Bewertet wird einmal beim Rundenende (eingefrorener Wert).
--
-- Rundenende: Journal.lua hat keinen Rueckruf; NeueRunde ist lokal. Erkannt wird das Ende hier nur lesend: per hooksecurefunc
-- (Nachhaken, aendert nichts) auf RH.AktualisiereLeiste, das Journal.lua nach jeder aufgezeichneten Zeile ruft, und alle 60 s ueber
-- RH.Spaeter. Eine Runde ist zu Ende, wenn RH.runde eine andere Tabelle ist oder RH.RundeLaeuft sie nicht mehr laufen sieht.
--
-- Nachricht "r" (Modul runden), flache Tabelle: k (Kennung = Beginn), t (Ende), a (Art), m (1 = mind. 30 Min., fuer Gold/h-Listen),
--   h (Gold/h, Kupfer), g (Muenzen), w (Beutewert), wb, o, d (Dauer s), z (Gebiet), i ("id:n,id:n", hoechstens 5).
-- Nachricht "p" (Modul rekorde): k ("<art>_h" bestes Gold/h, "<art>_e" groesster Ertrag), a, s ("h"/"e"), v (Kupfer), t, d.
-- Empfang: Plausibilitaet (Zeit, Dauer, Gold/h gegen Dauer und Ertrag, Obergrenzen); was nicht passt, wird verworfen.
-- Wochenwertung: die letzten 7 Tage (rollend, unabhaengig vom Reset); so steht es im Titel.

local _, RH = ...

local MIN_TEILEN = 300             -- kuerzere Runden werden nicht geteilt (wie die eigene Historie)
local MIN_WERTUNG = 1800           -- Gold/h-Wertungen erst ab 30 Minuten (Fairness 6.1)
local MAX_DAUER = 16 * 3600
local MAX_JE_STUNDE = 20000000     -- 2.000 g je Stunde: darueber ist es kein Farmen mehr
local WOCHE = 7 * 86400
local NACHLIEFERN_TAGE = 14 * 86400
local NACHLIEFERN_MAX = 10
local SCAN_ALTER = 14 * 86400
local AH_GEBUEHR = 0.95
local TAKT = 60
local EIGENE_MAX = 400
local ARTEN = { angeln = true, bergbau = true, dungeon = true }
local VORGABE_ANGABE = { gold_h = true, ertrag = true, dauer = true, items = false, gebiet = false }

local G = {}
RH.GildeRunden = G

-- ---------------------------------------------------------------------------
-- Texte (Deutsch und Englisch, gleiche Schluessel)
-- ---------------------------------------------------------------------------

local DE = {
  art_angeln = "Angeln",
  art_bergbau = "Bergbau",
  art_dungeon = "Dungeon",
  je_stunde = "%s/Std.",
  minuten = "%d Min.",
  stunden_minuten = "%d Std. %d Min.",
  r_goldkoenig = "Goldkönig der Woche (letzte 7 Tage, nur Geteiltes)",
  r_effizient = "Effizientester Farmer (letzte 7 Tage, ab 30 Min.)",
  r_beste_art = "Beste Runde: %s",
  r_groesste = "Größter Ertrag einer Runde",
  r_eigen_art = "Dein Bestwert: %s",
  r_eigen_groesste = "Dein größter Ertrag",
  w_summe = "%s (%d Runden)",
  w_runde = "%s (%s)",
  n_runde = "Runde %s",
  auch_zone = "auch %s %d %%",
  n_rekord = "Neuer Gildenrekord %s: %s",
  n_bestwert = "Neue Bestleistung %s: %s",
  n_rezept = "kann jetzt herstellen: %s",
  n_rezepte = "%d neue Rezepte",
  n_mitglied = "nutzt jetzt GROB",
  geschaetzt = "geschätzt",
}

local EN = {
  art_angeln = "Fishing",
  art_bergbau = "Mining",
  art_dungeon = "Dungeon",
  je_stunde = "%s/h",
  minuten = "%d min",
  stunden_minuten = "%d h %d min",
  r_goldkoenig = "Gold king of the week (last 7 days, shared only)",
  r_effizient = "Most efficient farmer (last 7 days, 30 min+)",
  r_beste_art = "Best run: %s",
  r_groesste = "Biggest haul in one run",
  r_eigen_art = "Your best: %s",
  r_eigen_groesste = "Your biggest haul",
  w_summe = "%s (%d runs)",
  w_runde = "%s (%s)",
  n_runde = "Run %s",
  auch_zone = "also %s %d%%",
  n_rekord = "New guild record %s: %s",
  n_bestwert = "New personal best %s: %s",
  n_rezept = "can now craft: %s",
  n_rezepte = "%d new recipes",
  n_mitglied = "now uses GROB",
  geschaetzt = "estimated",
}

local function Texte()
  if type(RH.sprache) == "string" then
    if RH.sprache == "en" then
      return EN
    end
    return DE
  end
  if GetLocale then
    local ok, ort = pcall(GetLocale)
    if ok and ort ~= "deDE" then
      return EN
    end
  end
  return DE
end

local function T(schluessel)
  return Texte()[schluessel] or DE[schluessel] or tostring(schluessel)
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
  if ARTEN[art] then
    return T("art_" .. art)
  end
  return art
end

-- Betraege nach der Geldregel (Kern.lua RH.Geld, D-G3), mit Muenzbildern: angezeigt wird im GROB-Fenster (Gilde).
local function Geld(kupfer)
  if RH.Geld then
    return RH.Geld(kupfer, "regel", true)
  end
  local k = tonumber(kupfer)
  if not k then
    return "-"
  end
  return tostring(math.floor(k / 10000)) .. "g"
end

local function Dauer(sekunden)
  local m = math.floor((tonumber(sekunden) or 0) / 60)
  if m < 60 then
    return TF("minuten", m)
  end
  local h = math.floor(m / 60)
  return TF("stunden_minuten", h, m - h * 60)
end

local function JeStunde(kupfer)
  return TF("je_stunde", Geld(kupfer))
end

-- ---------------------------------------------------------------------------
-- Hilfen
-- ---------------------------------------------------------------------------

local function Klar(v)
  if v == nil then
    return nil
  end
  if RH.GB and RH.GB.Klar then
    local ok, w = pcall(RH.GB.Klar, v)
    if ok then
      return w
    end
    return nil
  end
  if issecretvalue then
    local ok, geheim = pcall(issecretvalue, v)
    if not ok or geheim then
      return nil
    end
  end
  return v
end

local function Geheim(v)
  if v == nil or not issecretvalue then
    return false
  end
  local ok, ja = pcall(issecretvalue, v)
  return not ok or ja == true
end

local function Ich()
  if RH.Name then
    local ok, n = pcall(RH.Name)
    if ok and type(n) == "string" then
      return n
    end
  end
  return "?"
end

local function Speicher()
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  if type(db.gildeRunden) ~= "table" then
    db.gildeRunden = {}
  end
  local s = db.gildeRunden
  if type(s.eigene) ~= "table" then
    s.eigene = {}
  end
  if type(s.bekannt) ~= "table" then
    s.bekannt = {}
  end
  if type(s.gesendet) ~= "table" then
    s.gesendet = {}
  end
  return s
end

local function GildeAktiv()
  if not RH.Gilde or type(RH.Gilde.Aktiv) ~= "function" then
    return false
  end
  local ok, ja = pcall(RH.Gilde.Aktiv)
  return ok and ja == true
end

local function GildeName()
  if RH.Gilde and type(RH.Gilde.Name) == "function" then
    local ok, n = pcall(RH.Gilde.Name)
    if ok and type(n) == "string" then
      return n
    end
  end
  return nil
end

local function Ablage(modul)
  if not RH.Gilde or type(RH.Gilde.Ablage) ~= "function" then
    return {}
  end
  local ok, a = pcall(RH.Gilde.Ablage, modul)
  if ok and type(a) == "table" then
    return a
  end
  return {}
end

-- Freigabe (GildeFreigabe.lua entsteht gleichzeitig): ohne sie wird nichts geteilt (Vorgabe: alles aus).
local function Darf(modul, schluessel)
  local F = RH.GildeFreigabe
  if not F or type(F.Darf) ~= "function" then
    return false
  end
  local ok, ja = pcall(F.Darf, modul, schluessel)
  return ok and ja == true
end

local function Angabe(angabe)
  local F = RH.GildeFreigabe
  if F and type(F.Angabe) == "function" then
    local ok, ja = pcall(F.Angabe, "runden", angabe)
    if ok then
      return ja == true
    end
  end
  return VORGABE_ANGABE[angabe] == true
end

local function Sende(modul, typ, daten, an)
  if not RH.Gilde or type(RH.Gilde.Sende) ~= "function" then
    return false
  end
  local ok, ja = pcall(RH.Gilde.Sende, modul, typ, daten, an)
  return ok and ja == true
end

-- "Bin ich das?" nur ueber den Kern (RH.Gilde.Ich); ohne Kern kommt ohnehin nichts an.
local function VonMir(absender)
  if RH.Gilde and type(RH.Gilde.Ich) == "function" then
    local ok, ja = pcall(RH.Gilde.Ich, absender)
    return ok and ja == true
  end
  return false
end

-- Eine eigene Runde dieses Charakters (s.wer wurde beim Rundenende aus RH.Name() gesetzt).
local function Mein(s)
  return type(s) == "table" and s.wer ~= nil and (s.wer == Ich() or VonMir(s.wer))
end

-- Anzeigename ueber den Kern ("Name" auf dem eigenen Realm, sonst "Name-Realm").
local function Kurz(name)
  if RH.Gilde and type(RH.Gilde.Kurz) == "function" then
    local ok, n = pcall(RH.Gilde.Kurz, name)
    if ok and type(n) == "string" and n ~= "" then
      return n
    end
  end
  return name
end

-- Modulschalter allein (fuer "Modul aus, aber noch etwas gesendet" -> Widerruf "*").
local function ModulAn(modul)
  local F = RH.GildeFreigabe
  if F and type(F.An) == "function" then
    local ok, ja = pcall(F.An, modul)
    return ok and ja == true
  end
  return Darf(modul)
end

-- Was dieser Charakter in dieser Gilde gesendet hat: { runden = { [k] = zeit }, rekorde = { [k] = wert }, etwas = { [modul] = true } }.
-- Gefuehrt je Gilde und Charakter, weil Freigabe und Empfaenger je Gilde gelten. Ohne Gilde: nil.
local function Vermerk()
  local db = Speicher()
  local gilde = GildeName()
  if not db or not gilde then
    return nil
  end
  local g = db.gesendet[gilde]
  if type(g) ~= "table" then
    g = {}
    db.gesendet[gilde] = g
  end
  local ich = Ich()
  local v = g[ich]
  if type(v) ~= "table" then
    v = {}
    g[ich] = v
  end
  for _, feld in ipairs({ "runden", "rekorde", "etwas" }) do
    if type(v[feld]) ~= "table" then
      v[feld] = {}
    end
  end
  return v
end

local function Merke(modul, k, wert)
  local v = Vermerk()
  if v then
    v.etwas[modul] = true
    if k ~= nil then
      v[modul][k] = wert
    end
  end
end

-- ---------------------------------------------------------------------------
-- Wert der Beute aus eigenen Daten
-- ---------------------------------------------------------------------------

local function Haendlerpreis(id)
  local f = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if not f then
    return nil
  end
  local ok, _, _, _, _, _, _, _, _, _, _, preis = pcall(f, id)
  if ok then
    return tonumber(Klar(preis))
  end
  return nil
end

local function ItemName(id)
  local f = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if f then
    local ok, name = pcall(f, id)
    name = ok and Klar(name) or nil
    if type(name) == "string" and name ~= "" then
      return name
    end
  end
  return "Item " .. tostring(id)
end

-- Billigster fremder Preis eines Scans (e = 1: nur eigene Stueck, die zaehlen nicht), wie GrobMarkt.lua.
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

-- item -> Preis aus dem juengsten eigenen Scan (hoechstens SCAN_ALTER alt), nur fuer die gefragten Items.
local function EigeneScans(gesucht)
  local je = {}
  local ab = time() - SCAN_ALTER
  local function merke(item, zeit, zeilen)
    item, zeit = tonumber(item), tonumber(zeit)
    if not item or not zeit or not gesucht[item] or zeit < ab then
      return
    end
    local preis = ScanPreis(zeilen)
    if preis and (not je[item] or je[item].zeit < zeit) then
      je[item] = { zeit = zeit, preis = preis }
    end
  end
  local db = RobsHandelDB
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
  return je
end

-- Wert, Stueck ohne Preis, Basis ("s"/"v") und die wertvollsten Items als "id:n,..." (hoechstens 5).
local function Bewerte(items)
  local gesucht = {}
  for id in pairs(items) do
    gesucht[id] = true
  end
  local scans = EigeneScans(gesucht)
  local wert, ohne, basis = 0, 0, "v"
  local liste = {}
  for id, n in pairs(items) do
    local stueck = 0
    local v = Haendlerpreis(id) or 0
    local s = scans[id] and math.floor(scans[id].preis * AH_GEBUEHR) or 0
    if s > v then
      stueck = s
      basis = "s"
    else
      stueck = v
    end
    if stueck <= 0 then
      ohne = ohne + n
    end
    wert = wert + stueck * n
    table.insert(liste, { id = id, n = n, w = stueck * n })
  end
  table.sort(liste, function(a, b)
    if a.w ~= b.w then
      return a.w > b.w
    end
    return a.n > b.n
  end)
  local teile = {}
  for i = 1, math.min(5, #liste) do
    table.insert(teile, tostring(liste[i].id) .. ":" .. tostring(liste[i].n))
  end
  return math.floor(wert), ohne, basis, table.concat(teile, ",")
end

local function Ertrag(e)
  if e.g == nil and e.w == nil then
    return nil
  end
  return (tonumber(e.g) or 0) + (tonumber(e.w) or 0)
end

-- ---------------------------------------------------------------------------
-- Eigene Runden: Ende erkennen, festhalten, teilen
-- ---------------------------------------------------------------------------

local beobachtet = nil             -- die Runde aus Journal.lua, die gerade laeuft (dieselbe Tabelle)

local function Laeuft(r)
  if type(RH.RundeLaeuft) ~= "function" then
    return false
  end
  local ok, ja = pcall(RH.RundeLaeuft, r)
  return ok and ja and true or false
end

-- Was die Gilde von einer eigenen Runde bekommt: nur freigegebene Angaben.
local function Paket(s)
  local p = { k = s.k, t = s.t, a = s.a }
  if Angabe("gold_h") and s.h then
    p.h = s.h
    p.m = s.m
  end
  if Angabe("ertrag") then
    p.g = s.g
    p.w = s.w
    p.wb = s.wb
    if (s.o or 0) > 0 then
      p.o = s.o
    end
  end
  if Angabe("dauer") then
    p.d = s.d
  end
  if Angabe("gebiet") and s.z then
    p.z = s.z
  end
  if Angabe("items") and s.i and s.i ~= "" then
    p.i = s.i
  end
  return p
end

local function Teilbar(s)
  return type(s) == "table" and (s.d or 0) >= MIN_TEILEN and ((s.g or 0) + (s.w or 0) > 0 or (s.i or "") ~= "")
end

-- Eigene Bestwerte (nur dieser Charakter): [art_h] und [art_e] -> { v, t, d, a, s }.
-- zumSenden: nur aus Runden, die geteilt werden duerfen (nicht privat, Darf("runden", k)), und nur die freigegebenen Angaben
-- (_h nur mit Angabe gold_h, _e nur mit Angabe ertrag). Ohne zumSenden: alle eigenen Runden (nur fuer die eigene Anzeige).
local function Bestwerte(zumSenden)
  local db = Speicher()
  local b = {}
  if not db then
    return b
  end
  local mitH, mitE = true, true
  if zumSenden then
    mitH, mitE = Angabe("gold_h"), Angabe("ertrag")
  end
  for _, s in pairs(db.eigene) do
    if Mein(s) and s.a and (not zumSenden or (not s.privat and Teilbar(s) and Darf("runden", s.k))) then
      local e = mitE and (s.g or 0) + (s.w or 0) or 0
      if mitH and s.h and (s.d or 0) >= MIN_WERTUNG then
        local x = b[s.a .. "_h"]
        if not x or s.h > x.v then
          b[s.a .. "_h"] = { v = s.h, t = s.t, d = s.d, a = s.a, s = "h" }
        end
      end
      if e > 0 then
        local x = b[s.a .. "_e"]
        if not x or e > x.v then
          b[s.a .. "_e"] = { v = e, t = s.t, d = s.d, a = s.a, s = "e" }
        end
      end
    end
  end
  return b
end

local function RekordPaket(k, x)
  local p = { k = k, a = x.a, s = x.s, v = x.v, t = x.t }
  if Angabe("dauer") then
    p.d = x.d
  end
  return p
end

-- Die geteilten Bestwerte mit dem abgleichen, was die Gilde von diesem Charakter hat (Vermerk): geaenderte senden, nicht mehr
-- teilbare (Runde zurueckgehalten, Angabe abgehakt, Modul runden aus) einzeln widerrufen. Modul rekorde aus: das macht Aufraeumen.
local function AbgleichBestwerte()
  if not GildeAktiv() or not ModulAn("rekorde") then
    return
  end
  local v = Vermerk()
  if not v then
    return
  end
  local b = Bestwerte(true)
  for k, x in pairs(b) do
    if Darf("rekorde", k) and v.rekorde[k] ~= x.v and Sende("rekorde", "p", RekordPaket(k, x)) then
      Merke("rekorde", k, x.v)
    end
  end
  for k in pairs(v.rekorde) do
    if (not b[k] or not Darf("rekorde", k)) and Sende("rekorde", "widerruf", { m = "rekorde", k = tostring(k) }) then
      v.rekorde[k] = nil
    end
  end
end

-- Modul aus, aber dieser Charakter hat in dieser Gilde noch etwas gesendet (z. B. auf einem anderen Charakter ausgeschaltet):
-- Widerruf "*" und Vermerk leeren.
local function Aufraeumen()
  if not GildeAktiv() then
    return
  end
  local v = Vermerk()
  if not v then
    return
  end
  for _, modul in ipairs({ "runden", "rekorde" }) do
    if not ModulAn(modul) and (v.etwas[modul] or next(v[modul]) ~= nil) then
      if Sende(modul, "widerruf", { m = modul, k = "*" }) then
        v.etwas[modul] = nil
        v[modul] = {}
      end
    end
  end
end

local function Kuerze(db)
  local alle = {}
  local ab = time() - 365 * 86400
  for k, s in pairs(db.eigene) do
    if type(s) ~= "table" or (tonumber(s.t) or 0) < ab then
      db.eigene[k] = nil
    else
      table.insert(alle, s)
    end
  end
  if #alle > EIGENE_MAX then
    table.sort(alle, function(a, b)
      return (a.t or 0) > (b.t or 0)
    end)
    for i = EIGENE_MAX + 1, #alle do
      db.eigene[alle[i].k] = nil
    end
  end
end

local function Festhalten(s)
  local db = Speicher()
  if not db then
    return
  end
  db.eigene[s.k] = s
  Kuerze(db)
  if not Teilbar(s) or not Darf("runden", s.k) then
    s.privat = 1                    -- beim Rundenende nicht freigegeben: wird nie von selbst geteilt (G.Teile teilt sie spaeter)
  elseif Sende("runden", "r", Paket(s)) then
    Merke("runden", s.k, time())
  end
  AbgleichBestwerte()
end

-- Eine Runde ist zu Ende: Zahlen kopieren, Itemdaten anfordern und nach 3 s bewerten (eingefrorener Wert).
local function Abschluss(r)
  local db = Speicher()
  local beginn = tonumber(r.beginn)
  if not db or not beginn then
    return
  end
  if beginn <= (tonumber(db.zuletzt) or 0) then
    return
  end
  db.zuletzt = beginn
  local ende = tonumber(r.letzte) or beginn
  local d = math.max(0, math.min(MAX_DAUER, ende - beginn))
  if d < MIN_TEILEN then
    db.lauf = nil
    return
  end
  local items = {}
  local fehlt = false
  for id, n in pairs(type(r.items) == "table" and r.items or {}) do
    id, n = tonumber(id), tonumber(n)
    if id and n and n > 0 then
      items[id] = n
      if Haendlerpreis(id) == nil then
        fehlt = true
        if C_Item and C_Item.RequestLoadItemDataByID then
          pcall(C_Item.RequestLoadItemDataByID, id)
        end
      end
    end
  end
  -- Zone = Ort der Taetigkeit (Journal.lua RH.RundeZone: die Zone mit den meisten Ereignissen), nicht der Startort. Nur der alte
  -- Stand (Runde vor 0.31 ohne Zonen je Ereignis) faellt auf die beim Start gemerkte Zone zurueck.
  local zone, zweite, anteil = nil, nil, nil
  if type(RH.RundeZone) == "function" then
    local ok, a, b, c = pcall(RH.RundeZone, r)
    if ok then
      zone, zweite, anteil = Klar(a), Klar(b), tonumber(c)
    end
  end
  if type(zone) ~= "string" and type(db.lauf) == "table" and db.lauf.b == beginn then
    zone = db.lauf.z
  end
  if r.art == "dungeon" and type(r.name) == "string" then
    zone, zweite, anteil = r.name, nil, nil
  end
  if type(zone) ~= "string" or type(zweite) ~= "string" or not anteil then
    zweite, anteil = nil, nil
  end
  db.lauf = nil
  local s = { k = tostring(beginn), wer = Ich(), t = ende, a = tostring(r.art or "?"), d = d, g = math.floor(tonumber(r.kupfer) or 0),
              z = type(zone) == "string" and zone or nil, z2 = zweite, za = anteil }        -- z2/za nur lokal (nicht im Paket)
  local function fertig()
    s.w, s.o, s.wb, s.i = Bewerte(items)
    local e = s.g + s.w
    s.h = math.floor(e * 3600 / d)
    if d >= MIN_WERTUNG then
      s.m = 1
    end
    Festhalten(s)
  end
  if fehlt and RH.Spaeter then
    RH.Spaeter(3, function()
      local ok, fehler = pcall(fertig)
      if not ok and RH.Fehler then
        RH.Fehler("Gilde Runden", fehler)
      end
    end)
  else
    fertig()
  end
end

local function Pruefe()
  local db = Speicher()
  if not db then
    return
  end
  if beobachtet and (beobachtet ~= RH.runde or not Laeuft(beobachtet)) then
    local alt = beobachtet
    beobachtet = nil
    Abschluss(alt)
  end
  local r = RH.runde
  if beobachtet or type(r) ~= "table" or not tonumber(r.beginn) or tonumber(r.beginn) <= (tonumber(db.zuletzt) or 0) then
    return
  end
  if Laeuft(r) then
    beobachtet = r
    if type(db.lauf) ~= "table" or db.lauf.b ~= r.beginn then
      db.lauf = { b = r.beginn }      -- die Zone kommt erst beim Ende aus der Runde (Startort ist oft die Stadt)
    end
  else
    Abschluss(r)                    -- nach /reload oder Login: die Runde von damals ist schon vorbei
  end
end

-- Was beim Rundenende nicht gesendet werden konnte (Gilde noch nicht bereit, Warteschlange voll), spaeter senden.
local function Rueckstand()
  local db = Speicher()
  if not db or not GildeAktiv() then
    return
  end
  local v = Vermerk()
  if not v then
    return
  end
  local ab = time() - NACHLIEFERN_TAGE
  local n = 0
  for _, s in pairs(db.eigene) do
    if n >= 3 then
      return
    end
    if Mein(s) and s.geteilt then                -- alter Stand (vor 0.29): geteilt galt ohne Gilde; in die aktuelle uebernehmen
      v.runden[s.k] = v.runden[s.k] or s.geteilt
      v.etwas.runden = true
      s.geteilt = nil
    end
    if Mein(s) and not s.privat and not v.runden[s.k] and (s.t or 0) >= ab and Teilbar(s) and Darf("runden", s.k) then
      if Sende("runden", "r", Paket(s)) then
        Merke("runden", s.k, time())
      end
      n = n + 1
    end
  end
end

local function Takt()
  local ok, fehler = pcall(Pruefe)
  if ok then
    ok, fehler = pcall(Aufraeumen)
  end
  if ok then
    ok, fehler = pcall(Rueckstand)
  end
  if ok then
    ok, fehler = pcall(AbgleichBestwerte)
  end
  if not ok and RH.Fehler then
    RH.Fehler("Gilde Runden", fehler)
  end
  if RH.Spaeter then
    RH.Spaeter(TAKT, Takt)
  end
end

-- ---------------------------------------------------------------------------
-- Empfang mit Plausibilitaet
-- ---------------------------------------------------------------------------

local function Zahl(v, min, max)
  v = tonumber(v)
  if not v or v ~= v or v < min or v > max then
    return nil
  end
  return math.floor(v)
end

local function Text(v, laenge)
  if type(v) ~= "string" or v == "" or #v > laenge or string.find(v, "|", 1, true) then
    return nil
  end
  return v
end

local function ZeitOk(t)
  local jetzt = time()
  t = tonumber(t)
  if not t or t < jetzt - 90 * 86400 or t > jetzt + 3600 then
    return nil
  end
  return math.floor(t)
end

local function Art(a)
  a = Text(a, 12)
  if a and string.match(a, "^%l+$") then
    return a
  end
  return nil
end

-- Eine empfangene Runde pruefen. Rueckgabe: bereinigter Eintrag oder nil (verwerfen).
function G.PruefeRunde(x)
  if type(x) ~= "table" then
    return nil
  end
  local k = x.k
  if type(k) == "number" then
    k = tostring(math.floor(k))
  end
  if type(k) ~= "string" or not string.match(k, "^%d+$") or #k > 12 then
    return nil
  end
  local e = { k = k, t = ZeitOk(x.t), a = Art(x.a) }
  if not e.t or not e.a then
    return nil
  end
  if x.d ~= nil then
    e.d = Zahl(x.d, MIN_TEILEN, MAX_DAUER)
    if not e.d then
      return nil
    end
  end
  if x.g ~= nil or x.w ~= nil then
    e.g = Zahl(x.g or 0, 0, 1e10)
    e.w = Zahl(x.w or 0, 0, 1e10)
    if not e.g or not e.w then
      return nil
    end
    local grenze = MAX_JE_STUNDE * math.max(e.d or MAX_DAUER, MIN_WERTUNG) / 3600
    if e.g + e.w > grenze then
      return nil
    end
    if x.wb == "s" or x.wb == "v" then
      e.wb = x.wb
    end
    e.o = Zahl(x.o, 0, 100000)
  end
  if x.h ~= nil then
    e.h = Zahl(x.h, 0, MAX_JE_STUNDE)
    if not e.h then
      return nil
    end
    if e.d and e.g then
      local soll = (e.g + e.w) * 3600 / e.d
      if math.abs(e.h - soll) > math.max(10000, soll * 0.05) then
        return nil                   -- Gold/h passt nicht zu Ertrag und Dauer
      end
    end
    if x.m == 1 or x.m == "1" or x.m == true then
      if e.d and e.d < MIN_WERTUNG then
        return nil
      end
      e.m = 1
    end
  end
  if x.z ~= nil then
    e.z = Text(x.z, 48)
  end
  if x.i ~= nil then
    local i = Text(x.i, 100)
    if i and string.match(i, "^[%d:,]+$") then
      e.i = i
    end
  end
  return e
end

function G.PruefeRekord(x)
  if type(x) ~= "table" then
    return nil
  end
  local e = { a = Art(x.a), t = ZeitOk(x.t), s = x.s }
  if not e.a or not e.t or (e.s ~= "h" and e.s ~= "e") or x.k ~= e.a .. "_" .. e.s then
    return nil
  end
  e.k = x.k
  if x.d ~= nil then
    e.d = Zahl(x.d, MIN_TEILEN, MAX_DAUER)
    if not e.d then
      return nil
    end
  end
  if e.s == "h" then
    e.v = Zahl(x.v, 0, MAX_JE_STUNDE)
    if e.d and e.d < MIN_WERTUNG then
      return nil
    end
  else
    e.v = Zahl(x.v, 0, MAX_JE_STUNDE * math.max(e.d or MAX_DAUER, MIN_WERTUNG) / 3600)
  end
  if not e.v then
    return nil
  end
  return e
end

local function Liste(daten)
  if type(daten) ~= "table" then
    return {}
  end
  if type(daten[1]) == "table" then
    return daten
  end
  return { daten }
end

local function EmpfangeRunde(absender, typ, daten)
  if typ ~= "r" or VonMir(absender) or not RH.Gilde or type(RH.Gilde.Lege) ~= "function" then
    return
  end
  for _, x in ipairs(Liste(daten)) do
    local e = G.PruefeRunde(x)
    if e then
      pcall(RH.Gilde.Lege, "runden", absender, e.k, e)
    end
  end
end

local function EmpfangeRekord(absender, typ, daten)
  if typ ~= "p" or VonMir(absender) or not RH.Gilde or type(RH.Gilde.Lege) ~= "function" then
    return
  end
  for _, x in ipairs(Liste(daten)) do
    local e = G.PruefeRekord(x)
    if e then
      pcall(RH.Gilde.Lege, "rekorde", absender, e.k, e)
    end
  end
end

-- Nachliefern an genau einen (an): seit = neuester Zeitpunkt, den ER von MIR in diesem Modul hat (der Kern rechnet das je Paar).
-- Das eigene "schon gesendet"-Gedaechtnis zaehlt hier nicht (es galt der Gilde, nicht ihm). Runden: nur t > seit, letzte 14 Tage,
-- hoechstens 10 (die neuesten).
local function NachliefernRunden(an, seit)
  local db = Speicher()
  if not db or type(an) ~= "string" then
    return
  end
  local ab = math.max(tonumber(seit) or 0, time() - NACHLIEFERN_TAGE)
  local liste = {}
  for _, s in pairs(db.eigene) do
    if Mein(s) and not s.privat and (s.t or 0) > ab and Teilbar(s) and Darf("runden", s.k) then
      table.insert(liste, s)
    end
  end
  table.sort(liste, function(a, b)
    return a.t > b.t
  end)
  for i = 1, math.min(NACHLIEFERN_MAX, #liste) do
    if Sende("runden", "r", Paket(liste[i]), an) then
      Merke("runden")               -- nur "etwas gesendet" (fuer den Widerruf); geteilt mit der Gilde ist es damit nicht
    end
  end
end

local function NachliefernRekorde(an, seit)
  if type(an) ~= "string" then
    return
  end
  seit = tonumber(seit) or 0
  for k, x in pairs(Bestwerte(true)) do
    if (x.t or 0) > seit and Darf("rekorde", k) and Sende("rekorde", "p", RekordPaket(k, x), an) then
      Merke("rekorde")
    end
  end
end

-- ---------------------------------------------------------------------------
-- Anzeige-API
-- ---------------------------------------------------------------------------

local function ItemListe(i)
  if type(i) ~= "string" then
    return nil
  end
  local aus = {}
  for id, n in string.gmatch(i, "(%d+):(%d+)") do
    table.insert(aus, { item = tonumber(id), menge = tonumber(n) })
  end
  if #aus == 0 then
    return nil
  end
  return aus
end

local function Zeile(wer, e, eigen)
  return { wer = wer, kurz = Kurz(wer), t = tonumber(e.t) or 0, art = e.a, zone = e.z, dauer = e.d, gold = Ertrag(e), muenzen = e.g,
           wert = e.w, basis = e.wb, ohnePreis = e.o, jeStunde = e.h, wertung = e.m == 1, items = ItemListe(e.i), eigen = eigen or nil,
           k = e.k }
end

-- Alle geteilten Runden (empfangene und eigene, die gerade freigegeben sind), neueste zuerst. Eigene nur mit freigegebenen Angaben.
local function Alle()
  local aus = {}
  if not GildeAktiv() then
    return aus
  end
  for absender, je in pairs(Ablage("runden")) do
    if type(je) == "table" and not VonMir(absender) then
      for _, e in pairs(je) do
        if type(e) == "table" and e.a and e.t then
          table.insert(aus, Zeile(absender, e))
        end
      end
    end
  end
  local db = Speicher()
  local ich = Ich()
  if db then
    for _, s in pairs(db.eigene) do
      if Mein(s) and not s.privat and Teilbar(s) and Darf("runden", s.k) then
        local p = Paket(s)
        table.insert(aus, Zeile(ich, p, true))
      end
    end
  end
  table.sort(aus, function(a, b)
    return a.t > b.t
  end)
  return aus
end

function G.Runden()
  return Alle()
end

-- Kurzer Text je eigener Runde (Freigabe-Liste): Art, Gebiet, Datum.
local function FallText(s)
  local teile = { ArtName(s.a) }
  if s.z then
    local ort = s.z
    if type(s.z2) == "string" and tonumber(s.za) then
      ort = ort .. " (" .. TF("auch_zone", s.z2, tonumber(s.za)) .. ")"
    end
    table.insert(teile, ort)
  end
  if date then
    local ok, tag = pcall(date, "%d.%m. %H:%M", tonumber(s.t) or 0)
    if ok and type(tag) == "string" then
      table.insert(teile, tag)
    end
  end
  return table.concat(teile, ", ")
end

-- Eigene Runden dieses Charakters (alle, auch private), neueste zuerst; fuer die Fall-fuer-Fall-Liste der Freigabe.
-- Je Zeile zusaetzlich: k und id (Schluessel fuer Darf/Zurueckhalten/Teile), text (Art, Gebiet, Datum), teilbar (lang genug und mit
-- Ertrag), geteilt (Zeit, zu der sie in DIESER Gilde geteilt wurde, sonst nil), privat (beim Ende nicht freigegeben, nie von selbst
-- geteilt), zurueck (Modul an, aber diese Runde zurueckgehalten).
function G.Eigene()
  local db = Speicher()
  local aus = {}
  if not db then
    return aus
  end
  local v = Vermerk()
  local an = ModulAn("runden")
  for _, s in pairs(db.eigene) do
    if Mein(s) then
      local z = Zeile(s.wer, s, true)
      z.k = s.k
      z.id = s.k
      z.text = FallText(s)
      z.teilbar = Teilbar(s)
      z.geteilt = v and v.runden[s.k] or nil
      z.privat = s.privat == 1
      z.zurueck = an and not Darf("runden", s.k) or false
      table.insert(aus, z)
    end
  end
  table.sort(aus, function(a, b)
    return a.t > b.t
  end)
  return aus
end

-- Eine eigene Runde nachtraeglich teilen (Knopf/Haken "teilen"); nur wenn das Modul an ist und sie nicht zurueckgehalten wird.
function G.Teile(k)
  local db = Speicher()
  local s = db and db.eigene[tostring(k)]
  if not Mein(s) or not Teilbar(s) or not Darf("runden", s.k) then
    return false
  end
  s.privat = nil
  local ok = Sende("runden", "r", Paket(s))
  if ok then
    Merke("runden", s.k, time())
  end
  AbgleichBestwerte()
  return ok
end

-- Eine eigene Runde zurueckhalten (ja = true) oder wieder freigeben (ja = false). Den Widerruf sendet GildeFreigabe.lua; das
-- erneute Senden nach dem Freigeben macht der Rueckruf unten (FreigabeGeaendert).
function G.Zurueckhalten(k, ja)
  local db = Speicher()
  local s = db and db.eigene[tostring(k)]
  local F = RH.GildeFreigabe
  if not Mein(s) or not F or type(F.Zurueckhalten) ~= "function" then
    return false
  end
  local ok, erg = pcall(F.Zurueckhalten, "runden", s.k, ja and true or false, FallText(s))
  return ok and erg ~= false
end

-- Die zuletzt geteilten eigenen Runden (14 Tage, hoechstens 10) neu an die Gilde: nach Wiedereinschalten des Moduls oder einer
-- geaenderten Teilangabe (der Empfaenger ueberschreibt den Eintrag; so fallen abgehakte Angaben dort weg).
local function SendeNeu()
  local db = Speicher()
  if not db then
    return
  end
  local ab = time() - NACHLIEFERN_TAGE
  local liste = {}
  for _, s in pairs(db.eigene) do
    if Mein(s) and not s.privat and (s.t or 0) > ab and Teilbar(s) and Darf("runden", s.k) then
      table.insert(liste, s)
    end
  end
  table.sort(liste, function(a, b)
    return a.t > b.t
  end)
  for i = 1, math.min(NACHLIEFERN_MAX, #liste) do
    if Sende("runden", "r", Paket(liste[i])) then
      Merke("runden", liste[i].k, time())
    end
  end
end

-- Rueckruf aus GildeFreigabe.lua: Modul an/aus, Teilangabe geaendert, Fall zurueckgehalten/freigegeben. Den Widerruf beim
-- Ausschalten/Zurueckhalten sendet GildeFreigabe.lua selbst; hier wird nur der Vermerk nachgefuehrt und neu gesendet.
local function FreigabeGeaendert(art, modul, wer, an)
  local v = Vermerk()
  if modul == "runden" then
    if art == "modul" and an then
      SendeNeu()
    elseif art == "modul" then
      if v then
        v.runden = {}
        v.etwas.runden = nil
      end
    elseif art == "angabe" then
      SendeNeu()
    elseif art == "fall" and wer ~= nil then
      if an then
        G.Teile(wer)
      elseif v then
        v.runden[tostring(wer)] = nil
      end
    end
    AbgleichBestwerte()             -- Bestwerte haengen an den geteilten Runden und Angaben
  elseif modul == "rekorde" then
    if art == "modul" and not an then
      if v then
        v.rekorde = {}
        v.etwas.rekorde = nil
      end
    else
      if art == "fall" and wer ~= nil and v then
        v.rekorde[tostring(wer)] = nil
      end
      AbgleichBestwerte()
    end
  end
end

-- Anzeigename je Zeile (wer bleibt der volle Absender, fuer Vergleiche).
local function MitKurz(aus)
  for _, x in ipairs(aus) do
    if x.kurz == nil then
      x.kurz = Kurz(x.wer)
    end
  end
  return aus
end

function G.Rekorde()
  local aus = {}
  if not GildeAktiv() then
    return aus
  end
  local runden = Alle()
  local ab = time() - WOCHE
  -- Goldkoenig der Woche und effizientester Farmer
  local summe, zahl, hd, dd, letzt = {}, {}, {}, {}, {}
  for _, r in ipairs(runden) do
    if r.t >= ab then
      if r.gold then
        summe[r.wer] = (summe[r.wer] or 0) + r.gold
        zahl[r.wer] = (zahl[r.wer] or 0) + 1
        letzt[r.wer] = math.max(letzt[r.wer] or 0, r.t)
      end
      if r.jeStunde and r.wertung then
        local gewicht = r.dauer or MIN_WERTUNG
        hd[r.wer] = (hd[r.wer] or 0) + r.jeStunde * gewicht
        dd[r.wer] = (dd[r.wer] or 0) + gewicht
      end
    end
  end
  local koenig = nil
  for wer, s in pairs(summe) do
    if s > 0 and (not koenig or s > summe[koenig]) then
      koenig = wer
    end
  end
  if koenig then
    table.insert(aus, { titel = T("r_goldkoenig"), wer = koenig, wert = TF("w_summe", Geld(summe[koenig]), zahl[koenig]),
                        t = letzt[koenig], schluessel = "goldkoenig" })
  end
  local bester, besterWert = nil, nil
  for wer, s in pairs(hd) do
    local w = s / dd[wer]
    if not besterWert or w > besterWert then
      bester, besterWert = wer, w
    end
  end
  if bester then
    table.insert(aus, { titel = T("r_effizient"), wer = bester, wert = JeStunde(besterWert), t = time(), schluessel = "effizient" })
  end
  -- Beste Runde je Art (Gold/h, ab 30 Min.): aus Runden und gemeldeten Bestwerten
  local jeArt = {}
  local groesste = nil
  for _, r in ipairs(runden) do
    if r.jeStunde and r.wertung and (not jeArt[r.art] or r.jeStunde > jeArt[r.art].v) then
      jeArt[r.art] = { v = r.jeStunde, wer = r.wer, t = r.t, zone = r.zone, dauer = r.dauer }
    end
    if r.gold and (not groesste or r.gold > groesste.v) then
      groesste = { v = r.gold, wer = r.wer, t = r.t, art = r.art }
    end
  end
  for absender, je in pairs(Ablage("rekorde")) do
    if type(je) == "table" and not VonMir(absender) then
      for _, e in pairs(je) do
        if type(e) == "table" and e.a and tonumber(e.v) then
          if e.s == "h" and (not jeArt[e.a] or e.v > jeArt[e.a].v) then
            jeArt[e.a] = { v = e.v, wer = absender, t = e.t, dauer = e.d }
          elseif e.s == "e" and (not groesste or e.v > groesste.v) then
            groesste = { v = e.v, wer = absender, t = e.t, art = e.a }
          end
        end
      end
    end
  end
  local arten = {}
  for art in pairs(jeArt) do
    table.insert(arten, art)
  end
  table.sort(arten)
  for _, art in ipairs(arten) do
    local x = jeArt[art]
    local wert = JeStunde(x.v)
    if x.zone or x.dauer then
      wert = TF("w_runde", wert, x.zone or Dauer(x.dauer))
    end
    table.insert(aus, { titel = TF("r_beste_art", ArtName(art)), wer = x.wer, wert = wert, t = x.t, schluessel = "beste_" .. art })
  end
  if groesste then
    table.insert(aus, { titel = T("r_groesste"), wer = groesste.wer, wert = TF("w_runde", Geld(groesste.v), ArtName(groesste.art)),
                        t = groesste.t, schluessel = "groesste" })
  end
  -- Eigene persoenliche Rekorde daneben (alle eigenen Runden dieses Charakters, auch nicht geteilte; nur hier sichtbar)
  local eigene = Bestwerte(false)
  local eArten = {}
  local eGroesste = nil
  for k, x in pairs(eigene) do
    if x.s == "h" then
      table.insert(eArten, k)
    elseif not eGroesste or x.v > eGroesste.v then
      eGroesste = x
    end
  end
  table.sort(eArten)
  for _, k in ipairs(eArten) do
    local x = eigene[k]
    table.insert(aus, { titel = TF("r_eigen_art", ArtName(x.a)), wer = Ich(), wert = JeStunde(x.v), t = x.t, eigen = true,
                        schluessel = "eigen_" .. x.a })
  end
  if eGroesste then
    table.insert(aus, { titel = T("r_eigen_groesste"), wer = Ich(), wert = TF("w_runde", Geld(eGroesste.v), ArtName(eGroesste.a)),
                        t = eGroesste.t, eigen = true, schluessel = "eigen_groesste" })
  end
  return MitKurz(aus)
end

local function RundenText(r)
  local teile = {}
  if r.zone then
    table.insert(teile, r.zone)
  end
  if r.dauer then
    table.insert(teile, Dauer(r.dauer))
  end
  if r.gold then
    table.insert(teile, Geld(r.gold))
  end
  if r.jeStunde then
    table.insert(teile, JeStunde(r.jeStunde))
  end
  local text = TF("n_runde", ArtName(r.art))
  if #teile > 0 then
    text = text .. ": " .. table.concat(teile, ", ")
  end
  return text
end

-- Mitglieder mit Addon, die neu dazukamen (erstes Sehen; beim allerersten Blick wird nur der Stand gemerkt).
local function NeueMitglieder(aus)
  local db = Speicher()
  local gilde = GildeName()
  if not db or not gilde or not RH.Gilde or type(RH.Gilde.Mitglieder) ~= "function" then
    return
  end
  local ok, liste = pcall(RH.Gilde.Mitglieder)
  if not ok or type(liste) ~= "table" then
    return
  end
  local erstmals = type(db.bekannt[gilde]) ~= "table"
  if erstmals then
    db.bekannt[gilde] = {}
  end
  local b = db.bekannt[gilde]
  for _, m in ipairs(liste) do
    if type(m) == "table" and type(m.name) == "string" and not VonMir(m.name) then
      if not b[m.name] then
        if erstmals then
          b[m.name] = 0
        else
          b[m.name] = tonumber(m.zuletzt) or time()
        end
      end
      if b[m.name] > 0 then
        table.insert(aus, { t = b[m.name], wer = m.name, text = T("n_mitglied") })
      end
    end
  end
end

-- Neue Rezepte anderer (Modul "rezepte" aus GildeTeilen.lua, nur gelesen): je Absender und Tag zusammengefasst.
local function NeueRezepte(aus)
  local je = {}
  for absender, eintraege in pairs(Ablage("rezepte")) do
    if type(eintraege) == "table" and not VonMir(absender) then
      for schluessel, e in pairs(eintraege) do
        local t = type(e) == "table" and tonumber(e.t)
        if t then
          local tag = absender .. "|" .. math.floor(t / 86400)
          local x = je[tag]
          if not x then
            x = { wer = absender, t = t, n = 0 }
            je[tag] = x
          end
          x.n = x.n + 1
          x.t = math.max(x.t, t)
          x.item = tonumber(e.item) or tonumber(e.i) or tonumber(e.p) or tonumber(schluessel)
        end
      end
    end
  end
  for _, x in pairs(je) do
    local text
    if x.n == 1 and x.item then
      text = TF("n_rezept", ItemName(x.item))
    else
      text = TF("n_rezepte", x.n)
    end
    table.insert(aus, { t = x.t, wer = x.wer, text = text })
  end
end

function G.Neues(max)
  max = tonumber(max) or 20
  local aus = {}
  if not GildeAktiv() then
    return aus
  end
  local runden = Alle()
  for _, r in ipairs(runden) do
    table.insert(aus, { t = r.t, wer = r.wer, text = RundenText(r) })
  end
  -- Gildenrekorde: in zeitlicher Folge, jedes Mal, wenn eine Runde den bisherigen Bestwert ihrer Art schlaegt
  local folge = {}
  for i = #runden, 1, -1 do
    table.insert(folge, runden[i])
  end
  local best = {}
  for _, r in ipairs(folge) do
    if r.jeStunde and r.wertung then
      local b = best[r.art]
      if b and r.jeStunde > b then
        table.insert(aus, { t = r.t, wer = r.wer, text = TF("n_rekord", ArtName(r.art), JeStunde(r.jeStunde)) })
      end
      if not b or r.jeStunde > b then
        best[r.art] = r.jeStunde
      end
    end
  end
  for absender, je in pairs(Ablage("rekorde")) do
    if type(je) == "table" and not VonMir(absender) then
      for _, e in pairs(je) do
        if type(e) == "table" and e.a and tonumber(e.v) and tonumber(e.t) then
          local wert = Geld(e.v)
          if e.s == "h" then
            wert = JeStunde(e.v)
          end
          table.insert(aus, { t = tonumber(e.t), wer = absender, text = TF("n_bestwert", ArtName(e.a), wert) })
        end
      end
    end
  end
  pcall(NeueRezepte, aus)
  pcall(NeueMitglieder, aus)
  table.sort(aus, function(a, b)
    return a.t > b.t
  end)
  while #aus > max do
    table.remove(aus)
  end
  return MitKurz(aus)
end

-- ---------------------------------------------------------------------------
-- Anmeldung
-- ---------------------------------------------------------------------------

local angemeldet, gehakt, taktLaeuft, freigabeGehoert = false, false, false, false

local function Melde()
  if not angemeldet and RH.Gilde and type(RH.Gilde.Registriere) == "function" then
    angemeldet = true
    RH.Gilde.Registriere("runden", {
      empfange = EmpfangeRunde,
      nachliefern = NachliefernRunden,
    })
    RH.Gilde.Registriere("rekorde", {
      empfange = EmpfangeRekord,
      nachliefern = NachliefernRekorde,
    })
  end
  if not freigabeGehoert and RH.GildeFreigabe and type(RH.GildeFreigabe.BeiAenderung) == "function" then
    freigabeGehoert = true
    RH.GildeFreigabe.BeiAenderung(FreigabeGeaendert)
  end
  -- Nur nachhaken (hooksecurefunc): Journal.lua ruft RH.AktualisiereLeiste nach jeder aufgezeichneten Zeile.
  if not gehakt and type(RH.AktualisiereLeiste) == "function" and hooksecurefunc then
    gehakt = true
    hooksecurefunc(RH, "AktualisiereLeiste", function()
      local ok, fehler = pcall(Pruefe)
      if not ok and RH.Fehler then
        RH.Fehler("Gilde Runden", fehler)
      end
    end)
  end
end

Melde()

if RH.Bei then
  RH.Bei("PLAYER_LOGIN", function()
    Melde()
    if not taktLaeuft then
      taktLaeuft = true
      Takt()
    end
  end)
  -- Austritt: was ich ueber Mitglieder weiss, ist Gildendatum und geht mit. Erst loeschen, wenn der Kern 10 s spaeter noch keine
  -- Gilde sieht (beim Login/Laden meldet IsInGuild kurz falsch); geheime Werte zaehlen nicht.
  RH.Bei("PLAYER_GUILD_UPDATE", function()
    if not IsInGuild then
      return
    end
    local ok, drin = pcall(IsInGuild)
    if not ok or Geheim(drin) or drin then
      return
    end
    local function Pruefen()
      local db = Speicher()
      if db and not GildeAktiv() then
        local ok2, nochDrin = pcall(IsInGuild)
        if ok2 and not Geheim(nochDrin) and not nochDrin then
          db.bekannt = {}
        end
      end
    end
    if RH.Spaeter then
      RH.Spaeter(10, Pruefen)
    end
  end)
end
