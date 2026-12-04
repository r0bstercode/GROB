-- RobsHandel, Kauflage fuer GROB (Ein Fenster, 02.12.2026): die eine Kaufliste aus Daten.lua (Abschnitt "kaufliste",
-- Companion handel\grobexport\kaufliste.py), live ergaenzt um bestaetigte Kaeufe und frische Preisstufen dieser Sitzung.
--
--   RH.Kauf.Liste(filter)   -> zeilen, kopf   filter = nil | { liste = <id> } | { art = "vorrat"|"wagen"|"wunsch"|"wette" }
--   RH.Kauf.Gekauft(item)   -> stueck, letzteZeit   bestaetigte Kaeufe (kauf_ok), die der Companion noch nicht quittiert hat
--   RH.Kauf.Alter(zeile)    -> sekunden|nil, quelle, live   Alter der Preisstufen einer Zeile aus Liste()
--   RH.Kauf.AlterText(sek)  -> "zuletzt vor 6 Std." / "last 6 h ago"
--
-- Die eine Regel (Auftrag "Ein Fenster"): offenJetzt = max(0, bedarf - bestaetigte Kaeufe seit Stand). Bestaetigt heisst:
-- ein Eintrag kauf_ok (geschrieben nur in Messung.lua nach der Erfolgsmeldung des Clients), dessen nr ueber der Quittung des
-- Pakets liegt. AH-Suche, abgebrochener Kauf und Scan zaehlen nie. Nach dem Abgleich steckt der Kauf im neuen bedarf, und der
-- Eintrag ist quittiert: er zaehlt dann nicht noch einmal.
-- unterJetzt/kostenJetzt: ueber die Preisstufen bis zum Limit (RH.PruefeKauf), nie Menge x billigster Preis. Ein Scan oder eine
-- mitgelesene Suche dieser Sitzung, die neuer ist als bz, ersetzt die Stufen des Companions.
-- Hier wird nur gelesen und gerechnet: kein Aufruf ans Auktionshaus, nichts gezeichnet, kein Takt.

local _, RH = ...

RH.Kauf = RH.Kauf or {}
local K = RH.Kauf

local GROSS = 2 ^ 40

local DE = {
  gerade = "gerade eben",
  minuten = "zuletzt vor %d Min.",
  stunden = "zuletzt vor %d Std.",
  tage = "zuletzt vor %d Tagen",
  unbekannt = "Stand unbekannt",
  reserve_live = "Kauf würde eiserne Reserve anbrechen (fehlt %s, jetzt geprüft)",
  gold_live = "Gold reicht nicht (fehlt %s, jetzt geprüft)",
  charakter_live = "Nicht genug Gold auf diesem Charakter (fehlt %s)",
}
local EN = {
  gerade = "just now",
  minuten = "last %d min ago",
  stunden = "last %d h ago",
  tage = "last %d days ago",
  unbekannt = "age unknown",
  reserve_live = "Purchase would break into the iron reserve (%s missing, checked now)",
  gold_live = "Not enough gold (%s missing, checked now)",
  charakter_live = "Not enough gold on this character (%s missing)",
}
local texte = DE
local okOrt, ort = pcall(GetLocale)
if not (okOrt and ort == "deDE") then
  texte = EN
end
K.TEXTE = { de = DE, en = EN }

local function T(schluessel)
  return texte[schluessel] or DE[schluessel] or tostring(schluessel)
end

-- ---------------------------------------------------------------------------
-- Bestaetigte Kaeufe
-- ---------------------------------------------------------------------------

local function Quittung()
  if RH.quittungGilt == false then
    return 0
  end
  return tonumber(RH.daten and RH.daten.quittung) or 0
end

function K.Gekauft(item)
  item = tonumber(item)
  local db = RobsHandelDB
  local eintraege = type(db) == "table" and type(db.eintraege) == "table" and db.eintraege or {}
  if not item then
    return 0, nil
  end
  local q = Quittung()
  local menge, zuletzt = 0, nil
  for i = 1, #eintraege do
    local e = eintraege[i]
    if type(e) == "table" and e.art == "kauf_ok" and tonumber(e.item) == item and (tonumber(e.nr) or 0) > q then
      menge = menge + math.max(0, tonumber(e.menge) or 0)
      local z = tonumber(e.zeit)
      if z and (not zuletzt or z > zuletzt) then
        zuletzt = z
      end
    end
  end
  return menge, zuletzt
end

