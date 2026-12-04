-- RobsHandel, GildeTeilen: eigene Daten mit der Gilde teilen (GROB Gilde, E6). Module preise, rezepte, bestand, listen, gold.
--
-- Geteilt wird nur, was der Spieler freigibt (RH.GildeFreigabe.Darf: Modulschalter, dazu Fall fuer Fall zurueckhalten), und nur
-- eigene Daten: eigene AH-Scans (Scan.lua: Eintraege "scan", RH.scan.ergebnis), eigene Rezepte (Berufe.lua), eigener Bestand und
-- eigenes Gold (Bestand.lua) und eigene Listen (RH.ListenSicht). NIE Werte aus RH.daten (Companion, forever-ah.com, TSM).
-- Ohne RH.Gilde oder RH.GildeFreigabe (oder ohne Gilde) wird nichts gesendet.
--
-- Schluessel je Modul (gleich in der Ablage beim Empfaenger, in Darf(modul, schluessel) und im Widerruf { m, k }):
--   preise   Item-ID als Text          { p = billigster gesehener Preis (Kupfer, ohne eigene Auktionen), t = Scanzeit }
--   rezepte  Item-ID des Produkts      { b = Kennung des Berufs (Skill-Linie, 0 = unbekannt), n = Berufsname falls b = 0, c = Charaktere }
--   bestand  Item-ID als Text          { m = Menge ueber alle eigenen Charaktere des Realms (Taschen, Bank, Post; nichts Gebundenes),
--                                        kt = RH.Gilde.Konto() }
--   listen   Listen-ID                 { n = Name, a = Art (wagen|vorrat), p = "item:fehlt,item:fehlt,..." (nur offene Posten) }
--   gold     "g"                       { g = Gold aller eigenen Charaktere des Realms (Kupfer, auf ganze Gold), kt = RH.Gilde.Konto() };
--                                        Fall fuer Fall = Charaktername (Darf("gold", name)); Zurueckhalten schickt die neue Summe
-- bestand und gold sind kontoweit: jeder eigene Charakter in der Gilde sendet sie, die Anzeige (GT.Bestand, GT.Gold) nimmt je
-- Kontokennung kt nur den juengsten Absender (keine Doppelzaehlung). Ohne kt zaehlt jeder Absender als eigenes Konto.
-- Nachrichten: "neu" (Liste von Eintraegen mit k), "weg" (Liste { k }), "sync" ({ id, i, n, ks = "k1,k2,..." } in n Teilen: erst
-- wenn alle Teile da sind, loescht der Empfaenger alles andere von mir; unvollstaendig = nichts loeschen).
-- Gesendet wird nur, was sich geaendert hat (Kennung je Schluessel, gemerkt je Gilde UND Charakter in RobsHandelDB.gildeTeilen.sender),
-- gedeckelt je Modul. Modul aus, aber fuer diesen Charakter in dieser Gilde noch etwas als gesendet vermerkt: widerruf "*".
-- Nachliefern (nachliefern(an, seit), seit = neuestes t, das der andere von mir hat): unabhaengig vom Gesendet-Gedaechtnis alles mit
-- t > seit an genau diesen Empfaenger, gedeckelt (preise 100 neueste, rezepte voll nur bei seit = 0); bei seit > 0 vorher sync.
--
-- Fall-fuer-Fall-Oberflaeche: GT.Faelle(modul) fuer preise, rezepte, bestand, listen, gold → Liste { k (Schluessel wie in
-- Darf/Zurueckhalten), text (kurz, in der Sprache des Clients), zurueck = true wenn zurueckgehalten, item (bei Items) }.

local _, RH = ...

local GT = {}
RH.GildeTeilen = GT

local MODULE = { "preise", "rezepte", "bestand", "listen", "gold" }
local DECKEL = { preise = 200, rezepte = 600, bestand = 300, listen = 10, gold = 1 }
local POSTEN = 25                  -- offene Posten je Liste
local PREIS_TAGE = 7               -- aeltere eigene Scans werden nicht geteilt
local PREIS_SPEICHER = 400         -- eigene Scanpreise, die das Modul sich merkt (Eintraege "scan" werden nach der Quittung geloescht)
local JE_SENDUNG = 20              -- Eintraege je RH.Gilde.Sende
local TAKT = 300                   -- Sekunden zwischen zwei regelmaessigen Abgleichen
local NACH_EREIGNIS = 20           -- Sekunden nach einem Ereignis (Bank zu, AH zu, ...)
local MIN_ABSTAND = 60             -- hoechstens ein Abgleich je Minute
local NACHLIEFERN_SPERRE = 600     -- je Empfaenger und Modul hoechstens einmal in 10 Minuten nachliefern
local NACHLIEFERN = { preise = 100 } -- Deckel beim Nachliefern (sonst DECKEL)
local SYNC_TEIL = 900              -- Zeichen Schluesselliste je sync-Teil
local SYNC_TEILE = 30              -- mehr Teile nimmt der Empfaenger nicht an
local DE = false
local ZUKUNFT = 3600               -- Zeitstempel bis 1 h in der Zukunft werden auf jetzt gesetzt, mehr verworfen
local ALTER = 90 * 86400

-- Berufsnamen zur Skill-Linie (der Sender schickt nur die Kennung, der Empfaenger zeigt sie in seiner Sprache).
local BERUF_DE = { [164] = "Schmiedekunst", [165] = "Lederverarbeitung", [171] = "Alchemie", [182] = "Kräuterkunde",
  [185] = "Kochkunst", [186] = "Bergbau", [197] = "Schneiderei", [202] = "Ingenieurskunst", [333] = "Verzauberkunst",
  [356] = "Angeln", [393] = "Kürschnerei", [129] = "Erste Hilfe", [40] = "Gifte" }
