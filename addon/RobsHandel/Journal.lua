-- RobsHandel, Journal: zeichnet auf, was fuer das Aktivitaetsjournal des Handelsassistenten noetig ist.
--
-- Nur Aufzeichnen, nichts ausloesen: Das Addon hoert auf Ereignisse, die der Client von sich aus meldet (Betreten einer Zone
-- oder Instanz, eigener Angelauswurf, eigener Abbau, eigene Loot- und Muenzmeldungen im Chat, AFK, Abmelden), und schreibt
-- je Ereignis eine kurze Zeile in die eigenen SavedVariables (RobsHandelDB.journal). Fuer Runden fragt es keine Taschen ab, merkt sich
-- keine Positionen und stellt keine Anfragen ans Spiel. Runden, Zeitgrenzen, Werte und Zuordnung rechnet das Tool in Python.
--
-- Was eine Zeile traegt: nr (fortlaufend, gemeinsam mit den uebrigen Eintraegen), zeit, char, e (Art) und wenige Felder:
--   ein    Welt betreten (Login, Reload, Instanzwechsel): inst, typ, name, iid, zone, sub, login, reload
--   zone   neue Zone ohne Ladebildschirm: wie ein
--   aus    Abmelden oder Reload beginnt
--   afk    an = 1 oder 0
--   wurf   eigener Angelauswurf
--   abbau  eigener Abbau erfolgreich
--   loot   eigene Lootmeldung: l (Item aus dem Link), n (Menge), w ("l" erbeutet, "p" erhalten), q ("angel", "abbau" oder nichts)
--   geld   eigene Muenzmeldung: k (Kupfer), w ("allein" oder "anteil")
--   wurf, abbau, loot und geld tragen dazu zone und sub, so wie der Client sie in dem Moment meldet: Die Zone einer Runde ist
--   der Ort der Taetigkeit, nicht der Ort, an dem sie begann (ein Portal oder ein Flug meldet nicht immer eine neue Zone).
--   reset  Instanz zurueckgesetzt
--   geheim eine Meldung war fuer Addons nicht lesbar (hoechstens eine Zeile je Minute)
-- Versorgung, Stufe V0 (Buff-Beweise und gesehene Benutzungen, Abschnitt am Ende der Datei):
--   buffs   Stand der eigenen Buffs nach dem Laden und nach jedem Ladebildschirm: mit ("id,id,..."), api, iz
--   buff    ein Buff kam: s (Zauber), n (Name), d (Dauer), b (Nummer des Stapels), k und g (wie viele in diesem Stapel kamen
--           und gingen), mit (die uebrigen aktiven Buffs), v und w (Werte davor und danach: HP, Ruestung, Angriffskraft,
--           Staerke, Beweglichkeit, Ausdauer), eigen (1 = vom Charakter selbst oder seinem Begleiter gewirkt, 0 = von
--           jemand anderem; fehlt, wenn der Client keinen Urheber nennt)
--   buffweg ein Buff ging: s, n, r (Restdauer in Sekunden, -1 ohne Ablauf), b, tot = 1 wenn der Charakter dabei tot war
--   tod     der Charakter ist gestorben: mit (Buffs, die danach noch da sind), b
--   nutz    ein Verbrauchsgut aus den Taschen wurde benutzt: l (Item), s (Zauber), t (Stueck danach in den Taschen),
--           beleg ("h": genau dieses Item wurde in der Tasche oder auf der Aktionsleiste benutzt; "z": von den Items mit
--           diesem Zauber wurde genau dieses weniger). Wurden mehrere weniger, steht statt l kand ("id,id") und mehr = 1.
--           Wurde keines weniger, ist es keine Benutzung und es wird nichts geschrieben: Essen loest neben dem eigenen
--           Zauber oft den allgemeinen Zauber "Food" aus, den auch anderes Essen in den Taschen traegt.
--           (Vor dieser Fassung: ohne beleg, mehr = 1 wenn mehrere Items denselben Zauber tragen.)
-- Dafuer liest das Addon bei einer Taschenaenderung einmal je neuem Item den Zauber des Items und zaehlt die Items mit
-- Zauber (nur bei einer Taschenaenderung, nicht im Takt), und bei einer Aenderung der eigenen Buffs deren Liste. Buffs unter
-- einer Minute Dauer bleiben aussen vor.
-- Werte, die der Client als geheim kennzeichnet, werden nicht angefasst.

local NAME, RH = ...

local HOECHSTENS = 8000         -- so viele unquittierte Zeilen bleiben; darueber faellt der aelteste Block weg und wird gezaehlt
local BLOCK = 500
local ANGELN = { [7620] = true, [7731] = true, [7732] = true, [18248] = true, [33095] = true }
local BERGBAU = 2575

local letzterWurf, letzterAbbau = -1000, -1000
local lootQuelle, lootBis = nil, 0
local fensterSeitWurf = true
local letzteZone = nil
local warAfk = false
local letztesGeheim = -1000
local artVon = {}
local muster = nil
local neuerEinsatz = false      -- das gerade geschriebene Ereignis ist ein Auswurf oder ein neues Vorkommen (Einsatz, unten)

local function Klar(v)
  if v == nil then
    return nil
  end
  if issecretvalue then
    local ok, geheim = pcall(issecretvalue, v)
    if ok and geheim then
      return nil
    end
  end
  return v
end

-- Was seit dem Laden aufgezeichnet wurde, nur fuer die Anzeige in der Leiste (Leiste.lua). Runden und Werte rechnet das Tool.
-- abbau zaehlt Schlaege, vorkommen die Vorkommen (mehrere Schlaege kurz hintereinander sind eines).
RH.zaehler = { seit = time(), wurf = 0, abbau = 0, vorkommen = 0, stueck = 0, kupfer = 0 }

local function Zaehle(e, t)
  local z = RH.zaehler
  if e == "wurf" or e == "abbau" then
    z[e] = z[e] + 1
    if e == "abbau" and neuerEinsatz then
      z.vorkommen = (z.vorkommen or 0) + 1
    end
  elseif e == "loot" then
    z.stueck = z.stueck + (tonumber(t.n) or 1)
  elseif e == "geld" then
    z.kupfer = z.kupfer + (tonumber(t.k) or 0)
  end