-- ---------------------------------------------------------------------------
-- Rechnen
-- ---------------------------------------------------------------------------

-- Stueck und echte Kosten ueber die Stufen bis zum Limit, hoechstens menge. limit nil: ohne Grenze (nur Tiefe).
local function BisLimit(stufen, limit, menge)
  local grenze = limit or GROSS
  if RH.PruefeKauf then
    local _, m, s = RH.PruefeKauf(stufen, grenze, menge, GROSS, 0, nil)
    return m or 0, s or 0
  end
  local sortiert = {}
  for i = 1, #stufen do
    sortiert[i] = stufen[i]
  end
  table.sort(sortiert, function(a, b)
    return a.p < b.p
  end)
  local m, s = 0, 0
  for i = 1, #sortiert do
    local z = sortiert[i]
    if z.p > grenze or m >= menge then
      break
    end
    local nimm = math.min(z.m, menge - m)
    m, s = m + nimm, s + nimm * z.p
  end
  return m, s
end

local function Stufen(roh)
  local aus = {}
  if type(roh) ~= "table" then
    return aus
  end
  for i = 1, #roh do
    local z = roh[i]
    local p, m = type(z) == "table" and tonumber(z.p), type(z) == "table" and tonumber(z.m)
    if p and m and p > 0 and m > 0 then
      table.insert(aus, { p = p, m = m })
    end
  end
  table.sort(aus, function(a, b)
    return a.p < b.p
  end)
  return aus
end

-- Der Companion schreibt die Liste eines Teils als Zahl (Datenbank-Id), die Listensicht (Kern.lua, Abschnitt listen) fuehrt
-- dieselbe Liste als "L<id>". Hier wird einheitlich "L<id>" daraus, damit Filter und Spruenge zur Listensicht passen.
local function ListenId(l)
  if type(l) == "number" then
    return "L" .. string.format("%d", l)
  end
  return l
end
K.ListenId = ListenId

local function Passt(teil, filter)
  if filter == nil then
    return true
  end
  if filter.liste ~= nil and teil.l ~= ListenId(filter.liste) then
    return false
  end
  if filter.art ~= nil and teil.art ~= filter.art then
    return false
  end
  return true
end

-- Offene Menge ueber Teile: Vorrat-Teile zaehlen als Maximum (gemeinsamer Vorrat), alle anderen addieren sich.
local function Summe(teile, feld)
  local vorrat, rest = 0, 0
  for i = 1, #teile do
    local n = math.max(0, tonumber(teile[i][feld]) or 0)
    if teile[i].art == "vorrat" then
      vorrat = math.max(vorrat, n)
    else
      rest = rest + n
    end
  end
  return vorrat + rest
end

-- Gekaufte Stueck auf die Teile verteilen: zuerst Teile mit ok (Preis unter ihrem Limit), dann nach Rang. Die Vorrat-Teile
-- sind ein gemeinsamer Posten (Maximum).
local function Verteile(teile, gekauft)
  local gruppen, vorrat = {}, nil
  for i = 1, #teile do
    local t = teile[i]
    if t.art == "vorrat" then
      if not vorrat then
        vorrat = { teile = {}, offen = 0, ok = false, rang = GROSS }
        table.insert(gruppen, vorrat)
      end
      table.insert(vorrat.teile, t)
      vorrat.offen = math.max(vorrat.offen, math.max(0, tonumber(t.offen) or 0))
      vorrat.ok = vorrat.ok or t.ok == true
      vorrat.rang = math.min(vorrat.rang, tonumber(t.rang) or GROSS)
    else
      table.insert(gruppen, { teile = { t }, offen = math.max(0, tonumber(t.offen) or 0), ok = t.ok == true, rang = tonumber(t.rang) or GROSS, nr = i })
    end
  end
  table.sort(gruppen, function(a, b)
    if a.ok ~= b.ok then
      return a.ok
    end
    if a.rang ~= b.rang then
      return a.rang < b.rang
    end
    return (a.nr or 0) < (b.nr or 0)
  end)
  local rest = gekauft
  for i = 1, #gruppen do
    local g = gruppen[i]
    local nimm = math.min(rest, g.offen)
    rest = rest - nimm
    for j = 1, #g.teile do
      local t = g.teile[j]
      t.gekauftJetzt = nimm
      t.offenJetzt = math.max(0, (math.max(0, tonumber(t.offen) or 0)) - nimm)
    end
  end
end

