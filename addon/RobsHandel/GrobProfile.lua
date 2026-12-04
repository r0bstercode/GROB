-- RobsHandel, GROB Listen › Profile: der Profilassistent als Reiter (Ein Fenster EF4; Port von Fenster.lua "Assi", 0.24.0).
--
-- Charakter, Klasse, Rolle und Aktivitaet waehlen (Welle 4: jeder dieser Knoepfe und "Vorlage" / "Reicht fuer" oeffnet eine Auswahl
-- mit allen Moeglichkeiten auf einmal, GB.BaueAuswahl; die Vorlagen der gewaehlten Klasse und Rolle, bei vielen in bis zu drei
-- Spalten), die passende Vorlage oeffnen (gepruefte zuerst), je Platz das Item oder eine
-- Alternative und eine eigene Menge; die Vorschau zeigt je Posten Soll, was da ist (Bestand laut Paket plus dieser Charakter live),
-- was unterwegs ist (gekauft, noch nicht im Bestand) und was danach noch fehlt, mit Kosten aus vorlagePreise. Gerechnet wird wie das
-- Tool (Austauschformat-Listen.md Abschnitt 7): Ziel = ceil(a * Abende + r * Zielwochen) oder das feste Ziel fz.
-- "Als Profil mit Vorratsliste speichern" schreibt neues_profil bzw. profil_setze, "Fehlendes als Wagen speichern" einen
-- Auffuell-Wagen (neue_liste
-- mit fuer, dann neu/setze) - beides ueber RH.Liste (ListenEdit.lua), mit denselben Eintraegen wie das alte Fenster.
-- Ohne Companion (kein Paket) gibt es keine Vorlagen; die Seite sagt dann, was lokal geht und was den Companion braucht.
-- Bauen in Baue-Funktionen, Zeichnen setzt nur Texte; kein OnUpdate, im Kampf wird nichts gezeichnet. Nichts hier kauft.
-- Angemeldet wird nichts: GrobListen.lua baut den Reiter ueber RH.GrobProfile.Baue und zeichnet ihn ueber RH.GrobProfile.Zeichne.

local _, RH = ...
local GB = RH.GB

local P = {}
RH.GrobProfile = P

-- S2d (wie die Seite /listen?r=profile): Karte "Profile" (Tabelle der Profile mit Vorratsliste), darunter die Karte "Neues Profil"
-- mit dem Assistenten; ganze Flaeche RH.Grob.Flaeche() (760 x 500, ueber GrobListen.lua: eltern.breite/hoehe).
local ZEILEN = 9
local HOCH = 22
local ZEILEN_Y = -64               -- erste Zeile im Assistenten (Innenflaeche der Karte)
local PROFIL_ZEILEN = 2
local ABSTAND = 8
local ABENDE = { 1, 2, 4, 8 }
local WEG = { farmen = "weg_farmen", quest = "weg_quest", herstellen = "weg_herstellen" }
local PREIS_WORT = { geschaetzt = "preis_geschaetzt", veraltet = "preis_veraltet", Haendler = "preis_haendler" }
local EINHEIT = { Abend = "abend", Run = "run", Stunde = "stunde" }
local SPALTEN = {                  -- Schluessel, x, Breite, Ausrichtung (Name von x 22 bis 318; Englisch 6,5 px je Zeichen)
  { "da", 424, 48, "RIGHT" },
  { "unterwegs", 478, 64, "RIGHT" },
  { "fehlt", 548, 48, "RIGHT" },
  { "markt", 602, 64, "RIGHT" },
  { "kosten", 672, 72, "RIGHT" },
}

-- ---------------------------------------------------------------------------
-- Texte (de + en)
-- ---------------------------------------------------------------------------

local DE = {
  titel_neu = "Neues Profil",
  titel_profil = "Profil: %s",
  charakter = "Charakter: %s",
  klasse = "Klasse: %s",
  rolle = "Rolle: %s",
  alle = "alle",
  zuruecksetzen = "Zurücksetzen",
  vorlage = "Vorlage: %s",
  ungeprueft = "ungeprüft",
  keine_vorlage = "keine Vorlage",
  aktivitaet = "Aktivität: %s",
  reicht = "Reicht für: %s",
  e_abend = "%d Abend",
  e_abend_mehr = "%d Abende",
  e_run = "%d Run",
  e_run_mehr = "%d Runs",
  e_stunde = "%d Stunde",
  e_stunde_mehr = "%d Stunden",
  sp_platz = "Item",
  sp_alt = "Alt.",
  sp_menge = "Soll",
  sp_da = "hast",
  sp_unterwegs = "unterwegs",
  sp_fehlt = "fehlt",
  sp_markt = "Markt",
  sp_kosten = "Kosten",
  genug = "genug",
  kein_preis = "kein Preis",
  weg_farmen = "Farmen",
  weg_quest = "Quest",
  weg_herstellen = "Herstellen",
  preis_geschaetzt = "geschätzt",
  preis_veraltet = "Preis veraltet",
  preis_haendler = "Händler",
  tipp_preis = "Markt %s je Stück",
  tipp_soll = "Soll laut Vorlage: %d Stück",
  tipp_alt = "Klick auf „Alt.“: nächste Alternative dieses Platzes",
  summe = "Gold für Fehlendes: %s  ·  %d von %d Posten fehlen",
  ohne_preis = "%d ohne Preis",
  leer = "Keine Posten: die Vorlage braucht für diese Aktivität nichts, oder sie ist leer.",
  ohne_companion = "Keine Vorlagen im Paket: Sie kommen vom Programm (Programm starten, dann /reload).",
  lokal = "Lokal, auch ohne Programm: Vorschau rechnen, Mengen ändern, speichern, Wagen anlegen; alles geht beim /reload an das Programm.",
  companion = "Braucht das Programm: Vorlagen, Preise, Bestand anderer Charaktere, unterwegs und ob wirklich gekauft wird (Kaufliste).",
  uebernehmen = "Als Profil mit Vorratsliste speichern",
  auffuellen = "Fehlendes als Wagen speichern",
  gefunden = "Profil gefunden: %s. Speichern ändert es.",
  kein_profil = "Noch kein Profil für %s. Vorlage wählen, Mengen prüfen, dann „Als Profil mit Vorratsliste speichern“.",
  uebernommen_neu = "Profil mit Vorratsliste angelegt. Wartet auf Abgleich (/reload).",
  uebernommen = "Profil geändert. Wartet auf Abgleich (/reload).",
  wagen_neu = "Wagen angelegt: %d Posten. Wartet auf Abgleich (/reload).",
  wagen_nach = "Wagen nachgeführt: %d neu, %d geändert. Kein zweiter Wagen.",
  ohne_edit = "Speichern braucht ListenEdit.lua (kommt mit dem nächsten Addon-Stand).",
  menge_hinweis = "Soll in Stück, Enter übernimmt es in die Vorschau (noch nicht in die Liste).",
  profile_titel = "Profile",
  profile_leer = "Noch keine Profile. Unten ein Profil einrichten und speichern.",
  profile_tipp = "Klick: Profil unten laden. Rechtsklick: seine Vorratsliste in der Übersicht.",
  sp_profil = "Profil",
  sp_fuer = "Für",
  sp_vorlage = "Vorlage",
  sp_aktivitaet = "Aktivität",
  sp_woche = "je Woche",
  sp_liste = "Liste",
  vorratsliste = "Vorratsliste",
  account = "Account",
  sp_reserve = "Reserve",
  sp_reserve_tipp = "Mindestbestand in Wochen; leer: wie die Vorlage.",
  sp_stand = "Stand",
  stand_geaendert = "Vorlage geändert",
  stand_fehlt = "Vorlage fehlt",
  stand_folgt = "folgt der Vorlage",
  tipp_stand_geaendert = "Die Vorlage hat sich geändert. Übernehmen geht auf der Seite Listen › Profile.",
  tipp_stand_fehlt = "Die Vorlage dieses Profils fehlt in vorlagen.toml.",
  tipp_stand_folgt = "Dieses Profil hält keinen eigenen Stand fest: Änderungen an der Vorlage wirken sofort.",
  tipp_reserve = "Reserve: %s Wochen",
  tipp_reserve_vorlage = "Reserve: wie die Vorlage",
  komma = ",",
}

