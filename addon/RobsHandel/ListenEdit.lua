-- RobsHandel, Listen bearbeiten fuer GROB (Ein Fenster, EF4; doku\GROB-Ein-Fenster-Plan-2026-12-02.md Abschnitt 3.3).
--
-- RH.Liste ist die eine Stelle, an der GROB Listen anlegt und aendert. Geschrieben wird nur ueber RH.ListenAenderung (Kern.lua),
-- also mit genau den Eintraegen (art "liste") und Feldern, die das alte Fenster am AH schreibt (Fenster.lua: Speichere,
-- LoescheZeile, ListenAktion, Assi.Merken, Assi.Wagen) und die der Companion versteht (doku\Austauschformat-Listen.md):
--   RH.Liste.Neu(art, name, mehr)          neue_liste { tid, typ, name (, zweck, frist, besitzer, fuer) }
--   RH.Liste.Setze(liste, item, felder)    neu { tid, liste, item, felder } oder setze { zeile, basis, felder }
--   RH.Liste.Entferne(zeile)               loesche { zeile, basis }
--   RH.Liste.Abschliessen(liste)           erledigt { liste }          (nur Wagen, wie im alten Fenster)
--   RH.Liste.Loesche(liste)                loesche_liste { liste }     (die Rueckfrage macht die Oberflaeche: zwei Klicks)
--   RH.Liste.ProfilMerken(t)               neues_profil / profil_setze (Profilassistent, GrobProfile.lua)
--   RH.Liste.Auffuellen(vorrat, name, p)   neue_liste mit fuer, dann neu / setze (Fehlendes auf einen Wagen)
--   RH.Liste.BerufsAuftrag(c, b, z, g)     Eintrag "berufsliste" { c, b, z, g }: Auftrag an das Programm, eine Liste "Fuer Beruf
--                                          leveln einkaufen" anzulegen (S4; angelegt wird im Programm, auswertung\berufsauftrag.py)
-- Alle geben ok (true/false) und dann die Id bzw. einen erklaerenden Satz zurueck.
--
-- Eingaben pruefen: Stueckfelder (menge, min, ziel, max) sind ganze Stueck von 0 bis 100000 (wie das Tool, sammler/addon.py
-- ADDON_FELDER); Geldfelder (kauflimit, zielpreis) Kupfer von 0 bis 10^10. Geld liest RH.Liste.LiesGeld:
--   "16g", "52s", "75c", "16g 50s", "16g 50s 20c" (jede Einheit hoechstens einmal, Gross/klein egal)
--   eine Zahl OHNE Einheit gilt als GOLD, genau wie im alten Fenster (RH.LiesGeld): "1600" = 1600g, "12,5" = 12g 50s
--   (hoechstens zwei Nachkommastellen; "1.234" ohne Einheit wird abgelehnt, Einzelheiten bei LiesGeld).
--   Wer Kupfer meint, schreibt "1600c". Die Oberflaeche zeigt den gelesenen Betrag vor dem Speichern ("= 1600g 00s").
-- Ungueltiges wird nicht geschrieben; der Satz nennt die Einheit und ein Beispiel, der alte Wert bleibt.
--
-- Shift-Klick: ein eigener hooksecurefunc-Haken auf ChatFrameUtil.InsertLink und ChatEdit_InsertLink (dieselben Funktionen wie
-- Fenster.lua HakeLinks). Er tut nur etwas, wenn ein bei RH.Liste.MeldeFeld angemeldetes GROB-Feld sichtbar ist und den Fokus hat.
-- Der Haken des alten Fensters tut nur etwas, wenn SEIN Feld (RobsHandelEingabe) den Fokus hat. Es hat immer hoechstens ein
-- Eingabefeld den Fokus, also handelt bei einem Link nie mehr als einer der beiden Haken. Beide Haken derselben Datei melden
-- denselben Klick zweimal; das zweite Mal innerhalb von 0,3 s wird verworfen.
-- Nichts hier kauft, spricht mit dem Auktionshaus oder baut Rahmen.

local _, RH = ...

local Liste = {}
RH.Liste = Liste

local MENGE_BIS = 100000
local GELD_BIS = 10000000000
local NOTIZ_BIS = 200
local LINK_DOPPELT = 0.3
local STUECK_FELDER = { menge = true, min = true, ziel = true, max = true }
local GELD_FELDER = { kauflimit = true, zielpreis = true }

Liste.ARTEN = { "vorrat", "wagen", "wunsch" }          -- Reihenfolge in GROB: Vorrat, Wagen, Wunsch
Liste.GELD_BIS = GELD_BIS
Liste.MENGE_BIS = MENGE_BIS

-- ---------------------------------------------------------------------------
-- Texte (de + en)
-- ---------------------------------------------------------------------------