local function Kopie(t)
  local aus = {}
  for k, v in pairs(t) do
    aus[k] = v
  end
  return aus
end

-- Eine Zeile des Pakets -> Zeile mit den Live-Feldern, oder nil, wenn der Filter keinen ihrer Teile trifft.
local function Zeile(roh, filter, wartet)
  local item = tonumber(roh.item)
  if not item then
    return nil
  end
  local r = Kopie(roh)
  r.item = item
  r.wartet = wartet or nil
  local teile = {}
  if type(roh.teile) == "table" then
    for i = 1, #roh.teile do
      if type(roh.teile[i]) == "table" then
        local t = Kopie(roh.teile[i])
        t.l = ListenId(t.l)
        table.insert(teile, t)
      end
    end
  end
  r.teile = teile
  local gekauft, zuletzt = K.Gekauft(item)
  r.gekauft, r.gekauftUm = gekauft, zuletzt
  Verteile(teile, gekauft)

  local gewaehlt = {}
  for i = 1, #teile do
    if Passt(teile[i], filter) then
      table.insert(gewaehlt, teile[i])
    end
  end
  if filter ~= nil and #gewaehlt == 0 then
    return nil
  end

  if filter == nil then
    local bedarf = tonumber(roh.bedarf)
    if not bedarf then
      bedarf = Summe(teile, "offen")
    end
    r.bedarf = bedarf
    r.offenJetzt = math.max(0, bedarf - gekauft)
  else
    r.bedarf = Summe(gewaehlt, "offen")
    r.offenJetzt = Summe(gewaehlt, "offenJetzt")
    r.teileGewaehlt = gewaehlt
  end

  -- Limit: hoechstes Limit unter den Teilen mit ok, sonst das hoechste ueberhaupt; ohne Teile das der Zeile.
  local limit
  if filter == nil and tonumber(roh.limit) then
    limit = tonumber(roh.limit)
  else
    local okL, alleL = nil, nil
    local quelle = gewaehlt
    if filter == nil then
      quelle = teile
    end
    for i = 1, #quelle do
      local l = tonumber(quelle[i].limit)
      if l then
        alleL = math.max(alleL or 0, l)
        if quelle[i].ok == true then
          okL = math.max(okL or 0, l)
        end
      end
    end
    limit = okL or alleL or tonumber(roh.limit)
  end
  r.limitJetzt = limit

  -- Preisstufen: die frischeren gewinnen.
  local live = RH.AH and RH.AH.ScanFuer and RH.AH.ScanFuer(item)
  local bz = tonumber(roh.bz) or 0
  if type(live) == "table" and type(live.stufen) == "table" and (live.zeit or 0) > bz then
    r.stufenJetzt, r.zeitJetzt, r.quelleJetzt, r.live = Stufen(live.stufen), live.zeit, live.quelle, true
  elseif type(roh.stufen) == "table" and #roh.stufen > 0 then
    r.stufenJetzt, r.zeitJetzt, r.quelleJetzt, r.live = Stufen(roh.stufen), (bz > 0 and bz or nil), roh.bq, false
  else
    r.stufenJetzt, r.zeitJetzt, r.quelleJetzt, r.live = nil, (bz > 0 and bz or nil), roh.bq, false
  end
  local stufen = r.stufenJetzt
  if stufen and #stufen > 0 then
    r.preisJetzt = stufen[1].p
  elseif stufen then
    r.preisJetzt = nil                 -- frisch gelesen: kein fremdes Angebot
    r.keinAngebot = true
  else
    r.preisJetzt = tonumber(roh.preis)
  end

  -- Gekauft wird nur fuer Teile mit ok (wie kaufliste.py): Ist nur ein Teil ok, zaehlen unter/kosten nur dessen offene Menge.
  -- Ist kein Teil ok (Preis des Companions ueber allen Limits), rechnen frische Stufen mit der ganzen Menge bis zum Limit.
  local kaufMenge = r.offenJetzt
  local basis = gewaehlt
  if filter == nil then
    basis = teile
  end
  local okTeile = {}
  for i = 1, #basis do
    if basis[i].ok == true then
      table.insert(okTeile, basis[i])
    end
  end
  if #okTeile > 0 and #okTeile < #basis then
    kaufMenge = math.min(kaufMenge, Summe(okTeile, "offenJetzt"))
  end

  if r.offenJetzt <= 0 then
    r.unterJetzt, r.kostenJetzt, r.erledigt = 0, 0, true
  elseif stufen then
    local m, s = BisLimit(stufen, limit, kaufMenge)
    r.unterJetzt, r.kostenJetzt = m, s
    r.ohneLimit = limit == nil or nil
  else
    r.unterJetzt, r.kostenJetzt, r.ohnePreis = nil, nil, true
  end
  return r