local EN = {
  titel_neu = "New profile",
  titel_profil = "Profile: %s",
  charakter = "Character: %s",
  klasse = "Class: %s",
  rolle = "Role: %s",
  alle = "all",
  zuruecksetzen = "Reset",
  vorlage = "Template: %s",
  ungeprueft = "unchecked",
  keine_vorlage = "no template",
  aktivitaet = "Activity: %s",
  reicht = "Lasts for: %s",
  e_abend = "%d evening",
  e_abend_mehr = "%d evenings",
  e_run = "%d run",
  e_run_mehr = "%d runs",
  e_stunde = "%d hour",
  e_stunde_mehr = "%d hours",
  sp_platz = "Item",
  sp_alt = "Alt.",
  sp_menge = "Target",
  sp_da = "have",
  sp_unterwegs = "incoming",
  sp_fehlt = "missing",
  sp_markt = "Market",
  sp_kosten = "Cost",
  genug = "enough",
  kein_preis = "no price",
  weg_farmen = "Farm",
  weg_quest = "Quest",
  weg_herstellen = "Craft",
  preis_geschaetzt = "estimated",
  preis_veraltet = "price outdated",
  preis_haendler = "vendor",
  tipp_preis = "Market %s each",
  tipp_soll = "Target from the template: %d pieces",
  tipp_alt = "Click \"Alt.\": next alternative for this slot",
  summe = "Gold for what is missing: %s  ·  %d of %d items missing",
  ohne_preis = "%d without price",
  leer = "No items: the template needs nothing for this activity, or it is empty.",
  ohne_companion = "No templates in the package: they come from the program (start the program, then /reload).",
  lokal = "Local, also without the program: preview, change amounts, save, create carts; all of it goes to the program on /reload.",
  companion = "Needs the program: templates, prices, stock of other characters, incoming goods and whether buying really happens (buy list).",
  uebernehmen = "Save as profile with supply list",
  auffuellen = "Save missing as cart",
  gefunden = "Profile found: %s. Saving changes it.",
  kein_profil = "No profile for %s yet. Choose a template, check the amounts, then \"Save as profile with supply list\".",
  uebernommen_neu = "Profile with supply list created. Waiting for sync (/reload).",
  uebernommen = "Profile changed. Waiting for sync (/reload).",
  wagen_neu = "Cart created: %d items. Waiting for sync (/reload).",
  wagen_nach = "Cart updated: %d new, %d changed. No second cart.",
  ohne_edit = "Saving needs ListenEdit.lua (comes with the next addon version).",
  menge_hinweis = "Target in pieces; Enter puts it into the preview (not yet into the list).",
  profile_titel = "Profiles",
  profile_leer = "No profiles yet. Set one up below and save it.",
  profile_tipp = "Click: load the profile below. Right-click: its supply list in the Overview.",
  sp_profil = "Profile",
  sp_fuer = "For",
  sp_vorlage = "Template",
  sp_aktivitaet = "Activity",
  sp_woche = "per week",
  sp_liste = "List",
  vorratsliste = "Supply list",
  account = "Account",
  sp_reserve = "Reserve",
  sp_reserve_tipp = "Minimum stock in weeks; empty: as the template.",
  sp_stand = "Status",
  stand_geaendert = "template changed",
  stand_fehlt = "template missing",
  stand_folgt = "follows template",
  tipp_stand_geaendert = "The template has changed. Apply it on the page Lists › Profiles.",
  tipp_stand_fehlt = "This profile's template is missing from vorlagen.toml.",
  tipp_stand_folgt = "This profile keeps no state of its own: changes to the template apply at once.",
  tipp_reserve = "Reserve: %s weeks",
  tipp_reserve_vorlage = "Reserve: as the template",
  komma = ".",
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
-- Rechnen (ohne Rahmen; im Rauchtest geprueft)
-- ---------------------------------------------------------------------------

local st = nil                     -- Zustand des Assistenten (diese Sitzung)
local rahmen = nil

local function Zeichnen()
  if RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

local function KannSchreiben()
  return type(RH.Liste) == "table" and type(RH.Liste.ProfilMerken) == "function"
end

local function Sicht()
  if type(RH.ListenSicht) == "function" then
    local ok, s = pcall(RH.ListenSicht)
    if ok and type(s) == "table" then
      return s
    end
  end
  return { folge = {}, listen = {}, zeilen = {} }
end

local function MeinSchluessel()
  local realm = RH.Realm and RH.Realm() or ""
  return tostring(RH.Name()) .. "-" .. tostring(realm)
end

function P.Vorlagen()
  local v = GB.Daten("vorlagen")
  if type(v) ~= "table" then
    return {}
  end
  return v
end

-- Die waehlbaren Charaktere: dieser zuerst, dann die aus RobsHandelDB.bestand und dem Paket ("Name-Realm", Klasse).
function P.Charaktere()
  local aus, schon = {}, {}
  local function Dazu(s, k)
    if type(s) == "string" and s ~= "" and not schon[s] then
      schon[s] = true
      table.insert(aus, { s = s, k = k })
    elseif schon[s] and k then
      for i = 1, #aus do
        if aus[i].s == s and not aus[i].k then
          aus[i].k = k
        end
      end
    end
  end
  local _, eigene = nil, nil
  if UnitClass then
    _, eigene = UnitClass("player")
  end
  Dazu(MeinSchluessel(), type(eigene) == "string" and eigene ~= "" and eigene or nil)
  local db = RobsHandelDB
  local bestand = type(db) == "table" and type(db.bestand) == "table" and db.bestand or {}
  for name, z in pairs(bestand) do
    if type(name) == "string" and type(z) == "table" and type(z.realm) == "string" and z.realm ~= "" then
      Dazu(name .. "-" .. z.realm, type(z.ident) == "table" and z.ident.k or nil)
    end
  end
  local c = GB.Daten("charaktere")
  if type(c) == "table" then
    for i = 1, #c do
      if type(c[i]) == "table" then
        Dazu(c[i].s, type(c[i].k) == "string" and c[i].k ~= "" and c[i].k or nil)
      end
    end
  end
  return aus
end

-- Klassen zum Waehlen: nur aus den Daten (Vorlagen und Charaktere), dazu die des gewaehlten Charakters.
function P.Klassen(klasse)
  local aus, schon = {}, {}
  local function Dazu(k)
    if type(k) == "string" and k ~= "" and not schon[k] then
      schon[k] = true
      table.insert(aus, k)
    end
  end
  Dazu(klasse)
  local v = P.Vorlagen()
  for i = 1, #v do
    Dazu(type(v[i]) == "table" and v[i].kl)
  end
  local c = P.Charaktere()
  for i = 1, #c do
    Dazu(c[i].k)
  end
  return aus
end

-- Rollen der Vorlagen dieser Klasse (Feld r), in Reihenfolge der Vorlagen; "" = alle.
function P.Rollen(klasse)
  local aus, schon = { "" }, { [""] = true }
  local v = P.Vorlagen()
  for i = 1, #v do
    if type(v[i]) == "table" and v[i].kl == klasse and type(v[i].r) == "string" and not schon[v[i].r] then
      schon[v[i].r] = true
      table.insert(aus, v[i].r)
    end
  end
  return aus
end

-- Die erste Vorlage zu Klasse und Rolle (gepruefte vor ungeprueften); gibt es keine, bleibt die Wahl.
function P.WaehleVorlage(s)
  local v = P.Vorlagen()
  local ersatz = nil
  for i = 1, #v do
    local x = v[i]
    if type(x) == "table" and x.kl == s.klasse and (s.rolle == "" or x.r == s.rolle) then
      if x.g == 1 then
        s.vorlageNr = i
        return
      end
      ersatz = ersatz or i
    end
  end
  if ersatz then
    s.vorlageNr = ersatz
  end
end

-- Ziel eines Vorlagenitems fuer die Aktivitaet akt und n Abende (Fenster.lua Assi.Soll, wie addon_export.vorlagenliste).
function P.Soll(it, akt, n, zw)
  if tonumber(it.fz) then
    return math.max(0, math.floor(tonumber(it.fz)))
  end
  local v = type(it.v) == "table" and akt and it.v[akt]
  if type(v) ~= "table" then
    return 0
  end
  local x = (tonumber(v[1]) or 0) * n + (tonumber(v[2]) or 0) * zw
  if x <= 0 then
    return 0
  end
  return math.ceil(x - 1e-6)
end

local function Bestand(item)
  if type(RH.Liste) == "table" and type(RH.Liste.Bestand) == "function" then
    return RH.Liste.Bestand(item)
  end
  local lb = GB.Daten("listenBestand")
  local e = type(lb) == "table" and (lb[item] or lb[tostring(item)]) or nil
  return type(e) == "table" and tonumber(e.g) or 0
end

local function Unterwegs(sicht, item)
  if type(RH.Liste) == "table" and type(RH.Liste.Unterwegs) == "function" then
    return RH.Liste.Unterwegs(sicht, item)
  end
  return 0
end

-- Die Posten der Vorschau (Fenster.lua Assi.Rechne): je Item mit Ziel > 0 ein Posten, nach Platz; die Items desselben Platzes ohne
-- Ziel sind seine Alternativen. Je Posten: soll, menge (eigene oder soll), da, unterwegs, fehlt = menge - da - unterwegs, Kosten.
function P.Rechne(s)
  local v = P.Vorlagen()[s.vorlageNr]
  local aus = { vorlage = v, posten = {}, gold = 0, fehlen = 0, kaufen = 0, ohnePreis = 0 }
  if type(v) ~= "table" then
    return aus
  end
  local akt = type(v.akt) == "table" and v.akt[s.aktNr]
  local k = type(akt) == "table" and akt.k or nil
  local n = ABENDE[s.abendeNr] or 1
  local zw = tonumber(v.zw) or 1
  local items = type(v.items) == "table" and v.items or {}
  local plaetze, schon = {}, {}
  local pl = type(v.pl) == "table" and v.pl or {}
  for i = 1, #pl do
    if not schon[pl[i]] then
      schon[pl[i]] = true
      table.insert(plaetze, pl[i])
    end
  end
  for i = 1, #items do
    local p = type(items[i]) == "table" and (items[i].pl or "") or ""
    if not schon[p] then
      schon[p] = true
      table.insert(plaetze, p)
    end
  end
  local sicht = Sicht()
  local preise = GB.Daten("vorlagePreise")
  if type(preise) ~= "table" then
    preise = {}
  end
  for i = 1, #plaetze do
    local haupt, alt = {}, {}
    for j = 1, #items do
      local it = items[j]
      if type(it) == "table" and tonumber(it.id) and (it.pl or "") == plaetze[i] then
        local soll = P.Soll(it, k, n, zw)
        if soll > 0 then
          table.insert(haupt, { it = it, soll = soll })
        else
          table.insert(alt, it)
        end
      end
    end
    for j = 1, #haupt do
      local h = haupt[j]
      local wahl = { h.it }
      for a = 1, #alt do
        table.insert(wahl, alt[a])
      end
      local hid = tonumber(h.it.id)
      local nr = s.wahl[hid] or 1
      if nr > #wahl then
        nr = 1
      end
      local it = wahl[nr]
      local id = tonumber(it.id)
      local p = { platz = plaetze[i], it = it, item = id, haupt = hid, wahl = wahl, nr = nr, soll = h.soll, menge = s.menge[hid] or h.soll }
      p.eigen = s.menge[hid] ~= nil or nr > 1
      p.unterwegs = Unterwegs(sicht, id)
      p.da = Bestand(id)
      p.fehlt = math.max(0, p.menge - p.da - p.unterwegs)
      p.weg = WEG[it.h]
      local preis = preise[id] or preise[tostring(id)]
      preis = type(preis) == "table" and preis or {}
      p.preis = tonumber(preis.p)
      p.preisWort = preis.w
      if p.fehlt > 0 then
        aus.fehlen = aus.fehlen + 1
        if not p.weg then
          aus.kaufen = aus.kaufen + 1
          if p.preis then
            p.gold = p.preis * p.fehlt
            aus.gold = aus.gold + p.gold
          else
            aus.ohnePreis = aus.ohnePreis + 1
          end
        end
      end
      table.insert(aus.posten, p)
    end
  end
  return aus
end

-- Vorbelegen aus dem Profil l (Fenster.lua Assi.Vorbelegen): Vorlage, Aktivitaet, Abende, gewaehlte Alternativen, eigene Mengen.
function P.Vorbelegen(s, l)
  local v = P.Vorlagen()
  for i = 1, #v do
    if type(v[i]) == "table" and v[i].k == l.vorlage then
      s.vorlageNr = i
    end
  end
  local x = v[s.vorlageNr]
  if type(x) ~= "table" then
    return
  end
  local akt = type(x.akt) == "table" and x.akt or {}
  for i = 1, #akt do
    if type(akt[i]) == "table" and akt[i].k == l.aktivitaet then
      s.aktNr = i
    end
  end
  local abende = tonumber(l.abende)
  if abende then
    local best = nil
    for i = 1, #ABENDE do
      if not best or math.abs(ABENDE[i] - abende) < math.abs(ABENDE[best] - abende) then
        best = i
      end
    end
    s.abendeNr = best
  end
  local zeilen = {}
  local sicht = Sicht()
  for i = 1, #(sicht.zeilen or {}) do
    local z = sicht.zeilen[i]
    if z.liste == l.id then
      zeilen[z.item] = z
    end
  end
  local r = P.Rechne(s)
  for i = 1, #r.posten do
    local p = r.posten[i]
    local nr = 1
    if not zeilen[p.haupt] then
      for j = 2, #p.wahl do
        local z = zeilen[tonumber(p.wahl[j].id)]
        if z and not z.gerechnet and (tonumber(z.ziel) or 0) > 0 then
          nr = j
          break
        end
      end
    end
    s.wahl[p.haupt] = nr
    local z = zeilen[tonumber(p.wahl[nr].id)]
    if z and not z.gerechnet and tonumber(z.ziel) and tonumber(z.ziel) ~= p.soll then
      s.menge[p.haupt] = tonumber(z.ziel)
    end
  end
end

local function Profil(s, vorlage)
  if type(RH.Liste) == "table" and type(RH.Liste.Profil) == "function" then
    return RH.Liste.Profil(Sicht(), s.besitzer, vorlage)
  end
  return nil
end

local function KlasseVon(besitzer)
  local c = P.Charaktere()
  for i = 1, #c do
    if c[i].s == besitzer then
      return c[i].k
    end
  end
  return nil
end

local function Melde(farbe, text)
  if st then
    st.meldung = GB.Farbig(farbe, text)
  end
end

-- Neuer Zustand fuer einen Charakter: aus seinem Profil, sonst die erste Vorlage seiner Klasse.
function P.Neu(besitzer)
  local s = { besitzer = besitzer or MeinSchluessel(), vorlageNr = 1, aktNr = 1, abendeNr = 2, wahl = {}, menge = {}, ab = 0, rolle = "" }
  s.klasse = KlasseVon(s.besitzer) or ""
  st = s
  local l = Profil(s, nil)
  if l then
    P.Vorbelegen(s, l)
    local v = P.Vorlagen()[s.vorlageNr]
    s.klasse = type(v) == "table" and v.kl or s.klasse
    Melde(GB.GRAU, TF("gefunden", tostring(l.name or l.id)))
  else
    P.WaehleVorlage(s)
    Melde(GB.GRAU, TF("kein_profil", s.besitzer))
  end
  return s
end

-- "Als Vorrat uebernehmen" (Fenster.lua Assi.Merken): posten nennt jedes gewaehlte Item (eigen = 1 mit eigener Menge oder
-- Alternative), ohne alle anderen Items der Vorlage. Gibt die Id der Vorratsliste zurueck oder nil.
function P.Uebernehmen(s)
  if not KannSchreiben() then
    Melde(GB.GELB, T("ohne_edit"))
    return nil
  end
  local r = P.Rechne(s)
  local v = r.vorlage
  if type(v) ~= "table" then
    Melde(GB.ROT, T("ohne_companion"))
    return nil
  end
  local posten, ohne, gewaehlt = {}, {}, {}
  for i = 1, #r.posten do
    local p = r.posten[i]
    local eintrag = { item = p.item, ziel = p.menge, eigen = 0 }
    if p.eigen then
      eintrag.eigen = 1
    end
    table.insert(posten, eintrag)
    gewaehlt[p.item] = true
  end
  local items = type(v.items) == "table" and v.items or {}
  for i = 1, #items do
    local id = type(items[i]) == "table" and tonumber(items[i].id)
    if id and not gewaehlt[id] then
      table.insert(ohne, id)
    end
  end
  local akt = type(v.akt) == "table" and v.akt[s.aktNr]
  local ok, id, wie = RH.Liste.ProfilMerken({ vorlage = v.k, vorlageName = v.n or v.k, besitzer = s.besitzer,
                                              charName = string.match(s.besitzer, "^([^%-]+)") or s.besitzer,
                                              aktivitaet = type(akt) == "table" and akt.k or nil, abende = ABENDE[s.abendeNr],
                                              posten = posten, ohne = ohne })
  if not ok then
    Melde(GB.ROT, tostring(id))
    return nil
  end
  if wie == "neu" then
    Melde(GB.GRUEN, T("uebernommen_neu"))
  else
    Melde(GB.GRUEN, T("uebernommen"))
  end
  return id
end

-- "Fehlendes auf Einkaufszettel" (Fenster.lua Assi.Wagen): nur Posten, die man kauft (nicht Farmen/Quest/Herstellen).
function P.Auffuellen(s)
  if not KannSchreiben() then
    Melde(GB.GELB, T("ohne_edit"))
    return
  end
  local r = P.Rechne(s)
  local v = r.vorlage
  if type(v) ~= "table" then
    Melde(GB.ROT, T("ohne_companion"))
    return
  end
  local l = Profil(s, v.k)
  local vorratId = l and l.id or P.Uebernehmen(s)
  if not vorratId then
    return
  end
  local offen = {}
  for i = 1, #r.posten do
    local p = r.posten[i]
    if p.fehlt > 0 and not p.weg then
      table.insert(offen, { item = p.item, fehlt = p.fehlt })
    end
  end
  local ok, wagen, neu, geaendert, neuerWagen = RH.Liste.Auffuellen(vorratId, v.n or v.k, offen)
  if not ok then
    Melde(GB.GELB, tostring(wagen))
  elseif neuerWagen then
    Melde(GB.GRUEN, TF("wagen_neu", neu))
  else
    Melde(GB.GRUEN, TF("wagen_nach", neu, geaendert))
  end
end

-- ---------------------------------------------------------------------------
-- Bedienung
-- ---------------------------------------------------------------------------

local function KlassenName(k)
  if type(k) ~= "string" or k == "" then
    return "-"
  end
  local namen = LOCALIZED_CLASS_NAMES_MALE
  if type(namen) == "table" and type(namen[k]) == "string" then
    return namen[k]
  end
  return k
end

local function AbendeText(akt, n)
  local e = EINHEIT[type(akt) == "table" and akt.e or "Abend"] or "abend"
  if n == 1 then
    return TF("e_" .. e, n)
  end
  return TF("e_" .. e .. "_mehr", n)
end

-- Die Vorlagen, die zu Klasse und Rolle passen (Vorlagen ohne Klasse immer; die gewaehlte immer), als Nummern in P.Vorlagen().
-- Ohne Klasse oder ohne Treffer: alle.
function P.Passende(s)
  local v = P.Vorlagen()
  local aus = {}
  if s.klasse ~= nil and s.klasse ~= "" then
    for i = 1, #v do
      local x = v[i]
      if type(x) == "table" then
        local ohneKlasse = x.kl == nil or x.kl == ""
        local passt = x.kl == s.klasse and (s.rolle == nil or s.rolle == "" or x.r == nil or x.r == s.rolle)
        if ohneKlasse or passt or i == s.vorlageNr then
          table.insert(aus, i)
        end
      end
    end
  end
  local echte = 0
  for _, i in ipairs(aus) do
    if v[i].kl == s.klasse then
      echte = echte + 1
    end
  end
  if echte == 0 then
    aus = {}
    for i = 1, #v do
      if type(v[i]) == "table" then
        table.insert(aus, i)
      end
    end
  end
  return aus
end

-- Was die Auswahl eines Knopfs zeigt: { { wert, text, zusatz, tipp } ... } und der gewaehlte Wert.
function P.Moeglichkeiten(was, s)
  local aus, gewaehlt = {}, nil
  local v = P.Vorlagen()
  if was == "charakter" then
    local c = P.Charaktere()
    for i = 1, #c do
      table.insert(aus, { wert = c[i].s, text = c[i].s, zusatz = c[i].k and GB.Farbig(GB.GRAU, KlassenName(c[i].k)) or nil })
    end
    gewaehlt = s.besitzer
  elseif was == "klasse" then
    for _, k in ipairs(P.Klassen(s.klasse)) do
      table.insert(aus, { wert = k, text = KlassenName(k) })
    end
    gewaehlt = s.klasse
  elseif was == "rolle" then
    for _, r in ipairs(P.Rollen(s.klasse)) do
      table.insert(aus, { wert = r, text = (r ~= "" and r) or T("alle") })
    end
    gewaehlt = s.rolle
  elseif was == "vorlage" then
    for _, i in ipairs(P.Passende(s)) do
      local x = v[i]
      local zusatz = {}
      if (s.rolle == nil or s.rolle == "") and type(x.r) == "string" and x.r ~= "" then
        table.insert(zusatz, GB.Farbig(GB.GRAU, x.r))
      end
      if x.g ~= 1 then
        table.insert(zusatz, GB.Farbig(GB.GELB, T("ungeprueft")))
      end
      local tipp = { TF("klasse", KlassenName(x.kl)) }
      if type(x.r) == "string" and x.r ~= "" then
        table.insert(tipp, TF("rolle", x.r))
      end
      table.insert(aus, { wert = i, text = tostring(x.n or x.k), zusatz = table.concat(zusatz, " "), tipp = tipp })
    end
    gewaehlt = s.vorlageNr
  elseif was == "aktivitaet" then
    local x = v[s.vorlageNr]
    local akt = type(x) == "table" and type(x.akt) == "table" and x.akt or {}
    for i = 1, #akt do
      if type(akt[i]) == "table" then
        table.insert(aus, { wert = i, text = tostring(akt[i].n or akt[i].k) })
      end
    end
    gewaehlt = s.aktNr
  elseif was == "abende" then
    local x = v[s.vorlageNr]
    local akt = type(x) == "table" and type(x.akt) == "table" and x.akt[s.aktNr] or nil
    for i = 1, #ABENDE do
      table.insert(aus, { wert = i, text = AbendeText(akt, ABENDE[i]) })
    end
    gewaehlt = s.abendeNr
  end
  return aus, gewaehlt
end

-- Ein Eintrag der Auswahl gewaehlt: wirkt wie frueher das Durchschalten auf diesen Wert.
function P.Waehle(was, wert)
  if not st then
    return
  end
  local v = P.Vorlagen()
  if was == "charakter" then
    P.Neu(wert)
  elseif was == "klasse" then
    st.klasse = wert
    st.rolle, st.aktNr, st.wahl, st.menge, st.ab = "", 1, {}, {}, 0
    P.WaehleVorlage(st)
  elseif was == "rolle" then
    st.rolle = wert
    st.aktNr, st.wahl, st.menge, st.ab = 1, {}, {}, 0
    P.WaehleVorlage(st)
  elseif was == "vorlage" then
    if type(v[wert]) == "table" then
      st.vorlageNr = wert
      st.aktNr, st.wahl, st.menge, st.ab = 1, {}, {}, 0
      local l = Profil(st, v[wert].k)
      if l then
        P.Vorbelegen(st, l)
      end
    end
  elseif was == "aktivitaet" then
    st.aktNr = tonumber(wert) or 1
  elseif was == "abende" then
    if ABENDE[wert] then
      st.abendeNr = wert
    end
  end
end

local function AuswahlGewaehlt(wert, _, was)
  P.Waehle(was, wert)
  Zeichnen()
end

-- Die Knoepfe Charakter, Klasse, Rolle, Vorlage, Aktivitaet und "Reicht fuer" oeffnen die Auswahl mit allen Moeglichkeiten.
local AUSWAHL = { charakter = true, klasse = true, rolle = true, vorlage = true, aktivitaet = true, abende = true }

local function OeffneAuswahl(k)
  if not rahmen or not rahmen.auswahl or not st then
    return
  end
  local liste, gewaehlt = P.Moeglichkeiten(k.was, st)
  GB.ZeigeAuswahl(rahmen.auswahl, liste, { x = k.lx, y = k.ly, h = k.lh, breite = k.lw, gewaehlt = gewaehlt, von = k.was,
                                          klick = AuswahlGewaehlt })
end

local function Schritt(k)
  if not st or not k.was then
    return
  end
  if AUSWAHL[k.was] then
    OeffneAuswahl(k)
    return
  end
  if k.was == "zuruecksetzen" then
    P.Neu(st.besitzer)
  elseif k.was == "uebernehmen" then
    P.Uebernehmen(st)
  elseif k.was == "auffuellen" then
    P.Auffuellen(st)
  elseif k.was == "mehr" or k.was == "weniger" then
    st.ab = math.max(0, (st.ab or 0) + (k.was == "mehr" and ZEILEN or -ZEILEN))
  end
  Zeichnen()
end

local function Alternative(k)
  local z = k.zeile
  if not st or not z or not z.haupt then
    return
  end
  local r = P.Rechne(st)
  for j = 1, #r.posten do
    if r.posten[j].haupt == z.haupt then
      st.wahl[z.haupt] = r.posten[j].nr % #r.posten[j].wahl + 1
    end
  end
  Zeichnen()
end

-- Eine Menge aus der Zeile in die Vorschau: ganze Stueck, sonst erklaeren und den alten Wert zeigen.
local function MengeNehmen(feld)
  local z = feld.zeile
  if not st or not z or not z.haupt then
    return
  end
  local text = feld:GetText() or ""
  local n, fehler
  if type(RH.Liste) == "table" and type(RH.Liste.LiesMenge) == "function" then
    n, fehler = RH.Liste.LiesMenge(text)
  else
    n = tonumber(text)
  end
  local r = P.Rechne(st)
  for j = 1, #r.posten do
    local p = r.posten[j]
    if p.haupt == z.haupt then
      if not n then
        Melde(GB.ROT, tostring(fehler or text))
        feld:SetText(tostring(p.menge))
      elseif n == p.soll then
        st.menge[z.haupt] = nil
      else
        st.menge[z.haupt] = n
      end
    end
  end
  Zeichnen()
end

local function ZeilenTipp(z)
  local p = z.p
  if not p or not GameTooltip then
    return
  end
  GameTooltip:SetOwner(z, "ANCHOR_RIGHT")
  if GameTooltip.SetItemByID then
    GameTooltip:SetItemByID(p.item)
  end
  GB.TippZeile(TF("tipp_soll", p.soll), GB.WEISS)
  if p.preis then
    local s = TF("tipp_preis", GB.Geld(p.preis))
    if PREIS_WORT[p.preisWort] then
      s = s .. " (" .. T(PREIS_WORT[p.preisWort]) .. ")"
    end
    GB.TippZeile(s, GB.WEISS)
  end
  if #p.wahl > 1 then
    GB.TippZeile(T("tipp_alt"), GB.GRAU, true)
  end
  GameTooltip:Show()
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal) und Zeichnen
-- ---------------------------------------------------------------------------