local BERUF_EN = { [164] = "Blacksmithing", [165] = "Leatherworking", [171] = "Alchemy", [182] = "Herbalism",
  [185] = "Cooking", [186] = "Mining", [197] = "Tailoring", [202] = "Engineering", [333] = "Enchanting",
  [356] = "Fishing", [393] = "Skinning", [129] = "First Aid", [40] = "Poisons" }

local okOrt, ort = pcall(GetLocale)
local BERUF = BERUF_EN
if okOrt and ort == "deDE" then
  BERUF = BERUF_DE
  DE = true
end

-- ---------------------------------------------------------------------------
-- Kleinkram
-- ---------------------------------------------------------------------------

local function Klar(v)
  if v ~= nil and issecretvalue and issecretvalue(v) then
    return nil
  end
  return v
end

local function Zahl(v)
  v = tonumber(Klar(v))
  if v and v == v and v > -1e15 and v < 1e15 then
    return v
  end
  return nil
end

local function Ganz(v)
  v = Zahl(v)
  return v and math.floor(v) or nil
end

local function Text(v, max)
  v = Klar(v)
  if type(v) == "number" then
    v = tostring(v)
  end
  if type(v) ~= "string" or v == "" then
    return nil
  end
  if max and string.len(v) > max then
    v = string.sub(v, 1, max)
  end
  return v
end

local function ItemSchluessel(k)
  k = Text(k, 10)
  if k and string.match(k, "^%d+$") and tonumber(k) > 0 then
    return k
  end
  return nil
end

local function Ich()
  return RH.Name and RH.Name() or nil
end

-- Kommt die Nachricht von mir selbst (Echo im Gildenkanal)? Nur RH.Gilde.Ich entscheidet (kennt Realm und Forever-Namen).
local function BinIch(absender)
  local g = RH.Gilde
  if type(absender) ~= "string" or type(g) ~= "table" or type(g.Ich) ~= "function" then
    return false
  end
  local ok, ja = pcall(g.Ich, absender)
  return ok and ja == true
end

-- Kontokennung fuer kontoweite Daten (bestand, gold); nil, wenn der Kern sie (noch) nicht liefert.
local function Konto()
  local g = RH.Gilde
  if type(g) ~= "table" or type(g.Konto) ~= "function" then
    return nil
  end
  local ok, kt = pcall(g.Konto)
  if ok and (type(kt) == "string" or type(kt) == "number") then
    kt = tostring(kt)
    if kt ~= "" and string.len(kt) <= 32 then
      return kt
    end
  end
  return nil
end

local function Gilde()
  local g = RH.Gilde
  if type(g) ~= "table" or type(g.Aktiv) ~= "function" then
    return nil
  end
  local ok, aktiv = pcall(g.Aktiv)
  if not ok or not aktiv then
    return nil
  end
  return g
end

local function GildenName()
  local g = Gilde()
  if g and type(g.Name) == "function" then
    local ok, n = pcall(g.Name)
    if ok and type(n) == "string" and n ~= "" then
      return n
    end
  end
  return nil
end

-- Opt-in: ohne Freigabe-Modul ist nichts erlaubt.
local function Darf(modul, schluessel)
  local f = RH.GildeFreigabe
  if type(f) ~= "table" or type(f.Darf) ~= "function" then
    return false
  end
  local ok, ja = pcall(f.Darf, modul, schluessel)
  return ok and ja == true
end

local function Jetzt()
  return time()
end

-- Eigene Ablage dieses Moduls: RobsHandelDB.gildeTeilen = { preise = { [item] = { p, t } }, scanNr, sender = { [Gilde] = {
-- [Charakter] = { [modul] = { [schluessel] = { s = Kennung, t = Zeit } } } } } }
local function Ablage()
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  if type(db.gildeTeilen) ~= "table" then
    db.gildeTeilen = {}
  end
  local a = db.gildeTeilen
  if type(a.preise) ~= "table" then
    a.preise = {}
  end
  if type(a.sender) ~= "table" then
    a.sender = {}
  end
  return a
end

-- Was DIESER Charakter in DIESER Gilde von einem Modul gesendet hat (die Empfaenger legen es je Absender ab).
local function Gesendet(modul)
  local a, name, ich = Ablage(), GildenName(), Ich()
  if not a or not name or type(ich) ~= "string" or ich == "" then
    return nil
  end
  -- Alte Form (kontoweit je Gilde, vor 0.29.0 nie ausgeliefert): dem aktuellen Charakter zuschlagen.
  if type(a.gilde) == "table" then
    local alt = type(a.gilde[name]) == "table" and a.gilde[name].gesendet
    a.gilde = nil
    if type(alt) == "table" then
      a.sender[name] = a.sender[name] or {}
      a.sender[name][ich] = a.sender[name][ich] or alt
    end
  end
  -- Andere Gilden dieses Charakters vergessen: dort ist er nicht mehr, die Mitglieder loeschen seine Daten selbst.
  for g, je in pairs(a.sender) do
    if g ~= name and type(je) == "table" then
      je[ich] = nil
      if next(je) == nil then
        a.sender[g] = nil
      end
    end
  end
  if type(a.sender[name]) ~= "table" then
    a.sender[name] = {}
  end
  local s = a.sender[name]
  if type(s[ich]) ~= "table" then
    s[ich] = {}
  end
  if type(s[ich][modul]) ~= "table" then
    s[ich][modul] = {}
  end
  return s[ich][modul]
end

-- Kennung eines Eintrags: Felder sortiert, ohne t (ausser mitZeit) und ohne k.
local function Kennung(e, mitZeit)
  local namen = {}
  for k in pairs(e) do
    if k ~= "k" and (k ~= "t" or mitZeit) then
      table.insert(namen, k)
    end
  end
  table.sort(namen)
  local teile = {}
  for i = 1, #namen do
    teile[i] = namen[i] .. "=" .. tostring(e[namen[i]])
  end
  return table.concat(teile, ";")
end

-- ---------------------------------------------------------------------------
-- Eigene Charaktere (nur derselbe Realm; ohne bekannten Realm zaehlt der Charakter mit)
-- ---------------------------------------------------------------------------