end

local function Ordne(zeilen)
  table.sort(zeilen, function(a, b)
    local ra, rb = tonumber(a.rang) or GROSS, tonumber(b.rang) or GROSS
    if ra ~= rb then
      return ra < rb
    end
    return a.item < b.item
  end)
end

local function Abschnitt()
  local d = RH.Abschnitt and RH.Abschnitt("kaufliste")
  if type(d) ~= "table" then
    return nil
  end
  return d
end

local function Sammle(roh, filter, wartet)
  local aus = {}
  if type(roh) ~= "table" then
    return aus
  end
  for i = 1, #roh do
    if type(roh[i]) == "table" then
      local ok, r = pcall(Zeile, roh[i], filter, wartet)
      if ok and r then
        table.insert(aus, r)
      elseif not ok and RH.Fehler then
        RH.Fehler("Kaufliste", r)
      end
    end
  end
  Ordne(aus)
  return aus
end

-- ---------------------------------------------------------------------------
-- Eiserne Reserve live (S21): Die Liste des Companions ist bis zu einer Stunde alt. Darum rechnet das Addon beim Zeichnen nach:
-- frei = min(Gold dieses Charakters jetzt, gold des Pakets - seit dem Stand bestaetigt Gekauftes). gold des Pakets ist schon
-- "Gold aller Charaktere minus Reserve"; ohne gold im Paket gilt Gold jetzt minus reserve. Dann werden die Zeilen nach Rang
-- bedient (Kosten jetzt bis zum Limit); was nicht mehr passt, heisst zurueckgestellt (bez = false, zurueckLive, fehltLive, zgrund).
-- Ein Hinweis, keine Sperre: nichts verschwindet, Suchen und Kaufen bleiben moeglich. Eine spaetere, billigere Zeile kann noch passen.
-- ---------------------------------------------------------------------------

-- Seit dem Stand des Pakets bestaetigt ausgegebenes Gold (kauf_ok ueber der Quittung, juenger als stand).
local function Ausgegeben(stand)
  local db = RobsHandelDB
  local eintraege = type(db) == "table" and type(db.eintraege) == "table" and db.eintraege or {}
  local q = Quittung()
  local summe = 0
  for i = 1, #eintraege do
    local e = eintraege[i]
    if type(e) == "table" and e.art == "kauf_ok" and (tonumber(e.nr) or 0) > q and (not stand or (tonumber(e.zeit) or 0) > stand) then
      summe = summe + math.max(0, tonumber(e.kupfer) or 0)
    end
  end
  return summe
end

-- Gibt frei und was es begrenzt zurueck: "charakter" (das Gold dieses Charakters ist kleiner als das Verfuegbare), sonst "reserve"
-- (mit Reserve > 0) bzw. "gold" (ohne Reserve).
local function FreiJetzt(kopf)
  local grenze = "gold"
  if (kopf.reserve or 0) > 0 then
    grenze = "reserve"
  end
  local geld = nil
  if GetMoney then
    local ok, g = pcall(GetMoney)
    if ok and tonumber(g) then
      geld = tonumber(g)
    end
  end
  if kopf.gold then
    local frei = math.max(0, kopf.gold - Ausgegeben(kopf.stand))
    if geld and geld < frei then
      return geld, "charakter"
    end
    return frei, grenze
  elseif geld then
    return math.max(0, geld - (kopf.reserve or 0)), grenze
  end
  return nil, nil
end

-- Betrag fuer den Grund: wie GB.Geld (Geldregel), ohne GrobBausteine ein schlichtes "2g 50s".
local function Betrag(kupfer)
  kupfer = math.floor(tonumber(kupfer) or 0)
  if RH.GB and RH.GB.Geld then
    return RH.GB.Geld(kupfer)
  end
  local g, s, c = math.floor(kupfer / 10000), math.floor(kupfer / 100) % 100, kupfer % 100
  if g > 0 then
    return string.format("%dg %02ds", g, s)
  elseif s > 0 then
    return string.format("%ds %02dc", s, c)
  end
  return string.format("%dc", c)
end
K.FreiJetzt = FreiJetzt