local function BaueKnopf(eltern, breite, was)
  local k = GB.BaueKnopf(eltern, breite, 20, Schritt)
  k.was = was
  local rand = k:CreateTexture(nil, "BACKGROUND")
  rand:SetAllPoints(k)
  GB.Faerbe(rand, GB.RGBA(GB.WEISS, 0.05))
  return k
end

local function BaueZeile(eltern, i, breite)
  local z = CreateFrame("Frame", nil, eltern)
  z:SetSize(breite, HOCH)
  z:SetPoint("TOPLEFT", eltern, "TOPLEFT", 0, ZEILEN_Y - (i - 1) * HOCH)
  z:EnableMouse(true)
  z.icon = z:CreateTexture(nil, "ARTWORK")
  z.icon:SetSize(HOCH - 4, HOCH - 4)
  z.icon:SetPoint("LEFT", z, "LEFT", 2, 0)
  z.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
  z.name = GB.BaueText(z, "GameFontHighlightSmall")
  z.name:SetPoint("LEFT", z, "LEFT", 22, 0)
  z.name:SetWidth(296)
  if z.name.SetWordWrap then
    z.name:SetWordWrap(false)
  end
  z.alt = GB.BaueKnopf(z, 40, 18, Alternative)
  z.alt:SetPoint("LEFT", z, "LEFT", 324, 0)
  z.alt.zeile = z
  z.menge = CreateFrame("EditBox", nil, z, "InputBoxTemplate")
  z.menge:SetSize(44, 18)
  z.menge:SetPoint("LEFT", z, "LEFT", 374, 0)
  z.menge:SetAutoFocus(false)
  z.menge:SetMaxLetters(6)
  z.menge.zeile = z
  z.menge:SetScript("OnEscapePressed", function(self)
    self:ClearFocus()
  end)
  z.menge:SetScript("OnEnterPressed", function(self)
    self:ClearFocus()
  end)
  z.menge:SetScript("OnEditFocusLost", function(self)
    RH.Sicher("GROB Profil Menge", MengeNehmen, self)
  end)
  z.menge:SetScript("OnEditFocusGained", function()
    Melde(GB.GRAU, T("menge_hinweis"))
    if rahmen then
      rahmen.meldung:SetText(st and st.meldung or "")
    end
  end)
  z.f = {}
  for j = 1, #SPALTEN do
    local s = SPALTEN[j]
    local t = GB.BaueText(z, "GameFontHighlightSmall")
    t:SetPoint("LEFT", z, "LEFT", s[2], 0)
    t:SetWidth(s[3])
    t:SetJustifyH(s[4])
    if t.SetWordWrap then
      t:SetWordWrap(false)
    end
    z.f[s[1]] = t
  end
  z:SetScript("OnEnter", function(self)
    RH.Sicher("GROB Profil Tooltip", ZeilenTipp, self)
  end)
  z:SetScript("OnLeave", function()
    if GameTooltip then
      GameTooltip:Hide()
    end
  end)
  z:Hide()
  return z