local function MeinRealm()
  local r = RH.Realm and RH.Realm()
  if type(r) == "string" and r ~= "" then
    return r
  end
  return nil
end

local function GleicherRealm(realm, mein)
  return not mein or type(realm) ~= "string" or realm == "" or realm == mein
end

local function BestandChars()
  local db = RobsHandelDB
  local aus = {}
  if type(db) ~= "table" or type(db.bestand) ~= "table" then
    return aus
  end
  local mein = MeinRealm()
  for name, z in pairs(db.bestand) do
    if type(name) == "string" and type(z) == "table" and GleicherRealm(z.realm, mein) then
      aus[name] = z
    end
  end
  return aus
end

-- Ruft f(item, menge, gebunden) fuer jeden Platz in Taschen, Bank und Post eines Charakters.
local function JePlatz(z, f)
  local function Liste(p)
    if type(p) ~= "table" then
      return
    end
    for i = 1, #p do
      local s = p[i]
      if type(s) == "string" then
        local _, item, menge, _, gebunden = string.match(s, "^([^;]*);([^;]*);([^;]*);([^;]*);([^;]*)")
        item, menge = tonumber(item), tonumber(menge)
        if item and item > 0 and menge and menge > 0 then
          f(item, menge, gebunden == "1")
        end
      end
    end
  end
  if type(z.taschen) == "table" then
    Liste(z.taschen.p)
  end
  if type(z.bank) == "table" then
    Liste(z.bank.p)
  end
  if type(z.post) == "table" and type(z.post.b) == "table" then
    for _, brief in ipairs(z.post.b) do
      if type(brief) == "table" then
        Liste(brief.p)
      end
    end
  end
end

-- item -> Menge ueber alle eigenen Charaktere; mitGebunden fuer die eigenen Listen (was fehlt), ohne fuer das Teilen.
local function EigeneMengen(mitGebunden)
  local je = {}
  for _, z in pairs(BestandChars()) do
    JePlatz(z, function(item, menge, gebunden)
      if mitGebunden or not gebunden then
        je[item] = (je[item] or 0) + menge
      end
    end)
  end
  return je
end

-- ---------------------------------------------------------------------------
-- Sammeln: je Modul schluessel -> Eintrag (ohne Zurueckgehaltenes, gedeckelt). alle = true: ohne Darf und ohne Deckel (Faelle).
-- ---------------------------------------------------------------------------

local function ScanPreis(zeilen)
  local bester = nil
  if type(zeilen) ~= "table" then
    return nil
  end
  for _, z in ipairs(zeilen) do
    local p = type(z) == "table" and Zahl(z.p)
    if p and p > 0 and z.e ~= 1 and (not bester or p < bester) then
      bester = p
    end
  end
  return bester
end

-- Uebernimmt neue eigene Scans in das Gedaechtnis des Moduls (Eintraege "scan" verschwinden nach der Quittung des Tools).
local function LernePreise()
  local a = Ablage()
  if not a then
    return {}
  end
  local mem = a.preise
  local function Merke(item, zeit, zeilen, grund)
    item, zeit = Ganz(item), Ganz(zeit)
    if not item or item <= 0 or not zeit or grund then
      return
    end
    local alt = mem[item]
    if type(alt) == "table" and (tonumber(alt.t) or 0) >= zeit then
      return
    end
    local p = ScanPreis(zeilen)
    if p then
      mem[item] = { p = math.floor(p), t = zeit }
    else
      mem[item] = nil       -- juengster Scan ohne fremdes Angebot: kein Preis mehr
    end
  end
  local db = RobsHandelDB
  local bis = tonumber(a.scanNr) or 0
  if type(db) == "table" and type(db.eintraege) == "table" then
    for _, e in ipairs(db.eintraege) do
      if type(e) == "table" and e.art == "scan" and (tonumber(e.nr) or 0) > bis then
        Merke(e.item, e.zeit, e.zeilen, e.grund)
      end
    end
    a.scanNr = tonumber(db.nr) or bis
  end
  if RH.scan and type(RH.scan.ergebnis) == "table" then
    for item, x in pairs(RH.scan.ergebnis) do
      if type(x) == "table" then
        Merke(item, x.zeit, x.zeilen, x.grund)
      end
    end
  end
  -- Alte vergessen, hoechstens PREIS_SPEICHER behalten (die neuesten).
  local grenze = Jetzt() - PREIS_TAGE * 86400
  local liste = {}
  for item, x in pairs(mem) do
    if type(x) ~= "table" or not tonumber(x.p) or (tonumber(x.t) or 0) < grenze then
      mem[item] = nil
    else
      table.insert(liste, item)
    end
  end
  if #liste > PREIS_SPEICHER then
    table.sort(liste, function(x, y)
      return mem[x].t > mem[y].t
    end)
    for i = PREIS_SPEICHER + 1, #liste do
      mem[liste[i]] = nil
    end
  end
  return mem
end

local SAMMLE = {}

function SAMMLE.preise(alle)
  local mem = LernePreise()
  local liste = {}
  for item, x in pairs(mem) do
    local k = tostring(item)
    if alle or Darf("preise", k) then
      table.insert(liste, { k = k, p = x.p, t = x.t })
    end
  end
  table.sort(liste, function(x, y)
    if x.t ~= y.t then
      return x.t > y.t
    end
    return x.k < y.k
  end)
  return liste
end