end

-- ---------------------------------------------------------------------------
-- Laufende Runde, nur fuer die Anzeige in der Leiste. Dieselben Grenzen wie handel\auswertung\journal.py (ANGEL_PAUSE,
-- BERGBAU_PAUSE, Rueckkehr in den Dungeon, drei Einsaetze der anderen Taetigkeit, wobei die Schlaege an einem Vorkommen einer sind
-- (VORKOMMEN)), aber vereinfacht: ohne Abzug von AFK
-- und Offline-Zeit und ohne Korrekturen. Die gueltigen Runden mit Werten rechnet das Tool aus den aufgezeichneten Zeilen.
-- Die Runde liegt in RobsHandelDB.runde und uebersteht so ein /reload.
-- ---------------------------------------------------------------------------

local PAUSE = { angeln = 600, bergbau = 900 }
local ZURUECK = 1800
local FREMD = 3                 -- so viele Einsaetze der anderen Taetigkeit (Auswuerfe, Vorkommen) in Folge beginnen eine neue Runde
local VORKOMMEN = 10            -- Abbau-Schlaege mit hoechstens so viel Abstand sind ein Vorkommen (der Client meldet jeden Schlag)

local TAETIG = { wurf = true, abbau = true, loot = true, geld = true }

-- Ist dieses Ereignis ein neuer Einsatz (ein Auswurf oder ein neues Vorkommen) oder nur der naechste Schlag am selben Vorkommen?
-- Dieselbe Regel wie handel\auswertung\journal.py (einsaetze, VORKOMMEN). Gesetzt in Schreib, gelesen von Zaehle und Runde.
local vorherE, vorherZeit = nil, -1000

local function Einsatz(e, jetzt)
  if e ~= "wurf" and e ~= "abbau" then
    return false
  end
  local neu = not (e == "abbau" and vorherE == "abbau" and jetzt - vorherZeit <= VORKOMMEN)
  vorherE, vorherZeit = e, jetzt
  return neu
end

-- ---------------------------------------------------------------------------
-- Kurzrunden (S22): in der Liste der Runden (Bereich Aktivitaeten, Tooltip der Leiste, /rh runden) standardmaessig ausgeblendet,
-- ausser es war etwas Wertvolles dabei. Sie zaehlen weiter in allen Summen. Die Regel rechnet das Programm
-- (handel\auswertung\aktivitaet.kurzrunde, mit Item-Qualitaet) und liefert sie als runden[].kurz (1 oder 0); fehlt das Feld (aelteres
-- Paket), gilt hier dieselbe Regel ohne die Qualitaet. Die Wahl "alle anzeigen" steht in RobsHandelDB.kurzrundenZeigen.
-- ---------------------------------------------------------------------------

local KURZ_S = 60               -- kuerzer als so viele Sekunden
local KURZ_WERT = 20000         -- und Ertrag (Beute geschaetzt plus Muenzen) hoechstens 2 g

function RH.RundeKurz(x)
  if type(x) ~= "table" then
    return false
  end
  if x.kurz ~= nil then
    return x.kurz == 1 or x.kurz == true
  end
  local dauer = tonumber(x.dauer) or 0
  return dauer < KURZ_S and (tonumber(x.wert) or 0) + (tonumber(x.muenzen) or 0) <= KURZ_WERT
end

function RH.KurzrundenZeigen()
  return type(RobsHandelDB) == "table" and RobsHandelDB.kurzrundenZeigen == true
end

function RH.SetzeKurzrundenZeigen(an)
  if type(RobsHandelDB) == "table" then
    RobsHandelDB.kurzrundenZeigen = an and true or nil
  end
end

-- Die Runden einer Liste, die die Anzeige zeigt, und wie viele Kurzrunden ausgeblendet sind. Nur Anzeige: Summen rechnen mit allen.
function RH.SichtbareRunden(liste)
  local aus, weg = {}, 0
  local alle = RH.KurzrundenZeigen()
  for i = 1, #(liste or {}) do
    local x = liste[i]
    if type(x) == "table" then
      if not alle and RH.RundeKurz(x) then
        weg = weg + 1
      else
        table.insert(aus, x)
      end
    end
  end
  return aus, weg
end

-- Zone und Unterzone, wie der Client sie jetzt meldet (nil, wenn er sie nicht nennt oder sie geheim ist).
local function Hier()
  local zone, sub
  if GetRealZoneText then
    local ok, z = pcall(GetRealZoneText)
    zone = ok and Klar(z) or nil
  end
  if GetSubZoneText then
    local ok, s = pcall(GetSubZoneText)
    sub = ok and Klar(s) or nil
  end
  return zone, sub
end

-- Zaehlt ein Ereignis der Runde in seiner Zone (r.zonen: { { z = Zone, n = Zahl } } in der Reihenfolge des ersten Auftretens).
local function ZaehleZone(r, zone)
  if type(zone) ~= "string" or zone == "" then
    return
  end
  r.zonen = r.zonen or {}
  for _, x in ipairs(r.zonen) do
    if x.z == zone then
      x.n = x.n + 1
      return
    end
  end
  table.insert(r.zonen, { z = zone, n = 1 })
end

-- Zone der Runde nach derselben Regel wie das Tool (handel\auswertung\journal.py): die Zone mit den meisten Ereignissen,
-- bei Gleichstand die zuerst gesehene. Gibt (zone, zweite Zone, Anteil der zweiten in Prozent) zurueck; ein Dungeon-Run
-- heisst wie die Instanz. nil, solange kein Ereignis eine Zone trug.
function RH.RundeZone(r)
  r = r or RH.runde
  if type(r) ~= "table" then
    return nil
  end
  if r.art == "dungeon" then
    return r.name
  end
  if type(r.zonen) ~= "table" then
    return nil
  end
  local erste, zweite, summe = nil, nil, 0
  for _, x in ipairs(r.zonen) do
    summe = summe + x.n
    if not erste or x.n > erste.n then
      zweite, erste = erste, x
    elseif not zweite or x.n > zweite.n then
      zweite = x
    end
  end
  if not erste then
    return nil
  end
  if zweite then
    return erste.z, zweite.z, math.floor(zweite.n * 100 / summe + 0.5)
  end
  return erste.z
