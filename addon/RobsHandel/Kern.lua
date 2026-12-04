-- RobsHandel, Kern: Datenablage, Ereignisse, Zeitgeber, Fehlerfang.
-- Das Addon schreibt nur in seine eigenen SavedVariables (RobsHandelDB). Es kauft nichts. Einstellen und Abbrechen
-- geschehen nur durch Robs Klick im Fenster, je Klick hoechstens ein Aufruf (Fenster.lua). Suchanfragen laufen erst
-- nach einem Klick von Rob.

local NAME, RH = ...
RH = RH or {}
_G.RobsHandel = RH

RH.version = "0.38.0"
RH.geladenUm = time()
RH.ereignisse = {}
RH.unbekannteEreignisse = {}
RH.zeitgeber = {}

local rahmen = CreateFrame("Frame")
RH.rahmen = rahmen

-- ---------------------------------------------------------------------------
-- Fehlerfang: Ein Fehler hier darf das Spiel nicht stoeren. Er landet in den SavedVariables und einmal im Chat.
-- ---------------------------------------------------------------------------

function RH.Fehler(was, text)
  local db = RobsHandelDB
  if type(db) == "table" then
    db.fehler = db.fehler or {}
    if #db.fehler < 60 then
      table.insert(db.fehler, { zeit = time(), was = tostring(was), text = tostring(text) })
    end
  end
  if not RH.fehlerGemeldet then
    RH.fehlerGemeldet = true
    print("|cffff6060GROB:|r Fehler in " .. tostring(was) .. ": " .. tostring(text))
  end
end

function RH.Sicher(was, f, ...)
  local ok, a, b, c, d = pcall(f, ...)
  if not ok then
    RH.Fehler(was, a)
    return nil
  end
  return a, b, c, d
end

-- ---------------------------------------------------------------------------
-- Ereignisse
-- ---------------------------------------------------------------------------

function RH.Bei(ereignis, f)
  if not RH.ereignisse[ereignis] then
    RH.ereignisse[ereignis] = {}
    local ok = pcall(rahmen.RegisterEvent, rahmen, ereignis)
    if not ok then
      RH.unbekannteEreignisse[ereignis] = true
    end
  end
  table.insert(RH.ereignisse[ereignis], f)
end

rahmen:SetScript("OnEvent", function(_, ereignis, ...)
  local liste = RH.ereignisse[ereignis]
  if not liste then
    return
  end
  for i = 1, #liste do
    local ok, err = pcall(liste[i], ...)
    if not ok then
      RH.Fehler(ereignis, err)
    end
  end
end)

-- ---------------------------------------------------------------------------
-- Zeitgeber ohne C_Timer
-- ---------------------------------------------------------------------------

function RH.Spaeter(sekunden, f)
  table.insert(RH.zeitgeber, { um = GetTime() + sekunden, f = f })
end

rahmen:SetScript("OnUpdate", function()
  if #RH.zeitgeber == 0 then
    return
  end
  local jetzt = GetTime()
  for i = #RH.zeitgeber, 1, -1 do
    local z = RH.zeitgeber[i]
    if z and jetzt >= z.um then
      table.remove(RH.zeitgeber, i)
      local ok, err = pcall(z.f)
      if not ok then
        RH.Fehler("Zeitgeber", err)
      end
    end
  end
end)

-- ---------------------------------------------------------------------------
-- Datenablage
-- ---------------------------------------------------------------------------

-- Der volle Name des Charakters. Dieser Client liefert Vor- und Nachnamen getrennt ("Tom", "Eiche").
function RH.Name()
  local name, nachname = UnitName("player")
  if type(nachname) == "string" and nachname ~= "" and RegionalUniqueNamesEnabled and RegionalUniqueNamesEnabled() then
    local trenner = " "
    if Constants and Constants.CharacterNameSeparatorConsts and Constants.CharacterNameSeparatorConsts.CHARACTERNAME_SURNAME_SEPARATOR then
      trenner = Constants.CharacterNameSeparatorConsts.CHARACTERNAME_SURNAME_SEPARATOR
    end
    return name .. trenner .. nachname
  end
  return name
end

-- Buchungen (Buch.lua, 0.25.0) bleiben wie Listenaenderungen und Kaufbelege bis zur Quittung des Tools.
RH.BLEIBT = { haendler_verkauf = true, haendler_kauf = true, reparatur = true, post_verkauf = true, post_kauf = true,
  post_abgelaufen = true, post_abgebrochen = true, post_geld = true, post_versand = true, ah_abbruch = true, rechnung = true }

function RH.Eintrag(art, t)
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  t = t or {}
  db.nr = (db.nr or 0) + 1
  t.nr = db.nr
  t.art = art
  t.zeit = time()
  t.char = RH.Name()
  table.insert(db.eintraege, t)
  -- Ueber 3000 Eintraege faellt der aelteste weg. Listenaenderungen und Kaufbelege bleiben bis zur Quittung des Tools.
  while #db.eintraege > 3000 do
    local raus = 1
    for i = 1, #db.eintraege do
      local alt = db.eintraege[i]
      if not (type(alt) == "table" and (alt.art == "liste" or alt.art == "kauf_ok" or RH.BLEIBT[alt.art])) then
        raus = i
        break
      end
    end
    table.remove(db.eintraege, raus)
  end
  return t