function SAMMLE.rezepte(alle)
  local db = RobsHandelDB
  local je = {}
  if type(db) ~= "table" or type(db.berufe) ~= "table" then
    return {}
  end
  local mein = MeinRealm()
  local wer = type(db.berufeWer) == "table" and db.berufeWer or {}
  for char, berufe in pairs(db.berufe) do
    local w = wer[char]
    if type(char) == "string" and type(berufe) == "table" and GleicherRealm(type(w) == "table" and w.realm, mein) then
      for beruf, e in pairs(berufe) do
        if type(e) == "table" and type(e.rezepte) == "table" then
          local linie = Ganz(e.linie) or 0
          for _, r in ipairs(e.rezepte) do
            local item = type(r) == "table" and Ganz(r.item)
            if item and item > 0 then
              local k = tostring(item)
              if alle or Darf("rezepte", k) then
                local x = je[k]
                if not x then
                  x = { k = k, b = linie, chars = {} }
                  if linie == 0 then
                    x.n = Text(beruf, 40)
                  end
                  je[k] = x
                end
                x.chars[char] = true
              end
            end
          end
        end
      end
    end
  end
  local liste = {}
  for _, x in pairs(je) do
    local namen = {}
    for c in pairs(x.chars) do
      table.insert(namen, c)
    end
    table.sort(namen)
    x.chars = nil
    x.c = Text(table.concat(namen, ","), 120)
    table.insert(liste, x)
  end
  table.sort(liste, function(x, y)
    if x.b ~= y.b then
      return x.b < y.b
    end
    return tonumber(x.k) < tonumber(y.k)
  end)
  return liste
end

function SAMMLE.bestand(alle)
  local liste = {}
  local kt = Konto()
  for item, menge in pairs(EigeneMengen(false)) do
    local k = tostring(item)
    if alle or Darf("bestand", k) then
      table.insert(liste, { k = k, m = menge, kt = kt })
    end
  end
  table.sort(liste, function(x, y)
    if x.m ~= y.m then
      return x.m > y.m
    end
    return tonumber(x.k) < tonumber(y.k)
  end)
  return liste
end

function SAMMLE.listen(alle)
  local liste = {}
  if type(RH.ListenSicht) ~= "function" then
    return liste
  end
  local ok, s = pcall(RH.ListenSicht)
  if not ok or type(s) ~= "table" or type(s.folge) ~= "table" or type(s.listen) ~= "table" then
    return liste
  end
  local da = EigeneMengen(true)
  local gekauft = type(s.gekauft) == "table" and s.gekauft or {}
  local posten = {}
  for _, z in ipairs(type(s.zeilen) == "table" and s.zeilen or {}) do
    local item = type(z) == "table" and not z.entfernt and Ganz(z.item)
    local l = item and s.listen[z.liste]
    if l and (l.art == "wagen" or l.art == "vorrat") then
      local soll, hat
      if l.art == "wagen" then
        soll = Zahl(z.menge) or 0
        hat = (Zahl(z.gekauft) or 0) + (Zahl(gekauft[item]) or 0)
      else
        soll = Zahl(z.ziel) or Zahl(z.min) or Zahl(z.max) or 0
        hat = (da[item] or 0) + (Zahl(z.unterwegs) or 0)
      end
      local fehlt = math.floor(soll - hat)
      if fehlt > 0 then
        posten[l.id] = posten[l.id] or {}
        if #posten[l.id] < POSTEN then
          table.insert(posten[l.id], item .. ":" .. fehlt)
        end
      end
    end
  end
  for _, id in ipairs(s.folge) do
    local l = s.listen[id]
    local k = type(l) == "table" and Text(l.id, 40)
    if k and posten[l.id] and (alle or Darf("listen", k)) then
      local name = Text(l.name, 40) or (RH.LISTEN_ARTEN and RH.LISTEN_ARTEN[l.art]) or l.art
      table.insert(liste, { k = k, n = name, a = l.art, p = table.concat(posten[l.id], ",") })
    end
  end
  return liste
end

function SAMMLE.gold(alle)
  local summe, t, n = 0, 0, 0
  for name, z in pairs(BestandChars()) do
    local g = type(z.gold) == "table" and Zahl(z.gold.k)
    if g and g >= 0 and (alle or Darf("gold", name)) then
      summe = summe + g
      t = math.max(t, Ganz(z.gold.zeit) or 0)
      n = n + 1
    end
  end
  if n == 0 then
    return {}
  end
  if t <= 0 then
    t = nil
  end
  -- Auf ganze Gold: Kupfer und Silber aendern sich staendig und sind fuer die Gilde ohne Belang.
  return { { k = "g", g = math.floor(summe / 10000) * 10000, t = t, kt = Konto() } }
end

-- Zeit im Kennungsvergleich: bei Preisen ist ein neuer Scan auch bei gleichem Preis neu.
local MIT_ZEIT = { preise = true }

-- ---------------------------------------------------------------------------
-- Senden
-- ---------------------------------------------------------------------------

local function Sende(modul, typ, daten, an)
  local g = Gilde()
  if not g or type(g.Sende) ~= "function" then
    return false
  end
  local ok, ja = pcall(g.Sende, modul, typ, daten, an)
  if not ok then
    RH.Fehler("GildeTeilen " .. modul, ja)
    return false
  end
  return ja and true or false
end

local function Kopf(e)
  local x = {}
  for k, v in pairs(e) do
    x[k] = v
  end
  return x
end