end

local function NeueRunde(art, name)
  local r = { art = art, name = name, beginn = time(), letzte = time(), eigen = time(), wurf = 0, abbau = 0, stueck = 0, kupfer = 0, items = {} }
  RH.runde = r
  if type(RobsHandelDB) == "table" then
    RobsHandelDB.runde = r
  end
  return r
end

-- Laeuft die Runde noch? Ein Dungeon-Run auch dann, wenn Rob gerade draussen ist und binnen 30 Minuten zurueckkommen kann.
function RH.RundeLaeuft(r)
  r = r or RH.runde
  if type(r) ~= "table" then
    return false
  end
  if r.art == "dungeon" then
    return not r.draussen or time() - r.draussen <= ZURUECK
  end
  return time() - (r.eigen or r.letzte or 0) <= (PAUSE[r.art] or 600)     -- die Pause zaehlt ab dem letzten eigenen Ereignis
end

-- Ungefaehre Dauer in Sekunden: bis jetzt, solange die Runde laeuft, sonst bis zur letzten Aktivitaet.
function RH.RundeDauer(r)
  local ende = r.letzte or r.beginn
  if RH.RundeLaeuft(r) and not r.draussen then
    ende = time()
  end
  return math.max(0, ende - (r.beginn or ende))
end

-- Schaetzwert der Beute zum Normalpreis aus der Liste des Tools (vor Provision). Gibt Kupfer und die Stueck ohne Preis zurueck.
function RH.RundeWert(r)
  local wert, ohne = 0, 0
  local preise = RH.daten and RH.daten.tooltip or {}
  for id, n in pairs(r.items or {}) do
    local p = preise[id]
    if type(p) == "table" and (p.n or 0) > 0 then
      wert = wert + p.n * n
    else
      ohne = ohne + n
    end
  end
  return wert, ohne
end

local HERKUNFT = { angel = "angeln", abbau = "bergbau" }

-- Zaehlt ein Auswurf- oder Abbau-Ereignis in x (Runde oder ihr Nebenfund-Teil).
local function ZaehleEinsatz(x, e, t, jetzt)
  x[e] = (x[e] or 0) + 1
  if e == "abbau" and (neuerEinsatz or (x.vorkommen or 0) == 0) then
    x.vorkommen = (x.vorkommen or 0) + 1
  end
  x.letzte = jetzt
  ZaehleZone(x, t.zone)
end

-- Nebenfunde am Ende einer Runde im Freien (r.nf: Einsaetze der anderen Taetigkeit seit dem letzten eigenen Ereignis) gehoeren zur
-- naechsten Runde, wenn die alte endet (Pause) oder die andere Taetigkeit bleibt (FREMD Einsaetze): Regel wie journal.py
-- (_abspalten). Gibt die neue Runde aus ihnen zurueck, oder nil, wenn es keine gibt oder auch ihre Pause abgelaufen ist.
local function AusNebenfund(r, jetzt)
  local nf = type(r) == "table" and r.nf or nil
  if type(nf) ~= "table" or (nf.einsaetze or 0) == 0 or jetzt - (nf.letzte or 0) > (PAUSE[nf.art] or 600) then
    return nil
  end
  local n = NeueRunde(nf.art)
  n.beginn, n.letzte, n.eigen = nf.beginn, nf.letzte, nf.letzte
  n.wurf, n.abbau, n.vorkommen, n.stueck, n.items, n.zonen = nf.wurf or 0, nf.abbau or 0, nf.vorkommen, nf.stueck or 0, nf.items or {}, nf.zonen
  return n
end

local function Runde(e, t)
  local r = RH.runde
  local jetzt = time()
  if e == "ein" or e == "zone" then
    if t.inst == 1 and (t.typ == "party" or t.typ == "raid") then
      if r and r.art == "dungeon" and r.name == t.name and RH.RundeLaeuft(r) then
        r.draussen = nil                   -- zurueck im selben Run
      else
        NeueRunde("dungeon", t.name)
      end
    elseif r and r.art == "dungeon" and not r.draussen then
      r.draussen = jetzt
      r.letzte = jetzt
    end
    return
  end
  if e == "reset" then
    if r and r.art == "dungeon" then
      r.draussen = jetzt - ZURUECK - 1     -- zurueckgesetzt: Der naechste Eintritt ist ein neuer Run
    end
    return
  end
  local imRun = r ~= nil and r.art == "dungeon" and not r.draussen
  if e == "wurf" or e == "abbau" then
    local art = "bergbau"
    if e == "wurf" then
      art = "angeln"
    end
    if imRun then
      ZaehleEinsatz(r, e, t, jetzt)
      return
    end
    if r and r.art ~= "dungeon" and not RH.RundeLaeuft(r) then
      r = AusNebenfund(r, jetzt) or r      -- die alte Runde ist zu Ende: ihre Nebenfunde am Ende beginnen die naechste
    end
    if not r or r.art == "dungeon" or not RH.RundeLaeuft(r) then
      r = NeueRunde(art)
    end
    if r.art == art then
      r.nf, r.eigen = nil, jetzt
      ZaehleEinsatz(r, e, t, jetzt)
    else
      -- Nebenfund: zaehlt in der Runde und, fuer einen spaeteren Wechsel, in r.nf. Ein einzelnes Vorkommen mitten im Angeln bleibt
      -- Nebenfund; der dritte Einsatz in Folge (die Schlaege an einem Vorkommen sind einer) beginnt die neue Runde ab dem ersten.
      local nf = r.nf
      if type(nf) ~= "table" then
        nf = { art = art, beginn = jetzt, letzte = jetzt, wurf = 0, abbau = 0, stueck = 0, items = {}, einsaetze = 0 }
        r.nf = nf
      end
      if neuerEinsatz then
        nf.einsaetze = (nf.einsaetze or 0) + 1
      end
      ZaehleEinsatz(nf, e, t, jetzt)
      ZaehleEinsatz(r, e, t, jetzt)
      if nf.einsaetze >= FREMD then
        AusNebenfund(r, jetzt)
      end
    end
    return
  end
  if not imRun and r and r.art ~= "dungeon" and not RH.RundeLaeuft(r) then
    r = AusNebenfund(r, jetzt) or r        -- Beute eines Vorkommens nach dem Ende der Angelrunde gehoert zur neuen Runde
  end
  if not r or not RH.RundeLaeuft(r) or (r.art == "dungeon" and r.draussen) then
    return
  end
  if e == "loot" then
    if not imRun and not t.q then
      return                               -- im Freien zaehlt nur, was aus Fang oder Abbau stammt
    end
    local id = tonumber(string.match(tostring(t.l), "^(%d+)"))
    local n = tonumber(t.n) or 1
    local ziele = { r }
    if not imRun then
      if HERKUNFT[t.q] == r.art then
        r.nf, r.eigen = nil, jetzt          -- eigene Beute: kein Nebenfund am Ende
      elseif type(r.nf) == "table" then
        table.insert(ziele, r.nf)           -- Beute des Nebenfunds geht bei einem Wechsel mit
      end
    end
    for _, x in ipairs(ziele) do
      x.items = x.items or {}
      if id then
        x.items[id] = (x.items[id] or 0) + n
      end
      x.stueck = (x.stueck or 0) + n
      x.letzte = jetzt
      ZaehleZone(x, t.zone)
    end
  elseif e == "geld" and imRun then
    r.kupfer = (r.kupfer or 0) + (tonumber(t.k) or 0)
    r.letzte = jetzt
  end
