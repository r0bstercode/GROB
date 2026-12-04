-- RobsHandel, Berufe: gelernte Rezepte und Berufsraenge des eigenen Charakters (Schritt VT7b, statt FojjiCore).
--
-- Nur Aufzeichnen, nichts ausloesen: Das Addon liest das Berufsfenster, wenn Rob es oeffnet oder der Client meldet, dass sich
-- die Liste geaendert hat. Es setzt keine Filter, klappt nichts auf und oeffnet kein Fenster. Beim Login (und wenn sich
-- Fertigkeiten aendern) liest es die Raenge aller Berufe, auch der Sammelberufe, Kochen, Angeln und Erste Hilfe.
--
-- Ablage (Zustand, wird ueberschrieben):
--   RobsHandelDB.berufe[<Charaktername>][<Beruf, wie der Client ihn nennt>] = {
--     linie   Kennung der Fertigkeit (sprachunabhaengig, z. B. 164 Schmiedekunst); fehlt, wenn der Client keine nennt
--     rang, max, zeit       Rang, Hoechstrang, wann gelesen
--     rezepte               Liste { zauber, name, item, min, max, farbe, zutaten = { {item, menge}, ... }, offen = 1 }
--                           offen = 1: nicht alle Zutaten kamen an; dann bleibt die letzte volle Lesung des Rezepts stehen
--     rzeit                 wann das Berufsfenster zuletzt gelesen wurde
--     voll = 1|0            1 nur, wenn diese Lesung sicher alle gelernten Rezepte enthielt (kein Filter, nichts eingeklappt,
--                           alle Daten da). Bei 0 wird die alte Liste nur ergaenzt, nie gekuerzt.
--     vzeit                 wann zuletzt eine volle Lesung gelang
--     api                   "neu" (C_TradeSkillUI), "alt" (GetTradeSkill...) oder "craft" (GetCraft...)
--   }
--   RobsHandelDB.berufeWer[<Charaktername>] = { vorname, realm, realmRoh, guid, zeit, raenge, spez, spezZeit }
--     vorname/realmRoh/guid ergeben den Schluessel, unter dem FojjiCore denselben Charakter fuehrt ("Vorname-Realm-GUIDende");
--     so zaehlt das Programm Rezepte aus beiden Quellen nicht doppelt. raenge: wann die Raenge zuletzt gelesen wurden.
--     spez: Liste der Zauber der Spezialisierungen (SPEZ unten), die der Charakter kennt, aufsteigend; leer = er hat keine.
--     spezZeit: wann das geprueft wurde. Beide fehlen, solange der Client keine Abfrage dafuer hat (dann weiss es niemand).
-- Fremde Berufsfenster (verlinkt, Gilde, NPC) werden nicht gelesen. Im Kampf wird nichts gelesen, erst danach.

local NAME, RH = ...

local HOECHSTENS = 1500           -- Rezepte je Beruf
local ZUTATEN_HOECHSTENS = 12
local WARTEN = 1.0                -- Sekunden nach dem letzten Ereignis, bevor das Fenster gelesen wird

-- Fertigkeiten, die als Beruf gelten (Kennung der Fertigkeit im Spiel, sprachunabhaengig; dieselbe Liste wie LINIE in
-- handel\sammler\eigen_rezepte.py): Schmiedekunst 164, Lederverarbeitung 165, Alchemie 171, Kraeuterkunde 182, Kochen 185,
-- Bergbau 186, Schneiderei 197, Ingenieurskunst 202, Verzauberkunst 333, Angeln 356, Kuerschnerei 393, Erste Hilfe 129, Gifte 40.
local LINIEN = { [164] = true, [165] = true, [171] = true, [182] = true, [185] = true, [186] = true, [197] = true,
  [202] = true, [333] = true, [356] = true, [393] = true, [129] = true, [40] = true }

-- Spezialisierungen je Beruf: die Zauber, die der Charakter mit der Spezialisierung lernt. Aus den Spieldaten des Clients
-- (Build 1.60.1.71139, gelesen am 04.12.2026 von handel\sammler\spieldaten.py, spezialisierungen()): Zauber, die ein Rezept als
-- Gegenstand verlangt (ItemSparse.RequiredAbility) und die selbst eine Faehigkeit des Berufs sind (SkillLineAbility). Schneiderei
-- hat in diesem Client keine. Das Programm braucht nur die Zauber, die Namen kennt es aus den Spieldaten.
local SPEZ = {
  [164] = { 9787, 9788, 17039, 17040, 17041 },   -- Schmiedekunst: Waffen-, Ruestungsschmied, Schwert-, Hammer-, Axtschmiedemeister
  [165] = { 10656, 10658, 10660 },               -- Lederverarbeitung: Drachenschuppen-, Elementar-, Stammeslederer
  [202] = { 20219, 20222 },                      -- Ingenieurskunst: Gnomen-, Gobliningenieur
}