local function SendeStapel(modul, typ, liste, an)
  local i = 1
  while i <= #liste do
    local stapel = {}
    for j = i, math.min(#liste, i + JE_SENDUNG - 1) do
      table.insert(stapel, liste[j])
    end
    if not Sende(modul, typ, stapel, an) then
      return i - 1
    end
    i = i + JE_SENDUNG
  end
  return #liste
end

-- Gleicht ein Modul ab: sendet Neues und Geaendertes ("neu") und was nicht mehr geteilt wird ("weg").
local function Abgleich(modul)
  if not Gilde() then
    return
  end
  local gesendet = Gesendet(modul)
  if not gesendet then
    return
  end
  if not Darf(modul) then
    -- Modul aus, aber dieser Charakter hat hier noch etwas gesendet (z. B. auf einem anderen Charakter ausgeschaltet, oder der
    -- Widerruf ging nicht hinaus): selbst widerrufen. Beim Wiedereinschalten geht alles neu hinaus.
    if next(gesendet) ~= nil and Sende(modul, "widerruf", { m = modul, k = "*" }) then
      for k in pairs(gesendet) do
        gesendet[k] = nil
      end
    end
    return
  end
  local jetzt = Jetzt()
  local liste = SAMMLE[modul](false)
  local neu, da = {}, {}
  for i = 1, math.min(#liste, DECKEL[modul]) do
    local e = liste[i]
    da[e.k] = true
    local s = Kennung(e, MIT_ZEIT[modul])
    local alt = gesendet[e.k]
    if type(alt) ~= "table" or alt.s ~= s then
      e.t = e.t or jetzt
      table.insert(neu, { e = e, s = s })
    end
  end
  local weg = {}
  for k in pairs(gesendet) do
    if not da[k] then
      table.insert(weg, k)
    end
  end
  table.sort(weg)
  if #weg > 0 then
    local stapel = {}
    for _, k in ipairs(weg) do
      table.insert(stapel, { k = k })
    end
    local n = SendeStapel(modul, "weg", stapel)
    for i = 1, n do
      gesendet[weg[i]] = nil
    end
  end
  if #neu > 0 then
    local stapel = {}
    for _, x in ipairs(neu) do
      table.insert(stapel, Kopf(x.e))
    end
    local n = SendeStapel(modul, "neu", stapel)
    for i = 1, n do
      gesendet[neu[i].e.k] = { s = neu[i].s, t = neu[i].e.t }
    end
  end
end

local function AbgleichAlle()
  if not Gilde() then
    -- Ohne Gilde nichts tun. Der Sendestand bleibt (je Gilde und Charakter): kurz nach dem Login meldet der Client oft noch
    -- keine Gilde, und ein vergessener Stand koennte einen noetigen Widerruf verschlucken. Beim Beitritt zu einer anderen Gilde
    -- raeumt Gesendet() die alte weg; fehlende Daten beim Wiederbeitritt liefert das Nachliefern (seit = 0).
    return
  end
  for _, m in ipairs(MODULE) do
    RH.Sicher("GildeTeilen " .. m, Abgleich, m)
  end
end

-- Schluesselliste in Teilen <= SYNC_TEIL Zeichen; alle Teile tragen dieselbe id und n (Anzahl), der Empfaenger loescht erst,
-- wenn alle da sind.
local syncNr = 0

local function SendeSync(modul, ks, an)
  local teile, teil = {}, {}
  local laenge = 0
  for _, k in ipairs(ks) do
    if laenge > 0 and laenge + string.len(k) + 1 > SYNC_TEIL then
      table.insert(teile, table.concat(teil, ","))
      teil, laenge = {}, 0
    end
    table.insert(teil, k)
    laenge = laenge + string.len(k) + 1
  end
  table.insert(teile, table.concat(teil, ","))
  if #teile > SYNC_TEILE then
    return false
  end
  syncNr = syncNr + 1
  local id = tostring(Jetzt() % 100000) .. "." .. syncNr
  for i, s in ipairs(teile) do
    if not Sende(modul, "sync", { id = id, i = i, n = #teile, ks = s }, an) then
      return false
    end
  end
  return true
end

-- Nachliefern an genau einen Empfaenger: seit = neuestes t, das er von mir in diesem Modul hat (0 = nichts). Das eigene
-- Gesendet-Gedaechtnis zaehlt hier nicht (es gilt fuer die ganze Gilde), nur t > seit; dazu bei seit > 0 die Schluesselliste
-- (sync: er loescht, was ich nicht mehr teile).
local zuletztGeliefert = {}

local function Nachliefern(modul, an, seit)
  if not Gilde() or not Darf(modul) or type(an) ~= "string" or BinIch(an) then
    return
  end
  local sperre = modul .. "|" .. an
  local jetzt = Jetzt()
  if zuletztGeliefert[sperre] and jetzt - zuletztGeliefert[sperre] < NACHLIEFERN_SPERRE then
    return
  end
  zuletztGeliefert[sperre] = jetzt
  Abgleich(modul)                      -- erst der Gilde das Neueste, so tragen alle Eintraege ihr t
  local gesendet = Gesendet(modul) or {}
  seit = Zahl(seit) or 0
  local liste = SAMMLE[modul](false)
  local deckel = NACHLIEFERN[modul] or DECKEL[modul]
  local raus, ks = {}, {}
  for i = 1, math.min(#liste, DECKEL[modul]) do
    local e = liste[i]
    local alt = gesendet[e.k]
    e.t = e.t or (type(alt) == "table" and tonumber(alt.t)) or jetzt
    table.insert(ks, e.k)
    if (seit <= 0 or e.t > seit) and #raus < deckel then
      table.insert(raus, e)
    end
  end
  if seit > 0 then
    SendeSync(modul, ks, an)
  end
  SendeStapel(modul, "neu", raus, an)
end

-- ---------------------------------------------------------------------------
-- Empfangen
-- ---------------------------------------------------------------------------

local PRUEFE = {}

local function Zeit(v)
  local t, jetzt = Ganz(v), Jetzt()
  if not t or t < jetzt - ALTER or t > jetzt + ZUKUNFT then
    return nil
  end
  return math.min(t, jetzt)
end

function PRUEFE.preise(x)
  local k, p, t = ItemSchluessel(x.k), Ganz(x.p), Zeit(x.t)
  if k and p and p > 0 and p < 1e11 and t then
    return k, { p = p, t = t }
  end
end

function PRUEFE.rezepte(x)
  local k, b, t = ItemSchluessel(x.k), Ganz(x.b) or 0, Zeit(x.t)
  if k and b >= 0 and b < 100000 and t then
    return k, { b = b, n = Text(x.n, 40), c = Text(x.c, 120), t = t }
  end
end

local function Kt(v)
  v = Text(v, 32)
  if v and string.match(v, "^[%w%-_]+$") then
    return v
  end
  return nil
end

function PRUEFE.bestand(x)
  local k, m, t = ItemSchluessel(x.k), Ganz(x.m), Zeit(x.t)
  if k and m and m > 0 and m < 1e7 and t then
    return k, { m = m, t = t, kt = Kt(x.kt) }
  end
end

function PRUEFE.listen(x)
  local k, t, p = Text(x.k, 40), Zeit(x.t), Text(x.p, 600)
  if k and t and p and (x.a == "wagen" or x.a == "vorrat") and string.match(p, "^[%d:,]+$") then
    return k, { n = Text(x.n, 40) or "?", a = x.a, p = p, t = t }
  end
end

function PRUEFE.gold(x)
  local g, t = Ganz(x.g), Zeit(x.t)
  if x.k == "g" and g and g >= 0 and g < 1e13 and t then
    return "g", { g = g, t = t, kt = Kt(x.kt) }
  end
end

local function Ablage_(modul)
  local g = RH.Gilde
  if type(g) ~= "table" or type(g.Ablage) ~= "function" then
    return nil
  end
  local ok, a = pcall(g.Ablage, modul)
  if ok and type(a) == "table" then
    return a
  end
  return nil
end

local function Liste(daten)
  if type(daten) ~= "table" then
    return {}
  end
  if daten[1] ~= nil then
    return daten
  end
  return { daten }
end

local syncOffen = {}               -- [modul|absender] = { id, n, teile, zahl } (nur im Speicher)

local function Empfange(modul, absender, typ, daten)
  local g = RH.Gilde
  if type(g) ~= "table" or type(absender) ~= "string" or BinIch(absender) then
    return
  end
  local a = Ablage_(modul)
  local von = a and type(a[absender]) == "table" and a[absender] or {}
  if typ == "neu" then
    local zahl = 0
    for _ in pairs(von) do
      zahl = zahl + 1
    end
    for _, x in ipairs(Liste(daten)) do
      if type(x) == "table" then
        local k, e = PRUEFE[modul](x)
        if k and (von[k] or zahl < DECKEL[modul]) then
          if not von[k] then
            zahl = zahl + 1
          end
          if type(g.Lege) == "function" then
            pcall(g.Lege, modul, absender, k, e)
          end
        end
      end
    end
  elseif typ == "weg" then
    for _, x in ipairs(Liste(daten)) do
      local k = type(x) == "table" and Text(x.k, 40)
      if k and type(g.Entferne) == "function" then
        pcall(g.Entferne, modul, absender, k)
      end
    end
  elseif typ == "sync" then
    -- Teile sammeln; geloescht wird erst, wenn alle n Teile derselben id da sind. Unvollstaendig oder alte Form: nichts.
    if type(daten) ~= "table" then
      return
    end
    local id, i, n = Text(daten.id, 20), Ganz(daten.i), Ganz(daten.n)
    if not id or not i or not n or n < 1 or n > SYNC_TEILE or i < 1 or i > n then
      return
    end
    local schl = modul .. "|" .. absender
    local s = syncOffen[schl]
    if not s or s.id ~= id or s.n ~= n then
      s = { id = id, n = n, teile = {}, zahl = 0 }
      syncOffen[schl] = s
    end
    if not s.teile[i] then
      s.teile[i] = Text(daten.ks, SYNC_TEIL + 100) or ""
      s.zahl = s.zahl + 1
    end
    if s.zahl < s.n then
      return
    end
    syncOffen[schl] = nil
    local bleibt = {}
    for j = 1, s.n do
      for k in string.gmatch(s.teile[j] or "", "[^,]+") do
        bleibt[k] = true
      end
    end
    local raus = {}
    for k in pairs(von) do
      if not bleibt[k] then
        table.insert(raus, k)
      end
    end
    for _, k in ipairs(raus) do
      if type(g.Entferne) == "function" then
        pcall(g.Entferne, modul, absender, k)
      end
    end
  end
end

-- ---------------------------------------------------------------------------
-- Anzeige-API (nur Empfangenes, also die Daten der anderen; die eigenen stehen in den eigenen Bereichen)
-- ---------------------------------------------------------------------------

local function JeEintrag(modul, f)
  local a = Ablage_(modul)
  if not a then
    return
  end
  for wer, je in pairs(a) do
    if type(wer) == "string" and type(je) == "table" and not BinIch(wer) then
      for k, e in pairs(je) do
        if type(e) == "table" then
          f(wer, k, e)
        end
      end
    end
  end
end

-- { item, preis, t, wer, n } je Item: der juengste Preis (bei gleicher Zeit der billigere), n = Zahl der Melder. Neueste zuerst.
function GT.Preise()
  local je = {}
  JeEintrag("preise", function(wer, k, e)
    local item, p, t = tonumber(k), tonumber(e.p), tonumber(e.t) or 0
    if item and p then
      local x = je[item]
      if not x then
        x = { item = item, preis = p, t = t, wer = wer, n = 0 }
        je[item] = x
      elseif t > x.t or (t == x.t and p < x.preis) then
        x.preis, x.t, x.wer = p, t, wer
      end
      x.n = x.n + 1
    end
  end)
  local aus = {}
  for _, x in pairs(je) do
    table.insert(aus, x)
  end
  table.sort(aus, function(x, y)
    if x.t ~= y.t then
      return x.t > y.t
    end
    return x.item < y.item
  end)
  return aus
end

-- { item, beruf (Name in der Sprache des Clients), linie, wer = { Namen }, chars = { [Name] = "Charaktere" } } je Produkt.
function GT.Rezepte()
  local je = {}
  JeEintrag("rezepte", function(wer, k, e)
    local item = tonumber(k)
    if item then
      local x = je[item]
      local linie = tonumber(e.b) or 0
      if not x then
        x = { item = item, linie = linie, beruf = BERUF[linie] or e.n or "?", wer = {}, chars = {} }
        je[item] = x
      end
      table.insert(x.wer, wer)
      x.chars[wer] = e.c
    end
  end)
  local aus = {}
  for _, x in pairs(je) do
    table.sort(x.wer)
    table.insert(aus, x)
  end
  table.sort(aus, function(x, y)
    if x.beruf ~= y.beruf then
      return x.beruf < y.beruf
    end
    return x.item < y.item
  end)
  return aus
end

-- Kontoweite Module: je Kontokennung (kt, ohne kt der Absender selbst) nur der Absender mit dem juengsten Eintrag.
-- Liefert { [absender] = true } der zu zeigenden Absender.
local function JuengsteJeKonto(modul)
  local jeWer = {}
  JeEintrag(modul, function(wer, k, e)
    local x = jeWer[wer]
    if not x then
      x = { t = 0 }
      jeWer[wer] = x
    end
    x.t = math.max(x.t, tonumber(e.t) or 0)
    if type(e.kt) == "string" and e.kt ~= "" then
      x.kt = e.kt
    end
  end)
  local best = {}
  for wer, x in pairs(jeWer) do
    local konto = x.kt and ("kt:" .. x.kt) or ("wer:" .. wer)
    local b = best[konto]
    if not b or x.t > b.t or (x.t == b.t and wer < b.wer) then
      best[konto] = { wer = wer, t = x.t }
    end
  end
  local aus = {}
  for _, b in pairs(best) do
    aus[b.wer] = true
  end
  return aus
end

-- { item, gesamt, wer = { { name, menge, t } } } je Item, die groessten Mengen zuerst. Je Konto nur ein Absender.
function GT.Bestand()
  local je = {}
  local zeigen = JuengsteJeKonto("bestand")
  JeEintrag("bestand", function(wer, k, e)
    local item, m = tonumber(k), tonumber(e.m)
    if item and m and zeigen[wer] then
      local x = je[item]
      if not x then
        x = { item = item, gesamt = 0, wer = {} }
        je[item] = x
      end
      x.gesamt = x.gesamt + m
      table.insert(x.wer, { name = wer, menge = m, t = tonumber(e.t) or 0 })
    end
  end)
  local aus = {}
  for _, x in pairs(je) do
    table.sort(x.wer, function(a, b)
      if a.menge ~= b.menge then
        return a.menge > b.menge
      end
      return a.name < b.name
    end)
    table.insert(aus, x)
  end
  table.sort(aus, function(x, y)
    if x.gesamt ~= y.gesamt then
      return x.gesamt > y.gesamt
    end
    return x.item < y.item
  end)
  return aus
end

-- { wer, name, art, t, posten = { { item, fehlt } } } je Liste, neueste zuerst.
function GT.Listen()
  local aus = {}
  JeEintrag("listen", function(wer, k, e)
    local posten = {}
    for item, fehlt in string.gmatch(type(e.p) == "string" and e.p or "", "(%d+):(%d+)") do
      table.insert(posten, { item = tonumber(item), fehlt = tonumber(fehlt) })
    end
    if #posten > 0 then
      table.insert(aus, { wer = wer, id = k, name = e.n or "?", art = e.a, t = tonumber(e.t) or 0, posten = posten })
    end
  end)
  table.sort(aus, function(x, y)
    if x.t ~= y.t then
      return x.t > y.t
    end
    return x.wer < y.wer
  end)
  return aus
end

-- { wer, gold (Kupfer), t }, das meiste Gold zuerst. Je Konto nur ein Absender (der juengste).
function GT.Gold()
  local aus = {}
  local zeigen = JuengsteJeKonto("gold")
  JeEintrag("gold", function(wer, k, e)
    if k == "g" and tonumber(e.g) and zeigen[wer] then
      table.insert(aus, { wer = wer, gold = tonumber(e.g), t = tonumber(e.t) or 0 })
    end
  end)
  table.sort(aus, function(x, y)
    if x.gold ~= y.gold then
      return x.gold > y.gold
    end
    return x.wer < y.wer
  end)
  return aus
end

local function ItemText(item)
  local gb = RH.GB
  if item and type(gb) == "table" and type(gb.ItemName) == "function" then
    local ok, n = pcall(gb.ItemName, item)
    if ok and type(n) == "string" and n ~= "" then
      return n
    end
  end
  return "Item " .. tostring(item or "?")
end

-- Betrag nach der Geldregel (Kern.lua RH.Geld, D-G3), mit Muenzbildern: die Faelle stehen in der Freigabe im GROB-Fenster.
local function Betrag(kupfer)
  kupfer = tonumber(kupfer) or 0
  if type(RH.Geld) == "function" then
    local ok, s = pcall(RH.Geld, kupfer, "regel", true)
    if ok and type(s) == "string" then
      return s
    end
  end
  return tostring(math.floor(kupfer / 10000)) .. "g"
end

-- Zurueckgehaltene Schluessel eines Moduls laut Freigabe: { [tostring(k)] = true }.
local function Gehalten(modul)
  local f = RH.GildeFreigabe
  local aus = {}
  if type(f) ~= "table" or type(f.Zurueckgehalten) ~= "function" then
    return aus
  end
  local ok, liste = pcall(f.Zurueckgehalten)
  if ok and type(liste) == "table" then
    for _, x in ipairs(liste) do
      if type(x) == "table" and x.modul == modul and x.k ~= nil then
        aus[tostring(x.k)] = true
      end
    end
  end
  return aus
end

-- Was das Modul teilen wuerde (ohne Darf, ohne Deckel): fuer die Freigabe-Oberflaeche ("Fall fuer Fall").
-- Liste { k, text (kurz, Sprache des Clients), zurueck (bool), item (bei Item-Schluesseln) }; schluessel = k (alte Form).
-- Module: preise ("Item - Preis"), rezepte ("Item (Beruf)"), bestand ("Item x Menge"), listen ("Name (n Posten)"),
-- gold (je eigener Charakter des Realms: "Name: Gold").
function GT.Faelle(modul)
  local aus = {}
  local zurueck = Gehalten(modul)
  local function Dazu(k, text, item)
    k = tostring(k)
    table.insert(aus, { k = k, schluessel = k, text = text, zurueck = zurueck[k] == true, item = item })
  end
  if modul == "gold" then
    local namen = {}
    for name, z in pairs(BestandChars()) do
      if type(z.gold) == "table" and Zahl(z.gold.k) then
        table.insert(namen, name)
      end
    end
    table.sort(namen)
    local chars = BestandChars()
    for _, name in ipairs(namen) do
      Dazu(name, name .. ": " .. Betrag(math.floor(Zahl(chars[name].gold.k) / 10000) * 10000))
    end
    return aus
  end
  if not SAMMLE[modul] then
    return aus
  end
  local ok, liste = pcall(SAMMLE[modul], true)
  if not ok or type(liste) ~= "table" then
    return aus
  end
  for _, e in ipairs(liste) do
    local item = modul ~= "listen" and tonumber(e.k) or nil
    local text
    if modul == "preise" then
      text = ItemText(item) .. " - " .. Betrag(e.p)
    elseif modul == "rezepte" then
      text = ItemText(item) .. " (" .. (BERUF[e.b] or e.n or "?") .. ")"
    elseif modul == "bestand" then
      text = ItemText(item) .. " x" .. tostring(e.m)
    elseif modul == "listen" then
      local _, zahl = string.gsub(e.p or "", "[^,]+", "")
      text = tostring(e.n or "?") .. " (" .. zahl .. (DE and " Posten)" or (zahl == 1 and " item)" or " items)"))
    else
      text = tostring(e.k)
    end
    Dazu(e.k, text, item)
  end
  return aus
end

-- Sofort abgleichen (z. B. nach einer Aenderung in der Freigabe). Ohne Gilde oder Freigabe passiert nichts.
function GT.Jetzt()
  AbgleichAlle()
end

GT.MODULE = MODULE
GT.DECKEL = DECKEL

-- ---------------------------------------------------------------------------
-- Anmelden bei RH.Gilde und Zeitplan (RH.Spaeter, kein OnUpdate)
-- ---------------------------------------------------------------------------

local registriert = false

local function Registriere()
  if registriert then
    return true
  end
  local g = RH.Gilde
  if type(g) ~= "table" or type(g.Registriere) ~= "function" then
    return false
  end
  for _, m in ipairs(MODULE) do
    local modul = m
    local ok, err = pcall(g.Registriere, modul, {
      empfange = function(absender, typ, daten)
        RH.Sicher("GildeTeilen empfange " .. modul, Empfange, modul, absender, typ, daten)
      end,
      nachliefern = function(an, seit)
        RH.Sicher("GildeTeilen nachliefern " .. modul, Nachliefern, modul, an, seit)
      end,
    })
    if not ok then
      RH.Fehler("GildeTeilen Registriere", err)
    end
  end
  registriert = true
  return true
end

local geplant = false
local letzter = 0

local function Lauf()
  geplant = false
  if InCombatLockdown and InCombatLockdown() then
    geplant = true
    RH.Spaeter(30, Lauf)
    return
  end
  Registriere()
  letzter = GetTime()
  AbgleichAlle()
end

local function Plane(sekunden)
  if geplant then
    return
  end
  geplant = true
  local warte = math.max(sekunden or NACH_EREIGNIS, letzter + MIN_ABSTAND - GetTime())
  RH.Spaeter(math.max(1, warte), Lauf)
end

local function Takt()
  Plane(1)
  RH.Spaeter(TAKT, Takt)
end

-- Aenderungen in der Freigabe: die Freigabe schickt beim Ausschalten/Zurueckhalten den Widerruf, beim Ein-/Freigeben nichts.
-- Ausschalten: alles gilt als nicht gesendet. Zurueckhalten: der Fall gilt als nicht gesendet (kein "weg" hinterher noetig).
-- Danach ein baldiger Abgleich, der Wieder-Freigegebenes neu schickt. Gold: Faelle sind Charaktere, der Widerruf der Freigabe
-- (k = Charaktername) trifft den Schluessel "g" nicht – darum sofort die neue Summe senden (oder "weg", wenn keiner bleibt).
local function FreigabeGeaendert(art, modul, schluessel, an)
  if not DECKEL[modul] or art == "angabe" then
    return
  end
  local gesendet = Gilde() and Gesendet(modul)
  if gesendet and art == "fall" and modul == "gold" then
    Abgleich("gold")
    return
  end
  if gesendet and not an then
    if art == "modul" then
      for k in pairs(gesendet) do
        gesendet[k] = nil
      end
    elseif art == "fall" and schluessel ~= nil then
      gesendet[tostring(schluessel)] = nil
    end
  end
  Plane(3)
end

local beobachtet = false

local function BeobachteFreigabe()
  local f = RH.GildeFreigabe
  if beobachtet or type(f) ~= "table" or type(f.BeiAenderung) ~= "function" then
    return
  end
  beobachtet = true
  pcall(f.BeiAenderung, function(art, modul, schluessel, an)
    RH.Sicher("GildeTeilen Freigabe", FreigabeGeaendert, art, modul, schluessel, an)
  end)
end

GT._intern = { Abgleich = Abgleich, Nachliefern = Nachliefern, Empfange = Empfange, Sammle = SAMMLE, Gesendet = Gesendet,
  Registriere = Registriere, FreigabeGeaendert = FreigabeGeaendert }

Registriere()
BeobachteFreigabe()

if RH.Bei then
  RH.Bei("PLAYER_LOGIN", function()
    Registriere()
    BeobachteFreigabe()
    RH.Spaeter(45, Takt)
  end)
  local function Bald()
    Plane(NACH_EREIGNIS)
  end
  for _, e in ipairs({ "AUCTION_HOUSE_CLOSED", "BANKFRAME_CLOSED", "MAIL_CLOSED", "TRADE_SKILL_CLOSE", "PLAYER_MONEY",
    "BAG_UPDATE_DELAYED", "PLAYER_GUILD_UPDATE" }) do
    RH.Bei(e, Bald)
  end
end