end

-- GELD ANFANG (die Lua-Tests lesen diesen Block aus der Datei: tests\geld_lua.py; nur Lua ohne Client-Funktionen)
-- Die eine Geldregel fuer Seite und Spiel (D-G3, doku\Gestaltung-Regeln.md Abschnitt 5):
--   regel  ab 1 g Gold und Silber, ohne Kupfer, auf Silber gerundet: "893g 48s", "12g 00s", "1.234g 05s";
--          darunter "17s 61c", "17s" (Kupfer 0) und "46c". Nach einer groesseren Muenze ist die kleinere zweistellig.
--   genau  wie regel, aber immer bis aufs Kupfer ("893g 48s 12c"; Kupfer 0 faellt weg): Preise, nach denen Rob am AH handelt
--          (Limits, Einstellpreise, Gebuehren, Stufen, Kosten eines Kaufs).
--   kurz   wie regel, ab 100 g nur ganzes Gold ("893g"): nur Achsen, Graphlegende und die kleine Zeile einer Kennzahl.
-- bilder: Muenzbilder des Clients statt der Buchstaben (GROB-Fenster, Tooltips). Ohne Bilder (Chat, eingegebene Werte, Texte fuer
-- die Gilde) stehen g/s/c ohne Leerzeichen. Vorzeichen ist "-" (ASCII). Kein Betrag (nil, keine Zahl): "-".
-- Bild wie im Client (GOLD_AMOUNT_TEXTURE): Hoehe 0 = Schrifthoehe, also passend in jeder Schrift, 2 px Abstand zur Zahl.
local MUENZ_BILD = {
  g = "|TInterface\\MoneyFrame\\UI-GoldIcon:0:0:2:0|t",
  s = "|TInterface\\MoneyFrame\\UI-SilverIcon:0:0:2:0|t",
  c = "|TInterface\\MoneyFrame\\UI-CopperIcon:0:0:2:0|t",
}
local MUENZ_TEXT = { g = "g", s = "s", c = "c" }
RH.MUENZ_BILD = MUENZ_BILD

-- 1234567 -> "1.234.567"
local function Tausender(n)
  local s = string.format("%d", n)
  local aus = ""
  while string.len(s) > 3 do
    aus = "." .. string.sub(s, -3) .. aus
    s = string.sub(s, 1, -4)
  end
  return s .. aus
end

function RH.Geld(kupfer, art, bilder)
  kupfer = tonumber(kupfer)
  if not kupfer or kupfer ~= kupfer or kupfer == math.huge or kupfer == -math.huge then
    return "-"
  end
  local m = MUENZ_TEXT
  if bilder then
    m = MUENZ_BILD
  end
  local k = math.floor(math.abs(kupfer) + 0.5)
  local vz = ""
  if kupfer < 0 and k > 0 then
    vz = "-"
  end
  if art ~= "genau" and k >= 10000 then
    local silber = math.floor(k / 100 + 0.5)                     -- auf Silber gerundet: 1g 99s 99c -> 2g 00s
    if art == "kurz" and silber >= 10000 then
      return vz .. Tausender(math.floor(k / 10000 + 0.5)) .. m.g   -- ab 100 g ganzes Gold
    end
    local g = math.floor(silber / 100)
    return string.format("%s%s%s %02d%s", vz, Tausender(g), m.g, silber - g * 100, m.s)
  end
  local g = math.floor(k / 10000)
  local s = math.floor((k - g * 10000) / 100)
  local c = k - g * 10000 - s * 100
  if g > 0 then
    local text = string.format("%s%s%s %02d%s", vz, Tausender(g), m.g, s, m.s)
    if c > 0 then
      text = text .. string.format(" %02d%s", c, m.c)
    end
    return text
  elseif s > 0 then
    if c > 0 then
      return string.format("%s%d%s %02d%s", vz, s, m.s, c, m.c)
    end
    return string.format("%s%d%s", vz, s, m.s)
  end
  return string.format("%s%d%s", vz, c, m.c)
end

-- Fuer Chat und Texte ohne Bilder: die Regel ("893g 48s") und die genaue Form ("893g 48s 12c").
function RH.Gold(kupfer)
  return RH.Geld(kupfer, "regel", false)
end

function RH.GoldGenau(kupfer)
  return RH.Geld(kupfer, "genau", false)
end
-- GELD ENDE

function RH.Uhr(t)
  if not t or t == 0 then
    return "-"
  end
  return date("%H:%M", t)
end