-- Schwierigkeit eines Rezepts als Farbe, wie das Spiel die Zeile einfaerbt. Die alten Schnittstellen nennen sie als Text
-- (skillType von GetTradeSkillInfo, craftType von GetCraftInfo), die neue als Zahl aus Enum.TradeskillRelativeDifficulty.
local FARBE_TEXT = { difficult = "red", optimal = "orange", medium = "yellow", easy = "green", trivial = "grey" }
local FARBE_ENUM = { Optimal = "orange", Medium = "yellow", Easy = "green", Trivial = "grey" }
local FARBE_ZAHL = { [0] = "orange", [1] = "yellow", [2] = "green", [3] = "grey" }   -- Werte laut Doku, falls Enum fehlt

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

local function Zahl(v)
  v = Klar(v)
  if type(v) == "number" then
    return v
  end
  return nil
end

local function Text(v)
  v = Klar(v)
  if type(v) == "string" and v ~= "" then
    return v
  end
  return nil
end

-- Erste Kennung eines Links der Art art. Ein Link sieht so aus: "|cffffffff|Hitem:2592::::|h[Wool Cloth]|h|r", ein Rezept
-- "|Henchant:<Zauber>|h[...]|h"; manche Funktionen geben nur den inneren Teil ("item:2592:...") zurueck.
local function KennungAusLink(link, art)
  link = Text(link)
  if not link then
    return nil
  end
  local kennung = string.match(link, "|H" .. art .. ":(%d+)") or string.match(link, "^" .. art .. ":(%d+)")
  return tonumber(kennung)
end

local function ItemAusLink(link)
  return KennungAusLink(link, "item")
end

-- Zauber eines Rezepts: Rezeptlinks sind "enchant:<Zauber>", gelegentlich auch Zauberlinks "spell:<Zauber>".
local function ZauberAusLink(link)
  return KennungAusLink(link, "enchant") or KennungAusLink(link, "spell")
end

local function Pack(...)
  return { n = select("#", ...), ... }
end

local function Farbe(v)
  v = Klar(v)
  if type(v) == "string" then
    return FARBE_TEXT[v]
  end
  if type(v) ~= "number" then
    return nil
  end
  local e = Enum and Enum.TradeskillRelativeDifficulty
  if type(e) == "table" then
    for name, farbe in pairs(FARBE_ENUM) do
      if e[name] == v then
        return farbe
      end
    end
  end
  return FARBE_ZAHL[v]
end

-- Ruft eine Funktion des Clients, die es nicht in jedem Client gibt. Fehlt sie oder wirft sie einen Fehler, kommt nil.
local function Frage(f, ...)
  if type(f) ~= "function" then
    return nil
  end
  local p = Pack(pcall(f, ...))
  if not p[1] then
    return nil
  end
  return unpack(p, 2, p.n)
end

-- ---------------------------------------------------------------------------
-- Ablage
-- ---------------------------------------------------------------------------

local function GuidEnde()
  local guid = UnitGUID and Text(UnitGUID("player"))
  if not guid then
    return nil
  end
  return string.match(guid, "([^%-]+)$")
end

local function Ablage()
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  local name = RH.Name()
  if type(name) ~= "string" or name == "" then
    return nil
  end
  if type(db.berufe) ~= "table" then
    db.berufe = {}
  end
  if type(db.berufeWer) ~= "table" then
    db.berufeWer = {}
  end
  if type(db.berufe[name]) ~= "table" then
    db.berufe[name] = {}
  end
  local wer = db.berufeWer[name]
  if type(wer) ~= "table" then
    wer = {}
    db.berufeWer[name] = wer
  end
  local vorname = Text(UnitName("player"))
  if vorname then
    wer.vorname = vorname
  end
  local roh = GetRealmName and Klar(GetRealmName())
  if type(roh) == "string" then
    wer.realmRoh = roh
  end
  wer.realm = RH.Realm()
  local g = GuidEnde()
  if g then
    wer.guid = g
  end
  wer.zeit = time()
  return db.berufe[name], wer
end

