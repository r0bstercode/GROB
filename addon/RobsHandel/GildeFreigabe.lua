-- RobsHandel, GROB Gilde: Freigabe (GS12, doku\GROB-Eigenstaendig-Plan-2026-12-02.md Abschnitt 7 und E6,
-- doku\Farmanalyse-Gilde-Plan-2026-12-01.md Abschnitt 6.1).
--
-- Was der Spieler mit seiner Gilde teilt. Ab Werk ist alles AUS (opt-in). Je Modul ein Schalter, dazu Fall fuer Fall zurueckhalten
-- (eine Runde, ein Item, eine Liste ...). Fuer Runden sind die Angaben einzeln anhakbar (Standard bei Freigabe wie 6.1: Gold je Stunde,
-- Ertrag und Dauer an; Items und Gebiet aus). Geteilt werden nur eigene Daten; Fremddaten (forever-ah.com, TSM, Companion) gehoeren
-- nicht hierher und haben kein Modul.
--
-- Die Freigabe gilt je Gilde (RH.Gilde.Name()): ein Charakter ohne Gilde oder in einer anderen Gilde teilt nichts, bis dort
-- freigegeben wird. Die fruehere kontoweite Ablage wird einmalig in die Gilde uebernommen, in der sie zuerst gelesen wird.
--
-- Schnittstelle (fuer GildeKern.lua, GildeRunden.lua, GildeTeilen.lua, GrobGilde.lua):
--   RH.GildeFreigabe.MODULE                       feste Liste der Module, Reihenfolge = Anzeige
--   RH.GildeFreigabe.EXTRA                        getrennt freigebbare Angaben ohne Faelle ("duebel"); Darf/An/Setze wie Module
--   RH.GildeFreigabe.Darf(modul, schluessel)      true nur, wenn das Modul in der aktuellen Gilde an ist und schluessel (optional)
--                                                 nicht zurueckgehalten
--   RH.GildeFreigabe.Angabe(modul, angabe)        true nur, wenn das Modul an ist und die Teilangabe angehakt ist
--   RH.GildeFreigabe.An(modul)                    der Modulschalter allein
--   RH.GildeFreigabe.Gilde()                      Name der Gilde, fuer die die Freigabe gerade gilt (oder nil)
--   RH.GildeFreigabe.Setze(modul, an)             -> true | false, grund ("kampf", "modul", "gilde", "ablage")
--   RH.GildeFreigabe.SetzeAngabe(modul, angabe, an)
--   RH.GildeFreigabe.Zurueckhalten(modul, schluessel, ja, text)   text (optional): was in der Liste steht
--   RH.GildeFreigabe.Zurueckgehalten()            Liste { modul, k, text, t } neueste zuerst
--   RH.GildeFreigabe.Nachholen()                  offene Widerrufe erneut senden (-> Anzahl gesendet)
--   RH.GildeFreigabe.BeiAenderung(fn)             fn(art, modul, schluessel_oder_angabe, an), art = "modul" | "angabe" | "fall";
--                                                 z. B. damit ein Modul einen wieder freigegebenen Fall erneut schickt
--   RH.GildeFreigabe.Baue(eltern) / .Zeichne(rahmen)   Reiter g_freigabe
-- Ausschalten eines Moduls schickt RH.Gilde.Sende(modul, "widerruf", { m = modul, k = "*" }), Zurueckhalten eines Falls
-- { m = modul, k = schluessel }. Nimmt RH.Gilde.Sende den Widerruf nicht an (false, Fehler, Kern fehlt), wird er je Gilde gemerkt
-- und beim naechsten Aktiv-Werden der Gilde (Ereignisse unten) bzw. bei der naechsten Aenderung erneut versucht. Abhaken einer
-- Teilangabe schickt keinen Widerruf (die Runden blieben sonst ganz weg); was schon gesendet ist, bleibt bei den anderen, bis der
-- Runden-Teil neu sendet.
--
-- Oberflaeche "Fall fuer Fall": unter den Modulschaltern eine blaetterbare Liste der eigenen Faelle je Modul (Knoepfe), je Zeile ein
-- Haken "teilen" (aus = zurueckhalten). Quellen, alle defensiv: runden -> RH.GildeRunden.Eigene() (+ .Zurueckhalten(id, ja), .Teile(id)
-- fuer private Runden), andere -> RH.GildeTeilen.Faelle(modul) (Felder k oder schluessel, text, item); dazu die Ansicht
-- "Zurueckgehalten" aus der eigenen Ablage. Einstellungen aendern sich nie im Kampf.

local _, RH = ...

local GF = {}
RH.GildeFreigabe = GF

GF.MODULE = { "runden", "rekorde", "preise", "rezepte", "bestand", "listen", "gold" }
-- Eigene, getrennt freigebbare Angaben ohne Faelle (kein Knopf in der Fall-fuer-Fall-Liste): der Duebel-Zaehler (S14, GrobDuebel.lua).
-- Schalter, Darf, Widerruf und Nachholen wie bei den Modulen; der Haken steht auf dem freien Platz neben "Gold".
GF.EXTRA = { "duebel" }
-- Teilangaben je Modul: { name, Standard }. Reihenfolge = Anzeige.
GF.ANGABEN = {
  runden = { { "gold_h", true }, { "ertrag", true }, { "dauer", true }, { "items", false }, { "gebiet", false } },
}

local BREITE = 544
local MODUL_BREITE = 134
local MODUL_JE_ZEILE = 4
local ANGABE_BREITE = 86
local ANGABE_X = 106
local FALL_ZEILEN = 8
local FALL_HOCH = 20
local WAHL_BREITE = 60
local WAHL_GEHALTEN = 96
local NACHHOLEN_WARTEN = 8

-- ---------------------------------------------------------------------------
-- Texte (de + en), Muster wie GrobLager.lua
-- ---------------------------------------------------------------------------