-- ---------------------------------------------------------------------------
-- Datenvertrag (VT2): Passt das Paket des Tools (RobsHandelDaten aus dem Ordner RobsHandelDaten) zu diesem Addon?
-- RH.datenLage: "ok" | "zu_alt" (aelter als DATEN_ALT_AB) | "zu_neu" (Addon zu alt fuer das Paket) | "fehlt" (kein Paket).
-- RH.datenLageText: ein kurzer Satz dazu. Die Anzeige liest beides nur aus.
-- ---------------------------------------------------------------------------

RH.SCHEMA_BIS = 2                   -- diese Fassung versteht Pakete mit schema 1 und 2
RH.DATEN_ALT_AB = 120 * 60          -- wie Leiste.lua ALT_AB und Fenster.lua LISTE_HOECHSTENS
RH.DATEN_LAGE_TEXT = {
  ok = "Die Daten des Programms sind aktuell.",
  zu_alt = "Die Daten des Programms sind älter als zwei Stunden. Läuft der Sammler? Neue Daten kommen mit /reload.",
  zu_neu = "Die Daten des Programms sind für eine neuere Fassung von GROB. Bitte das Addon aktualisieren; bis dahin fehlt einiges.",
  fehlt = "Keine Daten vom Programm. Läuft der Sammler, und sind die GROB-Daten (Ordner RobsHandelDaten) in der Addon-Liste eingeschaltet?",
}
RH.datenLage = "fehlt"
RH.datenLageText = RH.DATEN_LAGE_TEXT.fehlt
RH.datenSchemaZuNeu = false

-- Versionstexte "a.b.c" Teil fuer Teil als Zahlen vergleichen ("0.10.0" ist neuer als "0.9.9"): -1, 0 oder 1.
-- Fehlende oder unlesbare Teile zaehlen als 0.
local function VersionTeile(v)
  local teile = {}
  for teil in string.gmatch(tostring(v or ""), "[^%.]+") do
    table.insert(teile, tonumber(string.match(teil, "^%d+")) or 0)
  end
  return teile
end