end

-- Klick in der Tabelle "Profile": das Profil in den Assistenten laden; Rechtsklick: seine Vorratsliste in der Uebersicht.
local function ProfilKlick(zeile, taste)
  local l = type(zeile) == "table" and zeile.l
  if type(l) ~= "table" then
    return
  end
  if taste == "RightButton" then
    if type(RH.Grob) == "table" and type(RH.Grob.Springe) == "function" then
      RH.Grob.Springe("listen", "listen_uebersicht", { liste = l.id, von = "profile" })
    end
    return
  end
  local s = P.Neu(type(l.besitzer) == "string" and l.besitzer ~= "account" and l.besitzer or MeinSchluessel())
  s.wahl, s.menge, s.ab = {}, {}, 0                     -- nur dieses Profil, nicht das zuerst gefundene
  P.Vorbelegen(s, l)
  local v = P.Vorlagen()[s.vorlageNr]
  s.klasse = type(v) == "table" and v.kl or s.klasse
  Melde(GB.GRAU, TF("gefunden", tostring(l.name or l.id)))
  Zeichnen()
end

function P.Baue(eltern)
  local r = CreateFrame("Frame", nil, eltern)
  r:SetAllPoints(eltern)
  r:Hide()
  local W, H = tonumber(eltern.breite) or 760, tonumber(eltern.hoehe) or 500
  r.breite, r.hoehe = W, H
  -- Karte "Profile": die Vorratslisten mit Vorlage (wie die Tabelle der Seite)
  r.profile = GB.BaueKarte(r, T("profile_titel"), "", { breite = W, hoehe = GB.KartenHoehe(14 + PROFIL_ZEILEN * 18 + 18) })
  r.profile:SetPoint("TOPLEFT", r, "TOPLEFT", 0, 0)
  local px, py, pinnen = GB.KartenInnen(r.profile)
  r.tabelle = GB.BaueTabelle(r.profile, {
    { titel = T("sp_profil"), art = "text" },
    { titel = T("sp_fuer"), art = "text", breite = 80 },
    { titel = T("sp_vorlage"), art = "text", breite = 136, weg = 1 },
    { titel = T("sp_aktivitaet"), art = "text", breite = 84 },
    { titel = T("sp_woche"), art = "zahl", breite = 56 },
    { titel = T("sp_reserve"), art = "text", breite = 52, tipp = T("sp_reserve_tipp") },
    { titel = T("sp_liste"), art = "aktion", breite = 92 },
    { titel = T("sp_stand"), art = "text", breite = 108 },
  }, { breite = pinnen, zeilen = PROFIL_ZEILEN, fussUnten = true, klick = ProfilKlick })
  r.tabelle:SetPoint("TOPLEFT", r.profile, "TOPLEFT", px, py)
  -- Karte "Neues Profil" (bzw. "Profil: Name"): der Assistent
  local y = -(r.profile.hoehe + ABSTAND)
  r.karte = GB.BaueKarte(r, T("titel_neu"), "", { breite = W, hoehe = H + y })
  r.karte:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  local kx, ky, IB = GB.KartenInnen(r.karte)
  local a = CreateFrame("Frame", nil, r.karte)
  a:SetPoint("TOPLEFT", r.karte, "TOPLEFT", kx, ky)
  a:SetSize(IB, H + y + ky - GB.KARTE_INNEN_Y)
  r.innen = a
  -- Knoepfe mit Auswahl: Lage in der Flaeche merken (lx, ly, lw, lh), dort oeffnet die Auswahl darunter
  local ax, ay = kx, -y - ky
  local function Wahlknopf(breite, was, x, zeile)
    local k = BaueKnopf(a, breite, was)
    k:SetPoint("TOPLEFT", a, "TOPLEFT", x, -zeile * 24)
    k.lx, k.ly, k.lw, k.lh = ax + x, ay + zeile * 24, breite, 20
    return k
  end
  r.charakter = Wahlknopf(200, "charakter", 0, 0)
  r.klasse = Wahlknopf(140, "klasse", 204, 0)
  r.rolle = Wahlknopf(140, "rolle", 348, 0)
  r.zuruecksetzen = BaueKnopf(a, 110, "zuruecksetzen")
  r.zuruecksetzen:SetPoint("TOPRIGHT", a, "TOPRIGHT", 0, 0)
  r.zuruecksetzen.text:SetText(T("zuruecksetzen"))
  r.vorlage = Wahlknopf(326, "vorlage", 0, 1)
  r.aktivitaet = Wahlknopf(180, "aktivitaet", 330, 1)
  r.abende = Wahlknopf(160, "abende", IB - 160, 1)
  r.kopf = CreateFrame("Frame", nil, a)
  r.kopf:SetSize(IB, 14)
  r.kopf:SetPoint("TOPLEFT", a, "TOPLEFT", 0, ZEILEN_Y + 14)
  local function Kopf(text, x, breite, wo)
    local t = GB.BaueText(r.kopf, "GameFontHighlightSmall")
    GB.SetzeFarbe(t, GB.GRAU)                          -- s2 leise wie die Spaltenkoepfe der Tabellen
    t:SetPoint("LEFT", r.kopf, "LEFT", x, 0)
    t:SetWidth(breite)
    t:SetJustifyH(wo)
    t:SetText(text)
  end
  Kopf(T("sp_platz"), 22, 296, "LEFT")
  Kopf(T("sp_alt"), 324, 40, "CENTER")
  Kopf(T("sp_menge"), 372, 48, "CENTER")
  for j = 1, #SPALTEN do
    Kopf(T("sp_" .. SPALTEN[j][1]), SPALTEN[j][2], SPALTEN[j][3], SPALTEN[j][4])
  end
  r.zeilen = {}
  for i = 1, ZEILEN do
    r.zeilen[i] = BaueZeile(a, i, IB)
  end
  r.leer = GB.BaueLeer(a)
  r.leer:SetPoint("TOPLEFT", a, "TOPLEFT", 4, ZEILEN_Y - 4)
  r.leer:SetWidth(IB - 8)
  local unten = ZEILEN_Y - ZEILEN * HOCH
  r.summe = GB.BaueText(a, "GameFontHighlightSmall")
  r.summe:SetPoint("TOPLEFT", a, "TOPLEFT", 0, unten - 4)
  r.summe:SetWidth(IB - 60)
  r.mehr = BaueKnopf(a, 24, "mehr")
  r.mehr.text:SetText(">")
  r.mehr:SetPoint("TOPRIGHT", a, "TOPRIGHT", 0, unten - 2)
  r.weniger = BaueKnopf(a, 24, "weniger")
  r.weniger.text:SetText("<")
  r.weniger:SetPoint("RIGHT", r.mehr, "LEFT", -4, 0)
  r.meldung = GB.BaueText(a, "GameFontHighlightSmall")
  r.meldung:SetPoint("TOPLEFT", a, "TOPLEFT", 0, unten - 22)
  r.meldung:SetWidth(IB)
  r.uebernehmen = BaueKnopf(a, 250, "uebernehmen")
  r.uebernehmen:SetPoint("TOPLEFT", a, "TOPLEFT", 0, unten - 44)
  r.uebernehmen.text:SetText(T("uebernehmen"))
  r.auffuellen = BaueKnopf(a, 210, "auffuellen")
  r.auffuellen:SetPoint("LEFT", r.uebernehmen, "RIGHT", 8, 0)
  r.auffuellen.text:SetText(T("auffuellen"))
  -- zuletzt gebaut: liegt ueber allem in der Flaeche (bis zu drei Spalten, je bis zu 15 Eintraege)
  r.auswahl = GB.BaueAuswahl(r, { breite = W, hoehe = H, spalten = 3, zeilen = 15, klick = AuswahlGewaehlt })
  rahmen = r
  return r
