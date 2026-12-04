-- GROB, Kopf der Uebersicht im Spiel (S1, S6, S7; doku\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md Abschnitte 3, 6b, 6c und
-- doku\Kopf-Abschnitt-Daten-2026-12-03.md). Vorbild ist der Kopf der Startseite im Programm (handel\fenster\karten.py: _block_kopf,
-- _kacheln, _kachel_lager, _block_gold): gleiche Bloecke, gleiche Reihenfolge, gleiche Woerter, gleiche Farben.
--
--   1. Statuszeile: Ein Addon kann nicht pruefen, ob das Programm laeuft. Ehrlich ist: gruen "Daten vom Programm, HH:MM" (englisch
--      "Program data from HH:MM", O12); gelb "Das Programm hat deine letzten Daten noch nicht gesehen – läuft es?" erst, wenn es
--      Eintraege nicht quittiert hat, die es seit dem vorigen Laden laengst haette lesen koennen (GB.CompanionLage().ungesehen; direkt
--      nach einem /reload bleibt es ruhig); ohne Daten.lua grau "ohne Programm". Dahinter "Preise von HH:MM" (kopf.preise).
--      Das Alter der Daten kommt aus derselben Quelle wie die Fusszeile (GB.CompanionLage).
--   2. Rechts in derselben Zeile: "Programm x · Addon y"; passt das Datenformat nicht (RH.datenLage "zu_neu") oder erwartet der
--      Companion eine andere Addon-Version (kopf.addon), steht der Hinweis davor (gelb).
--      Kennt das Programm eine neuere Fassung bei GitHub (kopf.neu, nur dann im Export: handel\kopfdaten.neue_fassung), steht
--      davor gelb "Neue Fassung 0.38.0 – /grob hallo" (englisch "New version 0.38.0 – /grob welcome"); der Tooltip nennt die
--      Adresse, ein Klick zeigt die letzte Seite der Begruessung mit dem Kopierfeld (RH.GrobBegruessung.Zeige(4)).
--      Programm und Addon haben EINE Fassung (handel.VERSION = RH.version); "Programm x" ist die des laufenden Programms.
--   3. Kennzahlen: Gold aller Charaktere (ohne Programm: dein Gold, live) und Lagerwert mit "davon frei · seit gestern".
--      "Handelsgold frei" steht seit S20 nicht mehr hier (kopf.hg bleibt im Export fuer aeltere Addons, wird aber nicht gezeigt);
--      der Platz ist fuer das Drop-Highlight der Gilde vorgesehen.
--   4. Graph "Gold, 7 Tage" (7/14/30): Gold und Lagerwert als zwei Linien, Tagesstreifen, Hilfslinien, Maus je Tag.
--   5. (S2d) Dahinter in derselben Reihe die Kacheln wie karten.seite_jetzt: "Posten gedeckt", "Raid", "Nächster Termin" aus dem
--      Abschnitt "uebersicht" (handel\grobexport\uebersicht.py). Fehlt er, fehlen sie. Alle Kacheln stehen in EINER Reihe, gleich
--      breit ueber die ganze Breite (Breite aus der Zahl der Kacheln). Platz fuer hoechstens KACHELN_MAX (7) Kacheln; schmaler als
--      KACHEL_MIN wird keine (K.KachelnMoeglich). Was in einer Kachel nicht passt, kuerzt der Client; der volle Text steht im Tooltip.
--   6. (S14) Ein Platz rechts in der Kachelreihe (eine schmale Kachel, ZUSATZ_BREITE x 42, versteckt, bis ihn jemand nutzt) fuer
--      spaetere Zusaetze. Anmelden mit K.ZusatzZeichne(function(rahmen) ... end); K.ZusatzPlatz(k) gibt den Rahmen. Dann wird die
--      Reihe schmaler, und K.Zeichne ruft die Funktion bei jedem Zeichnen (in pcall). Der Duebel Counter steht seit 0.33 in der
--      Titelleiste des Fensters (RH.Grob.TitelZusatz), der Platz hier ist leer.
-- Fehlt der Abschnitt "kopf" (alte Daten.lua, kein Programm), zeigt der Kopf nur, was er ohne ihn kann: kein Fehler, keine leeren Rahmen.
--
-- Schnittstelle fuer Grob.lua (jede Funktion vorher auf Existenz pruefen; ohne diese Datei bleibt die Uebersicht wie vorher):
--   RH.GrobKopf.HOEHE                         Platz, den Statuszeile und Kennzahlen oben brauchen
--   RH.GrobKopf.Baue(eltern, breite) -> k     Statuszeile und Kennzahlen, oben links an eltern
--   RH.GrobKopf.Zeichne(k)
--   RH.GrobKopf.BaueGraph(eltern, breite, hoehe) -> b   der Block "Gold, 7 Tage" (hoehe: Hoehe der Zeichenflaeche, sonst 52);
--                                                       Lage setzt der Aufrufer; b:GetHeight() ist die ganze Hoehe
--   RH.GrobKopf.ZusatzPlatz(k) -> Rahmen       Platz fuer den Duebel-Zaehler (S14), siehe 6.
--   RH.GrobKopf.ZusatzZeichne(f)               f(rahmen) zeichnet den Zusatzplatz (S14), siehe 6.
--   RH.GrobKopf.ZeichneGraph(b) -> true, wenn der Block zu sehen ist
--   RH.GrobKopf.ZeigtGoldAlle() -> true, wenn die Kennzahl das Gold aller Charaktere zeigt (sonst das eigene, live)
-- Bauregeln wie Grob.lua: CreateFrame nur in Baue..., im Kampf wird nichts gezeichnet, Texte aus GrobSprache.lua.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local K = {}
RH.GrobKopf = K