function RH.VergleicheVersion(a, b)
  local ta, tb = VersionTeile(a), VersionTeile(b)
  for i = 1, math.max(#ta, #tb) do
    local x, y = ta[i] or 0, tb[i] or 0
    if x < y then
      return -1
    elseif x > y then
      return 1
    end
  end
  return 0
end

function RH.PruefeDatenLage()
  local d = RH.daten or {}
  local erzeugt = tonumber(d.erzeugt) or 0
  local lage = "ok"
  if RH.datenSchemaZuNeu then
    lage = "zu_neu"
  elseif erzeugt <= 0 then
    lage = "fehlt"
  elseif type(d.addon_ab) == "string" and RH.VergleicheVersion(d.addon_ab, RH.version) > 0 then
    lage = "zu_neu"
  elseif time() - erzeugt > RH.DATEN_ALT_AB then
    lage = "zu_alt"
  end
  RH.datenLage = lage
  RH.datenLageText = RH.DATEN_LAGE_TEXT[lage]
  return lage
end

local function RichteEin()
  if type(RobsHandelDB) ~= "table" then
    RobsHandelDB = {}
  end
  local db = RobsHandelDB
  db.schema = 1
  -- Generation (Gesamtreview B6b): einmal beim Anlegen der Datenablage gesetzt, danach nie geaendert. Die Nummern nr gelten nur
  -- innerhalb einer Generation; das Tool schickt sie mit der Quittung zurueck. Eine Ablage von vor 0.23.1 bekommt jetzt eine und
  -- nimmt bis zum ersten Export mit Generation noch einen Export ohne an (generationAlt).
  if type(db.generation) ~= "string" or db.generation == "" then
    if (tonumber(db.nr) or 0) > 0 then
      db.generationAlt = true
    end
    db.generation = string.format("%x%04x", time(), math.random(0, 65535))
  end
  db.nr = db.nr or 0
  db.eintraege = db.eintraege or {}
  db.zustand = db.zustand or {}
  db.gesehen = db.gesehen or {}
  db.fenster = db.fenster or {}
  db.eigenePosts = db.eigenePosts or {}
  db.post = db.post or {}
  if type(db.einstellungen) ~= "table" then
    db.einstellungen = {}
  end
  RH.nrBeimLaden = db.nr
  if db.version ~= RH.version then
    db.fehler = {}          -- Fehler einer frueheren Fassung nicht weiter melden
  end
  db.version = RH.version
  RH.geladenVorher = tonumber(db.geladen)   -- das vorige Laden (/reload, Login): was davor geschah, konnte der Companion schon lesen
  db.geladen = time()

  -- Ein Paket mit neuerem Schema wird nicht gelesen (seine Felder koennten anders gemeint sein): leeres Paket, Lage "zu_neu".
  local daten = RobsHandelDaten
  RH.datenSchemaZuNeu = false
  if type(daten) == "table" and (tonumber(daten.schema) or 1) > RH.SCHEMA_BIS then
    RH.datenSchemaZuNeu = true
    daten = nil
  end
  if type(daten) ~= "table" or type(daten.empfehlungen) ~= "table" then
    daten = { schema = 1, erzeugt = 0, quittung = 0, empfehlungen = {}, tooltip = {} }
  end
  daten.tooltip = daten.tooltip or {}
  RH.daten = daten
  if RH.PruefeDatenLage() == "ok" then
    -- Einmal nachsehen, wenn das Paket die Grenze erreicht (kein wiederkehrender Zeitgeber).
    RH.Spaeter(math.max(1, RH.DATEN_ALT_AB - (time() - (tonumber(daten.erzeugt) or 0)) + 1), RH.PruefeDatenLage)
  end

  -- Passt der Export zu dieser Datenablage? Nur dann gelten Quittung und Listen daraus (B6b). Ein Export einer anderen
  -- Generation (Ablage geloescht oder ersetzt) oder ohne Generation (altes Tool) wird ignoriert; Empfehlungen zeigt er weiter.
  local gen = type(daten.generation) == "string" and daten.generation or ""
  if gen == db.generation then
    RH.exportPasst = true
    db.generationAlt = nil
  elseif gen == "" and db.generationAlt then
    RH.exportPasst = true
  else
    RH.exportPasst = (tonumber(daten.erzeugt) or 0) == 0
    if not RH.exportPasst then
      print("GROB: Die Liste des Programms gehoert zu einer anderen Datenablage. Listen und Quittung werden ignoriert, bis das Programm neu exportiert.")
    end
  end
  RH.quittungGilt = RH.exportPasst and (tonumber(daten.erzeugt) or 0) > 0

  -- Was das Tool quittiert hat, wird geloescht. So waechst die Datei nicht.
  local quittung = RH.quittungGilt and (tonumber(daten.quittung) or 0) or 0
  if quittung > 0 and quittung <= db.nr then
    local bleibt = {}
    for i = 1, #db.eintraege do
      local e = db.eintraege[i]
      if type(e) == "table" and (e.nr or 0) > quittung then
        table.insert(bleibt, e)
      end
    end
    db.eintraege = bleibt
  end
  -- Gemerkte Abrechnungen nach 40 Tagen vergessen.
  local grenze = time() - 40 * 86400
  for schluessel, zeit in pairs(db.gesehen) do
    if type(zeit) ~= "number" or zeit < grenze then
      db.gesehen[schluessel] = nil
    end
  end
end

RH.Bei("ADDON_LOADED", function(name)
  if name ~= NAME then
    return
  end
  RichteEin()
  RH.bereit = true
end)

-- ---------------------------------------------------------------------------
-- Einstellungen (Zahnrad im Fenster). Accountweit in RobsHandelDB.einstellungen; was fehlt, gilt ab Werk.
-- ---------------------------------------------------------------------------

RH.STANDARD = {
  ahOeffnen = true,            -- Fenster oeffnet beim Auktionshaus
  postOeffnen = false,         -- Fenster oeffnet beim Briefkasten (ab Werk aus, Review 1.12.2026)
  kompakt = true,              -- kompakte oder erweiterte Ansicht der Listen
  erledigtAus = false,         -- Erledigtes ausblenden
  teuerWeiter = true,          -- "Naechster offener" springt ueber zu Teures
  reiter = "heute",
}

function RH.Einstellung(name)
  local db = RobsHandelDB
  local e = type(db) == "table" and type(db.einstellungen) == "table" and db.einstellungen or nil
  if e == nil or e[name] == nil then
    return RH.STANDARD[name]
  end
  return e[name]
end

function RH.SetzeEinstellung(name, wert)
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return
  end
  if type(db.einstellungen) ~= "table" then
    db.einstellungen = {}
  end
  db.einstellungen[name] = wert
end

-- ---------------------------------------------------------------------------
-- Listen (doku\Austauschformat-Listen.md): Wunsch, Vorrat, Wagen. Das Tool haelt die Wahrheit (Daten.lua: listen).
-- Das Addon legt eigene Aenderungen als Eintraege "liste" ab und zeigt sie sofort an, bis das Tool sie quittiert
-- (quittung >= nr; dann loescht RichteEin sie). Ids aus "weg" werden entfernt und nie wieder angelegt.
-- Hier wird nur gerechnet und aufgeschrieben; nichts davon spricht mit dem Auktionshaus.
-- ---------------------------------------------------------------------------

RH.LISTEN_ARTEN = { wagen = "Einmal kaufen", vorrat = "Vorrat", wunsch = "Beobachten" }
RH.LISTEN_OPS = { neue_liste = true, neu = true, setze = true, loesche = true, erledigt = true, loesche_liste = true,
                  neues_profil = true, profil_setze = true }
local LISTEN_FELDER = { "min", "ziel", "max", "menge", "verbraucht", "kauflimit", "zielpreis", "prioritaet", "weg", "notiz", "exklusiv" }
local ANTWORT_TAGE = 3

local function Kopie(t)
  local aus = {}
  for k, v in pairs(t) do
    aus[k] = v
  end
  return aus
end

function RH.Realm()
  local realm = GetRealmName and GetRealmName()
  if (type(realm) ~= "string" or realm == "") and GetNormalizedRealmName then
    realm = GetNormalizedRealmName()
  end
  if type(realm) == "string" and realm ~= "" then
    return realm
  end
  -- Forever liefert hier mitunter nichts: dann den Realm aus den Charakterdaten des Tools ("Name-Realm") nehmen.
  local c = RH.daten and RH.daten.charaktere
  local name = RH.Name and RH.Name()
  if type(c) == "table" and type(name) == "string" then
    for _, x in ipairs(c) do
      if type(x) == "table" and type(x.s) == "string" and string.sub(x.s, 1, string.len(name) + 1) == name .. "-" then
        return string.sub(x.s, string.len(name) + 2)
      end
    end
  end
  return ""
end

-- Vorlaeufige Id einer im Spiel angelegten Liste oder Zeile: "A|<char>-<realm>|<nr>|<generation>" mit der nr ihres Eintrags.
function RH.TempId(nr)
  local db = RobsHandelDB
  local gen = type(db) == "table" and type(db.generation) == "string" and db.generation or ""
  return "A|" .. tostring(RH.Name()) .. "-" .. RH.Realm() .. "|" .. tostring(nr) .. "|" .. gen
end

-- Schreibt eine Listenaenderung als Eintrag (art "liste"). Felder genau wie im Austauschformat:
--   neue_liste: tid, typ, name (zweck, frist, besitzer)    neu: tid, liste, item, felder
--   setze: zeile, basis, felder                             loesche: zeile, basis
--   erledigt: liste                                         loesche_liste: liste
--   neues_profil: tid, vorlage, name, besitzer, aktivitaet, abende, posten, ohne (0.24.0, Profilassistent)
--   profil_setze: liste, aktivitaet, abende, posten, ohne
-- Gibt den Eintrag zurueck (mit tid bei neu, neue_liste und neues_profil) oder nil.
function RH.ListenAenderung(op, t)
  if not RH.LISTEN_OPS[op] or type(t) ~= "table" then
    return nil
  end
  t.op = op
  local e = RH.Eintrag("liste", t)
  if not e then
    return nil
  end
  if op == "neu" or op == "neue_liste" or op == "neues_profil" then
    e.tid = RH.TempId(e.nr)
  end
  RH.sicht = nil
  return e
end

-- Was dieses Spiel seit dem letzten Abgleich als gekauft gemeldet hat (kauf_ok, noch nicht quittiert): Item -> Stueck.
function RH.LokalGekauft()
  local aus = {}
  local db = RobsHandelDB
  local eintraege = type(db) == "table" and db.eintraege or {}
  for i = 1, #eintraege do
    local e = eintraege[i]
    if type(e) == "table" and e.art == "kauf_ok" and tonumber(e.item) then
      local item = tonumber(e.item)
      aus[item] = (aus[item] or 0) + (tonumber(e.menge) or 0)
    end
  end
  return aus
end

local function UebernimmFelder(z, felder)
  if type(felder) ~= "table" then
    return
  end
  for i = 1, #LISTEN_FELDER do
    local f = LISTEN_FELDER[i]
    if felder[f] ~= nil then
      z[f] = felder[f]
    end
  end
end

-- Die Sicht auf die Listen: Daten des Tools, darueber die eigenen offenen Aenderungen.
-- listen: Id -> Liste; folge: Ids in der Reihenfolge des Tools; zeilen: Liste der Zeilen; nach: Id -> Zeile;
-- wartet: Zahl der offenen Aenderungen; antworten: Konflikte und Ablehnungen der letzten Tage fuer diesen Charakter.
local function BaueSicht()
  local s = { listen = {}, folge = {}, zeilen = {}, nach = {}, wartet = 0, antworten = {}, antwortNach = {}, stand = 0 }
  local d = RH.daten and RH.daten.listen
  if type(d) ~= "table" or tonumber(d.schema) ~= 1 or RH.exportPasst == false then
    d = {}
  end
  local weg = type(d.weg) == "table" and d.weg or {}
  local ids = type(d.ids) == "table" and d.ids or {}
  local lokal = {}
  s.stand = tonumber(d.stand) or 0

  local function Echt(id)
    if type(id) ~= "string" then
      return id
    end
    return lokal[id] or ids[id] or id
  end
  local function Weg(id)
    return id ~= nil and weg[id] ~= nil
  end
  local function NeueListe(l)
    s.listen[l.id] = l
    table.insert(s.folge, l.id)
  end
  local function NeueZeile(z)
    table.insert(s.zeilen, z)
    s.nach[z.id] = z
  end

  if type(d.listen) == "table" then
    for i = 1, #d.listen do
      local l = d.listen[i]
      if type(l) == "table" and type(l.id) == "string" and RH.LISTEN_ARTEN[l.art] and not Weg(l.id) and not s.listen[l.id] then
        local kopie = Kopie(l)
        kopie.rev = tonumber(l.rev) or 0
        NeueListe(kopie)
      end
    end
  end
  if type(d.zeilen) == "table" then
    for i = 1, #d.zeilen do
      local z = d.zeilen[i]
      if type(z) == "table" and type(z.id) == "string" and tonumber(z.item) and s.listen[z.liste] and not Weg(z.id) and not s.nach[z.id] then
        local kopie = Kopie(z)
        kopie.item = tonumber(z.item)
        kopie.rev = tonumber(z.rev) or 0
        kopie.basisRev = kopie.rev                  -- als basis geschickt: der zuletzt geladene rev
        NeueZeile(kopie)
      end
    end
  end

  -- posten und ohne einer Profilaenderung auf die Zeilen der Liste l legen, wie das Tool (sammler/addon.py, _posten): ohne
  -- nimmt Zeilen heraus, posten legt fehlende an (nur zur Anzeige bis zum Abgleich, vorschau = true) und setzt eigene Zahlen.
  local function WendePosten(l, e)
    local gewaehlt = {}
    local posten = type(e.posten) == "table" and e.posten or {}
    for i = 1, #posten do
      local p = posten[i]
      if type(p) == "table" and tonumber(p.item) then
        gewaehlt[tonumber(p.item)] = true
      end
    end
    if type(e.ohne) == "table" then
      for i = 1, #e.ohne do
        local item = tonumber(e.ohne[i])
        if item and not gewaehlt[item] then
          for j = 1, #s.zeilen do
            local z = s.zeilen[j]
            if z.liste == l.id and z.item == item then
              z.entfernt = true
            end
          end
        end
      end
    end
    for i = 1, #posten do
      local p = posten[i]
      local item = type(p) == "table" and tonumber(p.item)
      if item then
        local z = nil
        for j = 1, #s.zeilen do
          local x = s.zeilen[j]
          if x.liste == l.id and x.item == item and not x.entfernt then
            z = x
            break
          end
        end
        local eigen = p.eigen == 1 or p.eigen == true
        if not z then
          z = { id = tostring(l.id) .. "|" .. item .. "|" .. tostring(e.nr), liste = l.id, item = item, rev = 0, basisRev = 1, neu = true,
                vorschau = true, wartet = true }
          if not eigen then
            z.gerechnet = true
          end
          z.ziel, z.min, z.max = tonumber(p.ziel), tonumber(p.min), tonumber(p.max)
          NeueZeile(z)
        elseif eigen or z.gerechnet then
          -- Eigene Zahl: gilt ab jetzt. Gerechnete Zeile: die im Spiel gerechnete Zahl zeigen, bis das Tool neu rechnet.
          z.ziel = tonumber(p.ziel) or z.ziel
          z.min = tonumber(p.min) or z.min
          z.max = tonumber(p.max) or z.max
          if eigen then
            z.gerechnet = nil
          end
          z.wartet = true
        end
      end
    end
  end

  -- Eine eigene Aenderung ueber die Sicht legen. Was auf eine geloeschte Id zielt, bleibt weg.
  local function Wende(e)
    local op = e.op
    if op == "neue_liste" then
      local tid = e.tid
      local id = Echt(tid)
      if type(tid) ~= "string" or Weg(id) or Weg(tid) or not RH.LISTEN_ARTEN[e.typ] then
        return
      end
      local l = s.listen[id]
      if not l then
        l = { id = id, art = e.typ, name = e.name, zweck = e.zweck, frist = e.frist, rev = 0, neu = true }
        NeueListe(l)
      end
      if l.fuer == nil and e.fuer ~= nil then
        l.fuer = Echt(e.fuer)                     -- Auffuell-Wagen einer Vorratsliste (Profilassistent)
      end
      l.wartet = true
    elseif op == "neues_profil" then
      -- Profilassistent (0.24.0): die Vorratsliste des neuen Profils traegt die tid des Eintrags. Ihre Zeilen kommen aus posten;
      -- die Zahlen ohne eigen sind die im Spiel gerechneten (das Tool rechnet dieselben aus dem Profil).
      local tid = e.tid
      local id = Echt(tid)
      if type(tid) ~= "string" or Weg(id) or Weg(tid) then
        return
      end
      local l = s.listen[id]
      if not l then
        l = { id = id, art = "vorrat", name = "Vorrat: " .. tostring(e.name or e.vorlage or ""), zweck = "versorgung", besitzer = e.besitzer,
              rev = 0, neu = true }
        NeueListe(l)
      end
      l.vorlage = l.vorlage or e.vorlage
      l.besitzer = l.besitzer or e.besitzer
      l.aktivitaet = e.aktivitaet or l.aktivitaet
      l.abende = tonumber(e.abende) or l.abende
      l.wartet = true
      WendePosten(l, e)
    elseif op == "profil_setze" then
      local l = s.listen[Echt(e.liste)]
      if not l or l.entfernt then
        return
      end
      l.aktivitaet = e.aktivitaet or l.aktivitaet
      l.abende = tonumber(e.abende) or l.abende
      l.wartet = true
      WendePosten(l, e)
    elseif op == "neu" then
      local tid = e.tid
      local lid = Echt(e.liste)
      local id = Echt(tid)
      local item = tonumber(e.item)
      if type(tid) ~= "string" or not item or not s.listen[lid] or s.listen[lid].entfernt or Weg(id) or Weg(tid) then
        return
      end
      local z = s.nach[id]
      if not z then
        -- Steht das Item schon offen in der Liste, fuehrt das Tool die Felder zusammen; die Sicht tut dasselbe.
        for i = 1, #s.zeilen do
          local x = s.zeilen[i]
          if x.liste == lid and x.item == item and not x.entfernt then
            z = x
            break
          end
        end
        if z then
          lokal[tid] = z.id
        else
          -- Das Tool legt die Zeile mit rev 1 an: eine Aenderung vor dem naechsten Export geht auf diese Grundlage.
          z = { id = id, liste = lid, item = item, rev = 0, basisRev = 1, neu = true }
          NeueZeile(z)
        end
      end
      UebernimmFelder(z, e.felder)
      z.wartet = true
    elseif op == "setze" or op == "loesche" then
      local z = s.nach[Echt(e.zeile)]
      if not z or z.entfernt then
        return
      end
      if op == "setze" then
        UebernimmFelder(z, e.felder)
        z.wartet = true
      else
        z.entfernt = true
      end
    elseif op == "erledigt" or op == "loesche_liste" then
      local l = s.listen[Echt(e.liste)]
      if l then
        l.entfernt = true
      end
    end
  end

  local db = RobsHandelDB
  local eintraege = type(db) == "table" and db.eintraege or {}
  for i = 1, #eintraege do
    local e = eintraege[i]
    if type(e) == "table" and e.art == "liste" then
      s.wartet = s.wartet + 1
      local ok, fehler = pcall(Wende, e)
      if not ok then
        RH.Fehler("Listenaenderung " .. tostring(e.nr), fehler)
      end
    end
  end

  -- Entferntes aus der Sicht nehmen: Zeilen geloeschter Listen gleich mit.
  local zeilen = {}
  for i = 1, #s.zeilen do
    local z = s.zeilen[i]
    local l = s.listen[z.liste]
    if z.entfernt or not l or l.entfernt then
      s.nach[z.id] = nil
    else
      table.insert(zeilen, z)
    end
  end
  s.zeilen = zeilen
  local folge = {}
  for i = 1, #s.folge do
    local l = s.listen[s.folge[i]]
    if l and not l.entfernt then
      table.insert(folge, l.id)
    else
      s.listen[s.folge[i]] = nil
    end
  end
  s.folge = folge

  -- Antworten des Tools auf eigene Aenderungen: Konflikte und Ablehnungen sichtbar machen.
  local ich = RH.Name()
  local grenze = time() - ANTWORT_TAGE * 86400
  if type(d.antworten) == "table" then
    for i = 1, #d.antworten do
      local a = d.antworten[i]
      if type(a) == "table" and (a.ergebnis == "konflikt" or a.ergebnis == "abgelehnt") and a.char == ich and (tonumber(a.zeit) or 0) >= grenze then
        table.insert(s.antworten, a)
        if type(a.ziel) == "string" and a.ziel ~= "" and not s.antwortNach[a.ziel] then
          s.antwortNach[a.ziel] = a
        end
      end
    end
  end
  s.gekauft = RH.LokalGekauft()
  return s
end

-- Die Sicht, neu gerechnet, sobald ein Eintrag dazukommt. Ein Fehler liefert eine leere Sicht.
function RH.ListenSicht()
  local db = RobsHandelDB
  local nr = type(db) == "table" and db.nr or 0
  if RH.sicht and RH.sichtNr == nr then
    return RH.sicht
  end
  local ok, s = pcall(BaueSicht)
  if not ok then
    RH.Fehler("Listen", s)
    s = { listen = {}, folge = {}, zeilen = {}, nach = {}, wartet = 0, antworten = {}, antwortNach = {}, stand = 0, gekauft = {} }
  end
  RH.sicht = s
  RH.sichtNr = nr
  return s
end

-- ---------------------------------------------------------------------------
-- /rh raid: Taschencheck vor dem Raid aus Daten.lua (raid, raidCharakter). Je Item: Bedarf fuer einen Abend, was jetzt
-- in den Taschen ist (live), was fehlt, und wo laut Tool der Rest liegt. Nur Anzeige im Chat.
-- ---------------------------------------------------------------------------

function RH.DruckeRaid()
  local liste = RH.daten and RH.daten.raid
  if type(liste) ~= "table" or #liste == 0 then
    print("GROB: Keine Raidliste: Programm laufen lassen und /reload")
    return
  end
  local zaehle = (C_Item and C_Item.GetItemCount) or GetItemCount
  local wer = RH.daten and RH.daten.raidCharakter
  local kopf = "GROB: Taschencheck fuer einen Raidabend"
  if type(wer) == "string" and wer ~= "" and wer ~= RH.Name() then
    kopf = kopf .. " (gerechnet fuer " .. wer .. ")"
  end
  print(kopf)
  local fehlen = 0
  for i = 1, #liste do
    local r = liste[i]
    local id = type(r) == "table" and tonumber(r.id)
    if id then
      local je = tonumber(r.je) or 0
      local da = 0
      if type(zaehle) == "function" then
        local ok, n = pcall(zaehle, id)
        da = ok and tonumber(n) or 0
      end
      local fehlt = math.max(0, je - da)
      local name = "Item " .. id
      if type(r.name) == "string" and r.name ~= "" then
        name = r.name
      end
      local text = "  " .. name .. ": " .. je .. " je Abend, " .. da .. " in den Taschen"
      if fehlt > 0 then
        fehlen = fehlen + 1
        text = text .. ", |cffee6a5ffehlt " .. fehlt .. "|r"
        if type(r.anderswo) == "string" and r.anderswo ~= "" then
          text = text .. " (sonst: " .. r.anderswo .. ")"
        end
      else
        text = text .. ", |cff5cc46bgenug|r"
      end
      print(text)
    end
  end
  if fehlen == 0 then
    print("GROB: Alles fuer einen Abend ist in den Taschen.")
  end
end

-- ---------------------------------------------------------------------------
-- Neu zeichnen und Abgleichen (Ein Fenster, Paket 5: das alte AH-Fenster ist weg, GROB ist das einzige Fenster)
-- ---------------------------------------------------------------------------

-- Scan, Kauf, eigene Auktionen und Listenaenderungen melden hier "etwas hat sich geaendert". GROB zeichnet dann gedrosselt neu,
-- nur wenn es offen ist (im Kampf ist es versteckt). GrobListen hakt sich mit hooksecurefunc hier ein.
function RH.Zeichne()
  if RH.Grob and RH.Grob.Plane then
    RH.Grob.Plane()
  end
end

-- Die eine Stelle, die neu laedt: Eintrag im Menue der Leiste. Nur nach einem Klick von Rob.
function RH.Abgleichen()
  ReloadUI()
end

-- /rh, Leiste und Minimap oeffnen GROB; ohne Bereich bleibt GROB, wo es zuletzt war.
function RH.ZeigeFenster(bereich, reiter)
  if not RH.Grob then
    return
  end
  if type(bereich) == "string" and RH.Grob.Springe then
    RH.Grob.Springe(bereich, reiter)
  elseif RH.GrobZeige then
    RH.GrobZeige()
  end
end

-- ---------------------------------------------------------------------------
-- Befehl /rh
-- ---------------------------------------------------------------------------

SLASH_ROBSHANDEL1 = "/rh"
SLASH_ROBSHANDEL2 = "/robshandel"
SlashCmdList["ROBSHANDEL"] = function(text)
  text = string.lower(text or "")
  if text == "test" and RH.Selbstpruefung then
    RH.Sicher("Selbstpruefung", RH.Selbstpruefung)
  elseif text == "fehler" then
    local f = RobsHandelDB and RobsHandelDB.fehler or {}
    print("GROB: " .. #f .. " Fehler gespeichert.")
    for i = math.max(1, #f - 4), #f do
      print("  " .. tostring(f[i].was) .. ": " .. tostring(f[i].text))
    end
  elseif text == "erkundung" and RH.Erkundung then
    RH.Sicher("Erkundung", RH.Erkundung)
    print("GROB: Erkundung fertig. Mit /reload kommt sie beim Programm an.")
  elseif text == "runden" and RH.DruckeRunden then
    RH.Sicher("Runden", RH.DruckeRunden)
  elseif text == "raid" and RH.DruckeRaid then
    RH.Sicher("Raid", RH.DruckeRaid)
  elseif text == "status" and RH.DruckeStatus then
    RH.Sicher("Status", RH.DruckeStatus)
  elseif (text == "menu" or text == "menue") and RH.ZeigeMenue then
    RH.Sicher("Menue", RH.ZeigeMenue)
  elseif (text == "gilde" or string.sub(text, 1, 6) == "gilde ") and RH.GildeBefehl then
    RH.Sicher("Gilde", RH.GildeBefehl, string.sub(text, 7))
  elseif text == "hilfe" or text == "help" or text == "?" then
    print("GROB " .. RH.version .. ": /grob oder /rh (Fenster auf/zu), /rh menu (Befehle als Knoepfe), /rh status (Datenstand und Abgleich), /rh runden (letzte Runden), /rh raid (Taschencheck vor dem Raid), /rh gilde (Gilde, /rh gilde test), /rh test, /rh fehler, /rh erkundung")
  elseif RH.GrobUmschalten then
    RH.Sicher("GROB", RH.GrobUmschalten)
  end
end