-- Kennung der Fertigkeit zu einem Berufsnamen, ueber die Berufsliste des Clients (nicht ueber Texte im Addon).
local function LinieZuName(beruf)
  if not (GetProfessions and GetProfessionInfo) then
    return nil
  end
  local p = Pack(GetProfessions())
  for i = 1, p.n do
    local idx = p[i]
    if type(idx) == "number" then
      local t = Pack(GetProfessionInfo(idx))
      if Text(t[1]) == beruf and LINIEN[Zahl(t[7]) or 0] then
        return t[7]
      end
    end
  end
  return nil
end

-- ---------------------------------------------------------------------------
-- Raenge aller Berufe (beim Login und wenn sich Fertigkeiten aendern)
-- ---------------------------------------------------------------------------

local function Raenge()
  local ablage, wer = Ablage()
  if not ablage then
    return
  end
  local gefunden = {}
  local n = 0
  local function Nimm(beruf, linie, rang, hoechst)
    beruf = Text(beruf)
    if not beruf or gefunden[beruf] then
      return
    end
    gefunden[beruf] = true
    n = n + 1
    local e = ablage[beruf]
    if type(e) ~= "table" then
      e = {}
      ablage[beruf] = e
    end
    if linie then
      e.linie = linie
    end
    if Zahl(rang) then
      e.rang = Zahl(rang)
    end
    if Zahl(hoechst) then
      e.max = Zahl(hoechst)
    end
    e.zeit = time()
  end
  -- 1. GetProfessions: Haupt- und Nebenberufe; GetProfessionInfo nennt Name (1.), Rang (3.), Hoechstrang (4.) und die Kennung
  --    der Fertigkeit (7. Rueckgabe)
  if GetProfessions and GetProfessionInfo then
    local p = Pack(GetProfessions())
    for i = 1, p.n do
      local idx = p[i]
      if type(idx) == "number" then
        local t = Pack(GetProfessionInfo(idx))
        local linie = Zahl(t[7])
        if linie and LINIEN[linie] then
          Nimm(t[1], linie, t[3], t[4])
        end
      end
    end
  end
  -- 2. C_SkillInfo: die Fertigkeitsliste des Charakters mit Kennung (skillID), fuer Clients ohne GetProfessions
  if C_SkillInfo and C_SkillInfo.GetNumSkillLines and C_SkillInfo.GetSkillLineInfo then
    for i = 1, (C_SkillInfo.GetNumSkillLines() or 0) do
      local s = C_SkillInfo.GetSkillLineInfo(i)
      if type(s) == "table" and not s.isHeader then
        local linie = Zahl(s.skillID)
        if linie and LINIEN[linie] then
          Nimm(s.name, linie, s.rank, s.maxRank)
        end
      end
    end
  end
  -- 3. Alte Fertigkeitsliste ohne Kennung: nur fuer Berufe, deren Fenster schon einmal gelesen wurde (sonst unbekannt, ob Beruf)
  if n == 0 and GetNumSkillLines and GetSkillLineInfo then
    for i = 1, (GetNumSkillLines() or 0) do
      local t = Pack(GetSkillLineInfo(i))
      local name = Text(t[1])
      if name and not t[2] and type(ablage[name]) == "table" and type(ablage[name].rezepte) == "table" then
        Nimm(name, nil, t[4], t[7])
      end
    end
  end
  if n > 0 then
    wer.raenge = time()
  end
end

-- ---------------------------------------------------------------------------
-- Spezialisierungen (beim Login und wenn sich die Zauber aendern): IsPlayerSpell, sonst IsSpellKnown, nur Abfragen
-- ---------------------------------------------------------------------------