-- Zeilen (nach Rang, ungefiltert) gegen frei: { [item] = fehlt } fuer die Zeilen, die die Reserve jetzt anbrechen wuerden.
local function ReserveLive(zeilen, frei)
  local aus = {}
  if not frei then
    return aus
  end
  local summe = 0
  for i = 1, #zeilen do
    local r = zeilen[i]
    if (r.offenJetzt or 0) > 0 and r.bez ~= false and not r.wartet then
      local k = tonumber(r.kostenJetzt)
      if k and k > 0 then
        if summe + k > frei then
          aus[r.item] = summe + k - frei
        else
          summe = summe + k
        end
      end
    end
  end
  return aus
end

function K.Liste(filter)
  if type(filter) ~= "table" then
    filter = nil
  end
  local d = Abschnitt()
  local kopf = { leer = d == nil, summe = 0, teil = nil, anzahl = 0, ohnePreis = 0, alt = 0, warten = {}, zurueckLive = 0 }
  if not d then
    return {}, kopf
  end
  kopf.stand, kopf.gold, kopf.reserve = tonumber(d.stand), tonumber(d.gold), tonumber(d.reserve)
  kopf.summeCompanion, kopf.teilCompanion = tonumber(d.summe), d.teil
  kopf.goldJetzt, kopf.grenzeJetzt = FreiJetzt(kopf)
  local zeilen = Sammle(d.zeilen, filter, false)
  -- Die Rangfolge gilt fuer die ganze Liste, auch wenn nur eine Liste gezeigt wird.
  local ganz = zeilen
  if filter ~= nil then
    ganz = Sammle(d.zeilen, nil, false)
  end
  local zurueck = ReserveLive(ganz, kopf.goldJetzt)
  local muster = T((kopf.grenzeJetzt or "gold") .. "_live")
  for i = 1, #zeilen do
    local r = zeilen[i]
    if zurueck[r.item] and r.bez ~= false then
      r.bez, r.zurueckLive, r.fehltLive, r.zgrund = false, true, zurueck[r.item], string.format(muster, Betrag(zurueck[r.item]))
      kopf.zurueckLive = kopf.zurueckLive + 1
    end
  end
  local jetzt = time()
  for i = 1, #zeilen do
    local r = zeilen[i]
    if r.offenJetzt > 0 then
      kopf.anzahl = kopf.anzahl + 1
      if r.kostenJetzt then
        kopf.summe = kopf.summe + r.kostenJetzt
      else
        kopf.ohnePreis = kopf.ohnePreis + 1
        kopf.teil = true
      end
      if r.zeitJetzt and jetzt - r.zeitJetzt > 2 * 3600 then
        kopf.alt = kopf.alt + 1
      end
    end
  end
  kopf.warten = Sammle(d.warten, filter, true)
  return zeilen, kopf
end

-- Alter der Preisstufen einer Zeile aus K.Liste: Sekunden (nil ohne Zeit), Quelle ("scan"|"suche" live, sonst bq des
-- Companions: "scan"|"markt"|nil) und ob es eine Messung dieser Sitzung ist.
function K.Alter(zeile)
  if type(zeile) ~= "table" then
    return nil, nil, false
  end
  local zeit = tonumber(zeile.zeitJetzt)
  if not zeit then
    return nil, zeile.quelleJetzt, zeile.live == true
  end
  return math.max(0, time() - zeit), zeile.quelleJetzt, zeile.live == true
end

function K.AlterText(sekunden)
  sekunden = tonumber(sekunden)
  if not sekunden then
    return T("unbekannt")
  end
  if sekunden < 60 then
    return T("gerade")
  elseif sekunden < 3600 then
    return string.format(T("minuten"), math.floor(sekunden / 60))
  elseif sekunden < 2 * 86400 then
    return string.format(T("stunden"), math.floor(sekunden / 3600))
  end
  return string.format(T("tage"), math.floor(sekunden / 86400))
end

-- ---------------------------------------------------------------------------
-- Kurzlage fuer Leisten-Tooltip, GROB-Uebersicht und Versorgung (RH.ListenLage; bis Paket 5 in Fenster.lua).
-- Kaufen kommt aus der einen Kaufliste oben (alle Herkuenfte, wie GROB Am AH › Kaufen): offen = offenJetzt > 0 plus Wunschzeilen ueber dem Limit, kaufbereit = etwas liegt unter dem Limit, zurueck = laut
-- Companion jetzt nicht bezahlbar (bez == false). Vorrat: die Profil-Vorratsliste dieses Charakters, sonst alle Vorratslisten;
-- da = Bestand laut Paket (listenBestand, ohne diesen Charakter) + was er jetzt live hat + Gekauftes unterwegs. Nur Lesen.
-- ---------------------------------------------------------------------------