local STATUS_HOCH = 16
local KACHELN_MAX = 7              -- Plaetze in der einen Kachelreihe (heute fuenf: Gold, Lagerwert, Versorgung, Raid, Termin)
local KACHEL_MIN = 96              -- schmaler wird keine Kachel (Wert "12.345g 67s" in 12 px passt noch)
K.KACHELN_MAX, K.KACHEL_MIN = KACHELN_MAX, KACHEL_MIN
local KACHEL_ABSTAND = 8
local KACHEL_HOCH = 42             -- wie GB.BaueKennzahl
local ZUSATZ_BREITE = 56           -- S14: schmale Kachel fuer eine kleine Zahl mit Symbol
K.ZUSATZ_BREITE = ZUSATZ_BREITE
-- Statuszeile, eine Reihe Kacheln (Gold, Lagerwert, Versorgung, Raid, Termin) wie die Kacheln der Seite
K.HOEHE = STATUS_HOCH + 4 + KACHEL_HOCH + 6

local GRAPH_TAGE = 30              -- laengste Spanne im Abschnitt kopf.tage
local GRAPH_HOCH = 52
local GRAPH_Y = 30                 -- Titel und Legende ueber dem Graphen
local GRAPH_ACHSE = 40             -- links neben der Flaeche: die Zahlen der Hilfslinien (sie decken keine Linie zu)
local TAGE_HOCH = 22               -- zwei kleine Zeilen unter dem Graphen
K.GRAPH_UMRAND = GRAPH_Y + TAGE_HOCH   -- Titel/Legende und Tage um die Zeichenflaeche (fuer Aufrufer, die eine Hoehe vorgeben)
local ZEITRAEUME = { 7, 14, 30 }
local TAG = 86400
local GOLD = { GB.FarbeRGB(GB.GOLD) }         -- --gold der Seite
local LAGER = { GB.FarbeRGB(GB.BLAU) }        -- --blau der Seite
local STREIFEN = { GB.FarbeRGB(GB.WEISS) }    -- --text der Seite

local function Kopf()
  local k = GB.Daten("kopf")
  if type(k) == "table" then
    return k
  end
  return nil
end

-- Im Abschnitt heisst -1 "kein Wert".
local function Wert(x)
  x = tonumber(x)
  if x == nil or x == -1 then
    return nil
  end
  return x
end

local function Plus(schluesselPlus, schluesselMinus, schluesselGleich, d, fmt)
  fmt = fmt or GB.Kurz
  if d > 0 then
    return RH.LF(schluesselPlus, fmt(d)), "gruen"
  elseif d < 0 then
    return RH.LF(schluesselMinus, fmt(-d)), nil
  end
  return L[schluesselGleich], nil
end

-- ---------------------------------------------------------------------------
-- Statuszeile und Versionen (S1, S6)
-- ---------------------------------------------------------------------------

-- Texte nur fuer den Hinweis auf eine neue Fassung (GrobSprache.lua bleibt unveraendert): deutsch nur im deutschen Client.
local function T(de, en)
  if RH.sprache == "de" then
    return de
  end
  return en
end

-- Die Adresse zum Herunterladen wie auf der letzten Seite der Begruessung (GrobBegruessung.lua, B.ADRESSE).
local ADRESSE = "github.com/r0bstercode/GROB/releases/latest"

function K.Adresse()
  local b = RH.GrobBegruessung
  if type(b) == "table" and type(b.ADRESSE) == "string" and b.ADRESSE ~= "" then
    return b.ADRESSE
  end
  return ADRESSE
end