local DE = {
  titel = "Was teilst du mit %s?",
  titel_ohne = "Was teilst du mit deiner Gilde?",
  einleitung = "Ab Werk wird nichts geteilt, nur deine eigenen Daten (nie Daten von forever-ah.com, TSM oder dem Programm). Beim Einloggen erfährt die Gilde aber immer, dass du GROB nutzt (Version).",
  modul_runden = "Runden",
  modul_rekorde = "Rekorde",
  modul_preise = "Eigene Scanpreise",
  modul_rezepte = "Rezepte",
  modul_bestand = "Bestand",
  modul_listen = "Listen",
  modul_gold = "Gold",
  kurz_runden = "Runden",
  kurz_rekorde = "Rekorde",
  kurz_preise = "Preise",
  kurz_rezepte = "Rezepte",
  kurz_bestand = "Bestand",
  kurz_listen = "Listen",
  kurz_gold = "Gold",
  satz_runden = "Abgeschlossene eigene Runden als kurze Zusammenfassung, nur mit den angehakten Angaben.",
  satz_rekorde = "Teilt deine Bestwerte aus geteilten Runden (für die Bestenlisten der Gilde).",
  satz_preise = "Billigster Preis je Item aus deinen eigenen AH-Scans.",
  satz_rezepte = "Welche Gegenstände deine Charaktere herstellen können.",
  satz_bestand = "Was deine Charaktere in Taschen, Bank und Post haben.",
  satz_listen = "Deine offenen Einkaufs- und Vorratslisten: wer braucht was.",
  satz_gold = "Das Gold deiner Charaktere.",
  modul_duebel = "Dübel-Counter",
  satz_duebel = "Dein Stand im Dübel-Counter als Zahl, damit die Gilde eine Summe sieht. GROB zeigt nur die Summe, nie Namen oder einzelne Stände. Ehrlich: Wer die Addon-Nachrichten mitliest, könnte die einzelnen Stände sehen.",
  angaben = "Angaben Runden:",
  angabe_gold_h = "Gold/Std.",
  angabe_ertrag = "Ertrag",
  angabe_dauer = "Dauer",
  angabe_items = "Items",
  angabe_gebiet = "Gebiet",
  angaben_tipp = "Welche Angaben einer Runde die Gilde sieht. Farmorte und Items können Geschäftsgeheimnisse sein.",
  warnung = "Ausschalten und Zurückhalten schickt einen Widerruf. Was andere schon empfangen haben, kann ein fremder Client nicht garantiert löschen.",
  faelle_titel = "Deine geteilten Fälle",
  gehalten = "Gehalten (%d)",
  gehalten_tipp = "Alle Fälle, die du zurückhältst, aus allen Modulen.",
  teilen = "teilen",
  teilen_tipp = "Haken weg: dieser Fall wird zurückgehalten und widerrufen. Haken setzen: er wird wieder geteilt.",
  privat = "privat",
  geteilt = "geteilt %s",
  leer = "Keine Fälle.",
  leer_rekorde = "Rekorde haben keine Einzelfälle: sie kommen aus deinen geteilten Runden. Halte eine Runde zurück, damit sie nicht zählt.",
  leer_gehalten = "Nichts zurückgehalten.",
  leer_fehlt = "Diese Liste kommt mit dem Gilden-Teil für dieses Modul.",
  hinweis_faelle = "Haken weg = zurückhalten (sendet einen Widerruf).",
  hinweis_gehalten = "Haken setzen = wieder freigeben.",
  hinweis_aus = "%s ist aus: davon wird nichts geteilt.",
  hinweis_keine_gilde = "Du bist in keiner Gilde. Die Freigabe gilt je Gilde.",
  erst_an = "Erst das Modul einschalten.",
  seite = "%d/%d",
  kampf = "Im Kampf lässt sich die Freigabe nicht ändern.",
}