end

local function Schreib(e, t)
  local db = RobsHandelDB
  if type(db) ~= "table" or type(db.journal) ~= "table" then
    return
  end
  t = t or {}
  if TAETIG[e] and t.zone == nil then
    local sub
    t.zone, sub = Hier()                   -- der Ort der Taetigkeit, gelesen im Moment des Ereignisses
    if sub ~= "" then
      t.sub = sub                          -- leere Unterzone nicht schreiben (das Tool liest fehlend wie leer)
    end
  end
  if e == "wurf" or e == "abbau" then
    neuerEinsatz = Einsatz(e, time())
  end
  Zaehle(e, t)
  local ok, fehler = pcall(Runde, e, t)    -- die Anzeige darf das Aufzeichnen nie stoeren
  if not ok then
    RH.Fehler("Laufende Runde", fehler)
  end
  if RH.AktualisiereLeiste then
    RH.AktualisiereLeiste()
  end
  db.nr = (db.nr or 0) + 1
  t.nr = db.nr
  t.art = "j"
  t.e = e
  t.zeit = time()
  t.char = RH.Name()
  local j = db.journal
  j[#j + 1] = t
  if #j > HOECHSTENS then
    -- Ein sehr langer Abend ohne Abgleich: den aeltesten Block verwerfen und die Luecke mit Umfang festhalten.
    local bleibt = {}
    for i = BLOCK + 1, #j do
      bleibt[#bleibt + 1] = j[i]
    end
    db.journalVerworfen = (db.journalVerworfen or 0) + BLOCK
    db.journalVerworfenBis = j[BLOCK] and j[BLOCK].nr or db.journalVerworfenBis
    db.journal = bleibt
  end
end

local function Zaubername(id)
  if C_Spell and C_Spell.GetSpellName then
    local ok, n = pcall(C_Spell.GetSpellName, id)
    if ok then
      return Klar(n)
    end
  elseif GetSpellInfo then
    local ok, n = pcall(GetSpellInfo, id)
    if ok then
      return Klar(n)
    end
  end
  return nil
end

-- "wurf" fuer Angeln, "abbau" fuer Bergbau, sonst nil. Hoehere Raenge tragen denselben Namen wie der erste Rang.
local function ArtDesZaubers(id)
  if type(id) ~= "number" then
    return nil
  end
  local a = artVon[id]
  if a == nil then
    a = false
    if ANGELN[id] then
      a = "wurf"
    elseif id == BERGBAU then
      a = "abbau"
    else
      local n = Zaubername(id)
      if type(n) == "string" then
        if n == Zaubername(BERGBAU) then
          a = "abbau"
        elseif n == Zaubername(7620) then
          a = "wurf"
        end
      end
    end
    artVon[id] = a
  end
  return a or nil
end

-- Macht aus einer Textvorlage des Clients ("You receive loot: %sx%d.") ein Suchmuster.
local function Muster(vorlage)
  if type(vorlage) ~= "string" or vorlage == "" then
    return nil
  end
  local m = string.gsub(vorlage, "%%%d+%$", "%%")
  m = string.gsub(m, "([%^%$%(%)%.%[%]%*%+%-%?])", "%%%1")
  m = string.gsub(m, "%%s", "(.+)")
  m = string.gsub(m, "%%d", "(%%d+)")
  return "^" .. m .. "$"
end

local function Teilmuster(vorlage)
  local m = Muster(vorlage)
  if not m then
    return nil
  end
  return string.sub(m, 2, -2)
end

local function BaueMuster()
  muster = {
    loot = {
      { Muster(LOOT_ITEM_SELF_MULTIPLE), "l" },
      { Muster(LOOT_ITEM_SELF), "l" },
      { Muster(LOOT_ITEM_PUSHED_SELF_MULTIPLE), "p" },
      { Muster(LOOT_ITEM_PUSHED_SELF), "p" },
    },
    anteil = Muster(LOOT_MONEY_SPLIT),
    allein = Muster(YOU_LOOT_MONEY),
    gold = Teilmuster(GOLD_AMOUNT),
    silber = Teilmuster(SILVER_AMOUNT),
    kupfer = Teilmuster(COPPER_AMOUNT),
    reset = Muster(INSTANCE_RESET_SUCCESS),
  }
end

local function Geheim(was)
  if GetTime() - letztesGeheim > 60 then
    letztesGeheim = GetTime()
    Schreib("geheim", { was = was })
  end
end

local function Ort(e, t)
  t = t or {}
  local drin, typ = false, nil
  if IsInInstance then
    local ok, a, b = pcall(IsInInstance)
    if ok then
      drin, typ = Klar(a), Klar(b)
    end
  end
  t.inst = drin and 1 or 0
  t.typ = typ
  if drin and GetInstanceInfo then
    local ok, name, _, _, _, _, _, _, iid = pcall(GetInstanceInfo)
    if ok then
      t.name = Klar(name)
      t.iid = Klar(iid)
    end
  end
  if GetRealZoneText then
    t.zone = Klar(GetRealZoneText())
  end
  if GetSubZoneText then
    t.sub = Klar(GetSubZoneText())
  end
  letzteZone = t.zone
  Schreib(e, t)
end

RH.Bei("ADDON_LOADED", function(name)
  if name ~= NAME then
    return
  end
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return
  end
  if type(db.journal) ~= "table" then
    db.journal = {}
  end
  -- Die laufende Runde von vor dem /reload weiterfuehren.
  if type(db.runde) == "table" and type(db.runde.items) == "table" and db.runde.beginn then
    RH.runde = db.runde
  else
    db.runde = nil
  end
  -- Was das Tool quittiert hat, wird geloescht (wie bei den uebrigen Eintraegen in Kern.lua).
  local quittung = RH.quittungGilt and (tonumber(RH.daten and RH.daten.quittung) or 0) or 0   -- nur bei passender Generation (B6b)
  if quittung > 0 and quittung <= (db.nr or 0) then
    local bleibt = {}
    for i = 1, #db.journal do
      local e = db.journal[i]
      if type(e) == "table" and (e.nr or 0) > quittung then
        bleibt[#bleibt + 1] = e
      end
    end
    db.journal = bleibt
  end
end)

RH.Bei("PLAYER_ENTERING_WORLD", function(erstesLogin, neuLaden)
  Ort("ein", { login = Klar(erstesLogin) and 1 or 0, reload = Klar(neuLaden) and 1 or 0 })
end)

RH.Bei("ZONE_CHANGED_NEW_AREA", function()
  if UnitOnTaxi then
    local ok, flug = pcall(UnitOnTaxi, "player")
    if ok and Klar(flug) then
      return                        -- die Zone nach der Landung meldet das naechste Ereignis
    end
  end
  local zone = GetRealZoneText and Klar(GetRealZoneText()) or nil
  if zone ~= letzteZone then
    Ort("zone")
  end
end)

RH.Bei("PLAYER_LOGOUT", function()
  Schreib("aus")
end)

RH.Bei("PLAYER_FLAGS_CHANGED", function(einheit)
  if Klar(einheit) ~= "player" or not UnitIsAFK then
    return
  end
  local wert = Klar(UnitIsAFK("player"))
  if wert == nil then
    return
  end
  local afk = wert and true or false
  if afk ~= warAfk then
    warAfk = afk
    Schreib("afk", { an = afk and 1 or 0 })
  end
end)

RH.Bei("UNIT_SPELLCAST_CHANNEL_START", function(einheit, _, zauber)
  if Klar(einheit) ~= "player" then
    return
  end
  if ArtDesZaubers(Klar(zauber)) == "wurf" then
    letzterWurf = GetTime()
    fensterSeitWurf = false
    Schreib("wurf")
  end
end)

RH.Bei("UNIT_SPELLCAST_SUCCEEDED", function(einheit, _, zauber)
  if Klar(einheit) ~= "player" then
    return
  end
  if ArtDesZaubers(Klar(zauber)) == "abbau" then
    letzterAbbau = GetTime()
    Schreib("abbau")
  end
  if RH.ItemBenutzt then
    local ok, fehler = pcall(RH.ItemBenutzt, Klar(zauber))
    if not ok then
      RH.Fehler("Benutzung", fehler)
    end
  end
end)

-- Woher ein Lootfenster stammt: Abbau, wenn unmittelbar davor abgebaut wurde; Angeln, wenn der Client es so nennt oder
-- kurz davor ausgeworfen wurde. Alles andere bleibt ohne Herkunft.
local letztesFenster = -1000

local function Lootfenster()
  local jetzt = GetTime()
  if jetzt - letztesFenster < 1.5 then
    return                          -- LOOT_READY und LOOT_OPENED melden dasselbe Fenster
  end
  letztesFenster = jetzt
  local angelfenster = not fensterSeitWurf and jetzt - letzterWurf < 32
  fensterSeitWurf = true
  lootQuelle = nil
  if jetzt - letzterAbbau < 4 then
    lootQuelle = "abbau"
  else
    local angel = nil
    if IsFishingLoot then
      local ok, wert = pcall(IsFishingLoot)
      if ok then
        angel = Klar(wert)
      end
    end
    if angel or (angel == nil and angelfenster) then
      lootQuelle = "angel"
    end
  end
  lootBis = jetzt + 20
end

RH.Bei("LOOT_OPENED", Lootfenster)
RH.Bei("LOOT_READY", Lootfenster)

RH.Bei("LOOT_CLOSED", function()
  lootBis = GetTime() + 2       -- Chatmeldungen kommen manchmal kurz nach dem Schliessen
end)

RH.Bei("CHAT_MSG_LOOT", function(text)
  text = Klar(text)
  if type(text) ~= "string" then
    Geheim("loot")
    return
  end
  if not muster then
    BaueMuster()
  end
  for i = 1, #muster.loot do
    local m = muster.loot[i]
    if m[1] then
      local a, b = string.match(text, m[1])
      if a then
        local link = string.match(text, "|Hitem:([%d:%-]+)|h")
        if link then
          local jetzt = GetTime()
          local q = nil
          if jetzt - letzterAbbau < 4 then
            q = "abbau"                 -- unmittelbar nach einem Abbau, auch ohne Lootfenster (schnelles Pluendern)
          elseif jetzt <= lootBis then
            q = lootQuelle
          elseif fensterSeitWurf == false and jetzt - letzterWurf < 32 then
            q = "angel"                 -- seit dem Auswurf kam kein Lootfenster-Ereignis: der Fang selbst
          end
          Schreib("loot", { l = link, n = tonumber(b) or 1, w = m[2], q = q })
        end
        return
      end
    end
  end
end)

RH.Bei("CHAT_MSG_MONEY", function(text)
  text = Klar(text)
  if type(text) ~= "string" then
    Geheim("geld")
    return
  end
  if not muster then
    BaueMuster()
  end
  local w = nil
  if muster.anteil and string.match(text, muster.anteil) then
    w = "anteil"
  elseif muster.allein and string.match(text, muster.allein) then
    w = "allein"
  end
  if not w then
    return
  end
  local function teil(m)
    return m and tonumber(string.match(text, m) or "") or 0
  end
  local k = teil(muster.gold) * 10000 + teil(muster.silber) * 100 + teil(muster.kupfer)
  if k > 0 then
    Schreib("geld", { k = k, w = w })
  end
end)

RH.Bei("CHAT_MSG_SYSTEM", function(text)
  text = Klar(text)
  if type(text) ~= "string" then
    return
  end
  if not muster then
    BaueMuster()
  end
  if muster.reset then
    local name = string.match(text, muster.reset)
    if name then
      Schreib("reset", { name = name })
    end
  end
end)

-- ---------------------------------------------------------------------------
-- Versorgung, Stufe V0: Buff-Beweise und gesehene Benutzungen
-- ---------------------------------------------------------------------------
-- Nur Aufzeichnen. Ob zwei Buffs stapeln, sich ueberschreiben, im Raid halten oder den Tod ueberstehen, rechnet das Tool
-- aus diesen Zeilen (handel\auswertung\buffbeweis.py).

local KURZ = 60                 -- Buffs mit kuerzerer Dauer (Procs, Heilungen ueber Zeit) werden nicht aufgezeichnet
local buffAlt = nil             -- [Zauber] = { n = Name, bis = Ablauf nach GetTime(), d = Dauer }
local werteAlt = nil
local buffFaellig = false
local nachLaden = false
local warTot = false
local itemZauber = {}           -- [Zauber] = { [Item] = true }
local itemZaubername = {}       -- [Name des Zaubers] = { [Item] = true }, falls der Client keine Zaubernummer nennt
local itemGeprueft = {}         -- [Item] = true
local mitZauber = {}            -- [Item] = Stueck beim letzten Zaehlen (false: noch nie gezaehlt), nur Items mit Zauber
local weniger = {}              -- [Item] = GetTime(), als die Zahl zuletzt sank
local benutzt = nil             -- { id = Item, um = GetTime() }: zuletzt in der Tasche oder auf der Leiste benutzt
local HAKEN = 10                -- so lange gilt eine solche Benutzung fuer den ersten passenden Zauber (Zauberzeit, Ziel waehlen)
local BLICKE = { 0.6, 2, 3 }    -- nach so vielen Sekunden (nacheinander) wird nachgesehen, ob ein Item weniger wurde
local auraApi, itemApi = "keine", 0

local function Zahl(f, ...)
  if type(f) ~= "function" then
    return nil
  end
  local ok, a, b = pcall(f, ...)
  if not ok then
    return nil
  end
  return Klar(a), Klar(b)
end

local function Werte()
  local hp = Zahl(UnitHealthMax, "player")
  local _, ruestung = Zahl(UnitArmor, "player")
  local ap
  if UnitAttackPower then
    local ok, basis, plus, minus = pcall(UnitAttackPower, "player")
    if ok and type(Klar(basis)) == "number" then
      ap = basis + (Klar(plus) or 0) + (Klar(minus) or 0)
    end
  end
  local teile = { hp or "", ruestung or "", ap or "" }
  for i = 1, 3 do
    local _, wert = Zahl(UnitStat, "player", i)
    teile[#teile + 1] = wert or ""
  end
  return table.concat(teile, ",")
end

-- Wer hat den Buff gewirkt? 1 = der Charakter selbst (auch Items und Essen) oder sein Begleiter, 0 = jemand anderes, nil =
-- unbekannt. Nur sourceUnit zaehlt: isFromPlayerOrPlayerPet heisst "von irgendeinem Spieler", das traefe auch fremde Segen.
local EIGEN = { player = true, pet = true, vehicle = true }

local function Urheber(quelle)
  if type(quelle) ~= "string" or quelle == "" then
    return nil
  end
  if EIGEN[quelle] then
    return 1
  end
  -- Ein anderes Kuerzel ("raid3", "party1pet") kann auch der Charakter selbst sein. Nur eine lesbare Antwort zaehlt; ist sie
  -- geheim oder fehlt UnitIsUnit, bleibt der Urheber unbekannt (nil), nie "fremd".
  if type(UnitIsUnit) ~= "function" then
    return nil
  end
  local unbekannt = false
  for _, ich in ipairs({ "player", "pet" }) do
    local ok, gleich = pcall(UnitIsUnit, quelle, ich)
    if ok then
      gleich = Klar(gleich)
    else
      gleich = nil
    end
    if gleich == true then
      return 1
    elseif gleich ~= false then
      unbekannt = true                     -- geheim, Fehler oder keine Antwort
    end
  end
  if unbekannt then
    return nil
  end
  return 0
end

-- Gibt (Tabelle, vollstaendig) zurueck. vollstaendig = false, wenn der Client einen Wert nicht herausgibt.
local function LiesBuffs()
  local aus = {}
  local A = C_UnitAuras
  for i = 1, 40 do
    local name, dauer, ablauf, zauber, quelle
    if A and A.GetAuraDataByIndex then
      auraApi = "C_UnitAuras"
      local ok, d = pcall(A.GetAuraDataByIndex, "player", i, "HELPFUL")
      if not ok or not d then
        break
      end
      name, dauer, ablauf, zauber, quelle = Klar(d.name), Klar(d.duration), Klar(d.expirationTime), Klar(d.spellId), Klar(d.sourceUnit)
    elseif UnitBuff then
      auraApi = "UnitBuff"
      local ok, n, _, _, _, d, e, q, _, _, z = pcall(UnitBuff, "player", i)
      if not ok or not n then
        break
      end
      name, dauer, ablauf, zauber, quelle = Klar(n), Klar(d), Klar(e), Klar(z), Klar(q)
    else
      return aus, false
    end
    if type(zauber) ~= "number" or type(name) ~= "string" then
      return aus, false
    end
    dauer = type(dauer) == "number" and dauer or 0
    if dauer == 0 or dauer >= KURZ then
      aus[zauber] = { n = name, d = math.floor(dauer + 0.5), bis = type(ablauf) == "number" and ablauf or 0, eigen = Urheber(quelle) }
    end
  end
  return aus, true
end

local function Liste(buffs, ausser)
  local ids = {}
  for id in pairs(buffs) do
    if id ~= ausser then
      ids[#ids + 1] = id
    end
  end
  table.sort(ids)
  return table.concat(ids, ",")
end

local function BuffStand()
  buffFaellig = false
  local neu, ganz = LiesBuffs()
  if not ganz then
    if auraApi ~= "keine" then
      Geheim("buff")
    end
    return
  end
  local werte = Werte()
  local tot = false
  if UnitIsDeadOrGhost then
    tot = Klar(UnitIsDeadOrGhost("player")) and true or false
  end
  local jetzt = GetTime()
  local stapel = ((RobsHandelDB and RobsHandelDB.nr) or 0) + 1
  if buffAlt == nil then
    nachLaden = false
    buffAlt, werteAlt, warTot = neu, werte, tot
    Schreib("buffs", { mit = Liste(neu), api = auraApi, iz = itemApi })
    return
  end
  local kamen, gingen = {}, {}
  for id in pairs(neu) do
    if not buffAlt[id] then
      kamen[#kamen + 1] = id
    end
  end
  for id in pairs(buffAlt) do
    if not neu[id] then
      gingen[#gingen + 1] = id
    end
  end
  table.sort(kamen)
  table.sort(gingen)
  for _, id in ipairs(gingen) do
    local a = buffAlt[id]
    local rest = -1
    if a.bis > 0 then
      rest = math.floor(a.bis - jetzt + 0.5)
    end
    Schreib("buffweg", { s = id, n = a.n, r = rest, b = stapel, tot = tot and 1 or nil })
  end
  for _, id in ipairs(kamen) do
    local b = neu[id]
    Schreib("buff", { s = id, n = b.n, d = b.d, b = stapel, k = #kamen, g = #gingen, mit = Liste(neu, id), v = werteAlt, w = werte, eigen = b.eigen })
  end
  if tot and not warTot then
    Schreib("tod", { mit = Liste(neu), b = stapel })
  end
  if nachLaden then
    nachLaden = false
    Schreib("buffs", { mit = Liste(neu), api = auraApi, iz = itemApi, b = stapel })
  end
  buffAlt, werteAlt, warTot = neu, werte, tot
end

local function BuffsPruefen()
  if not buffFaellig then
    buffFaellig = true
    RH.Spaeter(0.4, BuffStand)
  end
end

RH.Bei("UNIT_AURA", function(einheit)
  if Klar(einheit) == "player" then
    BuffsPruefen()
  end
end)

RH.Bei("PLAYER_DEAD", BuffsPruefen)

-- Werte ohne Buffwechsel aktuell halten, damit "davor" nicht von einem Ausruestungswechsel stammt.
RH.Bei("PLAYER_EQUIPMENT_CHANGED", function()
  RH.Spaeter(0.4, function()
    if buffAlt ~= nil and not buffFaellig then
      werteAlt = Werte()
    end
  end)
end)

-- Welcher Zauber gehoert zu welchem Verbrauchsgut in den Taschen? Je Item wird das einmal nachgesehen.
local function ItemZauber(id)
  local f = (C_Item and C_Item.GetItemSpell) or GetItemSpell
  if type(f) ~= "function" then
    return nil
  end
  itemApi = 1
  local ok, name, zauber = pcall(f, id)
  if not ok then
    return nil
  end
  return Klar(name), Klar(zauber)
end

local function Merke(schluessel, tabelle, id)
  tabelle[schluessel] = tabelle[schluessel] or {}
  tabelle[schluessel][id] = true
  if mitZauber[id] == nil then
    mitZauber[id] = false
  end
end

-- Stueck eines Items in den Taschen, Ladungen mitgezaehlt (ein Stein mit drei Ladungen zaehlt drei).
local function Stueck(id)
  local f = (C_Item and C_Item.GetItemCount) or GetItemCount
  local n = Zahl(f, id, false, true)
  if type(n) == "number" then
    return n
  end
  return nil
end

-- Bei jeder Taschenaenderung: Welches Item mit Zauber wurde weniger?
local function ZaehleMitZauber()
  local jetzt = GetTime()
  for id, alt in pairs(mitZauber) do
    local n = Stueck(id)
    if n then
      if alt and n < alt then
        weniger[id] = jetzt
      end
      mitZauber[id] = n
    end
  end
end

local function LiesTaschen()
  local C = C_Container
  local plaetze = (C and C.GetContainerNumSlots) or GetContainerNumSlots
  local itemIn = (C and C.GetContainerItemID) or GetContainerItemID
  local sofort = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
  if type(plaetze) ~= "function" or type(itemIn) ~= "function" or type(sofort) ~= "function" then
    return
  end
  for tasche = 0, 5 do
    local ok, n = pcall(plaetze, tasche)
    n = ok and tonumber(Klar(n)) or 0
    for platz = 1, n do
      local ok2, id = pcall(itemIn, tasche, platz)
      id = ok2 and Klar(id) or nil
      if type(id) == "number" and not itemGeprueft[id] then
        local ok3, _, _, _, _, _, klasse = pcall(sofort, id)
        if ok3 and Klar(klasse) == 0 then
          local name, zauber = ItemZauber(id)
          if type(zauber) == "number" then
            Merke(zauber, itemZauber, id)
            itemGeprueft[id] = true
          elseif type(name) == "string" then
            Merke(name, itemZaubername, id)
            itemGeprueft[id] = true
          end                              -- sonst: Itemdaten noch nicht geladen, beim naechsten Mal wieder
        elseif ok3 then
          itemGeprueft[id] = true
        end
      end
    end
  end
  ZaehleMitZauber()
end

RH.Bei("BAG_UPDATE_DELAYED", function()
  local ok, fehler = pcall(LiesTaschen)
  if not ok then
    RH.Fehler("Taschen lesen", fehler)
  end
end)

RH.Bei("PLAYER_ENTERING_WORLD", function()
  pcall(LiesTaschen)
  nachLaden = true
  BuffsPruefen()
end)

-- Welches Item wurde gerade benutzt? Nur beobachten (hooksecurefunc laeuft nach dem Aufruf und aendert nichts): ein Klick auf
-- ein Item in der Tasche oder auf ein Item auf der Aktionsleiste. Makros (/use) sieht das nicht; dann entscheidet die Zahl.
local function MerkeBenutzt(id)
  id = Klar(id)
  if type(id) == "number" then
    benutzt = { id = id, um = GetTime() }
  end
end

local function NachTasche(tasche, platz)
  if MerchantFrame and MerchantFrame.IsShown then
    local ok, offen = pcall(MerchantFrame.IsShown, MerchantFrame)
    if ok and Klar(offen) then
      return                               -- beim Haendler verkauft ein Klick, er benutzt nichts
    end
  end
  local f = (C_Container and C_Container.GetContainerItemID) or GetContainerItemID
  if type(f) == "function" then
    local ok, id = pcall(f, Klar(tasche), Klar(platz))
    if ok then
      MerkeBenutzt(id)
    end
  end
end

local function NachLeiste(feld)
  if type(GetActionInfo) == "function" then
    local ok, art, id = pcall(GetActionInfo, Klar(feld))
    if ok and Klar(art) == "item" then
      MerkeBenutzt(id)
    end
  end
end

local function HakeBenutzen()
  if not hooksecurefunc then
    return
  end
  if C_Container and type(C_Container.UseContainerItem) == "function" then
    hooksecurefunc(C_Container, "UseContainerItem", function(...)
      RH.Sicher("Benutzung Tasche", NachTasche, ...)
    end)
  elseif type(_G.UseContainerItem) == "function" then
    hooksecurefunc("UseContainerItem", function(...)
      RH.Sicher("Benutzung Tasche", NachTasche, ...)
    end)
  end
  if type(_G.UseAction) == "function" then
    hooksecurefunc("UseAction", function(...)
      RH.Sicher("Benutzung Leiste", NachLeiste, ...)
    end)
  end
end

RH.Bei("PLAYER_LOGIN", function()
  RH.Sicher("Benutzung Haken", HakeBenutzen)
end)

-- Aufgerufen bei jedem eigenen, gelungenen Zauber (oben, UNIT_SPELLCAST_SUCCEEDED). Welches Item dazu gehoert, sagt die
-- Zuordnung Zauber -> Item allein nicht (Essen loest zusaetzlich den allgemeinen Zauber "Food" aus, den anderes Essen in den
-- Taschen traegt). Es gilt: zuerst die beobachtete Benutzung (Tasche, Leiste; bis HAKEN Sekunden vor dem Zauber, fuer den ersten
-- passenden Zauber), sonst das eine Item, das weniger wurde (nachgesehen nach 0,6, 2,6 und 5,6 Sekunden). Wurde keines weniger,
-- wird nichts geschrieben; wurden mehrere weniger, eine Zeile ohne Item (kand, mehr = 1). Geraten wird nicht.
function RH.ItemBenutzt(zauber)
  if type(zauber) ~= "number" then
    return
  end
  local menge = itemZauber[zauber]
  if not menge then
    local name = Zaubername(zauber)
    if type(name) == "string" then
      menge = itemZaubername[name]
    end
  end
  if not menge then
    return
  end
  local um = GetTime()
  local ids, vorher = {}, {}
  for id in pairs(menge) do
    ids[#ids + 1] = id
    vorher[id] = Stueck(id)
  end
  table.sort(ids)
  local haken = nil
  if benutzt and um - benutzt.um <= HAKEN and menge[benutzt.id] then
    haken = benutzt.id
    benutzt = nil                          -- gilt nur fuer diesen einen Zauber
  end
  local function Entscheide(blick)
    local id, beleg = haken, "h"
    if not id then
      local gesunken = {}
      for _, x in ipairs(ids) do
        local n = Stueck(x)
        if (n and vorher[x] and n < vorher[x]) or (weniger[x] and weniger[x] >= um - 1) then
          gesunken[#gesunken + 1] = x
        end
      end
      if #gesunken > 1 then
        Schreib("nutz", { s = zauber, kand = table.concat(gesunken, ","), mehr = 1 })
        return
      elseif #gesunken == 1 then
        id, beleg = gesunken[1], "z"
      elseif BLICKE[blick + 1] then
        RH.Spaeter(BLICKE[blick + 1], function()
          Entscheide(blick + 1)            -- die Taschen melden sich manchmal spaeter (Verzoegerung)
        end)
        return
      else
        return                             -- nichts wurde weniger: keine Benutzung eines dieser Items
      end
    end
    local zaehle = (C_Item and C_Item.GetItemCount) or GetItemCount
    Schreib("nutz", { l = id, s = zauber, t = Zahl(zaehle, id), beleg = beleg })
  end
  RH.Spaeter(BLICKE[1], function()
    Entscheide(1)
  end)
end