-- kopf.neu: die neuere Fassung, die das Programm bei GitHub gefunden hat (nur gesetzt, wenn es eine gibt). Nil, wenn sie fehlt,
-- kein Fassungstext ist oder schon die eigene ist (Addon schon neu, Programm noch alt).
function K.NeueFassung(kopf)
  if type(kopf) ~= "table" or type(kopf.neu) ~= "string" then
    return nil
  end
  local neu = kopf.neu
  if not string.match(neu, "^%d+%.%d+[%.%d]*$") or string.len(neu) > 15 then
    return nil
  end
  -- nur zeigen, wenn die gemeldete Fassung als Zahl groesser ist als die des Addons (nicht bei gleichem oder neuerem Addon)
  local function teile(s)
    local t = {}
    for z in string.gmatch(tostring(s or ""), "%d+") do t[#t + 1] = tonumber(z) end
    return t
  end
  local a, b = teile(neu), teile(RH.version)
  for i = 1, 4 do
    local x, y = a[i] or 0, b[i] or 0
    if x ~= y then
      if x > y then return neu end
      return nil
    end
  end
  return nil
end

function K.NeuTipp(neu)
  return string.format(T("Neue Fassung %s ist da. Herunterladen: %s – dort GROB-Setup.exe starten, am besten bei geschlossenem "
                         .. "Spiel. Es aktualisiert Programm und Addon; deine Daten bleiben erhalten.\nKlick: Adresse zum Kopieren "
                         .. "(wie /grob hallo, letzte Seite).",
                         "New version %s is available. Download: %s – run GROB-Setup.exe there, best with the game closed. It "
                         .. "updates program and addon; your data stays.\nClick: address to copy (like /grob welcome, last page)."),
                       neu, K.Adresse())
end

-- Klick auf den Hinweis: die letzte Seite der Begruessung mit dem Kopierfeld; ohne sie die Adresse im Chat.
function K.ZeigeAdresse()
  local b = RH.GrobBegruessung
  if type(b) == "table" and type(b.ZeigeAdresse) == "function" then
    if b.ZeigeAdresse() then
      return true
    end
  end
  print("GROB: " .. K.Adresse())
  return false
end

function K.StatusDaten()
  if RH.PruefeDatenLage then
    pcall(RH.PruefeDatenLage)
  end
  local lage = GB.CompanionLage()
  local kopf = Kopf()
  local aus = {}
  local punkt = GB.Farbig(GB.GRAU, " · ")
  if lage.erzeugt <= 0 then
    aus.farbe = "grau"
    aus.links = GB.Farbig(GB.GRAU, L["kopf_ohne"])
    aus.tippLinks = L["kopf_ohne_tipp"]
  else
    local von = RH.LF("kopf_daten_von", GB.Wann(lage.erzeugt))
    local teile, klar = {}, {}
    if lage.ungesehen then
      aus.farbe = "gelb"
      table.insert(teile, GB.Farbig(GB.GELB, L["kopf_ungesehen"]))
      table.insert(teile, GB.Farbig(GB.GRAU, von))
      table.insert(klar, L["kopf_ungesehen"])
    else
      aus.farbe = "gruen"
      table.insert(teile, von)
    end
    table.insert(klar, von)
    if lage.alt then
      aus.farbe = "gelb"
      table.insert(teile, GB.Farbig(GB.GELB, L["stand_alt"]))
      table.insert(klar, L["stand_alt"])
    end
    if kopf then
      local preise = Wert(kopf.preise)
      local text = L["kopf_keine_preise"]
      if preise and preise > 0 then
        text = RH.LF("kopf_preise", GB.Wann(preise))
      end
      table.insert(teile, GB.Farbig(GB.GRAU, text))
      table.insert(klar, text)
    end
    aus.links = table.concat(teile, punkt)
    aus.tippLinks = table.concat(klar, " · ") .. "\n\n" .. L["kopf_tipp"]
  end
  -- rechts: Versionen, davor ein Hinweis, wenn Datenformat oder Addon-Version nicht passen
  local version = tostring(RH.version or "?")
  local v = RH.LF("kopf_addon", version)
  if kopf and type(kopf.tool) == "string" and kopf.tool ~= "" then
    v = RH.LF("kopf_programm", kopf.tool) .. " · " .. v
  end
  -- Hinweise: zuerst die neue Fassung (kopf.neu), dann Datenformat oder Addon-Version. Sichtbar ist nur der erste (die Zeile ist
  -- schmal), alle stehen im Tooltip.
  local hinweise = {}
  local neu = K.NeueFassung(kopf)
  aus.neu = neu
  if neu then
    table.insert(hinweise, string.format(T("Neue Fassung %s – /grob hallo", "New version %s – /grob welcome"), neu))
  end
  aus.tippRechts = v .. "\n\n" .. L["kopf_versionen_tipp"]
  if RH.datenLage == "zu_neu" then
    table.insert(hinweise, L["kopf_zu_neu"])
    if type(RH.datenLageText) == "string" and RH.datenLageText ~= "" then
      aus.tippRechts = RH.datenLageText .. "\n\n" .. aus.tippRechts
    end
  elseif kopf and type(kopf.addon) == "string" and kopf.addon ~= "" and kopf.addon ~= version then
    table.insert(hinweise, RH.LF("kopf_addon_erwartet", kopf.addon))
  end
  if neu then
    aus.tippRechts = K.NeuTipp(neu) .. "\n\n" .. aus.tippRechts
  end
  if #hinweise > 0 then
    aus.rechts = GB.Farbig(GB.GELB, hinweise[1]) .. GB.Farbig(GB.GRAU, " · " .. v)
    aus.tippRechts = table.concat(hinweise, "\n") .. "\n" .. aus.tippRechts
  else
    aus.rechts = GB.Farbig(GB.GRAU, v)
  end
  return aus
end

-- ---------------------------------------------------------------------------
-- Kennzahlen (S7): Gold, alle Charaktere | Lagerwert (wie karten.seite_jetzt; Handelsgold frei entfaellt seit S20).
-- ---------------------------------------------------------------------------

function K.ZeigtGoldAlle()
  local kopf = Kopf()
  return kopf ~= nil and Wert(kopf.gold) ~= nil
end

local function GoldLive()
  if not GetMoney then
    return nil
  end
  local ok, g = pcall(GetMoney)
  if ok then
    return tonumber(GB.Klar(g))
  end
  return nil
end

function K.Kennzahlen()
  local liste = {}
  local kopf = Kopf()
  local gold = kopf and Wert(kopf.gold)
  if gold then
    local t = { titel = L["kachel_gold_alle"], wert = GB.Geld(gold) }
    local gestern = Wert(kopf.goldGestern)
    if gestern then
      t.klein, t.farbe = Plus("kachel_heute_plus", "kachel_heute_minus", "kachel_heute_gleich", gold - gestern)
    end
    table.insert(liste, t)
  else
    local live = GoldLive()
    if live then
      table.insert(liste, { titel = L["kachel_gold_mein"], wert = GB.Geld(live), klein = L["kachel_gold_mein_klein"] })
    end
  end
  local lw = kopf and Wert(kopf.lw)
  local posten = kopf and Wert(kopf.lwPosten)
  if lw and lw >= 0 and posten and posten > 0 then
    local teile, genau = {}, {}
    local frei = Wert(kopf.lwFrei)
    if frei then
      table.insert(teile, RH.LF("kachel_lager_frei", GB.Kurz(frei)))
      table.insert(genau, RH.LF("kachel_lager_frei", GB.Geld(frei)))
    end
    if Wert(kopf.lwGestern) ~= nil then
      local d = tonumber(kopf.lwD) or (lw - Wert(kopf.lwGestern))      -- lwD gilt, solange es ein gestern gibt (auch -1 Kupfer)
      -- in der schmalen Kachel nur das Vorzeichen und der Betrag; "seit gestern" steht im Tooltip
      table.insert(teile, d > 0 and ("+" .. GB.Kurz(d)) or d < 0 and ("-" .. GB.Kurz(-d)) or "±0")
      table.insert(genau, (Plus("kachel_lager_plus", "kachel_lager_minus", "kachel_lager_gleich", d, GB.Geld)))
    end
    local tipp = RH.LF("kachel_lager_tipp", posten)
    if #genau > 0 then
      tipp = table.concat(genau, " · ") .. "\n" .. tipp
    end
    if gold then
      tipp = tipp .. "\n" .. RH.LF("kachel_vermoegen", GB.Geld(gold + lw))
    end
    table.insert(liste, { titel = L["kachel_lager"], wert = GB.Geld(lw), klein = table.concat(teile, " · "), tipp = tipp })
  end
  return liste
end

-- ---------------------------------------------------------------------------
-- Zweite Reihe (S2d): Posten gedeckt | Raid | Nächster Termin wie karten._kachel_versorgung, _kachel_raid, _kachel_termin.
-- ---------------------------------------------------------------------------

local function Uebersicht()
  local u = GB.Daten("uebersicht")
  if type(u) == "table" then
    return u
  end
  return nil
end

-- "Abend"/"Abende" usw. wie karten.EINHEIT_MEHRZAHL; unbekannte Einheit: wie sie ist.
function K.Einheit(e, zahl)
  e = tostring(e or "abend")
  local schluessel = "einheit_" .. e
  if zahl ~= 1 then
    schluessel = schluessel .. "_n"
  end
  local text = L[schluessel]
  if text == schluessel then
    return e
  end
  return text
end

-- "reicht für 1,1 Abende" (r ist zehnfach, wie im Abschnitt); nil ohne Zahl.
function K.Reicht(r, e)
  r = tonumber(r)
  if not r then
    return nil
  end
  local x = math.max(0, r) / 10
  local text
  if x >= 10 or x == math.floor(x) then
    text = GB.Zahl(x)                -- wie karten._komma: ab 10 und ganze Zahlen ohne Nachkomma
  else
    text = GB.Zahl(x, 1)
  end
  return RH.LF("kachel_raid_reicht", text, K.Einheit(e, x))
end

-- "heute", "morgen", "in 4 Tagen"
function K.TerminWann(t)
  t = tonumber(t) or 0
  if t <= 0 then
    return L["termin_heute"]
  elseif t == 1 then
    return L["termin_morgen"]
  end
  return RH.LF("termin_in_tagen", t)
end

-- Titel eines Eintrags wie in kalWoche (h kal/vers/wt/tz). Kalendertitel und Preisfenster schreibt GrobKalender.lua (RH.GrobKalenderText),
-- die Frist der Versorgung wie die Seite "Mindestbestand bis 7.12.". Zweiter Wert false, wenn ein Itemname noch fehlt.
-- tag: der Tag (JJJJ-MM-TT), wenn der Eintrag selbst keinen hat (kalWoche: der Tag gilt).
function K.EintragTitel(e, kurz, tag)
  if type(e) ~= "table" then
    return "", true
  end
  local iso = e.d or tag
  if e.h == "vers" and type(iso) == "string" then
    local j, m, d = string.match(iso, "^(%d+)%-(%d+)%-(%d+)")
    if j then
      return RH.LF("ue_mindest_bis", tonumber(d) .. "." .. tonumber(m) .. "."), true
    end
  end
  local kt = RH.GrobKalenderText
  if type(kt) == "table" and type(kt.Titel) == "function" then
    local ok, text, geladen = pcall(kt.Titel, e, kurz)
    if ok and type(text) == "string" and text ~= "" then
      return text, geladen ~= false
    end
  end
  if e.h == "wt" or e.h == "tz" then
    return (GB.ItemName(tonumber(e.i))), true
  end
  return tostring(e.n or e.ea or ""), true
end

-- Hoechstens n sichtbare Zeichen. Farbcodes (|cAARRGGBB, |r) zaehlen nicht, ein Bild im Text (|T...|t) zaehlt wie ein Zeichen;
-- war beim Abschneiden eine Farbe offen, wird sie geschlossen.
function K.Kuerze(text, n)
  text = tostring(text or "")
  local teile, sichtbar, i, offen = {}, 0, 1, false
  local laenge = string.len(text)
  while i <= laenge do
    local farbe = string.match(text, "^|c%x%x%x%x%x%x%x%x", i)
    local bild = string.match(text, "^|T.-|t", i)
    if farbe then
      table.insert(teile, { farbe, 0 })
      i = i + string.len(farbe)
    elseif string.sub(text, i, i + 1) == "|r" then
      table.insert(teile, { "|r", 0 })
      i = i + 2
    elseif bild then
      table.insert(teile, { bild, 1 })
      i = i + string.len(bild)
    else
      local c = string.match(text, "^[%z\1-\127\194-\244][\128-\191]*", i) or string.sub(text, i, i)
      table.insert(teile, { c, 1 })
      i = i + string.len(c)
    end
  end
  for _, t in ipairs(teile) do
    sichtbar = sichtbar + t[2]
  end
  if sichtbar <= n then
    return text
  end
  local aus, zahl = {}, 0
  for _, t in ipairs(teile) do
    if t[2] == 1 then
      if zahl >= n - 1 then
        break
      end
      zahl = zahl + 1
    elseif t[1] == "|r" then
      offen = false
    else
      offen = true
    end
    table.insert(aus, t[1])
  end
  table.insert(aus, "…")
  if offen then
    table.insert(aus, "|r")
  end
  return table.concat(aus)
end
local Kuerze = K.Kuerze

function K.Kennzahlen2()
  local liste = {}
  local u = Uebersicht()
  if not u then
    return liste
  end
  local v = u.vers
  if type(v) == "table" and (tonumber(v.po) or 0) > 0 then
    local po, g = tonumber(v.po), tonumber(v.g) or 0
    local t = { titel = L["kachel_vers"], wert = RH.LF("kachel_vers_wert", g, po), symbol = "bereich_versorgung" }
    if g >= po then
      t.klein, t.farbe = L["kachel_vers_nichts"], "gruen"
    else
      local ohne = tonumber(v.op) or 0
      if not tonumber(v.ko) then
        t.klein = L["kachel_vers_kein_preis"]
      elseif ohne > 0 then
        t.klein = RH.LF("kachel_vers_rest_ohne", GB.Kurz(tonumber(v.ko)), ohne)
      else
        t.klein = RH.LF("kachel_vers_rest", GB.Kurz(tonumber(v.ko)))
      end
      t.farbe = "gelb"
    end
    t.tipp = L["kachel_vers_tipp"]
    table.insert(liste, t)
  end
  local r = u.raid
  if type(r) == "table" and K.Reicht(r.r, r.e) then
    local t = { titel = L["kachel_raid"], wert = K.Reicht(r.r, r.e), klein = "" }
    if type(r.en) == "string" and r.en ~= "" then
      t.klein = RH.LF("kachel_raid_knapp", r.en)
    end
    if (tonumber(r.r) or 0) < 10 then
      t.farbe = "rot"
      t.klein = GB.Farbig(GB.ROT, t.klein)
    end
    table.insert(liste, t)
  end
  local tm = u.termin
  if type(tm) == "table" and tonumber(tm.t) then
    local t = { titel = L["kachel_termin"] }
    if tonumber(tm.t) < 0 or type(tm.e) ~= "table" then
      t.wert, t.klein = L["termin_keiner"], L["termin_sechs_wochen"]
    else
      local titel = K.EintragTitel(tm.e, false)
      t.wert = K.TerminWann(tm.t)
      t.klein = Kuerze(titel, 34)
      if tm.v then
        t.klein = t.klein .. " · " .. L["ue_vermutet"]
      end
      t.tipp = titel
    end
    table.insert(liste, t)
  end
  return liste
end

-- So viele Kacheln passen in `breite` nebeneinander, ohne schmaler als KACHEL_MIN zu werden (hoechstens KACHELN_MAX).
function K.KachelnMoeglich(breite)
  local n = math.floor(((tonumber(breite) or 0) + KACHEL_ABSTAND) / (KACHEL_MIN + KACHEL_ABSTAND))
  return math.max(0, math.min(KACHELN_MAX, n))
end

function K.Baue(eltern, breite)
  local k = { breite = breite }
  k.status = GB.BaueStatusZeile(eltern, breite)
  k.status:SetPoint("TOPLEFT", eltern, "TOPLEFT", 0, 0)
  -- Klick rechts in der Statuszeile: nur mit Hinweis auf eine neue Fassung (k.neu, aus K.Zeichne) die Adresse zum Kopieren
  k.status.halterRechts:SetScript("OnMouseUp", function()
    if k.neu and not GB.Kampf() then
      RH.Sicher("GROB neue Fassung", K.ZeigeAdresse)
    end
  end)
  k.reihe = GB.BaueKachelReihe(eltern, KACHELN_MAX, breite, { abstand = KACHEL_ABSTAND, bezug = k.status, punkt = "BOTTOMLEFT", y = -4 })
  k.kacheln = k.reihe.kacheln
  -- S14: Platz fuer einen Zusatz rechts in der Reihe: eine schmale Kachel (versteckt, bis ihn jemand nutzt)
  k.zusatz = CreateFrame("Frame", nil, eltern)
  k.zusatz:SetSize(ZUSATZ_BREITE, KACHEL_HOCH)
  k.zusatz:SetPoint("TOPRIGHT", k.status, "BOTTOMRIGHT", 0, -4)
  local rand = k.zusatz:CreateTexture(nil, "BACKGROUND")
  rand:SetAllPoints(k.zusatz)
  GB.Faerbe(rand, GB.FarbeRGB(GB.RAND))
  local grund = k.zusatz:CreateTexture(nil, "BORDER")
  grund:SetPoint("TOPLEFT", k.zusatz, "TOPLEFT", 1, -1)
  grund:SetPoint("BOTTOMRIGHT", k.zusatz, "BOTTOMRIGHT", -1, 1)
  GB.Faerbe(grund, GB.FarbeRGB(GB.KARTE))
  k.zusatz.breite, k.zusatz.hoehe = ZUSATZ_BREITE, KACHEL_HOCH
  k.zusatz:Hide()
  return k
end

function K.ZusatzPlatz(k)
  if type(k) == "table" then
    return k.zusatz
  end
  return nil
end

-- S14: Anmeldung fuer den Zusatzplatz. Gilt fuer jeden Kopf, auch fuer einen, der erst spaeter gebaut wird.
local zusatzZeichne = nil

function K.ZusatzZeichne(f)
  if type(f) == "function" then
    zusatzZeichne = f
  end
end

function K.Zeichne(k)
  if type(k) ~= "table" or GB.Kampf() then
    return
  end
  local status = K.StatusDaten()
  k.neu = status.neu
  GB.FuelleStatusZeile(k.status, status)
  -- eine Reihe: Gold, Lagerwert, dann Versorgung, Raid, Termin; mit genutztem Zusatzplatz (S14) um dessen Breite schmaler
  local liste = {}
  for _, quelle in ipairs({ K.Kennzahlen(), K.Kennzahlen2() }) do
    for _, t in ipairs(quelle) do
      table.insert(liste, t)
    end
  end
  local breite = k.breite
  local z = k.zusatz
  if z and zusatzZeichne then
    z.zeichne = zusatzZeichne
  end
  if z and type(z.zeichne) == "function" then
    breite = k.breite - ZUSATZ_BREITE - KACHEL_ABSTAND
    local ok, fehler = pcall(z.zeichne, z)
    if not ok and RH.Fehler then
      RH.Fehler("GROB Zusatz zeichnen", fehler)
    end
  end
  local passt = K.KachelnMoeglich(breite)
  while #liste > passt do
    table.remove(liste)             -- zu eng: die letzten fallen weg (heute nie: fuenf Kacheln in 760 px)
  end
  GB.FuelleKachelReihe(k.reihe, liste, { breite = breite })
end

-- ---------------------------------------------------------------------------
-- Graph "Gold, 7 Tage" (S7) wie karten._block_gold: Legende mit Endwerten, zwei Linien, Tagesstreifen, Tage darunter.
-- ---------------------------------------------------------------------------

local function Zeitraum()
  local db = RobsHandelDB
  local z = type(db) == "table" and type(db.grob) == "table" and tonumber(db.grob.goldTage) or nil
  for _, x in ipairs(ZEITRAEUME) do
    if x == z then
      return z
    end
  end
  return ZEITRAEUME[1]
end

local function MerkeZeitraum(z)
  local db = RobsHandelDB
  if type(db) ~= "table" then
    return
  end
  if type(db.grob) ~= "table" then
    db.grob = {}
  end
  db.grob.goldTage = z
end

-- Die letzten z Tage aus kopf.tage: { n, gold = {}, lager = {}, zeit = {} } (false = Luecke); eine Reihe mit weniger als zwei Werten
-- entfaellt, entfallen beide, gibt es nil (kein Block).
function K.GraphDaten(tage, z)
  if type(tage) ~= "table" or type(tage.g) ~= "table" or type(tage.l) ~= "table" then
    return nil
  end
  local gesamt = math.max(#tage.g, #tage.l)
  local n = math.min(tonumber(z) or 7, gesamt, GRAPH_TAGE)
  if n < 2 then
    return nil
  end
  local ab = gesamt - n
  local von = tonumber(tage.von) or 0
  local d = { n = n, gold = {}, lager = {}, zeit = {} }
  local mitGold, mitLager = 0, 0
  for j = 1, n do
    local i = ab + j
    local g, l = Wert(tage.g[i]), Wert(tage.l[i])
    d.gold[j] = g or false
    d.lager[j] = l or false
    if g then
      mitGold = mitGold + 1
    end
    if l then
      mitLager = mitLager + 1
    end
    if von > 0 then
      d.zeit[j] = von + (i - 1) * TAG + TAG / 2          -- Tagesmitte (Sommerzeit verschiebt nichts)
    end
  end
  if mitGold < 2 and mitLager < 2 then
    return nil
  end
  for j = 1, n do
    if mitGold < 2 then
      d.gold[j] = false
    end
    if mitLager < 2 then
      d.lager[j] = false
    end
  end
  d.mitGold, d.mitLager = mitGold >= 2, mitLager >= 2
  return d
end

local function Wochentage()
  local aus = {}
  for w in string.gmatch(L["wochentage"], "[^,]+") do
    table.insert(aus, w)
  end
  return aus
end

-- { wt = "Mi", datum = "3.12.", heute = true, wochenende = true } fuer eine Zeit (Tagesmitte); ohne Zeit leer.
local function Tag(t)
  if not t then
    return { wt = "", datum = "", heute = false, wochenende = false }
  end
  local d = date("*t", t)
  local wt = Wochentage()[d.wday] or ""
  return { wt = wt, datum = string.format("%d.%d", d.day, d.month), heute = date("%Y%m%d", t) == date("%Y%m%d"),
           wochenende = d.wday == 1 or d.wday == 7 }
end

-- Hilfslinien nach der Hoehe der Zeichenflaeche: unter 40 px eine (sonst ueberlappen die Beschriftungen), darueber drei.
function K.HilfsLinien(plot)
  if (tonumber(plot) or 0) < 40 then
    return 1
  end
  return 3
end

function K.BaueGraph(eltern, breite, hoehe)
  local plot = tonumber(hoehe) or GRAPH_HOCH
  local b = CreateFrame("Frame", nil, eltern)
  b:SetSize(breite, GRAPH_Y + plot + TAGE_HOCH)
  b.breite = breite
  b.titel = GB.BaueText(b, "GameFontHighlight")         -- s4 wie der Titel einer Karte
  GB.SetzeFarbe(b.titel, GB.WEISS)
  b.titel:SetPoint("TOPLEFT", b, "TOPLEFT", 0, 0)
  b.knoepfe = {}
  for i = 1, #ZEITRAEUME do
    local k = GB.BaueKnopf(b, 24, 14, function(self)
      MerkeZeitraum(self.tage)
      if not GB.Kampf() then
        K.ZeichneGraph(b)
      end
    end)
    k.tage = ZEITRAEUME[i]
    k.text:ClearAllPoints()
    k.text:SetPoint("CENTER", k, "CENTER", 0, 0)
    k.text:SetJustifyH("CENTER")
    k.text:SetText(tostring(ZEITRAEUME[i]))
    k:SetPoint("TOPRIGHT", b, "TOPRIGHT", -(#ZEITRAEUME - i) * 26, 0)
    b.knoepfe[i] = k
  end
  b.legende = {}
  for i = 1, 2 do
    local farbe = GOLD
    if i == 2 then
      farbe = LAGER
    end
    local strich = b:CreateTexture(nil, "ARTWORK")
    strich:SetSize(14, 2)
    GB.Faerbe(strich, farbe[1], farbe[2], farbe[3], 1)
    local text = b:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    text:SetJustifyH("LEFT")
    if text.SetWordWrap then
      text:SetWordWrap(false)
    end
    b.legende[i] = { strich = strich, text = text }
  end
  b.graph = GB.BaueLinienGraph(b, breite - GRAPH_ACHSE, plot, { punkte = GRAPH_TAGE, reihen = 2, maus = true, streifen = true,
                                                                 hilfslinien = K.HilfsLinien(plot), achse = GRAPH_ACHSE })
  b.graph:SetPoint("TOPLEFT", b, "TOPLEFT", GRAPH_ACHSE, -GRAPH_Y)
  b.tage = {}
  for i = 1, GRAPH_TAGE do
    local t = b:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    t:SetJustifyH("CENTER")
    t:Hide()
    b.tage[i] = t
  end
  b:Hide()
  return b
end

local function ZeichneLegende(b, d)
  local eintraege = {}
  local function Letzter(werte)
    for j = #werte, 1, -1 do
      if werte[j] then
        return werte[j]
      end
    end
    return nil
  end
  if d.mitGold then
    table.insert(eintraege, { b.legende[1], RH.LF("graph_gold", GB.Farbig(GB.WEISS, GB.Kurz(Letzter(d.gold)))) })
  else
    b.legende[1].strich:Hide()
    b.legende[1].text:Hide()
  end
  if d.mitLager then
    table.insert(eintraege, { b.legende[2], RH.LF("graph_lager", GB.Farbig(GB.WEISS, GB.Kurz(Letzter(d.lager)))) })
  else
    b.legende[2].strich:Hide()
    b.legende[2].text:Hide()
  end
  local vorher = nil
  for _, e in ipairs(eintraege) do
    local l, text = e[1], e[2]
    l.strich:ClearAllPoints()
    if vorher then
      l.strich:SetPoint("LEFT", vorher, "RIGHT", 12, 0)
    else
      l.strich:SetPoint("LEFT", b, "TOPLEFT", 0, -22)
    end
    l.text:ClearAllPoints()
    l.text:SetPoint("LEFT", l.strich, "RIGHT", 4, 0)
    l.text:SetText(text)
    l.strich:Show()
    l.text:Show()
    vorher = l.text
  end
end

function K.ZeichneGraph(b)
  if type(b) ~= "table" then
    return false
  end
  if GB.Kampf() then
    return false
  end
  local kopf = Kopf()
  local z = Zeitraum()
  local d = K.GraphDaten(kopf and kopf.tage, z)
  if not d then
    b:Hide()
    return false
  end
  b:Show()
  b.titel:SetText(RH.LF("graph_titel", z))
  for i = 1, #b.knoepfe do
    GB.WaehleKnopf(b.knoepfe[i], b.knoepfe[i].tage == z)
  end
  ZeichneLegende(b, d)
  local n = d.n
  local streifen, tipps, tage = {}, {}, {}
  for j = 1, n do
    local t = Tag(d.zeit[j])
    tage[j] = t
    if t.heute then
      streifen[j] = { GOLD[1], GOLD[2], GOLD[3], 0.10 }
    elseif t.wochenende then
      streifen[j] = { STREIFEN[1], STREIFEN[2], STREIFEN[3], 0.06 }
    elseif j % 2 == 1 then
      streifen[j] = { STREIFEN[1], STREIFEN[2], STREIFEN[3], 0.03 }
    else
      streifen[j] = false
    end
    local kopfzeile = t.wt .. " " .. t.datum
    if t.heute then
      kopfzeile = kopfzeile .. " (" .. L["graph_heute"] .. ")"
    end
    local g, l = L["graph_gold_unbekannt"], L["graph_lager_unbekannt"]
    if d.gold[j] then
      g = RH.LF("graph_gold", GB.Geld(d.gold[j]))
    end
    if d.lager[j] then
      l = RH.LF("graph_lager", GB.Geld(d.lager[j]))
    end
    tipps[j] = kopfzeile .. " · " .. g .. " · " .. l
  end
  GB.ZeichneLinienGraph(b.graph, {
    n = n,
    reihen = { { werte = d.lager, farbe = LAGER, dicke = 1.5, punkte = true }, { werte = d.gold, farbe = GOLD, dicke = 2, punkte = true } },
    streifen = streifen, hilfslinien = true, einheit = 10000, tipps = tipps,
  })
  -- Tage darunter: bei 7 jeder, bei 14 jeder zweite, bei 30 jeder fuenfte, von heute rueckwaerts gezaehlt (wie karten.goldbild_tage)
  local schritt = 5
  if n <= 7 then
    schritt = 1
  elseif n <= 14 then
    schritt = 2
  end
  local sp = (b.breite - GRAPH_ACHSE) / n
  for i = 1, #b.tage do
    local fs = b.tage[i]
    local t = tage[i]
    if i <= n and t and t.datum ~= "" and (n - i) % schritt == 0 then
      local text = t.datum
      -- bei 7 Tagen ist kein Platz fuer "27.11" unter jedem Tag: Monat nur am ersten Tag und am Monatsersten
      local tagnr = string.match(t.datum, "^(%d+)%.")
      if n <= 7 and tagnr and i > 1 and tagnr ~= "1" then
        text = tagnr .. "."
      end
      if n <= 14 then
        text = t.wt .. "\n" .. t.datum
      end
      if t.heute then
        text = GB.Farbig(GB.WEISS, text)
      end
      fs:ClearAllPoints()
      fs:SetPoint("TOP", b.graph, "BOTTOMLEFT", math.floor(sp * (i - 0.5) + 0.5), -2)
      fs:SetText(text)
      fs:Show()
    else
      fs:Hide()
    end
  end
  return true
end