local DE = {
  art_vorrat = "Vorrat",
  art_wagen = "Wagen",
  art_wunsch = "Wunsch",
  erkl_vorrat = "Bedarf entsteht, wenn der Bestand unter Mindest fällt; Gekauftes bleibt als Vorrat zurückgelegt und wird nie zum Verkauf vorgeschlagen; erledigt ist ein Vorrat nie, er füllt immer wieder auf.",
  erkl_wagen = "Bedarf ist einmal die Menge jeder Zeile; Gekauftes ist für dich zurückgelegt; erledigt, wenn alles gekauft ist (dann abschließen).",
  erkl_wunsch = "Bedarf entsteht nur, wenn der Preis unter deinem Zielpreis liegt; Gekauftes ist nicht zurückgelegt und darf weiterverkauft werden; erledigt, wenn die Menge da ist.",
  name_wagen = "Wagen %s",
  name_vorrat = "Vorrat (im Spiel)",
  name_wunsch = "Wunsch (im Spiel)",
  menge_leer = "Bitte eine Stückzahl eingeben (ganze Stück, 0 bis 100000, z. B. 20).",
  menge_falsch = "„%s“ ist keine Stückzahl. Erlaubt sind ganze Stück von 0 bis 100000, z. B. 20.",
  menge_mindestens = "Eine neue Zeile braucht mindestens 1 Stück.",
  geld_leer = "Bitte einen Betrag eingeben, z. B. 16g 50s (Einheiten g s c).",
  geld_falsch = "„%s“ ist kein Betrag. Schreibe mit Einheiten g s c, z. B. 16g, 52s, 16g 50s oder 75c.",
  geld_doppelt = "Die Einheit „%s“ steht zweimal im Betrag. Jede Einheit g s c höchstens einmal, z. B. 16g 50s.",
  geld_zu_hoch = "Der Betrag ist zu hoch (höchstens 1000000g).",
  geld_ohne_einheit = "Ohne Einheit gilt Gold: %s. Für Kupfer schreibe %sc.",
  geld_ohne_einheit_dez = "Ohne Einheit gilt Gold: %s.",
  notiz_falsch = "Die Notiz ist zu lang (höchstens 200 Zeichen).",
  feld_unbekannt = "Das Feld „%s“ gibt es nicht.",
  min_ueber_ziel = "Mindest (%d) darf nicht über dem Ziel (%d) liegen.",
  ziel_ueber_max = "Das Ziel (%d) darf nicht über dem Höchstbestand (%d) liegen.",
  liste_fehlt = "Diese Liste gibt es nicht (mehr). Nach /reload neu wählen.",
  zeile_fehlt = "Diese Zeile gibt es nicht (mehr).",
  item_fehlt = "Kein Item erkannt: Shift-Klick auf das Item, hineinziehen oder die Item-ID tippen.",
  art_falsch = "Unbekannte Listenart.",
  name_falsch = "Bitte einen Namen eingeben (höchstens 60 Zeichen).",
  vorschau = "Diese Zeile kommt aus dem Profilassistenten: ändern oder entfernen geht nach dem Abgleich (/reload).",
  nur_wagen = "Abschließen gibt es nur für einen Wagen; Vorrat und Wunsch kannst du löschen.",
  nichts = "Nichts geändert.",
  gespeichert = "Gespeichert. Wartet auf Abgleich (/reload).",
  nicht_gespeichert = "Konnte nicht speichern (keine Datenablage).",
  keine_vorlage = "Keine Vorlage vom Programm. Programm starten, dann /reload.",
  nichts_zu_kaufen = "Nichts zu kaufen: es fehlt nichts, was man kauft.",
  auffuellen_name = "Auffüllen: %s",
  auftrag_falsch = "Charakter, Beruf oder Vorlage fehlen.",
  auftrag_budget = "Bitte ein Gold-Budget eingeben, z. B. 100g.",
  auftrag_wartet = "Dieser Auftrag wartet schon auf das Programm (/reload).",
}