local function Spezialisierungen()
  if type(IsPlayerSpell) ~= "function" and type(IsSpellKnown) ~= "function" then
    return                                -- keine Abfrage im Client: spez bleibt, wie es war
  end
  local _, wer = Ablage()
  if not wer then
    return
  end
  local aus = {}
  for _, liste in pairs(SPEZ) do
    for _, zauber in ipairs(liste) do
      if Klar(Frage(IsPlayerSpell, zauber)) or Klar(Frage(IsSpellKnown, zauber)) then
        aus[#aus + 1] = zauber
      end
    end
  end
  table.sort(aus)
  wer.spez = aus
  wer.spezZeit = time()
end

-- ---------------------------------------------------------------------------
-- Berufsfenster lesen
-- ---------------------------------------------------------------------------

-- Aufbau: Fuer jede der drei Schnittstellen des Clients gibt es einen Leser, eine Tabelle mit denselben Zugriffsfunktionen.
-- Eine gemeinsame Schleife (Lies) baut daraus die Rezeptliste, Merke legt sie nach den Regeln im Dateikopf ab.
--   leser.api             "neu" (C_TradeSkillUI), "alt" (GetTradeSkill...) oder "craft" (GetCraft...)
--   leser.Eigenes()       true nur, wenn das offene Fenster ein eigener Beruf ist und seine Daten geladen sind
--   leser.Beruf()         name, linie, rang, max
--   leser.Gefiltert()     true, wenn eine Einstellung des Fensters (Filter, Suche, "nur herstellbar") Rezepte ausblenden kann
--   leser.Zeilen()        Zahl der Zeilen
--   leser.Zeile(i)        art, z: art "rezept", "kopf" (aufgeklappte Kopfzeile), "zu" (eingeklappte Kopfzeile),
--                         "weg" (kein gelerntes Rezept) oder "fehlt" (Daten noch nicht da); z = { name, zauber, item, min, max,
--                         farbe } und was der Leser selbst fuer die Zutaten braucht
--   leser.Zutaten(i, z)   Zahl der Zutaten (nil: unbekannt)
--   leser.Zutat(i, j, z)  item, menge der j-ten Zutat
-- Keiner der Leser setzt Filter, klappt etwas auf oder waehlt eine Zeile aus: nur Abfragen.

-- Zeigt eine Filterliste des alten Fensters alles? Eintrag 0 steht fuer "alle"; ist er aus, zaehlt, ob jeder einzelne Eintrag
-- (1 bis Zahl der Namen aus liste) an ist. Fehlt die Abfrage im Client, gibt es diesen Filter nicht.
local function ZeigtAlles(abfrage, liste)
  if type(abfrage) ~= "function" then
    return true
  end
  if Frage(abfrage, 0) then
    return true
  end
  if type(liste) ~= "function" then
    return false
  end
  local namen = Pack(pcall(liste))
  if not namen[1] or namen.n < 2 then
    return false
  end
  for k = 1, namen.n - 1 do
    if not Frage(abfrage, k) then
      return false
    end
  end
  return true
end

-- Haekchen im Fenster (z. B. "nur mit Material"), nur gelesen. f ist der Rahmen oder nil, wenn der Client ihn nicht hat.
local function Angehakt(f)
  if type(f) ~= "table" or type(f.GetChecked) ~= "function" then
    return false
  end
  local ok, an = pcall(f.GetChecked, f)
  return ok and Klar(an) and true or false
end

-- Ist das offene Fenster das eines anderen (Chatlink, Gilde, NPC)? Fragt jede Abfrage, die der Client hat.
local function FremdesFenster()
  local t = C_TradeSkillUI
  if type(t) == "table" and (Frage(t.IsTradeSkillLinked) or Frage(t.IsTradeSkillGuild) or Frage(t.IsNPCCrafting)) then
    return true
  end
  return Frage(IsTradeSkillLinked) and true or false
end

-- Kennung zum Berufsnamen: aus der Schnittstelle, wenn sie einen bekannten Beruf nennt, sonst ueber die Berufsliste.
local function Linie(name, ...)
  for i = 1, select("#", ...) do
    local k = Zahl((select(i, ...)))
    if k and LINIEN[k] then
      return k
    end
  end
  return name and LinieZuName(name) or nil
end

-- 1. Neue Schnittstelle C_TradeSkillUI. GetAllRecipeIDs liefert laut Doku alle Rezepte des Berufs, gelernte und ungelernte, und
--    beachtet keine Filter; gelernt sind die mit recipeInfo.learned. Zutaten, Produkt und Menge aus GetRecipeSchematic; fehlt die,
--    aus den Einzelabfragen (GetRecipeItemLink, GetRecipeNumReagents, ...), soweit der Client sie hat.
local function NeuerLeser()
  local t = C_TradeSkillUI
  if type(t) ~= "table" or type(t.GetAllRecipeIDs) ~= "function" or type(t.GetRecipeInfo) ~= "function" then
    return nil
  end
  local L = { api = "neu" }
  local ids = {}

  function L.Eigenes()
    if type(t.IsTradeSkillReady) == "function" and not Klar(t.IsTradeSkillReady()) then
      return false                        -- Daten noch nicht geladen; TRADE_SKILL_UPDATE folgt
    end
    if Frage(t.IsDataSourceChanging) then
      return false
    end
    return not FremdesFenster()
  end

  function L.Beruf()
    local info = Frage(t.GetBaseProfessionInfo)
    if type(info) ~= "table" or not Text(info.professionName) then
      info = Frage(t.GetChildProfessionInfo)
    end
    if type(info) == "table" and Text(info.professionName) then
      local name = Text(info.professionName)
      return name, Linie(name, info.professionID, info.parentProfessionID), info.skillLevel, info.maxSkillLevel
    end
    local name, rang, hoechst = Frage(GetTradeSkillLine)
    name = Text(name)
    if name == "UNKNOWN" then
      name = nil
    end
    return name, Linie(name), rang, hoechst
  end

  function L.Gefiltert()
    return false                          -- GetAllRecipeIDs beachtet keine Filter
  end

  function L.Zeilen()
    local liste = t.GetAllRecipeIDs()
    ids = type(liste) == "table" and liste or {}
    return #ids
  end

  -- Grundzutaten aus dem Schema: Plaetze anderer Art (wahlweise Zutaten) und nicht verlangte Plaetze zaehlen nicht.
  local function Plaetze(schema)
    if type(schema.reagentSlotSchematics) ~= "table" then
      return nil
    end
    local grund = Enum and Enum.CraftingReagentType and Enum.CraftingReagentType.Basic
    local aus = {}
    for _, platz in ipairs(schema.reagentSlotSchematics) do
      if type(platz) == "table" and not (grund and platz.reagentType ~= nil and platz.reagentType ~= grund) and platz.required ~= false then
        aus[#aus + 1] = platz
      end
    end
    return aus
  end

  function L.Zeile(i)
    local id = Zahl(ids[i])
    if not id then
      return "fehlt"
    end
    local info = t.GetRecipeInfo(id)
    if type(info) ~= "table" then
      return "fehlt"
    end
    if info.learned == false or info.isDummyRecipe or info.isGatheringRecipe or info.isSalvageRecipe then
      return "weg"
    end
    if info.learned ~= true then
      return "fehlt"                      -- unklar, ob gelernt
    end
    local z = { id = id, name = info.name, zauber = Zahl(info.recipeID) or id, farbe = Farbe(info.relativeDifficulty) }
    local schema = Frage(t.GetRecipeSchematic, id, false)
    if type(schema) == "table" then
      z.item, z.min, z.max = schema.outputItemID, schema.quantityMin, schema.quantityMax
      z.plaetze = Plaetze(schema)
    end
    if not Zahl(z.item) then
      z.item = ItemAusLink(Frage(t.GetRecipeItemLink, id))
    end
    if not Zahl(z.min) then
      z.min, z.max = Frage(t.GetRecipeNumItemsProduced, id)
    end
    return "rezept", z
  end

  function L.Zutaten(_, z)
    if z.plaetze then
      return #z.plaetze
    end
    return Zahl(Frage(t.GetRecipeNumReagents, z.id))
  end

  function L.Zutat(_, j, z)
    if z.plaetze then
      local platz = z.plaetze[j]
      local erste = type(platz.reagents) == "table" and platz.reagents[1]
      return type(erste) == "table" and erste.itemID or nil, platz.quantityRequired
    end
    local _, _, menge = Frage(t.GetRecipeReagentInfo, z.id, j)
    return ItemAusLink(Frage(t.GetRecipeReagentItemLink, z.id, j)), menge
  end

  return L
end

-- 2. Alte Schnittstelle GetTradeSkill...: eine Zeilenliste mit Kopfzeilen, so wie das Fenster sie gerade zeigt. Eingeklappte
--    Kopfzeilen und gesetzte Filter verbergen Rezepte, dann ist die Lesung nicht vollstaendig.
local function AlterLeser()
  if type(GetNumTradeSkills) ~= "function" or type(GetTradeSkillInfo) ~= "function" or type(GetTradeSkillLine) ~= "function" then
    return nil
  end
  local L = { api = "alt" }

  function L.Eigenes()
    local name = Text(GetTradeSkillLine())
    if not name or name == "UNKNOWN" then
      return false                        -- kein Berufsfenster offen
    end
    return not FremdesFenster()
  end

  function L.Beruf()
    local name, rang, hoechst = GetTradeSkillLine()
    name = Text(name)
    return name, Linie(name), rang, hoechst
  end

  function L.Gefiltert()
    if not ZeigtAlles(GetTradeSkillSubClassFilter, GetTradeSkillSubClasses) then
      return true
    end
    if not ZeigtAlles(GetTradeSkillInvSlotFilter, GetTradeSkillInvSlots) then
      return true
    end
    if Text(Frage(GetTradeSkillItemNameFilter)) then
      return true
    end
    local von, bis = Frage(GetTradeSkillItemLevelFilter)
    if (Zahl(von) or 0) > 0 or (Zahl(bis) or 0) > 0 then
      return true
    end
    return Angehakt(TradeSkillFrameAvailableFilterCheckButton)
  end

  function L.Zeilen()
    return Zahl(GetNumTradeSkills()) or 0
  end

  function L.Zeile(i)
    local name, art, _, aufgeklappt = GetTradeSkillInfo(i)
    art = Text(art)
    if art == "header" or art == "subheader" then
      return Klar(aufgeklappt) and "kopf" or "zu"
    end
    if not art or not Text(name) then
      return "fehlt"
    end
    local link = Frage(GetTradeSkillItemLink, i)
    local z = { name = name, farbe = Farbe(art), item = ItemAusLink(link) }
    z.zauber = ZauberAusLink(Frage(GetTradeSkillRecipeLink, i)) or ZauberAusLink(link)
    z.min, z.max = Frage(GetTradeSkillNumMade, i)
    return "rezept", z
  end

  function L.Zutaten(i)
    return Zahl(Frage(GetTradeSkillNumReagents, i))
  end

  function L.Zutat(i, j)
    local _, _, menge = Frage(GetTradeSkillReagentInfo, i, j)
    return ItemAusLink(Frage(GetTradeSkillReagentItemLink, i, j)), menge
  end

  return L
end

-- 3. Altes Verzauberungsfenster GetCraft.... Dasselbe Fenster dient Jaegern zum Abrichten von Tieren; das hat laut Doku keinen
--    anzeigbaren Fertigkeitsnamen (GetCraftDisplaySkillLine gibt nil) und wird nicht gelesen. Verzauberungen haben meist kein
--    Item: GetCraftItemLink gibt dann einen Rezeptlink (enchant:<Zauber>).
local function CraftLeser()
  if type(GetNumCrafts) ~= "function" or type(GetCraftInfo) ~= "function" or type(GetCraftDisplaySkillLine) ~= "function" then
    return nil
  end
  local L = { api = "craft" }

  function L.Eigenes()
    return Text(GetCraftDisplaySkillLine()) ~= nil and not FremdesFenster()
  end

  function L.Beruf()
    local name, rang, hoechst = GetCraftDisplaySkillLine()
    name = Text(name)
    return name, Linie(name), rang, hoechst
  end

  function L.Gefiltert()
    if not ZeigtAlles(GetCraftFilter, GetCraftSlots) then
      return true
    end
    if Text(Frage(GetCraftItemNameFilter)) then
      return true
    end
    return Angehakt(CraftFrameAvailableFilterCheckButton)
  end

  function L.Zeilen()
    return Zahl(GetNumCrafts()) or 0
  end

  function L.Zeile(i)
    local name, _, art, _, aufgeklappt = GetCraftInfo(i)
    art = Text(art)
    if art == "header" then
      return Klar(aufgeklappt) and "kopf" or "zu"
    end
    if not art or not Text(name) then
      return "fehlt"
    end
    local link = Frage(GetCraftItemLink, i)
    local z = { name = name, farbe = Farbe(art), item = ItemAusLink(link) }
    z.zauber = ZauberAusLink(link) or ZauberAusLink(Frage(GetCraftRecipeLink, i))
    z.min, z.max = Frage(GetCraftNumMade, i)
    return "rezept", z
  end

  function L.Zutaten(i)
    return Zahl(Frage(GetCraftNumReagents, i))
  end

  function L.Zutat(i, j)
    local _, _, menge = Frage(GetCraftReagentInfo, i, j)
    return ItemAusLink(Frage(GetCraftReagentItemLink, i, j)), menge
  end

  return L
end

-- Ein Rezept im Ablageformat. offen = 1, wenn nicht jede Zutat mit Item und Menge ankam oder es mehr als ZUTATEN_HOECHSTENS sind.
local function Rezept(leser, i, z)
  local r = { zauber = Zahl(z.zauber), name = Text(z.name), item = Zahl(z.item), min = Zahl(z.min), max = Zahl(z.max),
    farbe = z.farbe, zutaten = {} }
  if r.item and r.item <= 0 then
    r.item = nil
  end
  local zahl = Zahl(leser.Zutaten(i, z))
  local offen = zahl == nil or zahl > ZUTATEN_HOECHSTENS
  for j = 1, math.min(zahl or 0, ZUTATEN_HOECHSTENS) do
    local item, menge = leser.Zutat(i, j, z)
    item, menge = Zahl(item), Zahl(menge)
    if item and menge and item > 0 and menge > 0 then
      r.zutaten[#r.zutaten + 1] = { item, menge }
    else
      offen = true
    end
  end
  if offen then
    r.offen = 1
  end
  return r
end

-- Die gemeinsame Leseschleife. Gibt die Rezepte und ob die Lesung sicher alle gelernten Rezepte enthaelt.
local function Lies(leser)
  local liste = {}
  local voll = not leser.Gefiltert()
  local n = leser.Zeilen()
  if n == 0 then
    voll = false                          -- leere Liste: eher noch nicht geladen als kein Rezept
  end
  for i = 1, n do
    local art, z = leser.Zeile(i)
    if art == "zu" or art == "fehlt" then
      voll = false
    elseif art == "rezept" then
      if #liste >= HOECHSTENS then
        voll = false
        break
      end
      local r = Rezept(leser, i, z)
      if r.zauber or r.item or r.name then
        liste[#liste + 1] = r
      else
        voll = false
      end
    end
  end
  return liste, voll
end

-- Dasselbe Rezept in alter und neuer Lesung: ueber den Zauber, sonst das Produkt, sonst den Namen.
local function Schluessel(r)
  if type(r) ~= "table" then
    return nil
  end
  if Zahl(r.zauber) then
    return "z" .. r.zauber
  elseif Zahl(r.item) then
    return "i" .. r.item
  elseif Text(r.name) then
    return "n" .. r.name
  end
  return nil
end

-- Legt eine Lesung ab. Voll: die neue Liste ersetzt die alte. Nicht voll: die alte Liste bleibt, gelesene Rezepte werden
-- aktualisiert, neue angehaengt (bis HOECHSTENS). In beiden Faellen ersetzt ein Rezept mit offen = 1 keine fruehere Lesung
-- desselben Rezepts, die vollstaendig war.
local function Merke(leser, liste, voll)
  local ablage = Ablage()
  if not ablage then
    return
  end
  local name, linie, rang, hoechst = leser.Beruf()
  name = Text(name)
  if not name then
    return
  end
  local e = ablage[name]
  if type(e) ~= "table" then
    e = {}
    ablage[name] = e
  end
  local alt = type(e.rezepte) == "table" and e.rezepte or {}
  local altJe = {}
  for _, r in ipairs(alt) do
    local k = Schluessel(r)
    if k then
      altJe[k] = r
    end
  end
  local function Besser(r)
    local vorher = altJe[Schluessel(r)]
    if r.offen and vorher and not vorher.offen then
      return vorher
    end
    return r
  end
  local neu = {}
  if voll then
    for _, r in ipairs(liste) do
      neu[#neu + 1] = Besser(r)
    end
  else
    local gelesen, drin = {}, {}
    for _, r in ipairs(liste) do
      gelesen[Schluessel(r)] = r
    end
    for _, r in ipairs(alt) do
      local k = Schluessel(r)
      if k and not drin[k] then
        drin[k] = true
        neu[#neu + 1] = gelesen[k] and Besser(gelesen[k]) or r
      end
    end
    for _, r in ipairs(liste) do
      local k = Schluessel(r)
      if not drin[k] and #neu < HOECHSTENS then
        drin[k] = true
        neu[#neu + 1] = r
      end
    end
  end
  local jetzt = time()
  e.rezepte = neu
  e.api = leser.api
  e.rzeit = jetzt
  e.voll = voll and 1 or 0
  if voll then
    e.vzeit = jetzt
  end
  linie = Zahl(linie)
  if linie and LINIEN[linie] then
    e.linie = linie
  end
  if Zahl(rang) then
    e.rang = Zahl(rang)
    e.zeit = jetzt
  end
  if Zahl(hoechst) and Zahl(hoechst) > 0 then
    e.max = Zahl(hoechst)
  end
end

-- art: "fenster" (TRADE_SKILL_...: neue Schnittstelle, sonst die alte) oder "craft" (CRAFT_...). Im Kampf ruft die Buendelung
-- unten das nicht auf, sondern holt es nach dem Kampf nach.
local function LiesFenster(art)
  local leser
  if art == "craft" then
    leser = CraftLeser()
  else
    leser = NeuerLeser() or AlterLeser()
  end
  if not leser or not leser.Eigenes() then
    return
  end
  local liste, voll = Lies(leser)
  if #liste == 0 and not voll then
    return                                -- nichts Brauchbares gelesen: Ablage bleibt, wie sie war
  end
  Merke(leser, liste, voll)
end


-- ---------------------------------------------------------------------------
-- Ereignisse: gebuendelt, im Kampf aufgeschoben
-- ---------------------------------------------------------------------------

local geplant, nachKampf = {}, {}

local function Plane(art)
  if geplant[art] then
    return
  end
  geplant[art] = true
  RH.Spaeter(WARTEN, function()
    geplant[art] = nil
    if InCombatLockdown and InCombatLockdown() then
      nachKampf[art] = true
      return
    end
    if art == "raenge" then
      RH.Sicher("Berufe.Raenge", Raenge)
    elseif art == "spez" then
      RH.Sicher("Berufe.Spezialisierungen", Spezialisierungen)
    else
      RH.Sicher("Berufe.Fenster", LiesFenster, art)
    end
  end)
end

-- Oeffnen und Wechsel des Berufs lesen sofort. Die Aenderungsmeldungen kommen beim Herstellen in Serie bei jedem Stueck;
-- sie loesen hoechstens alle RUHE Sekunden eine Lesung aus (eine wird nachgeholt), sonst ruckelt es bei langen Listen.
local RUHE = 30
local letzteFensterlesung, nachholen = 0, false

local function PlaneFenster(sofort)
  local jetzt = GetTime()
  if sofort or jetzt - letzteFensterlesung >= RUHE then
    letzteFensterlesung = jetzt
    Plane("fenster")
  elseif not nachholen then
    nachholen = true
    RH.Spaeter(RUHE - (jetzt - letzteFensterlesung), function()
      nachholen = false
      letzteFensterlesung = GetTime()
      Plane("fenster")
    end)
  end
end

for _, ereignis in ipairs({ "TRADE_SKILL_SHOW", "TRADE_SKILL_DATA_SOURCE_CHANGED" }) do
  RH.Bei(ereignis, function()
    PlaneFenster(true)
  end)
end

for _, ereignis in ipairs({ "TRADE_SKILL_LIST_UPDATE", "TRADE_SKILL_UPDATE" }) do
  RH.Bei(ereignis, function()
    PlaneFenster(false)
  end)
end

for _, ereignis in ipairs({ "CRAFT_SHOW", "CRAFT_UPDATE" }) do
  RH.Bei(ereignis, function()
    Plane("craft")
  end)
end

RH.Bei("PLAYER_LOGIN", function()
  RH.Spaeter(3, function()
    Plane("raenge")
    Plane("spez")
  end)
end)

-- Die Zauberliste ist beim Login nicht immer schon geladen; SPELLS_CHANGED kommt danach (und wenn ein Zauber dazukommt).
-- Gebuendelt wie alles hier: hoechstens eine Pruefung je WARTEN Sekunden, im Kampf erst danach.
for _, ereignis in ipairs({ "SPELLS_CHANGED", "LEARNED_SPELL_IN_TAB" }) do
  RH.Bei(ereignis, function()
    Plane("spez")
  end)
end

RH.Bei("SKILL_LINES_CHANGED", function()
  Plane("raenge")
end)

-- ---------------------------------------------------------------------------
-- Fuer den Status (Leiste.lua, Datenstand im Spiel): welche Berufsfenster des eingeloggten Charakters schon gelesen wurden.
-- Nur Lesen: legt nichts an (anders als Ablage()), aendert nichts am Aufzeichnen.
-- ---------------------------------------------------------------------------

-- Sammelberufe ohne Herstellfenster (wie OHNE_REZEPTFENSTER in auswertung\datenstand.py): Kraeuterkunde, Kuerschnerei, Angeln.
local OHNE_FENSTER = { [182] = true, [393] = true, [356] = true }

-- Gibt eine nach Namen sortierte Liste { name, zeit, voll } zurueck (zeit nil: Fenster nie gelesen; voll true: die letzte Lesung
-- enthielt sicher alle Rezepte) und als zweiten Wert, ob das Addon fuer diesen Charakter ueberhaupt schon Berufe kennt.
function RH.BerufeGesehen()
  local aus = {}
  local db = RobsHandelDB
  local name = RH.Name and RH.Name()
  if type(db) ~= "table" or type(db.berufe) ~= "table" or type(name) ~= "string" then
    return aus, false
  end
  local b = db.berufe[name]
  if type(b) ~= "table" then
    return aus, false
  end
  for beruf, e in pairs(b) do
    if type(beruf) == "string" and type(e) == "table" then
      local zeit = tonumber(e.rzeit)
      local linie = tonumber(e.linie)
      if zeit or not (linie and OHNE_FENSTER[linie]) then
        aus[#aus + 1] = { name = beruf, zeit = zeit, voll = (zeit and tonumber(e.voll) == 1) and true or false }
      end
    end
  end
  table.sort(aus, function(x, y)
    return x.name < y.name
  end)
  return aus, true
end

RH.Bei("PLAYER_REGEN_ENABLED", function()
  local arten = {}
  for art in pairs(nachKampf) do
    arten[#arten + 1] = art
  end
  nachKampf = {}
  for _, art in ipairs(arten) do
    Plane(art)
  end
end)