local EN = {
  titel = "What do you share with %s?",
  titel_ohne = "What do you share with your guild?",
  einleitung = "Nothing is shared by default, only your own data (never data from forever-ah.com, TSM or the program). At login your guild always sees that you use GROB (version).",
  modul_runden = "Runs",
  modul_rekorde = "Records",
  modul_preise = "Own scan prices",
  modul_rezepte = "Recipes",
  modul_bestand = "Inventory",
  modul_listen = "Lists",
  modul_gold = "Gold",
  kurz_runden = "Runs",
  kurz_rekorde = "Records",
  kurz_preise = "Prices",
  kurz_rezepte = "Recipes",
  kurz_bestand = "Stock",
  kurz_listen = "Lists",
  kurz_gold = "Gold",
  satz_runden = "Your finished runs as a short summary, only with the ticked details.",
  satz_rekorde = "Shares your best values from shared runs (for the guild leaderboards).",
  satz_preise = "Cheapest price per item from your own AH scans.",
  satz_rezepte = "Which items your characters can craft.",
  satz_bestand = "What your characters hold in bags, bank and mail.",
  satz_listen = "Your open shopping and supply lists: who needs what.",
  satz_gold = "Your characters' gold.",
  modul_duebel = "Dübel Counter",
  satz_duebel = "Your Dübel Counter as a number, so the guild sees a total. GROB only shows the total, never names or single counts. To be honest: anyone reading the addon messages could see the single counts.",
  angaben = "Run details:",
  angabe_gold_h = "Gold/h",
  angabe_ertrag = "Earnings",
  angabe_dauer = "Duration",
  angabe_items = "Items",
  angabe_gebiet = "Zone",
  angaben_tipp = "Which details of a run the guild sees. Farming spots and items can be trade secrets.",
  warnung = "Turning off or holding back sends a revoke. What others have already received cannot be guaranteed to be deleted by their client.",
  faelle_titel = "Your shared cases",
  gehalten = "Held back (%d)",
  gehalten_tipp = "Every case you hold back, from all modules.",
  teilen = "share",
  teilen_tipp = "Untick: this case is held back and revoked. Tick: it is shared again.",
  privat = "private",
  geteilt = "shared %s",
  leer = "No cases.",
  leer_rekorde = "Records have no single cases: they come from your shared runs. Hold back a run to keep it out.",
  leer_gehalten = "Nothing held back.",
  leer_fehlt = "This list comes with the guild part for this module.",
  hinweis_faelle = "Untick = hold back (sends a revoke).",
  hinweis_gehalten = "Tick = share again.",
  hinweis_aus = "%s is off: nothing of it is shared.",
  hinweis_keine_gilde = "You are not in a guild. Sharing is set per guild.",
  erst_an = "Turn the module on first.",
  seite = "%d/%d",
  kampf = "Sharing settings cannot be changed in combat.",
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
-- Speicher und Regeln
-- ---------------------------------------------------------------------------

local IST_MODUL = {}
for i = 1, #GF.MODULE do
  IST_MODUL[GF.MODULE[i]] = true
end
-- Alle Schalter oben (Module, dann die Extra-Angaben)
local SCHALTER = {}
for i = 1, #GF.MODULE do
  table.insert(SCHALTER, GF.MODULE[i])
end
for i = 1, #GF.EXTRA do
  IST_MODUL[GF.EXTRA[i]] = true
  table.insert(SCHALTER, GF.EXTRA[i])
end

local rueckrufe = {}

local function Klar(v)
  if issecretvalue then
    local ok, geheim = pcall(issecretvalue, v)
    if not ok or geheim then
      return nil
    end
  end
  return v
end

-- Die Gilde, fuer die die Freigabe gilt (GildeKern.lua entsteht gleichzeitig: defensiv, Fehler nie weiterreichen).
local function GildenName()
  local G = RH.Gilde
  if type(G) ~= "table" or type(G.Name) ~= "function" then
    return nil
  end
  local ok, n = pcall(G.Name)
  n = ok and Klar(n) or nil
  if type(n) == "string" and n ~= "" then
    return n
  end
  return nil
end

GF.Gilde = GildenName

-- Frueher (0.29.0-Entwurf) kontoweit: RobsHandelDB.gildeFreigabe = { module = { [modul] = true }, angaben = ..., zurueck = ... }.
-- Erkennbar daran, dass unter diesen Schluesseln keine Gilden-Eintraege (mit module/angaben/zurueck) stehen.
local ALT = { "module", "angaben", "zurueck" }

local function AltesFormat(f)
  for i = 1, #ALT do
    local v = f[ALT[i]]
    if type(v) == "table" and v.module == nil and v.angaben == nil and v.zurueck == nil then
      return true
    end
  end
  return false
end

local function Umziehen(f, gilde)
  local alt = {}
  for i = 1, #ALT do
    local v = f[ALT[i]]
    if type(v) == "table" and v.module == nil and v.angaben == nil and v.zurueck == nil then
      alt[ALT[i]] = v
      f[ALT[i]] = nil
    end
  end
  if type(f[gilde]) ~= "table" then
    f[gilde] = alt
  end
end

-- RobsHandelDB.gildeFreigabe[<gilde>] = { module = { [modul] = true }, angaben = { [modul] = { [angabe] = bool } },
--   zurueck = { [modul] = { [tostring(schluessel)] = { k = schluessel, text = ..., t = Zeit } } },
--   offen = { [modul] = { [tostring(schluessel) oder "*"] = schluessel } } }   (offen: Widerrufe, die noch nicht raus sind)
-- Vor ADDON_LOADED gibt es keine Ablage, ohne Gilde keinen Eintrag: dann gilt alles als aus.
local function Ablage(anlegen)
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  local gilde = GildenName()
  if not gilde then
    return nil
  end
  local f = db.gildeFreigabe
  if type(f) ~= "table" then
    if not anlegen then
      return nil
    end
    f = {}
    db.gildeFreigabe = f
  end
  if AltesFormat(f) then
    Umziehen(f, gilde)
  end
  local e = f[gilde]
  if type(e) ~= "table" then
    if not anlegen then
      return nil
    end
    e = {}
    f[gilde] = e
  end
  if anlegen then
    if type(e.module) ~= "table" then
      e.module = {}
    end
    if type(e.angaben) ~= "table" then
      e.angaben = {}
    end
    if type(e.zurueck) ~= "table" then
      e.zurueck = {}
    end
  end
  return e, gilde
end

local function Kampf()
  if RH.GB and RH.GB.Kampf then
    return RH.GB.Kampf()
  end
  if InCombatLockdown then
    local ok, ja = pcall(InCombatLockdown)
    if ok and ja then
      return true
    end
  end
  return false
end

local function Jetzt()
  local ok, t = pcall(time)
  if ok and tonumber(t) then
    return t
  end
  return 0
end

local function Schluessel(s)
  if s == nil or s == "*" then
    return nil
  end
  local t = type(s)
  if t ~= "string" and t ~= "number" then
    return nil
  end
  if s == "" then
    return nil
  end
  return tostring(s)
end

local function AngabeDef(modul, angabe)
  local liste = GF.ANGABEN[modul]
  if type(liste) ~= "table" then
    return nil
  end
  for i = 1, #liste do
    if liste[i][1] == angabe then
      return liste[i]
    end
  end
  return nil
end

local function Melde(art, modul, wer, an)
  for i = 1, #rueckrufe do
    if RH.Sicher then
      RH.Sicher("Gilde Freigabe Rueckruf", rueckrufe[i], art, modul, wer, an)
    else
      pcall(rueckrufe[i], art, modul, wer, an)
    end
  end
end

-- Ein Widerruf an die Gilde; true nur, wenn RH.Gilde.Sende ihn eingereiht hat.
local function Senden(modul, k)
  local G = RH.Gilde
  if type(G) ~= "table" or type(G.Sende) ~= "function" then
    return false
  end
  local ok, ja = pcall(G.Sende, modul, "widerruf", { m = modul, k = k })
  return ok and ja == true
end

-- Merkt einen nicht gesendeten Widerruf. "*" ersetzt alle einzelnen des Moduls.
local function MerkeOffen(e, modul, k)
  if type(e.offen) ~= "table" then
    e.offen = {}
  end
  local o = e.offen[modul]
  if type(o) ~= "table" then
    o = {}
    e.offen[modul] = o
  end
  if k == "*" then
    for s in pairs(o) do
      o[s] = nil
    end
    o["*"] = "*"
  elseif o["*"] == nil then
    o[tostring(k)] = k
  end
end

local function VergissOffen(e, modul, k)
  if type(e) ~= "table" or type(e.offen) ~= "table" or type(e.offen[modul]) ~= "table" then
    return
  end
  if k == "*" then
    e.offen[modul] = nil
  else
    e.offen[modul][tostring(k)] = nil
    if next(e.offen[modul]) == nil then
      e.offen[modul] = nil
    end
  end
  if next(e.offen) == nil then
    e.offen = nil
  end
end

local function Widerruf(e, modul, k)
  if Senden(modul, k) then
    if k == "*" then
      VergissOffen(e, modul, "*")
    end
    return true
  end
  MerkeOffen(e, modul, k)
  return false
end

-- Offene Widerrufe der aktuellen Gilde erneut senden. Rueckgabe: Anzahl gesendet.
function GF.Nachholen()
  local e = Ablage(false)
  if not e or type(e.offen) ~= "table" then
    return 0
  end
  local G = RH.Gilde
  if type(G) ~= "table" or type(G.Sende) ~= "function" then
    return 0
  end
  if type(G.Aktiv) == "function" then
    local ok, aktiv = pcall(G.Aktiv)
    if not ok or aktiv ~= true then
      return 0
    end
  end
  local liste = {}
  for modul, o in pairs(e.offen) do
    if IST_MODUL[modul] and type(o) == "table" then
      for _, k in pairs(o) do
        table.insert(liste, { modul, k })
      end
    end
  end
  e.offen = nil
  local n = 0
  for i = 1, #liste do
    if Widerruf(e, liste[i][1], liste[i][2]) then
      n = n + 1
    end
  end
  return n
end

local function Offen()
  local e = Ablage(false)
  return e ~= nil and type(e.offen) == "table" and next(e.offen) ~= nil
end

function GF.An(modul)
  if not IST_MODUL[modul] then
    return false
  end
  local e = Ablage(false)
  if not e or type(e.module) ~= "table" then
    return false
  end
  return e.module[modul] == true
end

local function Gehalten(modul, schluessel)
  local s = Schluessel(schluessel)
  if not s then
    return false
  end
  local e = Ablage(false)
  if not e or type(e.zurueck) ~= "table" or type(e.zurueck[modul]) ~= "table" then
    return false
  end
  return e.zurueck[modul][s] ~= nil
end

function GF.Darf(modul, schluessel)
  if not GF.An(modul) then
    return false
  end
  if schluessel ~= nil and Gehalten(modul, schluessel) then
    return false
  end
  return true
end

-- Der Haken der Teilangabe allein (ohne Modulschalter), fuer die Anzeige.
local function AngabeHaken(modul, angabe)
  local def = AngabeDef(modul, angabe)
  if not def then
    return false
  end
  local e = Ablage(false)
  if e and type(e.angaben) == "table" and type(e.angaben[modul]) == "table" then
    local wert = e.angaben[modul][angabe]
    if wert == true or wert == false then
      return wert
    end
  end
  return def[2] == true
end

function GF.Angabe(modul, angabe)
  if not GF.An(modul) then
    return false
  end
  return AngabeHaken(modul, angabe)
end

function GF.Setze(modul, an)
  if not IST_MODUL[modul] then
    return false, "modul"
  end
  if Kampf() then
    return false, "kampf"
  end
  if type(RobsHandelDB) ~= "table" then
    return false, "ablage"
  end
  local e = Ablage(true)
  if not e then
    return false, "gilde"
  end
  an = an == true
  if an then
    VergissOffen(e, modul, "*")         -- was jetzt wieder geteilt wird, soll ein spaeter Widerruf nicht loeschen
  end
  GF.Nachholen()
  local vorher = e.module[modul] == true
  if an then
    e.module[modul] = true
  else
    e.module[modul] = nil
  end
  if vorher and not an then
    Widerruf(e, modul, "*")
  end
  if vorher ~= an then
    Melde("modul", modul, nil, an)
  end
  return true
end

function GF.SetzeAngabe(modul, angabe, an)
  if not AngabeDef(modul, angabe) then
    return false, "modul"
  end
  if Kampf() then
    return false, "kampf"
  end
  if type(RobsHandelDB) ~= "table" then
    return false, "ablage"
  end
  local e = Ablage(true)
  if not e then
    return false, "gilde"
  end
  GF.Nachholen()
  if type(e.angaben[modul]) ~= "table" then
    e.angaben[modul] = {}
  end
  local vorher = AngabeHaken(modul, angabe)
  e.angaben[modul][angabe] = (an == true)
  if vorher ~= (an == true) then
    Melde("angabe", modul, angabe, an == true)
  end
  return true
end

-- ja = true: Fall zurueckhalten (mit Widerruf, wenn das Modul an ist); ja = false: wieder freigeben.
function GF.Zurueckhalten(modul, schluessel, ja, text)
  if not IST_MODUL[modul] then
    return false, "modul"
  end
  local s = Schluessel(schluessel)
  if not s then
    return false, "schluessel"
  end
  if Kampf() then
    return false, "kampf"
  end
  if type(RobsHandelDB) ~= "table" then
    return false, "ablage"
  end
  local e = Ablage(true)
  if not e then
    return false, "gilde"
  end
  if not ja then
    VergissOffen(e, modul, schluessel)
  end
  GF.Nachholen()
  if type(e.zurueck[modul]) ~= "table" then
    e.zurueck[modul] = {}
  end
  local liste = e.zurueck[modul]
  local vorher = liste[s] ~= nil
  if ja then
    local eintrag = liste[s] or {}
    eintrag.k = schluessel
    eintrag.t = eintrag.t or Jetzt()
    if type(text) == "string" and text ~= "" then
      eintrag.text = text
    end
    liste[s] = eintrag
    if not vorher and GF.An(modul) then
      Widerruf(e, modul, schluessel)
    end
  else
    liste[s] = nil
    if next(liste) == nil then
      e.zurueck[modul] = nil
    end
  end
  if vorher ~= (ja == true) then
    Melde("fall", modul, schluessel, not ja)
  end
  return true
end

function GF.Zurueckgehalten()
  local aus = {}
  local e = Ablage(false)
  if not e or type(e.zurueck) ~= "table" then
    return aus
  end
  for m = 1, #GF.MODULE do
    local modul = GF.MODULE[m]
    local liste = e.zurueck[modul]
    if type(liste) == "table" then
      for s, x in pairs(liste) do
        if type(x) == "table" then
          local k = x.k
          if k == nil then
            k = s
          end
          table.insert(aus, { modul = modul, k = k, text = x.text, t = tonumber(x.t) or 0, rang = m })
        end
      end
    end
  end
  table.sort(aus, function(a, b)
    if a.t ~= b.t then
      return a.t > b.t
    end
    if a.rang ~= b.rang then
      return a.rang < b.rang
    end
    return tostring(a.k) < tostring(b.k)
  end)
  return aus
end

function GF.BeiAenderung(fn)
  if type(fn) == "function" then
    table.insert(rueckrufe, fn)
  end
end

-- Offene Widerrufe nachholen, sobald die Gilde (wieder) aktiv ist: nach Gildenliste/Login/Gildenwechsel, kurz verzoegert, damit
-- GildeKern.lua die Gildenliste schon gelesen hat. Ohne offene Widerrufe passiert nichts.
local geplant = false

local function PlaneNachholen()
  if geplant or not Offen() then
    return
  end
  if not RH.Spaeter then
    GF.Nachholen()
    return
  end
  geplant = true
  RH.Spaeter(NACHHOLEN_WARTEN, function()
    geplant = false
    GF.Nachholen()
  end)
end

if RH.Bei then
  RH.Bei("PLAYER_ENTERING_WORLD", PlaneNachholen)
  RH.Bei("PLAYER_GUILD_UPDATE", PlaneNachholen)
  RH.Bei("GUILD_ROSTER_UPDATE", PlaneNachholen)
end

-- ---------------------------------------------------------------------------
-- Faelle je Modul fuer die Oberflaeche: { modul, k, text, an (Haken "teilen"), rechts, privat, gehalten }
-- ---------------------------------------------------------------------------

-- Funktion eines anderen Gilden-Teils, defensiv: (true, Ergebnis) oder (false, nil), wenn sie fehlt oder schiefgeht.
local function Rufe(teil, name, ...)
  local m = RH[teil]
  if type(m) ~= "table" or type(m[name]) ~= "function" then
    return false, nil
  end
  local ok, a = pcall(m[name], ...)
  if not ok then
    return false, nil
  end
  return true, a
end

local function Datum(t)
  t = tonumber(t)
  if not t or t <= 0 or not date then
    return nil
  end
  local ok, s = pcall(date, "%d.%m. %H:%M", t)
  if ok and type(s) == "string" then
    return s
  end
  return nil
end

local function ArtName(art)
  if type(art) ~= "string" or art == "" then
    return nil
  end
  local L = RH.L
  if type(L) == "table" then
    local ok, t = pcall(function()
      return L["art_" .. art]
    end)
    if ok and type(t) == "string" and t ~= "art_" .. art then
      return t
    end
  end
  return art
end

local function ItemText(item, vorgabe)
  item = tonumber(item)
  if item and RH.GB and RH.GB.ItemName then
    local ok, name = pcall(RH.GB.ItemName, item, vorgabe)
    if ok and type(name) == "string" and name ~= "" then
      return name
    end
  end
  return vorgabe
end

local function RundeText(r)
  if type(r.text) == "string" and r.text ~= "" then
    return r.text
  end
  local teile = {}
  local art = ArtName(Klar(r.art))
  if art then
    table.insert(teile, art)
  end
  if type(r.zone) == "string" and r.zone ~= "" then
    table.insert(teile, r.zone)
  end
  local d = Datum(r.t)
  if d then
    table.insert(teile, d)
  end
  if #teile == 0 then
    return tostring(r.id or r.k)
  end
  return table.concat(teile, ", ")
end

local function FaelleRunden()
  local aus = {}
  local ok, liste = Rufe("GildeRunden", "Eigene")
  if not ok then
    return aus, false
  end
  for _, r in ipairs(type(liste) == "table" and liste or {}) do
    local k = type(r) == "table" and (r.id or r.k) or nil
    if Schluessel(k) then
      local gehalten = Gehalten("runden", k)
      local privat = r.privat == true or r.privat == 1
      local rechts = ""
      if privat then
        rechts = T("privat")
      elseif tonumber(r.geteilt) and RH.GB and RH.GB.Alter then
        rechts = TF("geteilt", RH.GB.Alter(tonumber(r.geteilt)))
      end
      table.insert(aus, { modul = "runden", k = k, text = RundeText(r), an = not gehalten and not privat, privat = privat,
                          gehalten = gehalten, rechts = rechts })
    end
  end
  return aus, true
end

local function FaelleTeilen(modul)
  local aus = {}
  local ok, liste = Rufe("GildeTeilen", "Faelle", modul)
  if not ok then
    return aus, false
  end
  for _, x in ipairs(type(liste) == "table" and liste or {}) do
    local k = nil
    if type(x) == "table" then
      k = x.k
      if k == nil then
        k = x.schluessel
      end
    end
    if Schluessel(k) then
      local text = type(x.text) == "string" and x.text ~= "" and x.text or nil
      if x.item and (not text or tonumber(text)) then
        text = ItemText(x.item, text or tostring(k))
      end
      local gehalten = Gehalten(modul, k)
      table.insert(aus, { modul = modul, k = k, text = text or tostring(k), an = not gehalten, gehalten = gehalten, rechts = "" })
    end
  end
  return aus, true
end

local function FallText(e)
  if type(e.text) == "string" and e.text ~= "" then
    return e.text
  end
  if (e.modul == "bestand" or e.modul == "preise" or e.modul == "rezepte") and tonumber(e.k) then
    return ItemText(e.k, tostring(e.k))
  end
  return tostring(e.k)
end

local function FaelleGehalten()
  local aus = {}
  local liste = GF.Zurueckgehalten()
  for i = 1, #liste do
    local e = liste[i]
    table.insert(aus, { modul = e.modul, k = e.k, text = FallText(e), an = false, gehalten = true, rechts = T("kurz_" .. e.modul) })
  end
  return aus, true
end

-- Liste der Ansicht ("runden", ..., "gehalten"); zweiter Wert false, wenn die Quelle fehlt.
local function Faelle(ansicht)
  if ansicht == "gehalten" then
    return FaelleGehalten()
  elseif ansicht == "runden" then
    return FaelleRunden()
  elseif ansicht == "rekorde" then
    return {}, true
  end
  return FaelleTeilen(ansicht)
end

-- Haken "teilen" einer Zeile umschalten. Runden ueber RH.GildeRunden (der Text der Liste kommt von dort), sonst direkt.
local function SchalteFall(f)
  local teilen = not f.an
  if f.modul == "runden" then
    if teilen then
      if f.gehalten then
        local ok, erg = Rufe("GildeRunden", "Zurueckhalten", f.k, false)
        if not ok then
          return GF.Zurueckhalten("runden", f.k, false)
        end
        return erg ~= false, "runden"
      end
      if f.privat then
        if not GF.An("runden") then
          return false, "erst_an"
        end
        local ok, erg = Rufe("GildeRunden", "Teile", f.k)
        return ok and erg ~= false, "runden"
      end
      return true
    end
    local ok, erg = Rufe("GildeRunden", "Zurueckhalten", f.k, true)
    if not ok then
      return GF.Zurueckhalten("runden", f.k, true, f.text)
    end
    return erg ~= false, "runden"
  end
  return GF.Zurueckhalten(f.modul, f.k, not teilen, f.text)
end

-- ---------------------------------------------------------------------------
-- Oberflaeche (Reiter g_freigabe): einmal gebaut, beim Zeichnen nur gesetzt. Seitenflaeche 544 x ~380.
-- ---------------------------------------------------------------------------

local rahmen = nil
local ansicht = "runden"
local seiten = {}
local meldung = nil

local function Neu()
  if RH.GrobZeichne then
    RH.GrobZeichne()
  elseif rahmen then
    GF.Zeichne(rahmen)
  end
end

local function Ergebnis(ok, grund)
  if not ok and grund == "kampf" then
    meldung = T("kampf")
  elseif not ok and grund == "erst_an" then
    meldung = T("erst_an")
  else
    meldung = nil
  end
  Neu()
end

local function Tipp(k, titel, text)
  k:SetScript("OnEnter", function(self)
    if GameTooltip then
      GameTooltip:SetOwner(self, "ANCHOR_TOP")
      GameTooltip:AddLine(titel)
      GameTooltip:AddLine(text, 1, 1, 1, true)
      GameTooltip:Show()
    end
  end)
  k:SetScript("OnLeave", function()
    if GameTooltip then
      GameTooltip:Hide()
    end
  end)
end

-- Ein Haken: Kaestchen links, Text rechts daneben, der ganze Knopf ist klickbar (flacher Knopf aus GrobBausteine, ohne Vorlage).
local function BaueHaken(eltern, breite, klick)
  local k = RH.GB.BaueKnopf(eltern, breite, 20, klick)
  k.kasten = k:CreateTexture(nil, "ARTWORK")
  k.kasten:SetSize(20, 20)
  k.kasten:SetPoint("LEFT", k, "LEFT", 0, 0)
  k.kasten:SetTexture("Interface\\Buttons\\UI-CheckBox-Up")
  k.haken = k:CreateTexture(nil, "OVERLAY")
  k.haken:SetSize(20, 20)
  k.haken:SetPoint("LEFT", k, "LEFT", 0, 0)
  k.haken:SetTexture("Interface\\Buttons\\UI-CheckBox-Check")
  k.haken:Hide()
  k.text:ClearAllPoints()
  k.text:SetPoint("LEFT", k, "LEFT", 22, 0)
  k.text:SetPoint("RIGHT", k, "RIGHT", -2, 0)
  return k
end

local function SetzeHaken(k, an, aktiv)
  if an then
    k.haken:Show()
  else
    k.haken:Hide()
  end
  if aktiv then
    k:Enable()
    k.text:SetFontObject("GameFontHighlightSmall")
    k.kasten:SetAlpha(1)
    k.haken:SetAlpha(1)
  else
    k:Disable()
    k.text:SetFontObject("GameFontDisableSmall")
    k.kasten:SetAlpha(0.5)
    k.haken:SetAlpha(0.5)
  end
end

local function Blaettern(richtung)
  seiten[ansicht] = (seiten[ansicht] or 1) + richtung
  Neu()
end

local function Waehle(neu)
  ansicht = neu
  meldung = nil
  Neu()
end

-- Eine Zeile der Fallliste: Haken "teilen" links, Text, rechts Zustand (privat, geteilt vor ...) bzw. Modul.
local function BaueFallZeile(p, y)
  local GB = RH.GB
  local z = CreateFrame("Frame", nil, p)
  z:SetSize(BREITE, FALL_HOCH)
  z:SetPoint("TOPLEFT", p, "TOPLEFT", 0, y)
  z.haken = BaueHaken(z, 74, function()
    local f = z.fall
    if not f then
      return
    end
    if GB.Kampf() then
      meldung = T("kampf")
      Neu()
      return
    end
    Ergebnis(SchalteFall(f))
  end)
  z.haken:SetPoint("LEFT", z, "LEFT", 0, 0)
  z.haken.text:SetText(T("teilen"))
  Tipp(z.haken, T("teilen"), T("teilen_tipp"))
  z.rechts = GB.BaueText(z, "GameFontDisableSmall")
  z.rechts:SetJustifyH("RIGHT")
  z.rechts:SetJustifyV("MIDDLE")
  z.rechts:SetWidth(110)
  z.rechts:SetPoint("RIGHT", z, "RIGHT", -2, 0)
  if z.rechts.SetWordWrap then
    z.rechts:SetWordWrap(false)
  end
  local name, halter = GB.BaueTippText(z, "GameFontHighlightSmall")
  halter:SetPoint("LEFT", z, "LEFT", 80, 0)
  halter:SetPoint("RIGHT", z.rechts, "LEFT", -6, 0)
  z.name = name
  z:Hide()
  return z
end

function GF.Baue(eltern)
  if rahmen then
    return rahmen
  end
  local GB = RH.GB
  local p = CreateFrame("Frame", nil, eltern)
  p:SetAllPoints(eltern)

  p.titel = GB.BaueAbschnitt(p, T("titel_ohne"))
  p.titel:SetPoint("TOPLEFT", p, "TOPLEFT", 2, 0)
  p.titel:SetWidth(BREITE - 4)
  if p.titel.SetWordWrap then
    p.titel:SetWordWrap(false)
  end
  p.einleitung = GB.BaueText(p, "GameFontDisableSmall")
  p.einleitung:SetPoint("TOPLEFT", p, "TOPLEFT", 2, -18)
  p.einleitung:SetWidth(BREITE - 4)
  p.einleitung:SetText(T("einleitung"))

  -- Modulschalter: 4 + 3 nebeneinander (dazu der Duebel-Zaehler), die Erklaerung je Modul als Tooltip
  p.module = {}
  for i = 1, #SCHALTER do
    local modul = SCHALTER[i]
    local k = BaueHaken(p, MODUL_BREITE - 4, function()
      if not rahmen or GB.Kampf() then
        meldung = T("kampf")
        Neu()
        return
      end
      Ergebnis(GF.Setze(modul, not GF.An(modul)))
    end)
    local spalte = (i - 1) % MODUL_JE_ZEILE
    local reihe = math.floor((i - 1) / MODUL_JE_ZEILE)
    k:SetPoint("TOPLEFT", p, "TOPLEFT", spalte * MODUL_BREITE, -46 - reihe * 22)
    k.text:SetText(T("modul_" .. modul))
    Tipp(k, T("modul_" .. modul), T("satz_" .. modul))
    p.module[modul] = k
  end
  -- Teilangaben der Runden in einer Zeile darunter
  p.angabenText = GB.BaueText(p, "GameFontDisableSmall")
  p.angabenText:SetPoint("TOPLEFT", p, "TOPLEFT", 2, -95)
  p.angabenText:SetWidth(ANGABE_X - 6)
  p.angabenText:SetText(T("angaben"))
  local runden = p.module.runden
  runden.angaben = {}
  local liste = GF.ANGABEN.runden
  for a = 1, #liste do
    local angabe = liste[a][1]
    local h = BaueHaken(p, ANGABE_BREITE - 2, function()
      if GB.Kampf() then
        meldung = T("kampf")
        Neu()
        return
      end
      Ergebnis(GF.SetzeAngabe("runden", angabe, not AngabeHaken("runden", angabe)))
    end)
    h:SetPoint("TOPLEFT", p, "TOPLEFT", ANGABE_X + (a - 1) * ANGABE_BREITE, -90)
    h.text:SetText(T("angabe_" .. angabe))
    Tipp(h, T("angabe_" .. angabe), T("angaben_tipp"))
    runden.angaben[angabe] = h
  end

  p.warnung = GB.BaueText(p, "GameFontHighlightSmall")
  p.warnung:SetPoint("TOPLEFT", p, "TOPLEFT", 2, -116)
  p.warnung:SetWidth(BREITE - 4)
  p.warnung:SetText(GB.Farbig(GB.GELB, T("warnung")))

  -- Fall fuer Fall: Titel, Blaettern, Modulauswahl, Zeilen, Hinweis unten
  p.fallTitel = GB.BaueAbschnitt(p, T("faelle_titel"))
  p.fallTitel:SetPoint("TOPLEFT", p, "TOPLEFT", 2, -144)
  p.vor = GB.BaueKnopf(p, 24, 20, function()
    Blaettern(1)
  end)
  p.vor:SetPoint("TOPRIGHT", p, "TOPRIGHT", 0, -141)
  p.vor.text:SetText(">")
  p.seitenText = GB.BaueText(p, "GameFontHighlightSmall")
  p.seitenText:SetWidth(48)
  p.seitenText:SetJustifyH("CENTER")
  p.seitenText:SetPoint("RIGHT", p.vor, "LEFT", -2, 0)
  p.zurueck = GB.BaueKnopf(p, 24, 20, function()
    Blaettern(-1)
  end)
  p.zurueck:SetPoint("RIGHT", p.seitenText, "LEFT", -2, 0)
  p.zurueck.text:SetText("<")
  p.meldung = GB.BaueText(p, "GameFontHighlightSmall")
  p.meldung:SetPoint("LEFT", p.fallTitel, "RIGHT", 12, 0)
  p.meldung:SetPoint("RIGHT", p.zurueck, "LEFT", -6, 0)
  if p.meldung.SetWordWrap then
    p.meldung:SetWordWrap(false)
  end

  p.wahl = {}
  local x = 0
  local ansichten = {}
  for i = 1, #GF.MODULE do
    ansichten[i] = GF.MODULE[i]
  end
  table.insert(ansichten, "gehalten")
  for i = 1, #ansichten do
    local name = ansichten[i]
    local breite = name == "gehalten" and WAHL_GEHALTEN or WAHL_BREITE
    local k = GB.BaueKnopf(p, breite, 20, function()
      Waehle(name)
    end)
    k:SetPoint("TOPLEFT", p, "TOPLEFT", x, -166)
    if name == "gehalten" then
      Tipp(k, T("faelle_titel"), T("gehalten_tipp"))
    else
      k.text:SetText(T("kurz_" .. name))
      Tipp(k, T("modul_" .. name), T("satz_" .. name))
    end
    p.wahl[name] = k
    x = x + breite + 2
  end

  p.faelle = {}
  for i = 1, FALL_ZEILEN do
    p.faelle[i] = BaueFallZeile(p, -190 - (i - 1) * FALL_HOCH)
  end
  p.leer = GB.BaueLeer(p)
  p.leer:SetPoint("TOPLEFT", p, "TOPLEFT", 4, -194)
  p.leer:SetWidth(BREITE - 8)
  p.leer:SetText(T("leer"))
  p.hinweis = GB.BaueText(p, "GameFontDisableSmall")
  p.hinweis:SetPoint("TOPLEFT", p, "TOPLEFT", 2, -194 - FALL_ZEILEN * FALL_HOCH)
  p.hinweis:SetWidth(BREITE - 4)
  if p.hinweis.SetWordWrap then
    p.hinweis:SetWordWrap(false)
  end

  rahmen = p
  return p
end

function GF.Zeichne(p)
  p = p or rahmen
  if not p or not p.module then
    return false
  end
  if Kampf() then
    return false
  end
  local GB = RH.GB
  local gilde = GildenName()
  local frei = gilde ~= nil and type(RobsHandelDB) == "table"
  if gilde then
    p.titel:SetText(TF("titel", gilde))
  else
    p.titel:SetText(T("titel_ohne"))
  end
  for i = 1, #SCHALTER do
    local modul = SCHALTER[i]
    local k = p.module[modul]
    local an = GF.An(modul)
    SetzeHaken(k, an, frei)
    if k.angaben then
      for angabe, h in pairs(k.angaben) do
        SetzeHaken(h, AngabeHaken(modul, angabe), frei and an)
      end
    end
  end

  local gehaltenZahl = #GF.Zurueckgehalten()
  for name, k in pairs(p.wahl) do
    GB.WaehleKnopf(k, name == ansicht)
    if name == "gehalten" then
      k.text:SetText(TF("gehalten", gehaltenZahl))
    end
  end

  local faelle, quelle = {}, true
  if frei then
    faelle, quelle = Faelle(ansicht)
  end
  local zahl = math.max(1, math.ceil(#faelle / FALL_ZEILEN))
  local seite = math.min(math.max(1, seiten[ansicht] or 1), zahl)
  seiten[ansicht] = seite
  if zahl > 1 then
    p.seitenText:SetText(TF("seite", seite, zahl))
    p.seitenText:Show()
    p.vor:Show()
    p.zurueck:Show()
    GB.SetzeAktion(p.vor, seite < zahl)
    GB.SetzeAktion(p.zurueck, seite > 1)
  else
    p.seitenText:Hide()
    p.vor:Hide()
    p.zurueck:Hide()
  end
  if meldung then
    p.meldung:SetText(GB.Farbig(GB.ROT, meldung))
  else
    p.meldung:SetText("")
  end
  local ab = (seite - 1) * FALL_ZEILEN
  for i = 1, FALL_ZEILEN do
    local z = p.faelle[i]
    local f = faelle[ab + i]
    if f then
      z.fall = f
      z.name:SetText(f.text or "")
      z.rechts:SetText(f.rechts or "")
      SetzeHaken(z.haken, f.an, frei)
      z:Show()
    else
      z.fall = nil
      z:Hide()
    end
  end
  if #faelle == 0 then
    local leer = "leer"
    if not quelle then
      leer = "leer_fehlt"
    elseif ansicht == "rekorde" then
      leer = "leer_rekorde"
    elseif ansicht == "gehalten" then
      leer = "leer_gehalten"
    end
    p.leer:SetText(T(leer))
    p.leer:Show()
  else
    p.leer:Hide()
  end
  if not gilde then
    p.hinweis:SetText(T("hinweis_keine_gilde"))
  elseif ansicht == "gehalten" then
    p.hinweis:SetText(T("hinweis_gehalten"))
  elseif not GF.An(ansicht) then
    p.hinweis:SetText(GB.Farbig(GB.GELB, TF("hinweis_aus", T("modul_" .. ansicht))))
  else
    p.hinweis:SetText(T("hinweis_faelle"))
  end
  return true
end

-- Nach dem Kampf gesperrte Haken wieder freigeben (nur wenn der Reiter offen ist).
RH.Bei("PLAYER_REGEN_ENABLED", function()
  meldung = nil
  if rahmen and rahmen:IsVisible() then
    Neu()
  end
end)