local EN = {
  art_vorrat = "Supply",
  art_wagen = "Cart",
  art_wunsch = "Wish",
  erkl_vorrat = "Need arises when stock falls below minimum; what you buy stays reserved as supply and is never suggested for sale; a supply is never done, it refills again and again.",
  erkl_wagen = "Need is each row's amount, once; what you buy is reserved for you; done when everything is bought (then close it).",
  erkl_wunsch = "Need arises only while the price is below your target price; what you buy is not reserved and may be resold; done when the amount is there.",
  name_wagen = "Cart %s",
  name_vorrat = "Supply (in game)",
  name_wunsch = "Wish (in game)",
  menge_leer = "Please enter a quantity (whole pieces, 0 to 100000, e.g. 20).",
  menge_falsch = "\"%s\" is not a quantity. Allowed are whole pieces from 0 to 100000, e.g. 20.",
  menge_mindestens = "A new row needs at least 1 piece.",
  geld_leer = "Please enter an amount, e.g. 16g 50s (units g s c).",
  geld_falsch = "\"%s\" is not an amount. Use the units g s c, e.g. 16g, 52s, 16g 50s or 75c.",
  geld_doppelt = "The unit \"%s\" appears twice. Use each unit g s c at most once, e.g. 16g 50s.",
  geld_zu_hoch = "The amount is too high (at most 1000000g).",
  geld_ohne_einheit = "Without a unit it counts as gold: %s. For copper write %sc.",
  geld_ohne_einheit_dez = "Without a unit it counts as gold: %s.",
  notiz_falsch = "The note is too long (at most 200 characters).",
  feld_unbekannt = "There is no field \"%s\".",
  min_ueber_ziel = "Minimum (%d) must not be above the target (%d).",
  ziel_ueber_max = "The target (%d) must not be above the maximum (%d).",
  liste_fehlt = "This list does not exist (any more). Choose again after /reload.",
  zeile_fehlt = "This row does not exist (any more).",
  item_fehlt = "No item recognised: shift-click the item, drag it here or type the item ID.",
  art_falsch = "Unknown list kind.",
  name_falsch = "Please enter a name (at most 60 characters).",
  vorschau = "This row comes from the profile assistant: change or remove it after the sync (/reload).",
  nur_wagen = "Only a cart can be closed; supply and wish lists can be deleted.",
  nichts = "Nothing changed.",
  gespeichert = "Saved. Waiting for sync (/reload).",
  nicht_gespeichert = "Could not save (no saved data).",
  keine_vorlage = "No template from the program. Start the program, then /reload.",
  nichts_zu_kaufen = "Nothing to buy: nothing that you buy is missing.",
  auffuellen_name = "Refill: %s",
  auftrag_falsch = "Character, profession or template missing.",
  auftrag_budget = "Please enter a gold budget, e.g. 100g.",
  auftrag_wartet = "This request is already waiting for the program (/reload).",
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

function Liste.ArtName(art)
  if art == "vorrat" or art == "wagen" or art == "wunsch" then
    return T("art_" .. art)
  end
  return tostring(art or "")
end

function Liste.Erklaerung(art)
  if art == "vorrat" or art == "wagen" or art == "wunsch" then
    return T("erkl_" .. art)
  end
  return ""
end

-- Name einer neuen Liste, wie das alte Fenster ihn vorschlaegt (NeuerListenName), mit den neuen Artnamen.
function Liste.NeuerName(art)
  if art == "wagen" then
    return TF("name_wagen", date("%d.%m."))
  end
  if art == "vorrat" then
    return T("name_vorrat")
  end
  return T("name_wunsch")
end

-- Das Preisfeld einer Art: Wunsch hat einen Zielpreis, Vorrat und Wagen ein Stuecklimit (wie Speichere).
function Liste.PreisFeld(art)
  if art == "wunsch" then
    return "zielpreis"
  end
  return "kauflimit"
end

-- ---------------------------------------------------------------------------
-- Eingaben lesen
-- ---------------------------------------------------------------------------

local function Ohne(text)
  text = string.gsub(text, "^%s+", "")
  return (string.gsub(text, "%s+$", ""))
end

-- Stueckzahl: ganze Zahl 0..100000. Gibt n zurueck oder nil und den Satz, der den Fehler erklaert.
function Liste.LiesMenge(text)
  if type(text) == "number" then
    text = tostring(text)
  end
  if type(text) ~= "string" or Ohne(text) == "" then
    return nil, T("menge_leer")
  end
  local t = Ohne(text)
  if not string.find(t, "^%d+$") then
    return nil, TF("menge_falsch", t)
  end
  local n = tonumber(t)
  if not n or n < 0 or n > MENGE_BIS then
    return nil, TF("menge_falsch", t)
  end
  return math.floor(n)
end

-- Ziffern vor der Goldmuenze: "1234" oder mit Tausenderpunkten "1.234" / "12.345.678" (sonst nil).
local function Tausender(zahl)
  if type(zahl) ~= "string" then
    return nil
  end
  if string.find(zahl, "^%d+$") then
    return zahl
  end
  local kopf, rest = string.match(zahl, "^(%d%d?%d?)(%..+)$")
  if not kopf or string.gsub(rest, "%.%d%d%d", "") ~= "" then
    return nil
  end
  return kopf .. string.gsub(rest, "%.", "")
end

-- 1234567 -> "1.234.567" (fuer den Vorschlag "meinst du 1.234g?")
local function MitPunkten(ziffern)
  local aus = ""
  while string.len(ziffern) > 3 do
    aus = "." .. string.sub(ziffern, -3) .. aus
    ziffern = string.sub(ziffern, 1, -4)
  end
  return ziffern .. aus
end

local function EinheitFehlt(ziffern)
  local vorschlag = MitPunkten(ziffern) .. "g"
  if RH.LF then
    return RH.LF("geld_einheit_fehlt", vorschlag)
  end
  return "? " .. vorschlag
end

-- Geld in Kupfer. Gibt kupfer, nil, hinweis zurueck oder nil und den Satz, der den Fehler erklaert. Regeln im Dateikopf.
-- Nie still um Faktor 10/100/1000 daneben (Review 03.12.2026):
--   ohne Einheit  "1600" = 1600g, "12,5"/"12.5" = 12g 50s, "12,34" = 12g 34s (hoechstens 2 Nachkommastellen, immer mit Hinweis).
--                 "1.234"/"1,234"/"1.234.567" (Gruppen zu genau drei Ziffern) wird abgelehnt: Einheit fehlt, meinst du 1.234g?
--                 Die Anzeige schreibt Gold mit Tausenderpunkt; wer abtippt und das g vergisst, laege sonst 1000-fach daneben.
--                 Drei oder mehr Nachkommastellen ("12,3456") sind kein Betrag.
--   mit Einheit   Tausenderpunkt nur vor g ("1.234g"); vor s und c, Komma oder Dezimalstellen ("12.5g", "1,234g", "1.234s") sind
--                 kein Betrag.
function Liste.LiesGeld(text)
  if type(text) == "number" then
    text = tostring(text)
  end
  if type(text) ~= "string" or Ohne(text) == "" then
    return nil, T("geld_leer")
  end
  local roh = Ohne(text)
  local t = string.lower(roh)
  local kupfer, hinweis
  if string.find(t, "^%d+$") or string.find(t, "^%d+[,.]%d%d?$") then
    local zahl = tonumber((string.gsub(t, ",", ".")))
    if not zahl then
      return nil, TF("geld_falsch", roh)
    end
    kupfer = math.floor(zahl * 10000 + 0.5)
    local betrag = RH.GoldGenau and RH.GoldGenau(kupfer) or tostring(kupfer)
    if string.find(t, "^%d+$") then
      hinweis = TF("geld_ohne_einheit", betrag, t)
    else
      hinweis = TF("geld_ohne_einheit_dez", betrag)        -- "12,5c" gaebe es nicht: kein Kupfer-Vorschlag
    end
  elseif string.find(t, "^%d%d?%d?[,.]%d%d%d[,.%d]*$") then
    -- Tausendergruppen ohne Einheit: "1.234", "1,234", "12.345.678" (ein Trennzeichen, Gruppen zu genau drei Ziffern)
    local kopf, rest = string.match(t, "^(%d%d?%d?)([,.].*)$")
    local zeichen = string.sub(rest, 1, 1)
    if (string.gsub(rest, "%" .. zeichen .. "%d%d%d", "")) ~= "" then
      return nil, TF("geld_falsch", roh)
    end
    return nil, EinheitFehlt(kopf .. (string.gsub(rest, "%" .. zeichen, "")))
  elseif string.find(t, "^[%d%.,]+$") then
    return nil, TF("geld_falsch", roh)                -- z. B. "12,3456" oder "1,2,3": nie raten
  else
    local summe, schon, pos, laenge = 0, {}, 1, string.len(t)
    local je = { g = 10000, s = 100, c = 1 }
    while pos <= laenge do
      local a, e, zahl, einheit = string.find(t, "^%s*([%d%.]+)%s*([gsc])%s*", pos)
      if einheit == "g" then
        zahl = Tausender(zahl)               -- "1.234g" (Tausenderpunkt wie in der Anzeige, RH.GoldGenau) = 1234g
      elseif zahl and not string.find(zahl, "^%d+$") then
        zahl = nil                           -- Silber und Kupfer ohne Punkt: "1.234s" waere nie so angezeigt
      end
      if not a or not zahl then
        return nil, TF("geld_falsch", roh)
      end
      if schon[einheit] then
        return nil, TF("geld_doppelt", einheit)
      end
      schon[einheit] = true
      summe = summe + (tonumber(zahl) or 0) * je[einheit]
      pos = e + 1
    end
    kupfer = summe
  end
  if kupfer > GELD_BIS then
    return nil, T("geld_zu_hoch")
  end
  return kupfer, nil, hinweis
end

-- Ein Feld aus einer Eingabe (Text) lesen: Stueck, Geld oder Notiz. Gibt wert oder nil, fehler zurueck (dazu ein Hinweis bei Geld).
function Liste.LiesFeld(feld, text)
  if STUECK_FELDER[feld] then
    return Liste.LiesMenge(text)
  elseif GELD_FELDER[feld] then
    return Liste.LiesGeld(text)
  elseif feld == "notiz" then
    local t = type(text) == "string" and Ohne(text) or ""
    if string.len(t) > NOTIZ_BIS then
      return nil, T("notiz_falsch")
    end
    return t
  end
  return nil, TF("feld_unbekannt", tostring(feld))
end

-- Felder pruefen, bevor sie ins Journal gehen (Grenzen wie das Tool). Gibt felder (bereinigt) oder nil, fehler zurueck.
local function PruefeFelder(felder)
  local aus = {}
  for f, w in pairs(felder) do
    if STUECK_FELDER[f] then
      local n = tonumber(w)
      if not n or n < 0 or n > MENGE_BIS or n ~= math.floor(n) then
        return nil, TF("menge_falsch", tostring(w))
      end
      aus[f] = n
    elseif GELD_FELDER[f] then
      local n = tonumber(w)
      if not n or n < 0 or n > GELD_BIS or n ~= math.floor(n) then
        return nil, TF("geld_falsch", tostring(w))
      end
      aus[f] = n
    elseif f == "notiz" then
      if type(w) ~= "string" or string.len(w) > NOTIZ_BIS then
        return nil, T("notiz_falsch")
      end
      aus[f] = w
    else
      return nil, TF("feld_unbekannt", tostring(f))
    end
  end
  return aus
end

-- ---------------------------------------------------------------------------
-- Daten lesen
-- ---------------------------------------------------------------------------

-- Ein Abschnitt des Pakets, gepackt oder nicht (wie GB.Daten; RH.Abschnitt aus Entpacken.lua).
local function Daten(name)
  if type(RH.Abschnitt) == "function" then
    local ok, wert = pcall(RH.Abschnitt, name)
    if ok then
      return wert
    end
    return nil
  end
  return type(RH.daten) == "table" and RH.daten[name] or nil
end
Liste.Daten = Daten

local function Sicht()
  if type(RH.ListenSicht) ~= "function" then
    return nil
  end
  local ok, s = pcall(RH.ListenSicht)
  if ok and type(s) == "table" and type(s.listen) == "table" then
    return s
  end
  return nil
end

function Liste.Zeile(sicht, listeId, item)
  item = tonumber(item)
  for i = 1, #((sicht and sicht.zeilen) or {}) do
    local z = sicht.zeilen[i]
    if z.liste == listeId and z.item == item then
      return z
    end
  end
  return nil
end

-- Der Schluessel, unter dem das Tool einen Charakter als Besitzer fuehrt: "Name-Realm" (wie Fenster.lua MeinSchluessel).
function Liste.MeinSchluessel()
  local realm = RH.Realm and RH.Realm() or ""
  return tostring(RH.Name()) .. "-" .. tostring(realm)
end

-- Die Vorratsliste eines Profils von besitzer (mit vorlage nur die dieser Vorlage), wie Fenster.lua MeinProfil.
function Liste.Profil(sicht, besitzer, vorlage)
  for i = 1, #((sicht and sicht.folge) or {}) do
    local l = sicht.listen[sicht.folge[i]]
    if l and l.art == "vorrat" and type(l.vorlage) == "string" and l.vorlage ~= "" and l.besitzer == besitzer
       and (vorlage == nil or l.vorlage == vorlage) then
      return l
    end
  end
  return nil
end

-- Was der eingeloggte Charakter selbst hat (Taschen und Bank, live), wie Fenster.lua EigeneZahl.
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

-- Bestand fuer Vorrat und Profil (ohne unterwegs): andere Charaktere und Orte laut listenBestand, dieser Charakter live
-- (wie Fenster.lua Bestand).
function Liste.Bestand(item)
  local lb = Daten("listenBestand")
  local e = type(lb) == "table" and (lb[item] or lb[tostring(item)]) or nil
  local ich = RH.Name()
  local gesamt, t, b = 0, 0, 0
  if type(e) == "table" then
    gesamt = tonumber(e.g) or 0
    if type(e.orte) == "table" then
      for i = 1, #e.orte do
        local o = e.orte[i]
        if type(o) == "table" and o.n == ich then
          t = tonumber(o.t) or 0
          b = tonumber(o.b) or 0
        end
      end
    end
  end
  local fremd = math.max(0, gesamt - t - b)
  local selbst = EigeneZahl(item, b) or (t + b)
  return fremd + selbst
end

-- Gekauftes unterwegs eines Items laut Tool (hoechster Wert ueber die Zeilen, wie Fenster.lua Assi.Unterwegs).
function Liste.Unterwegs(sicht, item)
  local n = 0
  for i = 1, #((sicht and sicht.zeilen) or {}) do
    local z = sicht.zeilen[i]
    if z.item == item then
      n = math.max(n, tonumber(z.unterwegs) or 0)
    end
  end
  return n
end

-- Preisvorschlag (Fenster.lua Vorschlagspreis): die Grenze einer Kaufzeile der Engine, sonst der Normalpreis (Beobachten: "ab").
function Liste.Vorschlagspreis(item, art)
  item = tonumber(item)
  local auftraege = Daten("auftraege")
  if art ~= "wunsch" and type(auftraege) == "table" then
    for i = 1, #auftraege do
      local a = auftraege[i]
      if type(a) == "table" and tonumber(a.item) == item and (tonumber(a.grenze) or 0) > 0 then
        return tonumber(a.grenze)
      end
    end
  end
  local tt = Daten("tooltip")
  local t = type(tt) == "table" and tt[item] or nil
  if type(t) == "table" then
    if art == "wunsch" and tonumber(t.ab) then
      return tonumber(t.ab)
    end
    return tonumber(t.n)
  end
  return nil
end

-- ---------------------------------------------------------------------------
-- Schreiben (immer ueber RH.ListenAenderung, Kern.lua)
-- ---------------------------------------------------------------------------

local function Schreibe(op, t)
  if type(RH.ListenAenderung) ~= "function" then
    return nil
  end
  return RH.ListenAenderung(op, t)
end

-- Neue Liste. mehr (optional): zweck, frist, besitzer, fuer. Gibt true, tid oder false, fehler zurueck.
function Liste.Neu(art, name, mehr)
  if art ~= "vorrat" and art ~= "wagen" and art ~= "wunsch" then
    return false, T("art_falsch")
  end
  if type(name) ~= "string" then
    name = ""
  end
  name = Ohne(name)
  if name == "" then
    name = Liste.NeuerName(art)
  end
  if string.len(name) > 60 then
    return false, T("name_falsch")
  end
  local t = { typ = art, name = name }
  if type(mehr) == "table" then
    for _, k in ipairs({ "zweck", "frist", "besitzer", "fuer" }) do
      if mehr[k] ~= nil then
        t[k] = mehr[k]
      end
    end
  end
  local e = Schreibe("neue_liste", t)
  if not e or not e.tid then
    return false, T("nicht_gespeichert")
  end
  return true, e.tid
end

-- Felder einer Zeile setzen; gibt es das Item in der Liste noch nicht, wird die Zeile angelegt (neu). Wie Speichere im alten
-- Fenster: geschrieben werden nur geaenderte Felder (setze, basis = zuletzt geladener rev); eine neue Vorratszeile mit nur
-- einer Menge bekommt ziel = min = Menge; senkt man das Ziel unter Mindest, sinkt Mindest mit. "limit" ist ein Kuerzel fuer das
-- Preisfeld der Art (kauflimit bzw. zielpreis). Gibt true, id (bzw. "nichts") oder false, fehler zurueck.
function Liste.Setze(listeId, item, felder)
  item = tonumber(item)
  if not item or item <= 0 then
    return false, T("item_fehlt")
  end
  local sicht = Sicht()
  local l = sicht and sicht.listen[listeId]
  if not l then
    return false, T("liste_fehlt")
  end
  local roh = {}
  for k, v in pairs(felder or {}) do
    if k == "limit" then
      k = Liste.PreisFeld(l.art)
    end
    roh[k] = v
  end
  local gut, fehler = PruefeFelder(roh)
  if not gut then
    return false, fehler
  end
  local z = Liste.Zeile(sicht, l.id, item)
  if z and z.vorschau then
    return false, T("vorschau")
  end
  if not z then
    if l.art == "vorrat" then
      if gut.menge then
        gut.ziel = gut.ziel or gut.menge
        gut.min = gut.min or gut.menge
        gut.menge = nil
      end
      if gut.ziel and not gut.min then
        gut.min = gut.ziel
      end
      if (gut.ziel or 0) < 1 then
        return false, T("menge_mindestens")
      end
    elseif (gut.menge or 0) < 1 then
      return false, T("menge_mindestens")
    end
  elseif l.art == "vorrat" and gut.menge then
    gut.ziel = gut.ziel or gut.menge
    gut.menge = nil
  end
  if l.art == "vorrat" then
    local alt = z or {}
    local ziel = gut.ziel or tonumber(alt.ziel)
    local min = gut.min or tonumber(alt.min)
    local max = gut.max or tonumber(alt.max)
    if gut.ziel and min and min > gut.ziel and not gut.min then
      gut.min = gut.ziel                         -- wie das alte Fenster: das Ziel zieht Mindest mit nach unten
      min = gut.ziel
    end
    if min and ziel and min > ziel then
      return false, TF("min_ueber_ziel", min, ziel)
    end
    if ziel and max and max > 0 and ziel > max then
      return false, TF("ziel_ueber_max", ziel, max)
    end
  end
  if z then
    local geaendert, n = {}, 0
    for k, v in pairs(gut) do
      local jetzt = z[k]
      if k ~= "notiz" then
        jetzt = tonumber(jetzt)
      end
      if jetzt ~= v then
        geaendert[k] = v
        n = n + 1
      end
    end
    if n == 0 then
      return true, "nichts"
    end
    local e = Schreibe("setze", { zeile = z.id, basis = z.basisRev or 0, felder = geaendert })
    if not e then
      return false, T("nicht_gespeichert")
    end
    return true, z.id
  end
  local e = Schreibe("neu", { liste = l.id, item = item, felder = gut })
  if not e or not e.tid then
    return false, T("nicht_gespeichert")
  end
  return true, e.tid
end

local function FindeZeile(zeile)
  if type(zeile) == "table" then
    return zeile
  end
  local sicht = Sicht()
  return sicht and sicht.nach and sicht.nach[zeile] or nil
end

-- Zeile von der Liste nehmen (loesche mit basis). Nicht bei Zeilen aus dem Profilassistenten vor dem Abgleich (wie LoescheZeile).
function Liste.Entferne(zeile)
  local z = FindeZeile(zeile)
  if type(z) ~= "table" or not z.id then
    return false, T("zeile_fehlt")
  end
  if z.vorschau then
    return false, T("vorschau")
  end
  local e = Schreibe("loesche", { zeile = z.id, basis = z.basisRev or 0 })
  if not e then
    return false, T("nicht_gespeichert")
  end
  return true, z.id
end

-- Wagen abschliessen (erledigt). Wie ListenAktion im alten Fenster nur fuer Wagen.
function Liste.Abschliessen(listeId)
  local sicht = Sicht()
  local l = sicht and sicht.listen[listeId]
  if not l then
    return false, T("liste_fehlt")
  end
  if l.art ~= "wagen" then
    return false, T("nur_wagen")
  end
  local e = Schreibe("erledigt", { liste = l.id })
  if not e then
    return false, T("nicht_gespeichert")
  end
  return true, l.id
end

-- Liste loeschen (loesche_liste). Die Rueckfrage (zweiter Klick) macht die Oberflaeche.
function Liste.Loesche(listeId)
  local sicht = Sicht()
  local l = sicht and sicht.listen[listeId]
  if not l then
    return false, T("liste_fehlt")
  end
  local e = Schreibe("loesche_liste", { liste = l.id })
  if not e then
    return false, T("nicht_gespeichert")
  end
  return true, l.id
end

-- Profilassistent "uebernehmen" (Fenster.lua Assi.Merken): t = { vorlage, vorlageName, besitzer, charName, aktivitaet, abende,
-- posten = { { item, ziel, eigen = 0|1 } }, ohne = { item, ... } }. Gibt es fuer besitzer und vorlage schon ein Profil, geht
-- profil_setze, sonst neues_profil. Gibt true, id, "neu"|"geaendert" oder false, fehler zurueck.
function Liste.ProfilMerken(t)
  if type(t) ~= "table" or type(t.vorlage) ~= "string" or t.vorlage == "" then
    return false, T("keine_vorlage")
  end
  local sicht = Sicht()
  local l = Liste.Profil(sicht, t.besitzer, t.vorlage)
  if l then
    local e = Schreibe("profil_setze", { liste = l.id, aktivitaet = t.aktivitaet, abende = t.abende, posten = t.posten, ohne = t.ohne })
    if not e then
      return false, T("nicht_gespeichert")
    end
    return true, l.id, "geaendert"
  end
  local name = tostring(t.vorlageName or t.vorlage) .. " (" .. tostring(t.charName or RH.Name()) .. ")"
  local e = Schreibe("neues_profil", { vorlage = t.vorlage, name = name, besitzer = t.besitzer, aktivitaet = t.aktivitaet, abende = t.abende,
                                       posten = t.posten, ohne = t.ohne })
  if not e or not e.tid then
    return false, T("nicht_gespeichert")
  end
  return true, e.tid, "neu"
end

-- Fehlendes auf einen Wagen, der die Vorratsliste vorratId auffuellt (Fenster.lua Assi.Wagen): gibt es schon einen offenen
-- fuer diese Liste, wird er nachgefuehrt (setze/neu), kein zweiter. offen = { { item, fehlt } } (nur, was man kauft).
-- Gibt true, wagenId, neu, geaendert, neuerWagen oder false, fehler zurueck.
function Liste.Auffuellen(vorratId, vorlageName, offen)
  if not vorratId then
    return false, T("liste_fehlt")
  end
  if type(offen) ~= "table" or #offen == 0 then
    return false, T("nichts_zu_kaufen")
  end
  local sicht = Sicht() or { folge = {}, listen = {}, zeilen = {} }
  local wagen = nil
  for i = 1, #sicht.folge do
    local w = sicht.listen[sicht.folge[i]]
    if w and w.art == "wagen" and w.fuer ~= nil and w.fuer == vorratId then
      wagen = w.id
    end
  end
  local neuerWagen = false
  if not wagen then
    local e = Schreibe("neue_liste", { typ = "wagen", name = TF("auffuellen_name", tostring(vorlageName or "")), zweck = "versorgung", fuer = vorratId })
    wagen = e and e.tid
    neuerWagen = true
    if not wagen then
      return false, T("nicht_gespeichert")
    end
    sicht = Sicht() or sicht
  end
  local neu, geaendert = 0, 0
  for i = 1, #offen do
    local p = offen[i]
    local item, fehlt = tonumber(p.item), tonumber(p.fehlt) or 0
    if item and fehlt > 0 then
      local z = Liste.Zeile(sicht, wagen, item)
      if z then
        local soll = (tonumber(z.gekauft) or 0) + fehlt
        if tonumber(z.menge) ~= soll then
          Schreibe("setze", { zeile = z.id, basis = z.basisRev or 0, felder = { menge = soll } })
          geaendert = geaendert + 1
        end
      else
        Schreibe("neu", { liste = wagen, item = item, felder = { menge = fehlt } })
        neu = neu + 1
      end
    end
  end
  return true, wagen, neu, geaendert, neuerWagen
end

-- ---------------------------------------------------------------------------
-- Auftrag an das Programm: "Fuer Beruf leveln einkaufen" (S4, Klarstellung zu S20/S21, O4/O5/O11)
-- ---------------------------------------------------------------------------
-- Die Liste legt das Programm an, nicht das Addon: dieselbe Rechnung wie die Seite (berufleveln.vorschau, dann speichere), mit
-- Rezepten, eigenem Bestand und Budget. Das Addon schreibt einen Eintrag "berufsliste" { c = Charakter "Name-Realm", b = Beruf
-- (Kennung wie im Paket berufVorlage), z = "300" | "plus100" | "rang" | "gold", g = Gold-Budget in Kupfer (nur bei "gold") } und
-- merkt ihn in RobsHandelDB.grob.berufAuftraege { nr, t, c, b, z, g }. Die Antwort steht nach dem Abgleich im Paket
-- (berufVorlage.a: nr, t, l = "L<id>" oder f = Fehlercode). Liste.BerufsAuftraege sagt je Auftrag, wo er steht:
--   wartet     noch nicht beim Programm (kein /reload seitdem oder das Programm hat die Datei noch nicht gelesen)
--   gelesen    das Programm hat quittiert, aber nicht geantwortet (aelteres Programm): bleibt so, bis AUFTRAG_TAGE um sind
--   angelegt   Antwort mit Liste; da = true, sobald die Liste in der Sicht steht
--   fehler     Antwort mit Fehlercode f; f = "alt": quittiert, aber aelter als die aelteste Antwort im Export (berufVorlage.ag, die
--              Antworten sind gekuerzt), also keine Antwort mehr zu erwarten: die Liste steht ggf. schon in "Alle Listen"
-- Derselbe Auftrag (Charakter, Beruf, Vorlage, Budget) wird nicht zweimal geschickt, solange er wartet; das Programm legt auch fuer
-- einen doppelt gelesenen Eintrag keine zweite Liste an.
local BERUF_ZIELE = { ["300"] = true, plus100 = true, rang = true, gold = true }
local AUFTRAG_TAGE = 14
local AUFTRAG_FERTIG = 86400        -- beantwortete Auftraege bleiben noch einen Tag sichtbar
if type(RH.BLEIBT) == "table" then
  RH.BLEIBT.berufsliste = true      -- der Eintrag bleibt in der Ablage bis zur Quittung des Programms, wie Listenaenderungen
end

local function Auftraege(anlegen)
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return nil
  end
  if type(db.grob) ~= "table" then
    if not anlegen then
      return nil
    end
    db.grob = {}
  end
  if type(db.grob.berufAuftraege) ~= "table" then
    if not anlegen then
      return nil
    end
    db.grob.berufAuftraege = {}
  end
  return db.grob.berufAuftraege
end

local function Quittung()
  if RH.quittungGilt == false then
    return 0
  end
  return tonumber(Daten("quittung")) or 0
end

-- Die Antwort des Programms auf den Auftrag a (aus berufVorlage.a) oder nil.
local function Antwort(a)
  local bv = Daten("berufVorlage")
  local liste = type(bv) == "table" and type(bv.a) == "table" and bv.a or {}
  for i = 1, #liste do
    local x = liste[i]
    if type(x) == "table" and tonumber(x.nr) == tonumber(a.nr) and tonumber(x.t) == tonumber(a.t) then
      return x
    end
  end
  return nil
end

-- Alle gemerkten Auftraege mit ihrem Stand (neueste zuerst): { nr, t, c, b, z, g, stand, l, f, bis, k, da }. Raeumt dabei auf:
-- aelter als AUFTRAG_TAGE, oder beantwortet (Liste da bzw. Fehler) und aelter als AUFTRAG_FERTIG.
function Liste.BerufsAuftraege()
  local roh = Auftraege(false)
  local aus = {}
  if not roh then
    return aus
  end
  local jetzt = time and time() or 0
  local sicht = Sicht()
  local quittung = Quittung()
  local bv = Daten("berufVorlage")
  local ag = type(bv) == "table" and tonumber(bv.ag) or nil
  local bleibt = {}
  for i = 1, #roh do
    local a = roh[i]
    if type(a) == "table" and tonumber(a.nr) and tonumber(a.t) then
      local x = { nr = tonumber(a.nr), t = tonumber(a.t), c = a.c, b = a.b, z = a.z, g = tonumber(a.g) }
      local antwort = Antwort(a)
      if antwort and antwort.l then
        x.stand, x.l, x.bis, x.k = "angelegt", antwort.l, tonumber(antwort.bis), tonumber(antwort.k)
        x.da = sicht ~= nil and sicht.listen[antwort.l] ~= nil
      elseif antwort then
        x.stand, x.f = "fehler", tostring(antwort.f or "fehler")
      elseif quittung >= x.nr and ag and x.t < ag then
        x.stand, x.f = "fehler", "alt"
      elseif quittung >= x.nr then
        x.stand = "gelesen"
      else
        x.stand = "wartet"
      end
      local alter = jetzt - x.t
      local fertig = (x.stand == "angelegt" and x.da) or x.stand == "fehler"
      if alter <= AUFTRAG_TAGE * 86400 and not (fertig and alter > AUFTRAG_FERTIG) then
        table.insert(bleibt, a)
        table.insert(aus, x)
      end
    end
  end
  if #bleibt ~= #roh then
    RobsHandelDB.grob.berufAuftraege = bleibt
  end
  table.sort(aus, function(p, q)
    if p.t ~= q.t then
      return p.t > q.t
    end
    return p.nr > q.nr
  end)
  return aus
end

-- Auftrag schreiben. c: Charakter "Name-Realm", b: Beruf, z: Vorlage (BERUF_ZIELE), g: Gold-Budget in Kupfer (nur bei "gold").
-- Gibt true, nr oder false, fehler zurueck.
function Liste.BerufsAuftrag(c, b, z, g)
  if type(c) ~= "string" or c == "" or type(b) ~= "string" or b == "" or not BERUF_ZIELE[z] then
    return false, T("auftrag_falsch")
  end
  local t = { c = c, b = b, z = z }
  if z == "gold" then
    g = tonumber(g)
    if not g or g <= 0 or g > GELD_BIS or g ~= math.floor(g) then
      return false, T("auftrag_budget")
    end
    t.g = g
  end
  local offen = Liste.BerufsAuftraege()
  for i = 1, #offen do
    local a = offen[i]
    if (a.stand == "wartet" or a.stand == "gelesen") and a.c == c and a.b == b and a.z == z and a.g == t.g then
      return false, T("auftrag_wartet")
    end
  end
  if type(RH.Eintrag) ~= "function" then
    return false, T("nicht_gespeichert")
  end
  local e = RH.Eintrag("berufsliste", t)
  local liste = Auftraege(true)
  if not e or not liste then
    return false, T("nicht_gespeichert")
  end
  table.insert(liste, { nr = e.nr, t = e.zeit, c = c, b = b, z = z, g = t.g })
  return true, e.nr
end

-- ---------------------------------------------------------------------------
-- Was eine Zeile gerade bewirkt (fuer die Anzeige in GrobListen.lua)
-- ---------------------------------------------------------------------------

-- l, z: Liste und Zeile der Sicht; p: Posten mit offen (bool) und fehlt (Stueck); kz: Zeile aus RH.Kauf.Liste oder nil.
-- Gibt einen Schluessel zurueck: "fertig" | "zurueck" (Gold reicht nicht) | "wartet" (Preis ueber Limit) | "kauf" (wird gekauft,
-- unter Limit) | "abgleich" (eigene Aenderung, Companion rechnet noch) | "beobachtet" (Wunsch ohne Kaufzeile) |
-- "kein_bedarf" (Vorrat ueber Mindest / ohne Kaufzeile) | "offen" (ohne Kaufliste: noch zu kaufen); dazu den Grund aus der Kaufliste.
function Liste.Wirkung(l, z, p, kz)
  if type(p) == "table" and p.offen == false then
    return "fertig"
  end
  if type(kz) == "table" then
    local teil = nil
    if type(kz.teile) == "table" then
      for i = 1, #kz.teile do
        local t = kz.teile[i]
        if type(t) == "table" and l and (t.l == l.id or (t.l == nil and t.art == l.art)) then
          teil = t
          break
        end
      end
    end
    if kz.warten == true or kz.wartet == true then
      return "wartet", kz.warum
    end
    if teil and teil.ok == false then
      return "wartet", kz.warum
    end
    if kz.bez == false then
      return "zurueck", kz.zgrund
    end
    local offenJetzt = tonumber(kz.offenJetzt or kz.bedarf)
    if offenJetzt and offenJetzt <= 0 then
      return "fertig"
    end
    if teil and teil.ok == nil and tonumber(kz.unterJetzt or kz.unter) == 0 then
      return "wartet", kz.warum
    end
    return "kauf", kz.warum
  end
  if type(z) == "table" and z.wartet then
    return "abgleich"
  end
  if l and l.art == "wunsch" then
    return "beobachtet"
  end
  if type(RH.Kauf) == "table" and type(RH.Kauf.Liste) == "function" then
    return "kein_bedarf"
  end
  return "offen"
end

-- ---------------------------------------------------------------------------
-- Shift-Klick und Ziehen in ein GROB-Feld
-- ---------------------------------------------------------------------------

local felder = {}                    -- angemeldete Eingabefelder: { feld, rueckruf }
local letzter = nil                  -- { id, um }: derselbe Klick kommt ueber beide Haken
local gehakt = false

-- Item-ID aus einem Link, einer Zahl oder einem Namen (Fenster.lua ItemAusEingabe).
function Liste.ItemAusText(text)
  if type(text) ~= "string" then
    return nil
  end
  local id = tonumber(string.match(text, "item:(%d+)"))
  if id then
    return id
  end
  text = Ohne(text)
  if text == "" then
    return nil
  end
  if string.find(text, "^%d+$") then
    return tonumber(text)
  end
  local info = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if type(info) == "function" then
    local ok, _, link = pcall(info, text)
    if ok and type(link) == "string" then
      return tonumber(string.match(link, "item:(%d+)"))
    end
  end
  return nil
end

-- Ein Item, das gerade am Cursor haengt (Ziehen auf ein Feld): Id, danach Cursor freigeben (nichts wird bewegt).
function Liste.ItemVomCursor()
  if not GetCursorInfo then
    return nil
  end
  local art, id, link = GetCursorInfo()
  if art ~= "item" then
    return nil
  end
  if ClearCursor then
    ClearCursor()
  end
  return tonumber(id) or (type(link) == "string" and tonumber(string.match(link, "item:(%d+)"))) or nil
end

-- Ein GROB-Eingabefeld anmelden: rueckruf(item, link) wird bei Shift-Klick gerufen, solange feld sichtbar ist und den Fokus hat.
function Liste.MeldeFeld(feld, rueckruf)
  if feld and type(rueckruf) == "function" then
    table.insert(felder, { feld = feld, rueckruf = rueckruf })
  end
end

-- Das angemeldete Feld mit Fokus, oder nil. Nur dieses bekommt den Link.
function Liste.FeldMitFokus()
  for i = 1, #felder do
    local f = felder[i].feld
    if f and f.IsVisible and f:IsVisible() and f.HasFocus and f:HasFocus() then
      return felder[i]
    end
  end
  return nil
end

function Liste.NimmLink(...)
  local x = Liste.FeldMitFokus()
  if not x then
    return false                     -- kein GROB-Feld hat den Fokus: der Link gehoert dem Chat oder dem alten Fenster
  end
  local link = nil
  for i = 1, select("#", ...) do
    local wert = select(i, ...)
    if type(wert) == "string" and string.find(wert, "item:%d+") then
      link = wert
      break
    end
  end
  if not link then
    return false
  end
  local id = tonumber(string.match(link, "item:(%d+)"))
  local jetzt = GetTime and GetTime() or 0
  if letzter and letzter.id == id and jetzt - letzter.um < LINK_DOPPELT then
    return false
  end
  letzter = { id = id, um = jetzt }
  x.rueckruf(id, link)
  return true
end

local function HakeLinks()
  if gehakt or not hooksecurefunc then
    return
  end
  gehakt = true
  if type(ChatFrameUtil) == "table" and type(ChatFrameUtil.InsertLink) == "function" then
    hooksecurefunc(ChatFrameUtil, "InsertLink", function(...)
      RH.Sicher("GROB Link", Liste.NimmLink, ...)
    end)
  end
  if type(ChatEdit_InsertLink) == "function" then
    hooksecurefunc("ChatEdit_InsertLink", function(...)
      RH.Sicher("GROB Link", Liste.NimmLink, ...)
    end)
  end
end

-- Nach dem Laden aller Addons haken (wie Fenster.lua): dann sitzt der Haken auch hinter einem Addon, das die Funktion ersetzt.
if RH.Bei then
  RH.Bei("PLAYER_LOGIN", function()
    RH.Sicher("GROB Link-Haken", HakeLinks)
  end)
end