end

local function ZeichneZeile(z, p)
  z.p = p
  z.haupt = p.haupt
  z.icon:SetTexture(GB.ItemIcon(p.item))
  local name, geladen = GB.ItemName(p.item, p.it.n)
  local text = GB.Farbig(GB.GRAU, tostring(p.platz) .. ": ") .. GB.Farbig(GB.ItemFarbe(p.item), name)
  if p.it.g ~= 1 then
    text = text .. " " .. GB.Farbig(GB.GELB, T("ungeprueft"))
  end
  z.name:SetText(text)
  if #p.wahl > 1 then
    z.alt.text:SetText(p.nr .. "/" .. #p.wahl)
    z.alt:Show()
  else
    z.alt:Hide()
  end
  if not (z.menge.HasFocus and z.menge:HasFocus()) then
    z.menge:SetText(tostring(p.menge))
  end
  z.f.da:SetText(tostring(p.da))
  if p.unterwegs > 0 then
    z.f.unterwegs:SetText(tostring(p.unterwegs))
  else
    z.f.unterwegs:SetText(GB.Farbig(GB.GRAU, "0"))
  end
  if p.fehlt > 0 then
    z.f.fehlt:SetText(GB.Farbig(GB.GELB, tostring(p.fehlt)))
  else
    z.f.fehlt:SetText(GB.Farbig(GB.GRUEN, T("genug")))
  end
  if p.preis then
    local m = GB.Geld(p.preis)
    if PREIS_WORT[p.preisWort] then
      m = m .. GB.Farbig(GB.GRAU, "~")
    end
    z.f.markt:SetText(m)
  else
    z.f.markt:SetText(GB.Farbig(GB.GRAU, "-"))
  end
  if p.fehlt <= 0 then
    z.f.kosten:SetText(GB.Farbig(GB.GRAU, "-"))
  elseif p.weg then
    z.f.kosten:SetText(GB.Farbig(GB.GOLD, T(p.weg)))
  elseif p.gold then
    local k = GB.Geld(p.gold)
    if PREIS_WORT[p.preisWort] then
      k = k .. GB.Farbig(GB.GRAU, "~")
    end
    z.f.kosten:SetText(k)
  else
    z.f.kosten:SetText(GB.Farbig(GB.GRAU, T("kein_preis")))
  end
  z:Show()
  return geladen
end

-- Spalte Stand (Paket listen.listen[].stand): geaendert / fehlt / folgt; ohne Feld: eigener Stand, leer wie die Seite.
local STAND_FARBE = { geaendert = GB.GELB, fehlt = GB.ROT, folgt = GB.GRAU }

-- Wochen wie die Seite: ganze Zahl ohne Nachkomma, sonst eine Stelle ("1,5" / "1.5").
local function Wochen(w)
  if w == math.floor(w) then
    return tostring(w)
  end
  return (string.gsub(string.format("%.1f", w), "%.", T("komma")))
end

-- Tabelle "Profile": Vorratslisten mit Vorlage (Profil, Fuer, Vorlage, Aktivitaet, je Woche, Reserve, Liste, Stand).
local function ZeichneProfile(r)
  local sicht = Sicht()
  local vorlagen = P.Vorlagen()
  local zeilen = {}
  for i = 1, #(sicht.folge or {}) do
    local l = sicht.listen and sicht.listen[sicht.folge[i]]
    if type(l) == "table" and l.art == "vorrat" and l.vorlage ~= nil and l.vorlage ~= "" then
      local v, akt = nil, l.aktivitaet
      for j = 1, #vorlagen do
        if type(vorlagen[j]) == "table" and vorlagen[j].k == l.vorlage then
          v = vorlagen[j]
        end
      end
      if type(v) == "table" and type(v.akt) == "table" then
        for j = 1, #v.akt do
          if type(v.akt[j]) == "table" and v.akt[j].k == l.aktivitaet then
            akt = v.akt[j].n or akt
          end
        end
      end
      local fuer = T("account")
      if type(l.besitzer) == "string" and l.besitzer ~= "" and l.besitzer ~= "account" then
        fuer = string.match(l.besitzer, "^([^%-]+)") or l.besitzer
      end
      local name = tostring(l.name or l.id)
      if st and st.besitzer == l.besitzer and type(vorlagen[st.vorlageNr]) == "table" and vorlagen[st.vorlageNr].k == l.vorlage then
        name = GB.Farbig(GB.GOLD, name)
      end
      -- Runde 2: Reserve in Wochen und Stand wie die Profiltabelle der Seite (fehlen beide: wie die Vorlage, eigener Stand)
      local tipp = { T("profile_tipp") }
      local reserve = tonumber(l.reserve)
      local reserveText = nil
      if reserve then
        reserveText = Wochen(reserve)
        table.insert(tipp, TF("tipp_reserve", reserveText))
      else
        table.insert(tipp, GB.Farbig(GB.GRAU, T("tipp_reserve_vorlage")))
      end
      local stand = nil
      if STAND_FARBE[l.stand] then
        stand = { text = T("stand_" .. l.stand), farbe = STAND_FARBE[l.stand] }
        table.insert(tipp, GB.Farbig(STAND_FARBE[l.stand], T("tipp_stand_" .. l.stand)))
      end
      table.insert(zeilen, { l = l, tipp = tipp,
        zellen = { name, fuer, (type(v) == "table" and (v.n or v.k)) or tostring(l.vorlage), akt, tonumber(l.abende), reserveText,
                   { wort = T("vorratsliste"), farbe = GB.GOLD }, stand } })
    end
  end
  GB.FuelleKarte(r.profile, { titel = T("profile_titel"), verweis = "", tipp = T("profile_tipp") })
  GB.FuelleTabelle(r.tabelle, zeilen, { leer = T("profile_leer") })
end

-- Gibt false zurueck, wenn noch Itemnamen fehlen.
function P.Zeichne(r)
  if GB.Kampf() then
    return true
  end
  r = r or rahmen
  if not r then
    return true
  end
  if not st then
    P.Neu(MeinSchluessel())
  end
  ZeichneProfile(r)
  local vorlagen = P.Vorlagen()
  local erg = P.Rechne(st)
  local v = erg.vorlage
  local l = Profil(st, type(v) == "table" and v.k or nil)
  local titel = T("titel_neu")
  if l then
    titel = TF("titel_profil", tostring(l.name or l.id))
  end
  GB.FuelleKarte(r.karte, { titel = titel, verweis = "", tipp = T("lokal") .. "\n" .. T("companion") })
  -- " ›" am Ende: der Knopf oeffnet eine Auswahl mit allen Moeglichkeiten
  local auf = GB.Farbig(GB.GRAU, " ›")
  r.charakter.text:SetText(TF("charakter", st.besitzer) .. auf)
  r.klasse.text:SetText(TF("klasse", KlassenName(st.klasse)) .. auf)
  r.rolle.text:SetText(TF("rolle", st.rolle ~= "" and st.rolle or T("alle")) .. auf)
  if type(v) == "table" then
    local t = tostring(v.n or v.k)
    if v.g ~= 1 then
      t = t .. " " .. GB.Farbig(GB.GELB, T("ungeprueft"))
    end
    r.vorlage.text:SetText(TF("vorlage", t) .. auf)
    local akt = type(v.akt) == "table" and v.akt[st.aktNr]
    r.aktivitaet.text:SetText(TF("aktivitaet", type(akt) == "table" and tostring(akt.n or akt.k) or "-") .. auf)
    r.abende.text:SetText(TF("reicht", AbendeText(akt, ABENDE[st.abendeNr] or 1)) .. auf)
  else
    r.vorlage.text:SetText(TF("vorlage", T("keine_vorlage")))
    r.aktivitaet.text:SetText(TF("aktivitaet", "-"))
    r.abende.text:SetText(TF("reicht", "-"))
  end
  local hoechstens = math.max(0, #erg.posten - ZEILEN)
  st.ab = math.min(math.max(0, st.ab or 0), hoechstens)
  if hoechstens > 0 then
    r.mehr:Show()
    r.weniger:Show()
    r.mehr:SetEnabled(st.ab < hoechstens)
    r.weniger:SetEnabled(st.ab > 0)
  else
    r.mehr:Hide()
    r.weniger:Hide()
  end
  local alle = true
  for i = 1, ZEILEN do
    local z = r.zeilen[i]
    local p = erg.posten[st.ab + i]
    if p then
      if not ZeichneZeile(z, p) then
        alle = false
      end
    else
      z.p, z.haupt = nil, nil
      z:Hide()
    end
  end
  if #vorlagen == 0 then
    r.leer:SetText(T("ohne_companion") .. "\n" .. T("lokal"))
    r.leer:Show()
    r.kopf:Hide()
  elseif #erg.posten == 0 then
    r.leer:SetText(T("leer"))
    r.leer:Show()
    r.kopf:Hide()
  else
    r.leer:Hide()
    r.kopf:Show()
  end
  local summe = TF("summe", GB.Geld(erg.gold), erg.fehlen, #erg.posten)
  if erg.ohnePreis > 0 then
    summe = summe .. GB.Farbig(GB.GRAU, "  ·  " .. TF("ohne_preis", erg.ohnePreis))
  end
  r.summe:SetText(summe)
  r.meldung:SetText(st.meldung or "")
  local schreiben = KannSchreiben() and #erg.posten > 0
  r.uebernehmen:SetEnabled(schreiben)
  r.auffuellen:SetEnabled(schreiben)
  if not KannSchreiben() then
    r.meldung:SetText(GB.Farbig(GB.GELB, T("ohne_edit")))
  end
  return alle
end