local function EigeneZahl(item, bankAlt)
  local zaehle = (C_Item and C_Item.GetItemCount) or GetItemCount
  if type(zaehle) ~= "function" then
    return nil
  end
  local ok, taschen = pcall(zaehle, item)
  local okBank, mitBank = pcall(zaehle, item, true)
  if not ok and not okBank then
    return nil
  end
  taschen = ok and tonumber(taschen) or 0
  mitBank = okBank and tonumber(mitBank) or 0
  return math.max(mitBank, taschen + (bankAlt or 0))
end

local function Vorhanden(item, unterwegs)
  local daten = RH.daten or {}
  local lb = RH.Abschnitt and RH.Abschnitt("listenBestand") or daten.listenBestand
  lb = type(lb) == "table" and lb[item]
  local ich = RH.Name and RH.Name()
  local gesamt, t, b = 0, 0, 0
  if type(lb) == "table" then
    gesamt = tonumber(lb.g) or 0
    if type(lb.orte) == "table" then
      for i = 1, #lb.orte do
        local o = lb.orte[i]
        if type(o) == "table" and o.n == ich then
          t = tonumber(o.t) or 0
          b = tonumber(o.b) or 0
        end
      end
    end
  end
  local fremd = math.max(0, gesamt - t - b)
  local selbst = EigeneZahl(item, b) or (t + b)
  return fremd + selbst + (tonumber(unterwegs) or 0)
end

local function ListenName(l)
  if type(l.name) == "string" and l.name ~= "" then
    return l.name
  end
  return (RH.LISTEN_ARTEN and RH.LISTEN_ARTEN[l.art]) or tostring(l.id)
end

-- Die Vorratsliste eines Profils dieses Charakters (Profilassistent), sonst nil.
local function MeinProfil(sicht)
  local ich = tostring(RH.Name and RH.Name()) .. "-" .. tostring(RH.Realm and RH.Realm())
  for i = 1, #(sicht.folge or {}) do
    local l = sicht.listen[sicht.folge[i]]
    if l and l.art == "vorrat" and type(l.vorlage) == "string" and l.vorlage ~= "" and l.besitzer == ich then
      return l
    end
  end
  return nil
end

function RH.ListenLage()
  local lage = { vorratName = nil, fehlen = 0, vorratPosten = 0, kaufenOffen = 0, kaufbereit = 0, zurueck = 0, profil = false }
  local zeilen, kopf = K.Liste()
  for i = 1, #zeilen do
    local r = zeilen[i]
    if (r.offenJetzt or 0) > 0 then
      lage.kaufenOffen = lage.kaufenOffen + 1
      if r.bez == false then
        lage.zurueck = lage.zurueck + 1
      elseif (tonumber(r.unterJetzt) or 0) > 0 then
        lage.kaufbereit = lage.kaufbereit + 1
      end
    end
  end
  -- Wunschzeilen ueber dem Limit (warten) zaehlen wie in GROB Am AH › Kaufen als offen.
  lage.kaufenOffen = lage.kaufenOffen + #(kopf.warten or {})
  local sicht = RH.ListenSicht and RH.ListenSicht()
  if type(sicht) ~= "table" or type(sicht.zeilen) ~= "table" or type(sicht.listen) ~= "table" then
    return lage
  end
  local eigenes = MeinProfil(sicht)
  if eigenes then
    lage.vorratName = ListenName(eigenes)
    lage.profil = true
  end
  for i = 1, #sicht.zeilen do
    local z = sicht.zeilen[i]
    local l = sicht.listen[z.liste]
    local item = tonumber(z.item)
    if item and l and l.art == "vorrat" and (eigenes == nil or eigenes.id == z.liste) then
      lage.vorratPosten = lage.vorratPosten + 1
      local soll = tonumber(z.ziel) or tonumber(z.min) or tonumber(z.max) or 0
      if soll > 0 and Vorhanden(item, z.unterwegs) < soll then
        lage.fehlen = lage.fehlen + 1
      end
      if not lage.vorratName then
        lage.vorratName = ListenName(l)
      end
    end
  end
  return lage
end
