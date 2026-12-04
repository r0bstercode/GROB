-- RobsHandel, GROB-Bereiche "Analysen" und "System" (Welle 3; S2d: gebaut wie die Seiten /analysen und /datenstand,
-- doku\Gestaltung-Regeln.md Abschnitt 8, Zeilen "Analysen › Bilanz/Tag" und "System › Datenstand").
--
-- Quelle der Analysen ist allein die eigene Buchhaltung des Addons (Buch.lua, Messung.lua; Eintraege in RobsHandelDB.eintraege). Das
-- geht ohne Companion. Gezaehlt wird nach denselben Regeln wie handel\sammler\eigen_buch.py (baue_eigene) und
-- handel\auswertung\kaufbelege.py:
--  - Eintraege von Charakteren ohne Nachnamen zaehlen nicht, wenn es denselben Namen mit Nachnamen gibt (eigen_buch.unklare_namen).
--  - Ein Brief zaehlt einmal: gleiche Kennung k und Nummer n, Ereigniszeit binnen 30 Minuten (eigen_buch._einmal).
--  - Briefzeit = Lesezeit + (Resttage - 30) Tage (wie TSM).
--  - AH-Verkauf: post_verkauf, Betrag gebot - provision (die Provision wird mitgemerkt). Alte Abrechnungen aus Messung.lua ('rechnung')
--    nur fuer Zeiten vor dem ersten post_*-Eintrag des Charakters und je Brief einmal. Ohne Item oder ohne Betrag keine Buchung.
--  - AH-Kauf: Kaufbeleg (kauf_ok) und Abrechnung (post_kauf, alte 'rechnung' buyer) desselben Kaufs zaehlen einmal (paarweise je
--    Charakter und Item wie kaufbelege.gruppiere: gleiche Menge, Betrag passt, Zeit binnen 15 Minuten; ein Beleg, dessen Menge die
--    Summe mehrerer Briefe ist, wird mit ihnen ein Kauf). Betrag aus der Abrechnung, sonst aus dem Kaufbeleg.
--  - Haendler: haendler_verkauf und haendler_kauf (Preis je Stueck mal Menge). Reparatur und Porto als Kosten.
--  - Einstellgebuehr: 'einstellung' mit abgebucht; zurueck kommt sie mit dem Verkauf (Abrechnung, Feld einstell). Beides steht getrennt.
--  - Gold per Post zwischen Charakteren (post_geld, post_versand geld) ist kein Handel und zaehlt nicht.
--  - Abgelaufene und abgebrochene Auktionen nur als Anzahl; Klick und Brief desselben Abbruchs zaehlen einmal.
--  - Goldaenderung je Charakter aus den Goldstaenden (Login, Logout); fuer den eingeloggten Charakter das Gold jetzt.
-- Nicht hier: Gewinn nach Einstand ("realisiert", FIFO wie handel\auswertung\bilanz.py) braucht die ganze Kaufgeschichte, die das Addon
-- nach der Quittung des Companions abgibt. Die eigene Spalte heisst deshalb ehrlich "Ein minus Aus", nie "Gewinn".
-- Runde 2 (doku\Spielfenster-Exportfelder-2026-12-03.md, alles freiwillig; fehlt ein Feld, bleibt es wie oben):
--   Paketfeld bilanz          Bilanz mit Quelle "Companion" (Umschalter Companion/Addon rechts in der Filterzeile): Kacheln, Je Item
--                             mit "realisiert" (FIFO, Wort der Seite), offen (Stueck), offener Wert, Summenzeile "weitere", Je Woche.
--   Paketfeld tagesabschluss  nur heute und gestern: Zweck der Kaeufe, Gebuehren verloren; Umschalter "Zettel und Runden" mit
--                             Einkaufszettel, Runden, Empfehlungen, Verbraucht und Nachrechnung. Aeltere Tage wie bisher.
--
-- Aufbau in der Flaeche RH.Grob.Flaeche() (760 x 500), Bausteine aus GrobBausteine.lua (Karten, Kachelreihe, Tabellen, Filterleiste):
--   Bilanz  Kacheln (Erloes am AH netto, AH-Provision, Gekauft, Einstellgebuehren, Ein minus Aus; eine Reihe) · Filter Zeitraum und
--           Zeige · Karte "Je Item" (Tabelle wie die Seite: Item, gekauft, Einstand, verkauft, Erloes; statt "realisiert" Ein minus
--           Aus) · darunter "Weitere Auswertungen": Je Woche und Goldaenderung je Charakter.
--   Tag     Filter Tag (Vortag, die letzten sieben Tage) · Tagesabschluss als Ueberschrift · Kacheln (Gold, Unterschied, Verkauft am
--           AH, Gekauft, Einstellgebuehren) · links Verkauft am AH und Gekauft, rechts Gold je Charakter und Je Tag (Klick waehlt den
--           Tag, Blaettern in die Vergangenheit). "Woher der Unterschied kommt" steht im Tooltip von Unterschied und Gold.
-- Gerechnet wird einmal je Stand der Eintraege (Schluessel aus nr und Anzahl), gezeichnet auf PLAYER_MONEY und MAIL_INBOX_UPDATE
-- (gedrosselt ueber Grob.lua). Kein OnUpdate, im Kampf nichts. Alle Rahmen entstehen in Baue...; Zeichnen fuellt nur.
--
-- Abschnitt "System" (unten, klar abgegrenzt): meldet den Bereich "system" bei Grob.lua an (RH.GrobBereich, wie jede Grob*.lua).
--   Datenstand  wie /datenstand: Satz, Kacheln (Was das Programm weiss, Eigenes Addon), Tipp, Karte "Was das Programm schon weiss" mit der
--               Tabelle Je Bereich (Bereich, Zustand, Grund; mit Fortschritt, wenn das Paket ihn hat, Quellen im Tooltip). Quelle:
--               Paketfeld datenstand (addon_export.datenstandblock). Mit dem Paketfeld datenstandTab dazu die Kachel Eigene Erfassung
--               und der Filter Zeige: Je Bereich, Je Charakter, Je Thema.
--   Status      mit dem Paketfeld sysStatus wie /system: Kacheln (Sammler, Stundenstand, TSM-App, Luecken, Formatpruefung), Quellen:
--               Alter und Zustand, Speicher und Meldungen. Ohne sysStatus der ruhige Satz "kommt" wie der Platzhalter in Grob.lua.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local ABSTAND = 8                  -- zwischen Kacheln, Filtern und Karten (GB.KARTE_ABSTAND)
local KACHEL_HOCH = 42             -- GB.BaueKachelReihe
local FILTER_HOCH = 16             -- GB.BaueFilterLeiste
local KOPF_HOCH = 16               -- Zeile "Tagesabschluss ..." (s4)
local ITEM_HOCH = 24               -- Tabellenzeile mit Item (Bild 20)
local ZEILE_HOCH = 18              -- Tabellenzeile ohne Bild
local TAB_KOPF, TAB_FUSS = 14, 18  -- wie GB.BaueTabelle
local LINKS = 444                  -- linke Spalte wie die Uebersicht; rechts der Rest (308)
local UNTEN_ZEILEN = 5             -- Je Woche und Gold je Charakter (Bilanz), Gold je Charakter (Tag)
local ITEM_ZEILEN_MAX = 14         -- gebaute Zeilen der grossen Tabellen; gezeigt wird, was in die Karte passt
local TAGE = 14                    -- Tage je Seite in der Tabelle Je Tag (wenigstens)
local BLAETTER_HOECHSTENS = 30     -- so weit zurueck: 30 x 14 Tage
local KACHELN_TAG = 7              -- Filter Tag: die letzten sieben Tage
local POST_TAGE = 30
local DOPPELT = 30 * 60            -- derselbe Brief, zweimal gelesen
local ABSTAND_KAUF = 15 * 60       -- Kauf: Fenster, wenn die Post beteiligt ist
local NAH = 5 * 60                 -- Kauf: Fenster zwischen zwei Kaufbelegen
local ABBRUCH_NAH = 15 * 60        -- Klick und Brief eines Abbruchs
local TEILE_HOECHSTENS = 8
local ARTEN = { haendler_verkauf = true, haendler_kauf = true, reparatur = true, post_verkauf = true, post_kauf = true, post_abgelaufen = true,
  post_abgebrochen = true, post_geld = true, post_versand = true, ah_abbruch = true, goldstand = true, rechnung = true, kauf_ok = true,
  einstellung = true }
local POST_ARTEN = { post_verkauf = true, post_kauf = true, post_abgelaufen = true, post_abgebrochen = true, post_geld = true }
local EIN = { ah_verkauf = true, haendler_verkauf = true, gebuehr_zurueck = true }
local VERKAUF = { ah_verkauf = true, haendler_verkauf = true }
local KAUF = { ah_kauf = true, haendler_kauf = true }
-- Felder je Item: Art der Buchung -> { Stueckfeld, Betragsfeld }
local ITEM_FELD = { ah_verkauf = { "verkauft_ah", "erloes_ah" }, haendler_verkauf = { "verkauft_haendler", "erloes_haendler" },
  ah_kauf = { "gekauft_ah", "einkauf_ah" }, haendler_kauf = { "gekauft_haendler", "einkauf_haendler" }, gebuehr = { nil, "gebuehr" },
  gebuehr_zurueck = { nil, "zurueck" } }
local VORRANG = { post = 1, addon = 2 }
local ZEITRAEUME = { "heute", "woche", "monat", "alles" }
local ZEITRAUM_TAGE = { heute = 0, woche = 6, monat = 29 }
local ZEIGE = { "gekauft", "verkauft", "alle" }
local WOCHENTAGE = { "wt_so", "wt_mo", "wt_di", "wt_mi", "wt_do", "wt_fr", "wt_sa" }
local WOCHENTAGE_LANG = { "wl_so", "wl_mo", "wl_di", "wl_mi", "wl_do", "wl_fr", "wl_sa" }
local EREIGNISSE = { "PLAYER_MONEY", "MAIL_INBOX_UPDATE" }
-- System › Datenstand: Zustand eines Bereichs (Paket: voll | eingeschraenkt | noch_nicht) -> Zustandsart (GB.Status) und Wort
local DS_STATUS = { voll = "ok", eingeschraenkt = "teil", noch_nicht = "fehlt" }
local DS_RANG = { voll = 0, eingeschraenkt = 1, noch_nicht = 2 }
local DS_ZEILEN = 16               -- gebaute Zeilen der Tabelle Je Bereich (das Paket hat hoechstens 12 Bereiche)
-- Analysen › Zeitstrahl (S12): Abschnitt "zeitstrahl" (handel\grobexport\zeitstrahl.py: Gold je Charakter, Marken je Tag und Art;
-- Summe und Lagerwert nur vor den letzten 30 Tagen, vs/vl) und kopf.tage (Gold aller Charaktere und Lagerwert der letzten 30 Tage; nicht
-- doppelt exportiert). Eine Tabelle statt vieler Locals (Lua 5.1: hoechstens 200).
local ZS = {
  ZEITRAEUME = { 7, 30, 90 },      -- wie die Seite (ohne "alles"; der Export hat 90 Tage)
  CHARAKTERE = 4,                  -- wie MAX_CHARAKTERE im Export
  MARKEN = 90,                     -- gebaute Marken: hoechstens 3 je Tag bei 30 Tagen, 1 je Tag bei 90 (gebuendelt wie die Seite)
  BUENDEL_LANG = 30,               -- wie zeitstrahl.BUENDEL_LANG: ab mehr Tagen werden alle Marken eines Tages gebuendelt
  BUENDEL_MAX = 3,                 -- sonst ab mehr als so vielen Arten an einem Tag
  ARTEN = { "sammeln", "dungeon", "drop", "verkauf", "kauf", "herstellen", "rezept" },   -- Reihenfolge der Seite (zeitstrahl.ARTEN)
  TEXTE = 3,                       -- t, t2, t3 je Gruppe
  TIPP_ZEILEN = 14,                -- wie die Seite: so viele Ereignisse im Tooltip eines Buendels
  ACHSE = 40,                      -- links neben der Flaeche: Zahlen der Hilfslinien (wie GrobKopf.lua)
  STREIFEN = 44,                   -- Platz fuer Marken ueber der Flaeche der Linien (die Seite laesst oben 74 von 360 px frei)
  TAGE_HOCH = 24,                  -- zwei kleine Zeilen unter dem Graphen
  LEGENDE_HOCH = 14,
  SYMBOL = 16,                     -- groesste Marke; gezeichnet wie die Seite: Tagesbreite - 3, zwischen 9 und 16 px
  RAND = 4,                        -- wie GRAPH_RAND in GrobBausteine.lua (GB.ZeichneLinienGraph): Marken auf derselben Hoehe wie die Linie
  TAG = 86400,
  -- Symbol je Art, wenn die Marke kein eigenes Bild hat (wie zeitstrahl.ART_SYMBOL); Drop ohne Bild ist ein Punkt, "mix" die Zahl
  ART_SYMBOL = { sammeln = "taetigkeit_farmen", dungeon = "instanz_dungeon", verkauf = "aktion_verkaufen", kauf = "aktion_kaufen",
                 herstellen = "taetigkeit_herstellen", rezept = "taetigkeit_herstellen" },
  FILTER_SYMBOL = { drop = "taetigkeit_fund" },   -- nur in der Aufklappliste (die Marke selbst zeigt das Bild des Items)
  WERT = { sammeln = "zw_potenzial", dungeon = "zw_potenzial", drop = "zw_potenzial", verkauf = "zw_ein", kauf = "zw_aus" },
  GOLD = {},                       -- Summe wie der Graph der Uebersicht (GB.GOLD; gefuellt in ZS.Farben)
  LAGER = {},                      -- Lagerwert-Linie (GB.BLAU)
  VERM = {},                       -- Vermoegen (GB.GRUEN, wie die Seite)
  STIEL = {},                      -- Ereignislinie (GB.GRAU, halb durchsichtig)
}
-- Analysen › Erfolgsquote (Welle 7): Abschnitt "erfolg" (handel\grobexport\erfolgsquote.py). Eine Tabelle wie ZS (Lua 5.1: hoechstens
-- 200 Locals); Spalten, Bauen und Zeichnen stehen unten bei den anderen Reitern.
local ER = {
  ZEILEN = 9,                      -- Arten (erfolgsquote.ARTEN): alle in einer Seite
  MIN_FAELLE = 5,                  -- wie erfolgsquote.MIN_FAELLE (nur fuer den Spaltenkopf; die Zeilen nehmen mf aus dem Paket)
  -- Symbol je Art (Begriffe des Symbolsatzes, GB.Sym); ohne Eintrag nur das Wort
  SYMBOL = { einstellen = "aktion_einstellen", halten = "aktion_halten", herstellen = "aktion_herstellen", wette = "aktion_kaufen",
             haendler = "aktion_haendler", investition = "aktion_herstellen", eingestellt = "aktion_einstellen",
             verarbeiten = "aktion_verarbeiten", kaufen = "aktion_kaufen", farmen = "aktion_farmen", behalten = "aktion_behalten",
             pruefen = "aktion_pruefen" },
  MESSWEG = { engine = "er_mw_engine", inv = "er_mw_inv", chance = "er_mw_chance", addon = "er_mw_addon" },
}
-- Charakterlinien in Text- und Grautoenen (die Seite: Textfarbe mit verschiedenen Strichen; Striche kann der Linien-Baustein nicht)
ZS.STIL = { { hex = "WEISS", a = 0.85, dicke = 1.5 }, { hex = "GRAU", a = 0.9, dicke = 1.5 },
            { hex = "WEISS", a = 0.5, dicke = 1.3, punkte = true }, { hex = "GRAU", a = 0.55, dicke = 1.3, punkte = true } }
-- Farben erst beim ersten Zeichnen (GB.FarbeRGB steht beim Laden der Datei vielleicht noch nicht bereit); einmal, danach nichts mehr
function ZS.Farben()
  if ZS.GOLD[1] then
    return
  end
  ZS.GOLD[1], ZS.GOLD[2], ZS.GOLD[3] = GB.FarbeRGB(GB.GOLD)
  ZS.LAGER[1], ZS.LAGER[2], ZS.LAGER[3] = GB.FarbeRGB(GB.BLAU)
  ZS.VERM[1], ZS.VERM[2], ZS.VERM[3] = GB.FarbeRGB(GB.GRUEN)
  ZS.STIEL[1], ZS.STIEL[2], ZS.STIEL[3] = GB.FarbeRGB(GB.GRAU)
  ZS.STIEL[4] = 0.45
  for _, st in ipairs(ZS.STIL) do
    st.farbe = { GB.FarbeRGB(GB[st.hex]) }
  end
end

-- ---------------------------------------------------------------------------
-- Eigene Texte (Deutsch und Englisch, gleiche Schluessel). Die deutschen Woerter sind die der Seite.
-- ---------------------------------------------------------------------------

local DE = {
  f_zeitraum = "Zeitraum",
  zr_heute = "Heute",
  zr_woche = "7 Tage",
  zr_monat = "30 Tage",
  zr_alles = "Alles",
  f_zeige = "Zeige",
  zg_gekauft = "gekauft (%d)",
  zg_verkauft = "verkauft (%d)",
  zg_alle = "alle (%d)",
  seit = "Erfasst seit %s",
  seit_companion = "Erfasst seit %s (ältere Einträge hat das Programm)",
  leer = "Noch nichts erfasst.",
  leer_hinweis = "Das Addon bucht selbst: Verkäufe und Käufe aus der Post, Händler, Einstellgebühren und Reparaturen. Öffne nach dem Handeln den Briefkasten.",
  k_erloes = "Erlös am AH, netto",
  k_erloes_klein = "%d Verkäufe",
  k_erloes_tipp = "Nach Provision, wie die Post abrechnet. Dazu beim Händler verkauft: %s.",
  k_provision = "AH-Provision",
  k_provision_klein = "laut Abrechnung",
  k_provision_tipp = "Beim Verkauf abgezogen, aus den Abrechnungen der Post (gemessen, nicht geschätzt).",
  k_gekauft = "Gekauft",
  k_gekauft_klein = "%d Käufe",
  k_gekauft_tipp = "Am AH %s, beim Händler %s.",
  k_gebuehr = "Einstellgebühren",
  k_gebuehr_klein = "%s zurück",
  k_gebuehr_klein_tag = "%d abgelaufen",
  k_gebuehr_tipp = "Bezahlt beim Einstellen: %s. Zurück kommt sie mit dem Verkauf: %s. Zurückgekommen: %d abgelaufen, %d abgebrochen.",
  k_netto = "Ein minus Aus",
  k_netto_klein = "Kosten %s",
  k_netto_tipp = "Alles, was hereinkam, minus alles, was hinausging (Reparatur und Porto: %s). Das ist kein Gewinn: den Einstand der verkauften Ware kennt erst das Programm.",
  t_je_item = "Je Item",
  sp_item = "Item",
  sp_gekauft = "gekauft",
  sp_gekauft_tipp = "Stück, am AH und bei Händlern.",
  sp_einstand = "Einstand",
  sp_einstand_tipp = "Bezahlt für die gekauften Stück im Zeitraum.",
  sp_verkauft = "verkauft",
  sp_verkauft_tipp = "Stück am AH; beim Händler steht es im Tooltip.",
  sp_erloes = "Erlös",
  sp_erloes_tipp = "Am AH, netto nach Provision.",
  sp_netto = "Ein minus Aus",
  sp_netto_tipp = "Alle Einnahmen minus alle Ausgaben des Items im Zeitraum. Ein Gewinn ist es erst mit dem Einstand der verkauften Stück.",
  item_leer = "Kein Item in dieser Auswahl.",
  item_fuss = "%d Items",
  tipp_ah_kauf = "Am AH gekauft: %d für %s",
  tipp_haendler_kauf = "Beim Händler gekauft: %d für %s",
  tipp_haendler = "Beim Händler verkauft: %d für %s",
  tipp_provision = "AH-Provision: %s",
  tipp_gebuehr = "Einstellgebühren: %s, zurück %s",
  tipp_ein_aus = "Ein %s, Aus %s",
  nicht_gezaehlt = "Nicht gezählt: %d ohne erkennbares Item, %d ohne Betrag.",
  unklar = "Nicht gezählt (ohne Nachnamen): %s",
  umbuchung = "Gold per Post zwischen Charakteren zählt nicht.",
  realisiert_fehlt = "„realisiert“ (Erlös minus Einstand) zeigt die Seite; dafür braucht es die ganze Kaufgeschichte im Programm.",
  t_je_woche = "Je Woche",
  sp_woche = "Woche",
  woche = "%d, Woche %d",
  sp_erloes_ah = "Erlös am AH",
  sp_einkauf = "Einkauf",
  sp_verkaeufe = "Verkäufe",
  woche_tipp = "Ein %s, Aus %s · beim Händler verkauft %s",
  woche_leer = "Noch keine Woche erfasst.",
  t_gold = "Goldänderung je Charakter",
  sp_charakter = "Charakter",
  sp_aenderung = "Änderung",
  gold_leer = "Noch keine zwei Goldstände im Zeitraum.",
  gold_summe = "Zusammen %s",
  gold_seit = "Seit %s",
  f_tag = "Tag",
  vortag = "‹ Vortag",
  heute = "heute",
  tag_kopf = "Tagesabschluss %s",
  tag_laeuft = "%s · bis jetzt (%s)",
  tag_tipp = "Nur Fakten aus der eigenen Buchhaltung und den Goldständen. Der Tag läuft von Mitternacht bis Mitternacht.",
  datum = "%d.%d.",
  datum_lang = "%d.%d.%d",
  k_gold_jetzt = "Gold jetzt",
  k_gold_abend = "Gold am Abend",
  k_gold_klein = "am Morgen %s",
  k_gold_tipp = "Alle Charaktere mit Goldstand (beim Ein- und Ausloggen gemerkt, für den eingeloggten Charakter das Gold jetzt).",
  k_unterschied = "Unterschied",
  k_unterschied_jetzt = "jetzt minus Morgen",
  k_unterschied_abend = "Abend minus Morgen",
  k_verkauft = "Verkauft am AH",
  woher = "Woher der Unterschied kommt",
  w_verkauft = "Verkauft am AH, nach Provision: %s",
  w_haendler = "Verkauft an Händler: %s",
  w_zurueck = "Einstellgebühr zurück: %s",
  w_gekauft = "Gekauft: %s",
  w_gebuehr = "Einstellgebühren: %s",
  w_kosten = "Porto und Reparatur: %s",
  w_erklaert = "Erklärt durch Buchungen: %s",
  w_rest = "Rest: %s (Beute, Questgold, Gold per Post, Rundung)",
  t_verkauft = "Verkauft am AH",
  sp_stueck = "Stück",
  sp_netto_ah = "Netto",
  verkauft_leer = "An diesem Tag nichts am AH verkauft.",
  verkauft_fuss = "an Händler: %s",
  verkauft_tipp = "%d Verkäufe, %d Stück · Provision %s, netto %s",
  t_gekauft = "Gekauft",
  sp_wo = "Wo",
  wo_ah = "AH",
  wo_haendler = "Händler",
  sp_bezahlt = "Bezahlt",
  gekauft_leer = "An diesem Tag nichts gekauft.",
  t_gold_tag = "Gold",
  sp_morgen = "Morgen",
  sp_abend = "Abend",
  sp_jetzt_kopf = "jetzt",
  sp_unterschied = "Unterschied",
  gold_tag_leer = "Für diesen Tag ist kein Goldstand bekannt.",
  gold_erster = "Morgen: erster Stand des Tages",
  t_je_tag = "Je Tag",
  sp_tag = "Tag",
  sp_ein = "Ein",
  sp_aus = "Aus",
  sp_netto_kurz = "Netto",
  je_tag_tipp = "Klick: diesen Tag zeigen",
  je_tag_zeile = "Ein %s, Aus %s, Netto %s",
  wt_so = "So",
  wt_mo = "Mo",
  wt_di = "Di",
  wt_mi = "Mi",
  wt_do = "Do",
  wt_fr = "Fr",
  wt_sa = "Sa",
  wl_so = "Sonntag",
  wl_mo = "Montag",
  wl_di = "Dienstag",
  wl_mi = "Mittwoch",
  wl_do = "Donnerstag",
  wl_fr = "Freitag",
  wl_sa = "Samstag",
  ds_wissen = "Was das Programm weiß",
  ds_wissen_wert = "%d von %d voll",
  ds_wissen_klein = "%d eingeschränkt, %d noch nicht",
  ds_addon = "Eigenes Addon",
  ds_addon_da = "da",
  ds_addon_alt = "veraltet",
  ds_addon_nicht = "noch nicht gesehen",
  ds_addon_klein = "Stand %s",
  ds_addon_tipp = "Hat das Programm die Daten dieses Addons gelesen? Das steht in der Quittung der Daten.lua; /reload holt neue Daten.",
  ds_tipp = "Tipp: %s",
  ds_t_wissen = "Was das Programm schon weiß",
  ds_t_wissen_tipp = "Je Bereich: voll (alle Quellen da, genug Tage), eingeschränkt (mit Grund) oder noch nicht (mit dem, was fehlt).",
  ds_sp_bereich = "Bereich",
  ds_sp_zustand = "Zustand",
  ds_sp_grund = "Grund",
  ds_voll = "voll",
  ds_eingeschraenkt = "eingeschränkt",
  ds_noch_nicht = "noch nicht",
  ds_alle_da = "Alle Daten da.",
  ds_leer = "Noch kein Datenstand im Paket. Nach dem nächsten /reload mit laufendem Programm steht er hier.",
  -- Runde 2 (Paket: bilanz, tagesabschluss, datenstand k/f/q, datenstandTab, sysStatus)
  q_companion = "Programm",
  q_addon = "Addon",
  zc_gekauft = "gekauft (%d)",
  zc_ohne = "ohne Einstand (%d)",
  zc_rest = "Bestand offen (%d)",
  zc_alle = "alle (%d)",
  kc_real = "Realisiert",
  kc_real_klein = "%s ohne Einstand",
  kc_real_tipp = "Erlös minus Einstand der verkauften Stück (FIFO: die zuerst gekauften zuerst). Dazu %s Erlös ohne Einstand: dafür ist kein Einkauf bekannt.",
  kc_erloes_klein = "wie TSM bucht",
  kc_erloes_tipp = "Nach Provision, wie TSM bucht. Dazu bei Händlern verkauft: %s.",
  kc_provision_klein = "geschätzt: 5 %",
  kc_provision_tipp = "Geschätzt: 5 % vom Brutto. Die gemessene Provision zeigt die Quelle Addon.",
  kc_gebuehr = "Gebühren verloren",
  kc_gebuehr_klein = "%d abgelaufen",
  kc_gebuehr_tipp = "Einstellgebühren abgelaufener Auktionen, geschätzt mit 24 h: %d abgelaufen.",
  kc_rest = "Restbestand",
  kc_rest_klein = "%s Stück",
  kc_rest_tipp = "Potenzial: offener Wert der Reststücke zum Marktwert. Einstand der Reststücke: %s. Ohne Marktpreis: %s.",
  sp_einstand_c_tipp = "Bezahlt für alle gekauften Stück.",
  sp_realisiert = "realisiert",
  sp_realisiert_tipp = "Erlös minus Einstand (FIFO). „offen“: Für die verkauften Stück ist kein Einkauf bekannt.",
  sp_offen_stueck = "offen (Stück)",
  sp_offen_stueck_tipp = "Gekauft und noch nicht verkauft.",
  sp_offen_wert = "offener Wert",
  sp_offen_wert_tipp = "Die offenen Stück zum Marktwert.",
  c_offen = "offen",
  c_keine_daten = "keine Daten",
  c_tipp_kauf = "Gekauft: %d für %s",
  c_tipp_verkauf = "Am AH verkauft: %d für %s",
  c_tipp_haendler = "Bei Händlern verkauft: %s",
  c_tipp_ohne = "Realisiert offen für %d Stück (%s Erlös): kein Einkauf bekannt.",
  c_tipp_rest = "Offen: %d Stück, Wert %s",
  c_tipp_ab = "Abgelaufen: %d",
  c_tipp_variante = "Mehrere Varianten des Items zusammen.",
  c_weitere = "%d weitere Items",
  c_weitere_tipp = "Summe der übrigen Items, die das Paket nicht einzeln enthält.",
  c_fuss = "%d von %d Items",
  c_item_tipp = "Aus der Buchhaltung des Programms (TSM und eigenes Addon), über die ganze Zeit. Realisiert nach FIFO.",
  sp_haendler = "Händler",
  sp_haendler_tipp = "Erlös bei Händlern.",
  sp_ohne_einstand = "ohne Einstand",
  sp_ohne_einstand_tipp = "Erlös, für den kein Einkauf bekannt ist.",
  sp_abgelaufen = "abgelaufen",
  c_woche_tipp = "Einkauf am AH %s, bei Händlern %s",
  f_teil = "Zeige",
  teil_ueberblick = "Überblick",
  teil_mehr = "Zettel und Runden",
  gekauft_zweck = "Versorgung %s · anderes %s",
  zweck_v = "Zweck: Versorgung",
  zweck_a = "Zweck: anderes",
  k_gebuehr_verloren = "Gebühren verloren (geschätzt): %s",
  abschluss_tipp = "Aus dem Tagesabschluss des Programms (nur heute und gestern).",
  t_zettel = "Einkaufszettel der Versorgung",
  sp_regel = "Regel",
  sp_zettel = "Auf dem Zettel",
  sp_bis = "Bis je Stück",
  sp_selber_tag = "Am selben Tag gekauft",
  zettel_leer = "An diesem Tag kein Einkaufszettel.",
  t_runden = "Runden",
  sp_taetigkeit = "Tätigkeit",
  sp_runden = "Runden",
  sp_aktiv = "Aktive Zeit",
  sp_muenzen = "Münzgold",
  sp_beute = "Beute",
  sp_beute_tipp = "Beute, geschätzt",
  sp_je_stunde = "Gold je Stunde",
  zu_kurz = "zu kurz",
  runden_leer = "An diesem Tag keine Runde.",
  t_empf = "Empfehlungen des Tages",
  sp_ausgang = "Ausgang",
  sp_zahl = "Zahl",
  empf_leer = "An diesem Tag keine Empfehlung.",
  empf_fuss = "%d zusammen",
  em_verkauft = "verkauft",
  em_ausgefuehrt = "ausgeführt",
  em_erledigt = "erledigt",
  em_eingestellt = "eingestellt",
  em_spaeter = "später empfohlen",
  em_teilweise = "teilweise",
  em_offen = "noch offen",
  em_nicht_ausgefuehrt = "nicht ausgeführt",
  em_gehalten = "gehalten",
  em_verfallen = "verfallen",
  em_abgelehnt = "abgelehnt",
  em_sonst = "sonst",
  t_verbraucht = "Verbraucht",
  sp_benutzt = "Benutzt",
  verbraucht_leer = "An diesem Tag nichts verbraucht.",
  verbraucht_tipp = "laut Journal des Addons",
  t_nach = "Nachrechnung: nicht genutzte Hinweise",
  sp_menge = "Menge",
  sp_einsatz = "Einsatz",
  sp_erwartet = "Erwartet",
  nach_leer = "Kein ungenutzter Hinweis.",
  nach_tipp = "Hinweise, denen du nicht gefolgt bist: was der Einsatz gewesen wäre und was er erwartet hätte.",
  ds_sp_fortschritt = "Fortschritt",
  ds_f_von = "%s von %s %s",
  ds_f_genug = "%s %s, genug ab %s",
  ds_e_tage = "Tage",
  ds_e_items = "Items",
  ds_e_orte = "Orte",
  ds_e_berufe = "Berufe",
  ds_e_runden = "Runden",
  ds_quellen = "Quellen: %s",
  dsq_tsm = "TSM-Preisdatei",
  dsq_oeffentlich = "öffentliche Marktquelle",
  dsq_scan = "eigene Besuche am Auktionshaus",
  dsq_eigen = "eigenes Addon",
  dsq_buchung = "Buchhaltung",
  dsq_eigen_buchung = "eigene Buchhaltung",
  dsq_rezept_kann = "gelernte Rezepte",
  dsq_runde = "eigene Runden",
  dsq_syndicator = "Syndicator",
  dsq_fojji = "FojjiCore",
  ds_tipp_titel = "Tipp: %s (%s)",
  ds_z_bereich = "Je Bereich",
  ds_z_char = "Je Charakter",
  ds_z_thema = "Je Thema",
  ds_t_char = "Je Charakter",
  ds_char_tipp = "Was jeder Charakter einmal tun muss, damit das eigene Addon alles kennt. Danach /reload oder ausloggen.",
  ds_sp_char = "Charakter",
  ds_sp_login = "Einloggen",
  ds_sp_bank = "Bank",
  ds_sp_post = "Briefkasten",
  ds_sp_auktion = "Auktionen",
  ds_sp_beruf = "Berufsfenster",
  ds_sp_haendler = "Händler",
  ds_erledigt = "erledigt",
  ds_offen = "offen",
  ds_beruf_offen = "%d von %d offen",
  ds_char_leer = "Kein Charakter im Paket.",
  ds_t_thema = "Je Thema",
  ds_thema_tipp = "Sagen das eigene Addon und das fremde dasselbe? Grün heißt: Das fremde Addon ist hier nicht mehr nötig.",
  ds_sp_thema = "Thema",
  ds_sp_gegen = "Verglichen mit",
  ds_sp_urteil = "Urteil",
  ds_sp_eigen = "Eigene Daten",
  ds_th_bestand = "Bestand",
  ds_th_rezepte = "Gelernte Rezepte",
  ds_th_buchhaltung = "Buchhaltung",
  ds_th_markt = "Marktwerte ohne TSM",
  ds_g_bestand = "Syndicator",
  ds_g_rezepte = "FojjiCore",
  ds_g_buchhaltung = "TSM",
  ds_g_markt = "TSM-Preisdatei",
  ds_u_gruen = "bestätigt",
  ds_u_gelb = "weicht teils ab",
  ds_u_rot = "weicht ab",
  ds_u_blau = "nur eigene Daten",
  ds_u_grau = "nicht verglichen",
  ds_eigen_ja = "ja",
  ds_eigen_nein = "noch keine",
  ds_thema_leer = "Kein Thema im Paket.",
  ds_erfassung = "Eigene Erfassung",
  ds_erfassung_wert = "%d von %d bestätigt",
  ds_erfassung_klein = "%d noch ohne eigene Daten",
  ds_erfassung_alle = "alle mit eigenen Daten",
  st_sammler = "Sammler",
  st_laeuft = "läuft",
  st_laeuft_nicht = "läuft nicht",
  st_seit = "seit %s",
  st_sammler_tipp = "Der Sammler holt die TSM-Preisdatei und schreibt das Paket für dieses Addon.",
  st_stunde = "Stundenstand",
  st_stunde_tipp = "Neuester Stundenstand der TSM-Preisdatei (Mindestpreis, Auktionszahl, aktueller Wert): %s.",
  st_app = "TSM-App",
  st_app_ok = "zuletzt ok",
  st_app_fehler = "mit Fehler",
  st_app_tipp = "Wann die TSM-App die Preisdatei zuletzt geschrieben hat: %s. Grün unter 30 Minuten, gelb unter 90 Minuten.",
  st_luecken = "Lücken",
  st_keine = "keine",
  st_luecke_laeuft = "gerade eine Lücke",
  st_luecke_klein = "in Stundenständen",
  st_luecken_tipp = "Stunden ohne neuen Stand in der Preisdatei.",
  st_format = "Formatprüfung",
  st_format_ok = "ok",
  st_format_offen = "%d offen",
  st_abgewiesen = "%d abgewiesen",
  st_nichts_abgewiesen = "nichts abgewiesen",
  st_format_tipp = "%d nicht ausgewertet, %d abgewiesene Dateifassungen.",
  st_t_quellen = "Quellen: Alter und Zustand",
  st_quellen_tipp = "Je Inhalt der TSM-Preisdatei: wie oft er kommt, wie viele Stände da sind, wie alt der neueste ist und ob die Prüfung ihn annimmt.",
  st_sp_inhalt = "Inhalt der Preisdatei",
  st_sp_takt = "Takt",
  st_sp_staende = "Stände",
  st_sp_neu = "Neuester Stand",
  st_sp_alter = "Alter",
  st_sp_pruefung = "Prüfung",
  st_stuendlich = "stündlich",
  st_taeglich = "täglich",
  st_p_ok = "ok",
  st_p_kein = "kein Stand",
  st_p_auff = "auffällig",
  st_quellen_leer = "Keine Quelle im Paket.",
  stq_non_commodity_data = "Mindestpreis, Auktionszahl, aktueller Wert",
  stq_non_commodity_scan_stat = "Marktwert (14 Tage)",
  stq_non_commodity_historical = "Historischer Wert (60 Tage)",
  stq_region_stat = "Regionaler Marktwert",
  stq_region_historical = "Regionaler historischer Wert",
  stq_region_sale = "Regionale Verkäufe und Verkaufsquote",
  stq_commodity_historical = "Historischer Wert für Stapelware (bisher immer leer)",
  st_t_speicher = "Speicher und Meldungen",
  st_sp_was = "Was",
  st_sp_stand = "Stand",
  st_db = "Datenbank",
  st_mb = "%s MB",
  st_meldungen = "Meldungen (die letzten 30)",
  st_meldungen_wert = "%d Warnungen, %d Fehler",
  st_luecken_zeile = "Lücken in den Stundenständen",
  st_luecken_wert = "%d, gerade läuft eine",
  -- Analysen › Zeitstrahl (S12), Wörter wie die Seite /zeitstrahl
  zs_zeitraum = "Zeitraum",
  zs_tage = "%d Tage",
  zs_linien = "Linien",
  zs_summe = "Gold, alle",
  zs_lager = "Lagerwert",
  zs_charaktere = "Charaktere",
  zs_k_gold = "Gold, alle Charaktere",
  zs_k_lager = "Lagerwert",
  zs_k_verm = "Vermögen",
  zs_k_verm_klein = "Gold und Lagerwert",
  zs_k_ereignisse = "Ereignisse",
  zs_k_ereignisse_klein = "im Zeitraum, alle Arten",
  zs_im_zeitraum = "%s im Zeitraum",
  zs_keine_werte = "keine Werte im Zeitraum",
  zs_k_tipp = "Gold: Stand am Ende jedes Tages (heute: bisher), wie im Tagesabschluss. Lagerwert: wie auf der Lagerseite.",
  zs_ohne = "Den Zeitstrahl liefert das Programm. Mit einem neueren Programm und /reload steht er hier.",
  zs_leer = "Für diese Linien gibt es im Zeitraum keine Werte. Wähle oben eine Linie oder einen längeren Zeitraum.",
  zs_heute = "heute",
  zs_unbekannt = "unbekannt",
  zs_ereignis = "%d Ereignis",
  zs_ereignisse = "%d Ereignisse",
  zs_mehr = "… und %d weitere",
  zs_wert = "%s %s",
  zs_gruppe = "%s ×%d",
  za_sammeln = "Sammeltag",
  za_dungeon = "Dungeon und Raid",
  za_drop = "Großer Drop",
  za_verkauf = "Großer Verkauf",
  za_kauf = "Großer Kauf",
  za_herstellen = "Massenherstellung",
  za_rezept = "Rezept gelernt",
  zw_potenzial = "geschätzt %s (Potenzial: Beute zum heutigen Preis)",
  zw_ein = "eingenommen %s",
  zw_aus = "ausgegeben %s",
  zw_herstellen = "%d Herstellungen",
  zs_verm = "Vermögen",
  zs_arten = "Ereignisse",
  zs_arten_alle = "alle ›",
  zs_arten_keine = "keine ›",
  zs_arten_teil = "%d von %d ›",
  zs_arten_zeigen = "Alle zeigen",
  zs_art_an = "gezeigt",
  zs_art_aus = "aus",
  zs_k_ab = "Symbole ab %s",
  -- Analysen › Erfolgsquote (Welle 7), Wörter wie die Seite /analysen?r=erfolg
  er_ohne = "Die Erfolgsquote liefert das Programm. Mit einem neueren Programm und /reload steht sie hier.",
  er_k_arten = "Arten mit Quote",
  er_von = "%s von %s",
  er_ab_faellen = "ab %d Fällen je Art",
  er_k_arten_tipp = "Eine Quote gibt es ab %d abgeschlossenen Fällen je Art. Nur zur Ansicht: Die Quote ändert weder Rang noch Empfehlungen.",
  er_k_ab = "Abgeschlossen",
  er_nicht_messbar = "%s nicht messbar",
  er_alle_messbar = "alle messbar",
  er_k_ab_tipp = "Zeitfenster vorbei und messbar. Gezählt werden die Fälle der letzten %d Tage.",
  er_k_offen = "Noch offen",
  er_naechster = "nächster am %s",
  er_nichts_offen = "nichts offen",
  er_k_offen_tipp = "Das Zeitfenster dieser Fälle ist noch nicht vorbei; sie zählen erst danach.",
  er_k_engine = "Engine",
  er_fertig = "%s Fälle fertig",
  er_ab = "ab %s",
  er_noch_nichts = "noch nichts",
  er_nach_tagen = "nach 7 Tagen",
  er_k_engine_tipp = "Jede Entscheidung der Engine bekommt 7 Tage danach ihren Ausgang. „Unklar“ hat kein Urteil: %s Fälle.",
  er_k_um = "Von dir umgesetzt",
  er_k_um_tipp = "%s von %s abgeschlossenen Empfehlungen ganz oder teilweise umgesetzt. Das sagt nichts darüber, ob sie richtig waren.",
  er_prozent = "%d %%",
  er_zu_wenig = "zu wenig Fälle",
  er_t_arten = "Erfolgsquote je Art",
  er_t_arten_tipp = "Wie oft lag eine Empfehlung nach ihrem Zeitfenster richtig? Vom Programm empfohlen und von dir getan stehen getrennt. „Halten“ ohne wesentlichen Unterschied steht unter Egal. Nur zur Ansicht.",
  er_sp_art = "Art",
  er_sp_empfohlen = "Empfohlen",
  er_sp_empfohlen_tipp = "Fälle, die das Programm empfahl (je Einheit oder Item und Tag einer).",
  er_sp_ab = "Abgeschlossen",
  er_sp_ab_tipp = "Zeitfenster vorbei und messbar.",
  er_sp_richtig = "Richtig",
  er_sp_richtig_tipp = "Anteil richtig unter den abgeschlossenen; unter %d Fällen „zu wenig Fälle“.",
  er_sp_getan = "Von dir getan",
  er_sp_getan_tipp = "Davon abgeschlossene Fälle, in denen du es laut Buchhaltung, Kaufbelegen oder Addon wirklich getan hast.",
  er_sp_richtig_getan = "Richtig, getan",
  er_sp_richtig_getan_tipp = "Anteil richtig unter dem, was du getan hast.",
  er_sp_offen = "Offen",
  er_sp_offen_tipp = "Zeitfenster noch nicht vorbei.",
  er_stand = "Fälle der letzten %d Tage, Stand %s",
  er_tage = "Fälle der letzten %d Tage",
  er_leer = "Noch keine Empfehlung gezählt.",
  er_mw_engine = "Engine, 7 Tage",
  er_mw_inv = "Rechnung, 72 Std.",
  er_mw_chance = "Marktstand, 72 Std.",
  er_mw_addon = "Addon und Buchhaltung, 4 Tage",
  er_tipp_richtig = "%s von %s abgeschlossenen Fällen richtig",
  er_tipp_getan = "Von dir getan: %s, davon %s richtig",
  er_tipp_ohne_getan = "Von dir getan: nicht messbar (dieser Messweg ordnet keine eigenen Käufe oder Verkäufe zu)",
  er_tipp_offen = "%s noch offen, der nächste schließt am %s",
  er_tipp_offen_n = "%s noch offen",
  er_tipp_nm = "Nicht messbar: %s Fälle",
  er_tipp_min = "Eine Quote gibt es ab %d abgeschlossenen Fällen; sie wirkt nicht auf den Rang.",
  er_t_um = "Was du umgesetzt hast",
  er_t_um_tipp = "Aus der Historie, zugeordnet nach Item, Charakter und Zeit. Der Anteil sagt nichts darüber, ob eine Empfehlung richtig war.",
  er_sp_umgesetzt = "Umgesetzt",
  er_sp_teilweise = "Teilweise",
  er_sp_nicht = "Nicht",
  er_sp_nicht_tipp = "Verfallen, abgelehnt oder nach vier Tagen nicht ausgeführt.",
  er_sp_anteil = "Anteil",
  er_sp_anteil_tipp = "Umgesetzt und teilweise je abgeschlossene Empfehlung.",
  er_um_leer = "Noch keine Empfehlung in der Historie.",
}

local EN = {
  f_zeitraum = "Period",
  zr_heute = "Today",
  zr_woche = "7 days",
  zr_monat = "30 days",
  zr_alles = "All",
  f_zeige = "Show",
  zg_gekauft = "bought (%d)",
  zg_verkauft = "sold (%d)",
  zg_alle = "all (%d)",
  seit = "Recorded since %s",
  seit_companion = "Recorded since %s (older entries are with the program)",
  leer = "Nothing recorded yet.",
  leer_hinweis = "The addon keeps its own books: sales and purchases from the mail, vendor, deposits and repairs. Open your mailbox after trading.",
  k_erloes = "AH sales, net",
  k_erloes_klein = "%d sales",
  k_erloes_tipp = "After the AH cut, as the mail settles it. Sold to vendors as well: %s.",
  k_provision = "AH cut",
  k_provision_klein = "from AH mail",
  k_provision_tipp = "Taken on each sale, read from the AH mail (measured, not estimated).",
  k_gekauft = "Bought",
  k_gekauft_klein = "%d purchases",
  k_gekauft_tipp = "At the AH %s, from vendors %s.",
  k_gebuehr = "Deposits",
  k_gebuehr_klein = "%s returned",
  k_gebuehr_klein_tag = "%d expired",
  k_gebuehr_tipp = "Paid when posting: %s. It comes back with the sale: %s. Came back: %d expired, %d cancelled.",
  k_netto = "In minus out",
  k_netto_klein = "Costs %s",
  k_netto_tipp = "Everything that came in minus everything that went out (repairs and postage: %s). This is not a profit: only the program knows the cost of what you sold.",
  t_je_item = "Per item",
  sp_item = "Item",
  sp_gekauft = "bought",
  sp_gekauft_tipp = "Pieces, at the AH and from vendors.",
  sp_einstand = "Cost",
  sp_einstand_tipp = "Paid for the pieces bought in this period.",
  sp_verkauft = "sold",
  sp_verkauft_tipp = "Pieces at the AH; vendor sales are in the tooltip.",
  sp_erloes = "Proceeds",
  sp_erloes_tipp = "At the AH, net after the AH cut.",
  sp_netto = "In minus out",
  sp_netto_tipp = "All income minus all spending for the item in this period. It is a profit only once the cost of the sold pieces is known.",
  item_leer = "No item in this selection.",
  item_fuss = "%d items",
  tipp_ah_kauf = "Bought at the AH: %d for %s",
  tipp_haendler_kauf = "Bought from vendors: %d for %s",
  tipp_haendler = "Sold to vendors: %d for %s",
  tipp_provision = "AH cut: %s",
  tipp_gebuehr = "Deposits: %s, returned %s",
  tipp_ein_aus = "In %s, out %s",
  nicht_gezaehlt = "Not counted: %d without known item, %d without amount.",
  unklar = "Not counted (no surname): %s",
  umbuchung = "Gold mailed between characters does not count.",
  realisiert_fehlt = "The web page shows “realised” (proceeds minus cost); that needs the full purchase history in the program.",
  t_je_woche = "Per week",
  sp_woche = "Week",
  woche = "%d, week %d",
  sp_erloes_ah = "AH sales",
  sp_einkauf = "Purchases",
  sp_verkaeufe = "Sales",
  woche_tipp = "In %s, out %s · sold to vendors %s",
  woche_leer = "No week recorded yet.",
  t_gold = "Gold change per character",
  sp_charakter = "Character",
  sp_aenderung = "Change",
  gold_leer = "No two gold readings in this period yet.",
  gold_summe = "Total %s",
  gold_seit = "Since %s",
  f_tag = "Day",
  vortag = "‹ Day before",
  heute = "today",
  tag_kopf = "Day summary %s",
  tag_laeuft = "%s · until now (%s)",
  tag_tipp = "Only facts from your own books and gold readings. A day runs from midnight to midnight.",
  datum = "%d/%d",
  datum_lang = "%d/%d/%d",
  k_gold_jetzt = "Gold now",
  k_gold_abend = "Gold at day end",
  k_gold_klein = "morning %s",
  k_gold_tipp = "All characters with a gold reading (taken at login and logout; for the character you play, the gold right now).",
  k_unterschied = "Difference",
  k_unterschied_jetzt = "now minus morning",
  k_unterschied_abend = "evening - morning",
  k_verkauft = "Sold at the AH",
  woher = "Where the difference comes from",
  w_verkauft = "Sold at the AH, after the cut: %s",
  w_haendler = "Sold to vendors: %s",
  w_zurueck = "Deposits returned: %s",
  w_gekauft = "Bought: %s",
  w_gebuehr = "Deposits: %s",
  w_kosten = "Postage and repairs: %s",
  w_erklaert = "Explained by bookings: %s",
  w_rest = "Rest: %s (loot, quest gold, mailed gold, rounding)",
  t_verkauft = "Sold at the AH",
  sp_stueck = "Qty",
  sp_netto_ah = "Net",
  verkauft_leer = "Nothing sold at the AH on this day.",
  verkauft_fuss = "to vendors: %s",
  verkauft_tipp = "%d sales, %d pieces · AH cut %s, net %s",
  t_gekauft = "Bought",
  sp_wo = "Where",
  wo_ah = "AH",
  wo_haendler = "Vendor",
  sp_bezahlt = "Paid",
  gekauft_leer = "Nothing bought on this day.",
  t_gold_tag = "Gold",
  sp_morgen = "Morning",
  sp_abend = "Evening",
  sp_jetzt_kopf = "Now",
  sp_unterschied = "Difference",
  gold_tag_leer = "No gold reading known for this day.",
  gold_erster = "Morning: first reading of the day",
  t_je_tag = "Per day",
  sp_tag = "Day",
  sp_ein = "In",
  sp_aus = "Out",
  sp_netto_kurz = "Net",
  je_tag_tipp = "Click: show this day",
  je_tag_zeile = "In %s, out %s, net %s",
  wt_so = "Sun",
  wt_mo = "Mon",
  wt_di = "Tue",
  wt_mi = "Wed",
  wt_do = "Thu",
  wt_fr = "Fri",
  wt_sa = "Sat",
  wl_so = "Sunday",
  wl_mo = "Monday",
  wl_di = "Tuesday",
  wl_mi = "Wednesday",
  wl_do = "Thursday",
  wl_fr = "Friday",
  wl_sa = "Saturday",
  ds_wissen = "What the program knows",
  ds_wissen_wert = "%d of %d complete",
  ds_wissen_klein = "%d limited, %d not yet",
  ds_addon = "Own addon",
  ds_addon_da = "seen",
  ds_addon_alt = "outdated",
  ds_addon_nicht = "not seen yet",
  ds_addon_klein = "as of %s",
  ds_addon_tipp = "Has the program read this addon's data? The receipt in Daten.lua says so; /reload fetches new data.",
  ds_tipp = "Tip: %s",
  ds_t_wissen = "What the program already knows",
  ds_t_wissen_tipp = "Per area: complete (all sources there, enough days), limited (with the reason) or not yet (with what is missing).",
  ds_sp_bereich = "Area",
  ds_sp_zustand = "Status",
  ds_sp_grund = "Reason",
  ds_voll = "complete",
  ds_eingeschraenkt = "limited",
  ds_noch_nicht = "not yet",
  ds_alle_da = "All data there.",
  ds_leer = "No data status in the data file yet. It appears after the next /reload with the program running.",
  q_companion = "Program",
  q_addon = "Addon",
  zc_gekauft = "bought (%d)",
  zc_ohne = "no cost (%d)",
  zc_rest = "stock left (%d)",
  zc_alle = "all (%d)",
  kc_real = "Realised",
  kc_real_klein = "%s without cost",
  kc_real_tipp = "Proceeds minus the cost of the pieces sold (FIFO: first bought, first sold). Plus %s proceeds without cost: no purchase is known for them.",
  kc_erloes_klein = "as TSM books it",
  kc_erloes_tipp = "After the AH cut, as TSM books it. Sold to vendors as well: %s.",
  kc_provision_klein = "estimated: 5 %",
  kc_provision_tipp = "Estimated: 5 % of the gross. The measured cut is under source Addon.",
  kc_gebuehr = "Deposits lost",
  kc_gebuehr_klein = "%d expired",
  kc_gebuehr_tipp = "Deposits of expired auctions, estimated with 24 h: %d expired.",
  kc_rest = "Stock left",
  kc_rest_klein = "%s pieces",
  kc_rest_tipp = "Potential: value of the pieces left at market value. Cost of the pieces left: %s. Without market price: %s.",
  sp_einstand_c_tipp = "Paid for all pieces bought.",
  sp_realisiert = "realised",
  sp_realisiert_tipp = "Proceeds minus cost (FIFO). “open”: no purchase is known for the pieces sold.",
  sp_offen_stueck = "open (qty)",
  sp_offen_stueck_tipp = "Bought and not sold yet.",
  sp_offen_wert = "open value",
  sp_offen_wert_tipp = "The open pieces at market value.",
  c_offen = "open",
  c_keine_daten = "no data",
  c_tipp_kauf = "Bought: %d for %s",
  c_tipp_verkauf = "Sold at the AH: %d for %s",
  c_tipp_haendler = "Sold to vendors: %s",
  c_tipp_ohne = "Realised open for %d pieces (%s proceeds): no purchase known.",
  c_tipp_rest = "Open: %d pieces, value %s",
  c_tipp_ab = "Expired: %d",
  c_tipp_variante = "Several variants of the item together.",
  c_weitere = "%d more items",
  c_weitere_tipp = "Sum of the other items the data file does not list one by one.",
  c_fuss = "%d of %d items",
  c_item_tipp = "From the program's books (TSM and your own addon), over the whole time. Realised by FIFO.",
  sp_haendler = "Vendors",
  sp_haendler_tipp = "Proceeds from vendors.",
  sp_ohne_einstand = "without cost",
  sp_ohne_einstand_tipp = "Proceeds for which no purchase is known.",
  sp_abgelaufen = "expired",
  c_woche_tipp = "Bought at the AH %s, from vendors %s",
  f_teil = "Show",
  teil_ueberblick = "Overview",
  teil_mehr = "List and runs",
  gekauft_zweck = "Supply %s · other %s",
  zweck_v = "Purpose: supply",
  zweck_a = "Purpose: other",
  k_gebuehr_verloren = "Deposits lost (estimated): %s",
  abschluss_tipp = "From the program's day summary (today and yesterday only).",
  t_zettel = "Supply shopping list",
  sp_regel = "Rule",
  sp_zettel = "On the list",
  sp_bis = "Up to each",
  sp_selber_tag = "Bought the same day",
  zettel_leer = "No shopping list on this day.",
  t_runden = "Runs",
  sp_taetigkeit = "Activity",
  sp_runden = "Runs",
  sp_aktiv = "Active time",
  sp_muenzen = "Coin gold",
  sp_beute = "Loot",
  sp_beute_tipp = "Loot, estimated",
  sp_je_stunde = "Gold per hour",
  zu_kurz = "too short",
  runden_leer = "No run on this day.",
  t_empf = "Recommendations of the day",
  sp_ausgang = "Outcome",
  sp_zahl = "Count",
  empf_leer = "No recommendation on this day.",
  empf_fuss = "%d in all",
  em_verkauft = "sold",
  em_ausgefuehrt = "done",
  em_erledigt = "settled",
  em_eingestellt = "posted",
  em_spaeter = "recommended later",
  em_teilweise = "partly",
  em_offen = "still open",
  em_nicht_ausgefuehrt = "not done",
  em_gehalten = "kept",
  em_verfallen = "lapsed",
  em_abgelehnt = "declined",
  em_sonst = "other",
  t_verbraucht = "Used up",
  sp_benutzt = "Used",
  verbraucht_leer = "Nothing used up on this day.",
  verbraucht_tipp = "according to the addon's journal",
  t_nach = "Check: hints not followed",
  sp_menge = "Qty",
  sp_einsatz = "Stake",
  sp_erwartet = "Expected",
  nach_leer = "No unused hint.",
  nach_tipp = "Hints you did not follow: what the stake would have been and what it would have returned.",
  ds_sp_fortschritt = "Progress",
  ds_f_von = "%s of %s %s",
  ds_f_genug = "%s %s, enough from %s",
  ds_e_tage = "days",
  ds_e_items = "items",
  ds_e_orte = "places",
  ds_e_berufe = "professions",
  ds_e_runden = "runs",
  ds_quellen = "Sources: %s",
  dsq_tsm = "TSM price file",
  dsq_oeffentlich = "public market source",
  dsq_scan = "your own AH visits",
  dsq_eigen = "own addon",
  dsq_buchung = "bookkeeping",
  dsq_eigen_buchung = "own bookkeeping",
  dsq_rezept_kann = "learned recipes",
  dsq_runde = "own runs",
  dsq_syndicator = "Syndicator",
  dsq_fojji = "FojjiCore",
  ds_tipp_titel = "Tip: %s (%s)",
  ds_z_bereich = "Per area",
  ds_z_char = "Per character",
  ds_z_thema = "Per topic",
  ds_t_char = "Per character",
  ds_char_tipp = "What each character has to do once so your own addon knows everything. Then /reload or log out.",
  ds_sp_char = "Character",
  ds_sp_login = "Log in",
  ds_sp_bank = "Bank",
  ds_sp_post = "Mailbox",
  ds_sp_auktion = "Auctions",
  ds_sp_beruf = "Professions",
  ds_sp_haendler = "Vendor",
  ds_erledigt = "done",
  ds_offen = "open",
  ds_beruf_offen = "%d of %d open",
  ds_char_leer = "No character in the data file.",
  ds_t_thema = "Per topic",
  ds_thema_tipp = "Do your own addon and the other one say the same? Green means: the other addon is no longer needed here.",
  ds_sp_thema = "Topic",
  ds_sp_gegen = "Compared with",
  ds_sp_urteil = "Verdict",
  ds_sp_eigen = "Own data",
  ds_th_bestand = "Inventory",
  ds_th_rezepte = "Learned recipes",
  ds_th_buchhaltung = "Bookkeeping",
  ds_th_markt = "Market values without TSM",
  ds_g_bestand = "Syndicator",
  ds_g_rezepte = "FojjiCore",
  ds_g_buchhaltung = "TSM",
  ds_g_markt = "TSM price file",
  ds_u_gruen = "confirmed",
  ds_u_gelb = "partly differs",
  ds_u_rot = "differs",
  ds_u_blau = "own data only",
  ds_u_grau = "not compared",
  ds_eigen_ja = "yes",
  ds_eigen_nein = "none yet",
  ds_thema_leer = "No topic in the data file.",
  ds_erfassung = "Own recording",
  ds_erfassung_wert = "%d of %d confirmed",
  ds_erfassung_klein = "%d without own data yet",
  ds_erfassung_alle = "all with own data",
  st_sammler = "Collector",
  st_laeuft = "running",
  st_laeuft_nicht = "not running",
  st_seit = "since %s",
  st_sammler_tipp = "The collector fetches the TSM price file and writes the data file for this addon.",
  st_stunde = "Hourly snapshot",
  st_stunde_tipp = "Newest hourly snapshot of the TSM price file (min buyout, auction count, current value): %s.",
  st_app = "TSM app",
  st_app_ok = "last run ok",
  st_app_fehler = "with error",
  st_app_tipp = "When the TSM app last wrote the price file: %s. Green under 30 minutes, yellow under 90 minutes.",
  st_luecken = "Gaps",
  st_keine = "none",
  st_luecke_laeuft = "a gap right now",
  st_luecke_klein = "in hourly snapshots",
  st_luecken_tipp = "Hours without a new snapshot in the price file.",
  st_format = "Format check",
  st_format_ok = "ok",
  st_format_offen = "%d open",
  st_abgewiesen = "%d rejected",
  st_nichts_abgewiesen = "nothing rejected",
  st_format_tipp = "%d not evaluated, %d rejected file versions.",
  st_t_quellen = "Sources: age and state",
  st_quellen_tipp = "Per content of the TSM price file: how often it comes, how many snapshots there are, how old the newest is and whether the check accepts it.",
  st_sp_inhalt = "Content of the price file",
  st_sp_takt = "Cycle",
  st_sp_staende = "Snapshots",
  st_sp_neu = "Newest",
  st_sp_alter = "Age",
  st_sp_pruefung = "Check",
  st_stuendlich = "hourly",
  st_taeglich = "daily",
  st_p_ok = "ok",
  st_p_kein = "no snapshot",
  st_p_auff = "suspicious",
  st_quellen_leer = "No source in the data file.",
  stq_non_commodity_data = "Min buyout, auction count, current value",
  stq_non_commodity_scan_stat = "Market value (14 days)",
  stq_non_commodity_historical = "Historical value (60 days)",
  stq_region_stat = "Region market value",
  stq_region_historical = "Region historical value",
  stq_region_sale = "Region sales and sale rate",
  stq_commodity_historical = "Historical value for commodities (always empty so far)",
  st_t_speicher = "Storage and messages",
  st_sp_was = "What",
  st_sp_stand = "State",
  st_db = "Database",
  st_mb = "%s MB",
  st_meldungen = "Messages (the last 30)",
  st_meldungen_wert = "%d warnings, %d errors",
  st_luecken_zeile = "Gaps in the hourly snapshots",
  st_luecken_wert = "%d, one running now",
  zs_zeitraum = "Period",
  zs_tage = "%d days",
  zs_linien = "Lines",
  zs_summe = "Gold, all",
  zs_lager = "Inventory value",
  zs_charaktere = "Characters",
  zs_k_gold = "Gold, all characters",
  zs_k_lager = "Inventory value",
  zs_k_verm = "Net worth",
  zs_k_verm_klein = "Gold and inventory value",
  zs_k_ereignisse = "Events",
  zs_k_ereignisse_klein = "in this period, all kinds",
  zs_im_zeitraum = "%s in this period",
  zs_keine_werte = "no values in this period",
  zs_k_tipp = "Gold: balance at the end of each day (today: so far), as in the daily summary. Inventory value: as on the inventory page.",
  zs_ohne = "The timeline comes from the program. With a newer program and /reload it shows here.",
  zs_leer = "These lines have no values in this period. Pick a line above or a longer period.",
  zs_heute = "today",
  zs_unbekannt = "unknown",
  zs_ereignis = "%d event",
  zs_ereignisse = "%d events",
  zs_mehr = "… and %d more",
  zs_wert = "%s %s",
  zs_gruppe = "%s ×%d",
  za_sammeln = "Gathering day",
  za_dungeon = "Dungeon and raid",
  za_drop = "Big drop",
  za_verkauf = "Big sale",
  za_kauf = "Big purchase",
  za_herstellen = "Mass crafting",
  za_rezept = "Recipe learned",
  zw_potenzial = "estimated %s (potential: loot at today's price)",
  zw_ein = "received %s",
  zw_aus = "spent %s",
  zw_herstellen = "%d crafts",
  zs_verm = "Net worth",
  zs_arten = "Events",
  zs_arten_alle = "all ›",
  zs_arten_keine = "none ›",
  zs_arten_teil = "%d of %d ›",
  zs_arten_zeigen = "Show all",
  zs_art_an = "shown",
  zs_art_aus = "hidden",
  zs_k_ab = "symbols from %s",
  er_ohne = "The success rate comes from the program. With a newer program and /reload it shows here.",
  er_k_arten = "Kinds with a rate",
  er_von = "%s of %s",
  er_ab_faellen = "from %d cases each",
  er_k_arten_tipp = "A rate shows from %d closed cases per kind. Display only: the rate changes neither rank nor recommendations.",
  er_k_ab = "Closed",
  er_nicht_messbar = "%s unmeasurable",
  er_alle_messbar = "all measurable",
  er_k_ab_tipp = "Time window over and measurable. Counted are the cases of the last %d days.",
  er_k_offen = "Still open",
  er_naechster = "next on %s",
  er_nichts_offen = "nothing open",
  er_k_offen_tipp = "The time window of these cases is not over yet; they count afterwards.",
  er_k_engine = "Engine",
  er_fertig = "%s cases done",
  er_ab = "from %s",
  er_noch_nichts = "nothing yet",
  er_nach_tagen = "after 7 days",
  er_k_engine_tipp = "Every engine decision gets its outcome 7 days later. “Unclear” has no verdict: %s cases.",
  er_k_um = "Done by you",
  er_k_um_tipp = "%s of %s closed recommendations carried out fully or in part. This says nothing about whether they were right.",
  er_prozent = "%d%%",
  er_zu_wenig = "too few cases",
  er_t_arten = "Success rate per kind",
  er_t_arten_tipp = "How often was a recommendation right after its time window? Recommended by the program and done by you are kept apart. “Hold” without a real difference counts as No difference. Display only.",
  er_sp_art = "Kind",
  er_sp_empfohlen = "Recommended",
  er_sp_empfohlen_tipp = "Cases the program recommended (one per unit or item and day).",
  er_sp_ab = "Closed",
  er_sp_ab_tipp = "Time window over and measurable.",
  er_sp_richtig = "Right",
  er_sp_richtig_tipp = "Share right among the closed cases; below %d cases “too few cases”.",
  er_sp_getan = "Done by you",
  er_sp_getan_tipp = "Closed cases in which you really did it, by your accounting, purchase records or the addon.",
  er_sp_richtig_getan = "Right, done",
  er_sp_richtig_getan_tipp = "Share right among what you did.",
  er_sp_offen = "Open",
  er_sp_offen_tipp = "Time window not over yet.",
  er_stand = "Cases of the last %d days, as of %s",
  er_tage = "Cases of the last %d days",
  er_leer = "No recommendation counted yet.",
  er_mw_engine = "Engine, 7 days",
  er_mw_inv = "Calculation, 72 hrs",
  er_mw_chance = "Market data, 72 hrs",
  er_mw_addon = "Addon and accounting, 4 days",
  er_tipp_richtig = "%s of %s closed cases right",
  er_tipp_getan = "Done by you: %s, of these %s right",
  er_tipp_ohne_getan = "Done by you: not measurable (this method does not match your own purchases or sales)",
  er_tipp_offen = "%s still open, the next closes on %s",
  er_tipp_offen_n = "%s still open",
  er_tipp_nm = "Not measurable: %s cases",
  er_tipp_min = "A rate shows from %d closed cases; it does not affect the rank.",
  er_t_um = "What you carried out",
  er_t_um_tipp = "From the history, matched by item, character and time. The share says nothing about whether a recommendation was right.",
  er_sp_umgesetzt = "Done",
  er_sp_teilweise = "Partly",
  er_sp_nicht = "Not",
  er_sp_nicht_tipp = "Expired, declined or not carried out after four days.",
  er_sp_anteil = "Share",
  er_sp_anteil_tipp = "Done and partly per closed recommendation.",
  er_um_leer = "No recommendation in the history yet.",
}

local TEXTE = DE
local okOrt, ort = pcall(GetLocale)
if type(RH.sprache) == "string" then
  if RH.sprache == "en" then
    TEXTE = EN
  end
elseif not (okOrt and ort == "deDE") then
  TEXTE = EN
end

local function T(schluessel)
  return TEXTE[schluessel] or DE[schluessel] or tostring(schluessel)
end

local function TF(schluessel, ...)
  local muster = T(schluessel)
  local ok, text = pcall(string.format, muster, ...)
  if ok then
    return text
  end
  return muster
end

-- ---------------------------------------------------------------------------
-- Rechnen (rein, ohne Spiel-API; die Tests rufen es ueber RH.GrobAnalysen)
-- ---------------------------------------------------------------------------

local function Zahl(x)
  if type(x) == "number" then
    return math.floor(x)
  end
  return nil
end

local function Runde(x)
  return math.floor(x + 0.5)
end

-- Zeit des Vorgangs eines Briefs: Lesezeit + (Resttage - 30) Tage (wie TSM und eigen_buch._ereigniszeit).
local function Ereigniszeit(e)
  if type(e.tage) == "number" then
    return math.floor(e.zeit + (e.tage - POST_TAGE) * 86400)
  end
  local ablauf = Zahl(e.ablauf)
  if ablauf and ablauf ~= 0 then
    return ablauf - POST_TAGE * 86400
  end
  return e.zeit
end

-- Menge: Feld menge, sonst "(N)" am Ende des Betreffs, sonst 1 (eigen_buch._menge).
local function Menge(e)
  local m = Zahl(e.menge)
  if m and m > 0 then
    return m
  end
  if type(e.betreff) == "string" then
    local n = tonumber(string.match(e.betreff, "%((%d+)%)%s*$"))
    if n then
      return n
    end
  end
  return 1
end

-- Namen ohne Nachnamen, zu denen es denselben Namen mit Nachnamen gibt (eigen_buch.unklare_namen).
local function Unklar(eintraege)
  local namen = {}
  for i = 1, #eintraege do
    local e = eintraege[i]
    if type(e) == "table" and type(e.char) == "string" and e.char ~= "" then
      namen[e.char] = true
    end
  end
  local aus = {}
  for n in pairs(namen) do
    if not string.find(n, " ", 1, true) then
      for m in pairs(namen) do
        if string.sub(m, 1, #n + 1) == n .. " " then
          aus[n] = true
        end
      end
    end
  end
  return aus
end

-- Briefe, die mehrfach gelesen wurden, zaehlen einmal (eigen_buch._einmal).
local function Einmal(liste)
  local aus, gesehen = {}, {}
  for i = 1, #liste do
    local e = liste[i]
    local doppelt = false
    if POST_ARTEN[e.art] and e.k then
      local schluessel = table.concat({ e.char, e.art, tostring(e.k), tostring(e.n or 1) }, "\1")
      local t = Ereigniszeit(e)
      local zeiten = gesehen[schluessel] or {}
      for j = 1, #zeiten do
        if math.abs(t - zeiten[j]) <= DOPPELT then
          doppelt = true
        end
      end
      if not doppelt then
        table.insert(zeiten, t)
        gesehen[schluessel] = zeiten
      end
    end
    if not doppelt then
      table.insert(aus, e)
    end
  end
  return aus
end

-- Kaufbelege: wie kaufbelege.gruppiere mit den Quellen "post" (Abrechnung) und "addon" (kauf_ok).
local function Fenster(a, b)
  if a == "post" or b == "post" then
    return ABSTAND_KAUF
  end
  return NAH
end

local function BetragPasst(a, b, menge)
  if not a or not b then
    return true
  end
  return math.abs(a - b) <= math.max(menge, math.floor(math.max(a, b) / 100))
end

local function QuellenKupfer(g, quelle)
  local s = 0
  for i = 1, #g.mitglieder do
    local m = g.mitglieder[i]
    if m.quelle == quelle then
      s = s + (m.kupfer or 0)
    end
  end
  if s == 0 then
    return nil
  end
  return s
end

local function ImFenster(m, mitglieder)
  for i = 1, #mitglieder do
    local x = mitglieder[i]
    if math.abs(m.t - x.t) > Fenster(m.quelle, x.quelle) then
      return false
    end
  end
  return true
end

local function Paare(ms)
  table.sort(ms, function(a, b)
    if VORRANG[a.quelle] ~= VORRANG[b.quelle] then
      return VORRANG[a.quelle] < VORRANG[b.quelle]
    end
    if a.t ~= b.t then
      return a.t < b.t
    end
    return a.nr < b.nr
  end)
  local gruppen = {}
  for i = 1, #ms do
    local m = ms[i]
    local beste, besterAbstand, besterBeginn = nil, nil, nil
    for j = 1, #gruppen do
      local g = gruppen[j]
      local passt = g.menge == m.menge and ImFenster(m, g.mitglieder)
      local abstand, beginn = nil, nil
      for k = 1, #g.mitglieder do
        local x = g.mitglieder[k]
        if x.quelle == m.quelle then
          passt = false
        end
        if passt and not BetragPasst(m.kupfer, QuellenKupfer(g, x.quelle), m.menge) then
          passt = false
        end
        local d = math.abs(m.t - x.t)
        if not abstand or d < abstand then
          abstand = d
        end
        if not beginn or x.t < beginn then
          beginn = x.t
        end
      end
      if passt and (not beste or abstand < besterAbstand or (abstand == besterAbstand and beginn < besterBeginn)) then
        beste, besterAbstand, besterBeginn = g, abstand, beginn
      end
    end
    if beste then
      table.insert(beste.mitglieder, m)
    else
      table.insert(gruppen, { menge = m.menge, mitglieder = { m } })
    end
  end
  return gruppen
end

-- Stufe 2: Ein Kauf aus einer Meldung, dessen Menge die Summe mehrerer Einzelkaeufe der anderen Quelle im Fenster ist, wird mit
-- ihnen ein Kauf (ein Kauf, mehrere Briefe). Mehrere passende Summen: die zeitlich naechste.
local function Teile(gruppen)
  local einzel = {}
  for i = 1, #gruppen do
    if #gruppen[i].mitglieder == 1 then
      table.insert(einzel, gruppen[i])
    end
  end
  table.sort(einzel, function(a, b)
    local x, y = a.mitglieder[1], b.mitglieder[1]
    if VORRANG[x.quelle] ~= VORRANG[y.quelle] then
      return VORRANG[x.quelle] < VORRANG[y.quelle]
    end
    if a.menge ~= b.menge then
      return a.menge > b.menge
    end
    if x.t ~= y.t then
      return x.t < y.t
    end
    return x.nr < y.nr
  end)
  local weg = {}
  for i = 1, #einzel do
    local g = einzel[i]
    if not weg[g] then
      local m = g.mitglieder[1]
      local q = "post"
      if m.quelle == "post" then
        q = "addon"
      end
      local kand = {}
      for j = 1, #einzel do
        local h = einzel[j]
        local x = h.mitglieder[1]
        if not weg[h] and h ~= g and x.quelle == q and h.menge < m.menge and math.abs(x.t - m.t) <= Fenster(q, m.quelle) then
          table.insert(kand, h)
        end
      end
      table.sort(kand, function(a, b)
        local da, db = math.abs(a.mitglieder[1].t - m.t), math.abs(b.mitglieder[1].t - m.t)
        if da ~= db then
          return da < db
        end
        return a.mitglieder[1].nr < b.mitglieder[1].nr
      end)
      while #kand > TEILE_HOECHSTENS do
        table.remove(kand)
      end
      local bester, besterAbstand = nil, nil
      local gewaehlt = {}
      local function Pruefe()
        local k, alleMitBetrag, abstand = 0, true, 0
        for a = 1, #gewaehlt do
          local x = gewaehlt[a].mitglieder[1]
          if x.kupfer then
            k = k + x.kupfer
          else
            alleMitBetrag = false
          end
          abstand = abstand + math.abs(x.t - m.t)
          for b = 1, #gewaehlt do
            if math.abs(x.t - gewaehlt[b].mitglieder[1].t) > Fenster(q, q) then
              return
            end
          end
        end
        if not alleMitBetrag then
          k = nil
        end
        if BetragPasst(m.kupfer, k, m.menge) and (not besterAbstand or abstand < besterAbstand) then
          bester, besterAbstand = {}, abstand
          for a = 1, #gewaehlt do
            bester[a] = gewaehlt[a]
          end
        end
      end
      local function Probiere(n, summe)
        if summe > m.menge then
          return
        end
        if summe == m.menge then
          if #gewaehlt >= 2 then
            Pruefe()
          end
          return
        end
        if n > #kand then
          return
        end
        table.insert(gewaehlt, kand[n])
        Probiere(n + 1, summe + kand[n].menge)
        table.remove(gewaehlt)
        Probiere(n + 1, summe)
      end
      Probiere(1, 0)
      if bester then
        for a = 1, #bester do
          for b = 1, #bester[a].mitglieder do
            table.insert(g.mitglieder, bester[a].mitglieder[b])
          end
          weg[bester[a]] = true
        end
      end
    end
  end
  local aus = {}
  for i = 1, #gruppen do
    if not weg[gruppen[i]] then
      table.insert(aus, gruppen[i])
    end
  end
  return aus
end

-- Alle Buchungen aus den Eintraegen. itemVonName(name) -> Item-ID oder nil (der Client kennt den Namen vielleicht noch nicht).
-- Gibt { buchungen = { {art, char, t, kupfer, item, menge} }, gold = { {char, t, kupfer} }, enden = { {art, char, t} },
-- ohneItem, ohneBetrag, unklar = { Namen }, seit } zurueck.
local function Rechne(eintraege, itemVonName)
  local aus = { buchungen = {}, gold = {}, enden = {}, ohneItem = 0, ohneBetrag = 0, unklar = {}, seit = nil }
  if type(eintraege) ~= "table" then
    return aus
  end
  local unklar = Unklar(eintraege)
  for n in pairs(unklar) do
    table.insert(aus.unklar, n)
  end
  table.sort(aus.unklar)
  local roh = {}
  for i = 1, #eintraege do
    local e = eintraege[i]
    if type(e) == "table" and ARTEN[e.art] and type(e.zeit) == "number" and type(e.char) == "string" and not unklar[e.char] then
      table.insert(roh, e)
    end
  end
  table.sort(roh, function(a, b)
    if a.zeit ~= b.zeit then
      return a.zeit < b.zeit
    end
    return (tonumber(a.nr) or 0) < (tonumber(b.nr) or 0)
  end)
  local liste = Einmal(roh)
  if liste[1] then
    aus.seit = liste[1].zeit
  end

  local namen = {}
  local function ItemVon(e)
    local i = Zahl(e.item)
    if i and i > 0 then
      return i
    end
    if type(e.name) ~= "string" or e.name == "" or type(itemVonName) ~= "function" then
      return nil
    end
    if namen[e.name] == nil then
      local ok, id = pcall(itemVonName, e.name)
      namen[e.name] = (ok and tonumber(id)) or false
    end
    return namen[e.name] or nil
  end
  local function Buche(art, char, t, kupfer, item, menge, provision)
    table.insert(aus.buchungen, { art = art, char = char, t = t, kupfer = kupfer, item = item, menge = menge, provision = provision })
  end

  local ersterPost = {}
  for i = 1, #liste do
    local e = liste[i]
    if POST_ARTEN[e.art] and (not ersterPost[e.char] or e.zeit < ersterPost[e.char]) then
      ersterPost[e.char] = e.zeit
    end
  end
  local function VorPost(e)
    return not ersterPost[e.char] or e.zeit < ersterPost[e.char]
  end

  local alte = {}
  local meldungen = {}
  local klicks, briefe = {}, {}
  for i = 1, #liste do
    local e = liste[i]
    local art, char = e.art, e.char
    if art == "haendler_verkauf" or art == "haendler_kauf" then
      local item, menge, kupfer = ItemVon(e), Zahl(e.menge), Zahl(e.kupfer)
      if not item or not menge or menge <= 0 or not kupfer then
        aus.ohneItem = aus.ohneItem + 1
      else
        Buche(art, char, e.zeit, kupfer * menge, item, menge)
      end
    elseif art == "post_verkauf" or (art == "rechnung" and e.rolle == "seller" and VorPost(e)) then
      local gebot, provision, einstell = Zahl(e.gebot) or 0, Zahl(e.provision) or 0, Zahl(e.einstell) or 0
      local zaehlt = true
      if art == "rechnung" then
        -- Messung.lua liest dieselbe Post bei jedem Oeffnen: Name, Betraege und Ablauf (halbe Stunde) kennzeichnen sie.
        local ablauf = Zahl(e.ablauf) or 0
        if ablauf == 0 then
          ablauf = e.zeit + (tonumber(e.tage) or 0) * 86400
        end
        local stufe = Runde(ablauf / 1800)
        local kennung = table.concat({ "v", char, tostring(e.name), gebot, tostring(e.einstell), provision }, "\1")
        for d = -1, 1 do
          if alte[kennung .. "\1" .. (stufe + d)] then
            zaehlt = false
          end
        end
        if zaehlt then
          alte[kennung .. "\1" .. stufe] = true
        end
      end
      if zaehlt then
        local item, menge = ItemVon(e), Menge(e)
        if not item then
          aus.ohneItem = aus.ohneItem + 1
        elseif gebot <= 0 then
          aus.ohneBetrag = aus.ohneBetrag + 1
        else
          local t = Ereigniszeit(e)
          Buche("ah_verkauf", char, t, gebot - provision, item, menge, provision)
          if einstell > 0 then
            Buche("gebuehr_zurueck", char, t, einstell, item, menge)
          end
        end
      end
    elseif art == "post_kauf" or art == "kauf_ok" or (art == "rechnung" and e.rolle == "buyer" and VorPost(e)) then
      local item = ItemVon(e)
      if not item then
        aus.ohneItem = aus.ohneItem + 1
      elseif art == "kauf_ok" then
        local menge = Zahl(e.menge)
        if menge and menge > 0 then
          local k = Zahl(e.kupfer)
          if k == 0 then
            k = nil
          end
          table.insert(meldungen, { quelle = "addon", char = char, item = item, t = e.zeit, menge = menge, kupfer = k, nr = tonumber(e.nr) or 0 })
        end
      else
        local zaehlt = true
        if art == "rechnung" then
          local ablauf = Zahl(e.ablauf)
          local stufe = e.zeit
          if ablauf and ablauf ~= 0 then
            stufe = Runde(ablauf / 1800)
          end
          local kennung = table.concat({ "k", char, tostring(e.name), tostring(e.gebot), stufe }, "\1")
          zaehlt = not alte[kennung]
          alte[kennung] = true
        end
        if zaehlt then
          local k = Zahl(e.gebot)
          if k == 0 then
            k = nil
          end
          table.insert(meldungen, { quelle = "post", char = char, item = item, t = Ereigniszeit(e), menge = Menge(e), kupfer = k, nr = tonumber(e.nr) or 0 })
        end
      end
    elseif art == "post_abgelaufen" then
      if ItemVon(e) and Zahl(e.menge) then
        table.insert(aus.enden, { art = "abgelaufen", char = char, t = Ereigniszeit(e) })
      else
        aus.ohneItem = aus.ohneItem + 1
      end
    elseif art == "post_abgebrochen" then
      local item, menge = ItemVon(e), Zahl(e.menge)
      if item and menge then
        table.insert(briefe, { char = char, item = item, menge = menge, t = Ereigniszeit(e) })
      else
        aus.ohneItem = aus.ohneItem + 1
      end
    elseif art == "ah_abbruch" then
      local item, menge = ItemVon(e), Zahl(e.menge)
      if item and menge then
        table.insert(klicks, { char = char, item = item, menge = menge, t = e.zeit })
      end
    elseif art == "reparatur" then
      local k = Zahl(e.kupfer)
      if k and k > 0 then
        Buche("reparatur", char, e.zeit, k)
      end
    elseif art == "post_versand" then
      local porto = Zahl(e.porto)
      if porto and porto > 0 then
        Buche("porto", char, e.zeit, porto)
      end
    elseif art == "einstellung" then
      local betrag = Zahl(e.abgebucht)
      if betrag and betrag > 0 then
        Buche("gebuehr", char, e.zeit, betrag, ItemVon(e), Zahl(e.menge))
      end
    elseif art == "goldstand" then
      local k = Zahl(e.kupfer)
      if k and k >= 0 and not (k == 0 and e.anlass == "logout") then
        table.insert(aus.gold, { char = char, t = e.zeit, kupfer = k })
      end
    end
  end

  -- AH-Kaeufe: Beleg und Abrechnung desselben Kaufs zaehlen einmal.
  local je = {}
  local reihe = {}
  for i = 1, #meldungen do
    local m = meldungen[i]
    local s = m.char .. "\1" .. m.item
    if not je[s] then
      je[s] = {}
      table.insert(reihe, s)
    end
    table.insert(je[s], m)
  end
  for i = 1, #reihe do
    local gruppen = Teile(Paare(je[reihe[i]]))
    for j = 1, #gruppen do
      local g = gruppen[j]
      local k = QuellenKupfer(g, "post") or QuellenKupfer(g, "addon")
      local t = nil
      for a = 1, #g.mitglieder do
        if not t or g.mitglieder[a].t < t then
          t = g.mitglieder[a].t
        end
      end
      if k then
        Buche("ah_kauf", g.mitglieder[1].char, t, k, g.mitglieder[1].item, g.menge)
      else
        aus.ohneBetrag = aus.ohneBetrag + 1
      end
    end
  end

  -- Abbrueche: Klick und Brief desselben Abbruchs zaehlen einmal (der Klick traegt die genaue Zeit).
  local frei = {}
  for i = 1, #briefe do
    frei[i] = briefe[i]
  end
  for i = 1, #klicks do
    local k = klicks[i]
    local beste, abstand = nil, nil
    for j = 1, #frei do
      local p = frei[j]
      local d = math.abs(p.t - k.t)
      if p.char == k.char and p.item == k.item and p.menge == k.menge and d <= ABBRUCH_NAH and (not abstand or d < abstand) then
        beste, abstand = j, d
      end
    end
    if beste then
      table.remove(frei, beste)
    end
    table.insert(aus.enden, { art = "abgebrochen", char = k.char, t = k.t })
  end
  for i = 1, #frei do
    table.insert(aus.enden, { art = "abgebrochen", char = frei[i].char, t = frei[i].t })
  end
  return aus
end

-- Summen fuer die Zeit von <= t (< bis, wenn bis). live = { char, kupfer, t }: Gold des eingeloggten Charakters jetzt (oder nil).
local function Summe(r, von, bis, live)
  local s = { ah_verkauf = 0, haendler_verkauf = 0, gebuehr_zurueck = 0, ah_kauf = 0, haendler_kauf = 0, gebuehr = 0, reparatur = 0, porto = 0,
    ein = 0, aus = 0, verkaeufe = 0, verkaeufe_ah = 0, kaeufe = 0, provision = 0, anzahl = 0, abgelaufen = 0, abgebrochen = 0, items = {},
    gold = {} }
  local function Drin(t)
    return t >= von and (not bis or t < bis)
  end
  local je = {}
  for i = 1, #r.buchungen do
    local b = r.buchungen[i]
    if Drin(b.t) then
      s.anzahl = s.anzahl + 1
      s[b.art] = s[b.art] + b.kupfer
      local ein = EIN[b.art]
      if ein then
        s.ein = s.ein + b.kupfer
      else
        s.aus = s.aus + b.kupfer
      end
      if VERKAUF[b.art] then
        s.verkaeufe = s.verkaeufe + 1
      end
      if b.art == "ah_verkauf" then
        s.verkaeufe_ah = s.verkaeufe_ah + 1
        s.provision = s.provision + (b.provision or 0)
      elseif KAUF[b.art] then
        s.kaeufe = s.kaeufe + 1
      end
      if b.item then
        local x = je[b.item]
        if not x then
          x = { item = b.item, ein = 0, aus = 0, verkauft = 0, gekauft = 0, verkauft_ah = 0, erloes_ah = 0, verkauft_haendler = 0,
                erloes_haendler = 0, gekauft_ah = 0, einkauf_ah = 0, gekauft_haendler = 0, einkauf_haendler = 0, gebuehr = 0, zurueck = 0,
                provision = 0 }
          je[b.item] = x
          table.insert(s.items, x)
        end
        if ein then
          x.ein = x.ein + b.kupfer
        else
          x.aus = x.aus + b.kupfer
        end
        local feld = ITEM_FELD[b.art]
        if feld then
          if feld[1] then
            x[feld[1]] = x[feld[1]] + (b.menge or 0)
          end
          x[feld[2]] = x[feld[2]] + b.kupfer
        end
        x.provision = x.provision + (b.provision or 0)
        if VERKAUF[b.art] then
          x.verkauft = x.verkauft + (b.menge or 0)
        elseif KAUF[b.art] then
          x.gekauft = x.gekauft + (b.menge or 0)
        end
      end
    end
  end
  s.kosten = s.reparatur + s.porto
  s.netto = s.ein - s.aus
  for i = 1, #s.items do
    local x = s.items[i]
    x.netto = x.ein - x.aus
    x.einkauf = x.einkauf_ah + x.einkauf_haendler
  end
  for i = 1, #r.enden do
    local x = r.enden[i]
    if Drin(x.t) then
      s[x.art] = s[x.art] + 1
    end
  end
  -- Goldaenderung: Stand am Beginn (letzter davor, sonst erster im Zeitraum) bis zum letzten Stand (eingeloggt: Gold jetzt).
  local staende, namen = {}, {}
  for i = 1, #r.gold do
    local g = r.gold[i]
    if not bis or g.t < bis then
      if not staende[g.char] then
        staende[g.char] = {}
        table.insert(namen, g.char)
      end
      table.insert(staende[g.char], g)
    end
  end
  if live and live.char and live.kupfer and staende[live.char] then
    table.insert(staende[live.char], { char = live.char, t = live.t, kupfer = live.kupfer })
  end
  table.sort(namen)
  for i = 1, #namen do
    local liste = staende[namen[i]]
    table.sort(liste, function(a, b)
      return a.t < b.t
    end)
    local start, ende = nil, nil
    for j = 1, #liste do
      local g = liste[j]
      if g.t <= von then
        start = g
      elseif not start then
        start = g
      end
      ende = g
    end
    if start and ende and ende.t > start.t and ende.t >= von then
      table.insert(s.gold, { char = namen[i], delta = ende.kupfer - start.kupfer, seit = start.t, start = start.kupfer, ende = ende.kupfer })
    end
  end
  return s
end

-- Je Tag (Schluessel "YYYY-MM-DD" in Ortszeit): { ein, aus, verkaeufe }.
local function JeTag(r)
  local aus = {}
  for i = 1, #r.buchungen do
    local b = r.buchungen[i]
    local k = date("%Y-%m-%d", b.t)
    local x = aus[k]
    if not x then
      x = { ein = 0, aus = 0, verkaeufe = 0 }
      aus[k] = x
    end
    if EIN[b.art] then
      x.ein = x.ein + b.kupfer
    else
      x.aus = x.aus + b.kupfer
    end
    if VERKAUF[b.art] then
      x.verkaeufe = x.verkaeufe + 1
    end
  end
  return aus
end

-- Je Woche (ISO-Woche wie bilanz.je_woche der Seite), neueste zuerst: { jahr, woche, erloes_ah, erloes_haendler, einkauf, verkaeufe,
-- ein, aus }.
local function IsoWoche(t)
  local d = date("*t", t)
  local wtag = (d.wday + 5) % 7 + 1                                  -- Montag 1 ... Sonntag 7
  local donnerstag = time({ year = d.year, month = d.month, day = d.day - wtag + 4, hour = 12, min = 0, sec = 0 })
  local x = date("*t", donnerstag)
  return x.year, math.floor((x.yday - 1) / 7) + 1
end

local function JeWoche(r)
  local je, liste = {}, {}
  for i = 1, #r.buchungen do
    local b = r.buchungen[i]
    local jahr, woche = IsoWoche(b.t)
    local k = jahr * 100 + woche
    local x = je[k]
    if not x then
      x = { jahr = jahr, woche = woche, schluessel = k, erloes_ah = 0, erloes_haendler = 0, einkauf = 0, verkaeufe = 0, ein = 0, aus = 0 }
      je[k] = x
      table.insert(liste, x)
    end
    if b.art == "ah_verkauf" then
      x.erloes_ah = x.erloes_ah + b.kupfer
    elseif b.art == "haendler_verkauf" then
      x.erloes_haendler = x.erloes_haendler + b.kupfer
    elseif KAUF[b.art] then
      x.einkauf = x.einkauf + b.kupfer
    end
    if VERKAUF[b.art] then
      x.verkaeufe = x.verkaeufe + 1
    end
    if EIN[b.art] then
      x.ein = x.ein + b.kupfer
    else
      x.aus = x.aus + b.kupfer
    end
  end
  table.sort(liste, function(a, b)
    return a.schluessel > b.schluessel
  end)
  return liste
end

-- Gold je Charakter fuer einen Tag [von, bis): Morgen (letzter Stand davor, sonst der erste des Tages), Abend (letzter Stand vor bis;
-- live: Gold jetzt des eingeloggten Charakters). Alle Charaktere mit einem Stand vor bis, nach Namen.
local function GoldJe(r, von, bis, live)
  local je, namen = {}, {}
  local function Merke(char, t, kupfer)
    local x = je[char]
    if not x then
      x = { char = char }
      je[char] = x
      table.insert(namen, char)
    end
    if t < von then
      if not x.vorT or t >= x.vorT then
        x.vorT, x.vor = t, kupfer
      end
    elseif not x.ersterT or t < x.ersterT then
      x.ersterT, x.erster = t, kupfer
    end
    if not x.endeT or t >= x.endeT then
      x.endeT, x.ende = t, kupfer
    end
  end
  for i = 1, #r.gold do
    local g = r.gold[i]
    if g.t < bis then
      Merke(g.char, g.t, g.kupfer)
    end
  end
  if live and live.char and live.kupfer and live.t and live.t >= von and live.t < bis then
    Merke(live.char, live.t, live.kupfer)
  end
  table.sort(namen)
  local aus = {}
  for i = 1, #namen do
    local x = je[namen[i]]
    local anfang = x.vor or x.erster
    table.insert(aus, { char = x.char, anfang = anfang, ende = x.ende, diff = x.ende - anfang, ohneAnfang = x.vor == nil })
  end
  return aus
end

RH.GrobAnalysen = { Rechne = Rechne, Summe = Summe, JeTag = JeTag, JeWoche = JeWoche, GoldJe = GoldJe }

-- ---------------------------------------------------------------------------
-- Stand aus dem Spiel (einmal je Stand der Eintraege gerechnet)
-- ---------------------------------------------------------------------------

local gemerkt = { schluessel = nil, r = nil, tage = nil, wochen = nil }

local function ItemVonName(name)
  local f = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if not f then
    return nil
  end
  local ok, _, link = pcall(f, name)
  link = ok and GB.Klar(link) or nil
  if type(link) ~= "string" then
    return nil
  end
  return tonumber(string.match(link, "item:(%d+)"))
end

local function Stand()
  local db = RobsHandelDB
  local liste = {}
  if type(db) == "table" and type(db.eintraege) == "table" then
    liste = db.eintraege
  end
  local le = RH.letzteEinstellung
  local schluessel = table.concat({ tostring(type(db) == "table" and db.nr), #liste, tostring(type(le) == "table" and le.abgebucht) }, "|")
  -- Offene Faelle (Itemname noch unbekannt, Betrag eines Belegs spaeter nachgetragen) aendern db.nr nicht: dann jedes Mal
  -- neu rechnen, bis nichts mehr offen ist (Zeichnen ist ohnehin gedrosselt).
  local offen = gemerkt.r and ((gemerkt.r.ohneItem or 0) > 0 or (gemerkt.r.ohneBetrag or 0) > 0)
  if gemerkt.schluessel ~= schluessel or not gemerkt.r or offen then
    gemerkt.r = Rechne(liste, ItemVonName)
    gemerkt.tage = JeTag(gemerkt.r)
    gemerkt.wochen = JeWoche(gemerkt.r)
    gemerkt.schluessel = schluessel
  end
  return gemerkt.r, gemerkt.tage, gemerkt.wochen
end

local function Live()
  if not GetMoney or not RH.Name then
    return nil
  end
  local ok, k = pcall(GetMoney)
  local ok2, name = pcall(RH.Name)
  if ok and ok2 and type(k) == "number" and type(name) == "string" then
    return { char = name, kupfer = k, t = time() }
  end
  return nil
end

-- Beginn eines Tages (Ortszeit), zurueck Tage vor heute.
local function Tagesbeginn(zurueck, stunde)
  local t = date("*t")
  return time({ year = t.year, month = t.month, day = t.day - zurueck, hour = stunde or 0, min = 0, sec = 0 })
end

-- Betrag nach der Geldregel (GB.Geld), auf Wunsch mit "+".
local function Betrag(k, plus)
  k = tonumber(k) or 0
  local text = GB.Geld(k)
  if plus and k > 0 then
    text = "+" .. text
  end
  return text
end

local function Vorzeichen(k)
  k = tonumber(k) or 0
  if k > 0 then
    return GB.Farbig(GB.GRUEN, Betrag(k, true))
  elseif k < 0 then
    return GB.Farbig(GB.ROT, Betrag(k))
  end
  return GB.Farbig(GB.GRAU, Betrag(0))
end

-- Kurzer Betrag mit Vorzeichen fuer die kleine Zeile einer Kachel.
local function KurzVorzeichen(k)
  k = tonumber(k) or 0
  if k > 0 then
    return "+" .. GB.Kurz(k)
  end
  return GB.Kurz(k)
end

local function Flaeche()
  if RH.Grob and type(RH.Grob.Flaeche) == "function" then
    local ok, w, h = pcall(RH.Grob.Flaeche)
    if ok and tonumber(w) and tonumber(h) then
      return tonumber(w), tonumber(h)
    end
  end
  return 760, 500
end

local function SeitText(r)
  if not r.seit then
    return ""
  end
  if RH.quittungGilt then
    return TF("seit_companion", GB.Wann(r.seit))
  end
  return TF("seit", GB.Wann(r.seit))
end

-- Hinweise der Buchhaltung (was nicht zaehlt) fuer den Tooltip einer Kartenzeile.
local function Hinweise(stand, mehr)
  local z = {}
  if stand.seit then
    table.insert(z, SeitText(stand))
  end
  table.insert(z, T("umbuchung"))
  if (stand.ohneItem or 0) > 0 or (stand.ohneBetrag or 0) > 0 then
    table.insert(z, TF("nicht_gezaehlt", stand.ohneItem or 0, stand.ohneBetrag or 0))
  end
  if type(stand.unklar) == "table" and #stand.unklar > 0 then
    table.insert(z, TF("unklar", table.concat(stand.unklar, ", ")))
  end
  if mehr then
    table.insert(z, mehr)
  end
  return table.concat(z, "\n")
end

-- Datum wie die Seite ohne fuehrende Nullen (3.12. bzw. 12/3), lang mit Jahr.
local function Datum(t, lang)
  local d = date("*t", t)
  local a, b = d.day, d.month
  if TEXTE == EN then
    a, b = d.month, d.day
  end
  if lang then
    return TF("datum_lang", a, b, d.year)
  end
  return TF("datum", a, b)
end

local function WochentagKurz(t)
  return T(WOCHENTAGE[date("*t", t).wday] or "wt_so")
end

local function TagName(zurueck)
  if zurueck == 0 then
    return T("heute")
  end
  local mittag = Tagesbeginn(zurueck, 12)
  return WochentagKurz(mittag) .. " " .. Datum(mittag)
end

-- ---------------------------------------------------------------------------
-- Zustand der Ansicht (nur fuer diese Sitzung)
-- ---------------------------------------------------------------------------

local zustand = { zeitraum = "woche", zeige = "alle", tag = 0, seite = { item = 1, woche = 1, tage = 1, citem = 1, cwoche = 1 }, tagFolgen = false,
                  quelle = "companion", zeigeC = "alle", teil = "ueberblick", dsZeige = "bereich",
                  zsTage = 30, zsLinien = { summe = true, lager = true, verm = false, c1 = true, c2 = true, c3 = true, c4 = true },
                  zsArten = { sammeln = true, dungeon = true, drop = true, verkauf = true, kauf = true, herstellen = true, rezept = true } }

local function Neu()
  if GB.Kampf() then
    return
  end
  if RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

local function FilterKlick(gruppe, wahl)
  if gruppe == "zeitraum" then
    zustand.zeitraum = wahl
    zustand.seite.item = 1
  elseif gruppe == "zeige" then
    zustand.zeige = wahl
    zustand.seite.item = 1
  elseif gruppe == "tag" then
    if wahl == "vortag" then
      zustand.tag = zustand.tag + 1
    else
      zustand.tag = tonumber(string.match(tostring(wahl), "^t(%d+)$")) or 0
    end
    zustand.tagFolgen = true                                           -- die Tabelle Je Tag blaettert zum gewaehlten Tag
  elseif gruppe == "quelle" then
    zustand.quelle = wahl
  elseif gruppe == "zeigeC" then
    zustand.zeigeC = wahl
    zustand.seite.citem = 1
  elseif gruppe == "teil" then
    zustand.teil = wahl
  elseif gruppe == "dsZeige" then
    zustand.dsZeige = wahl
  elseif gruppe == "zsZeit" then
    zustand.zsTage = tonumber(wahl) or 30
  elseif string.sub(tostring(gruppe), 1, 3) == "zl_" then
    zustand.zsLinien[wahl] = not zustand.zsLinien[wahl]                  -- Linien des Zeitstrahls ein- und ausblenden
  end
  Neu()
end

-- Knoepfe einer Filterleiste neu beschriften (die Zahlen und Tage aendern sich; die Knoepfe selbst entstehen nur in Baue...).
local function Beschrifte(f, gruppe, texte)
  for _, g in ipairs(f.gruppen or {}) do
    if g.schluessel == gruppe then
      for _, k in ipairs(g.knoepfe) do
        if texte[k.wahlSchluessel] then
          k.inhalt = texte[k.wahlSchluessel]
        end
      end
    end
  end
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal, beim ersten Anklicken des Bereichs)
-- ---------------------------------------------------------------------------

local SPALTEN_ITEM = {
  { titel = T("sp_item"), art = "item" },
  { titel = T("sp_gekauft"), art = "zahl", breite = 56, tipp = T("sp_gekauft_tipp") },
  { titel = T("sp_einstand"), art = "geld", breite = 90, tipp = T("sp_einstand_tipp") },
  { titel = T("sp_verkauft"), art = "zahl", breite = 56, tipp = T("sp_verkauft_tipp") },
  { titel = T("sp_erloes"), art = "geld", breite = 90, tipp = T("sp_erloes_tipp") },
  { titel = T("sp_netto"), art = "geld", breite = 96, tipp = T("sp_netto_tipp") },
}
local SPALTEN_WOCHE = {
  { titel = T("sp_woche"), art = "text" },
  { titel = T("sp_erloes_ah"), art = "geld", breite = 84 },
  { titel = T("sp_einkauf"), art = "geld", breite = 84 },
  { titel = T("sp_verkaeufe"), art = "zahl", breite = 56 },
  { titel = T("sp_netto"), art = "geld", breite = 86 },
}
local SPALTEN_GOLD = {
  { titel = T("sp_charakter"), art = "text" },
  { titel = T("sp_aenderung"), art = "geld", breite = 96 },
}
local SPALTEN_VERKAUFT = {
  { titel = T("sp_item"), art = "item" },
  { titel = T("sp_stueck"), art = "zahl", breite = 56 },
  { titel = T("sp_netto_ah"), art = "geld", breite = 90 },
}
local SPALTEN_GEKAUFT = {
  { titel = T("sp_item"), art = "item" },
  { titel = T("sp_wo"), art = "text", breite = 64 },
  { titel = T("sp_stueck"), art = "zahl", breite = 56 },
  { titel = T("sp_bezahlt"), art = "geld", breite = 90 },
}
local SPALTEN_GOLD_TAG = {
  { titel = T("sp_charakter"), art = "text" },
  { titel = T("sp_morgen"), art = "geld", breite = 80, weg = true },
  { titel = T("sp_abend"), art = "geld", breite = 80 },
  { titel = T("sp_unterschied"), art = "geld", breite = 84 },
}
local SPALTEN_TAGE = {
  { titel = T("sp_tag"), art = "text" },
  { titel = T("sp_verkaeufe"), art = "zahl", breite = 52 },
  { titel = T("sp_ein"), art = "geld", breite = 72 },
  { titel = T("sp_aus"), art = "geld", breite = 72, weg = true },
  { titel = T("sp_netto_kurz"), art = "geld", breite = 72 },
}
-- Bilanz aus dem Paket (bilanz): die Spalten der Seite, "realisiert" wie dort (FIFO)
local SPALTEN_C_ITEM = {
  { titel = T("sp_item"), art = "item" },
  { titel = T("sp_gekauft"), art = "zahl", breite = 50, tipp = T("sp_gekauft_tipp") },
  { titel = T("sp_einstand"), art = "geld", breite = 80, tipp = T("sp_einstand_c_tipp") },
  { titel = T("sp_verkauft"), art = "zahl", breite = 56, tipp = T("sp_verkauft_tipp") },
  { titel = T("sp_erloes"), art = "geld", breite = 80, tipp = T("sp_erloes_tipp") },
  { titel = T("sp_realisiert"), art = "geld", breite = 80, tipp = T("sp_realisiert_tipp") },
  { titel = T("sp_offen_stueck"), art = "zahl", breite = 86, tipp = T("sp_offen_stueck_tipp") },
  { titel = T("sp_offen_wert"), art = "geld", breite = 80, tipp = T("sp_offen_wert_tipp") },
}
local SPALTEN_C_WOCHE = {
  { titel = T("sp_woche"), art = "text" },
  { titel = T("sp_erloes_ah"), art = "geld", breite = 84 },
  { titel = T("sp_haendler"), art = "geld", breite = 80, tipp = T("sp_haendler_tipp") },
  { titel = T("sp_einkauf"), art = "geld", breite = 84 },
  { titel = T("sp_realisiert"), art = "geld", breite = 84, tipp = T("sp_realisiert_tipp") },
  { titel = T("sp_ohne_einstand"), art = "geld", breite = 88, tipp = T("sp_ohne_einstand_tipp") },
  { titel = T("sp_verkaeufe"), art = "zahl", breite = 60 },
  { titel = T("sp_abgelaufen"), art = "zahl", breite = 70 },
}
-- Tag aus dem Paket (tagesabschluss, nur heute und gestern)
local SPALTEN_ZETTEL = {
  { titel = T("sp_item"), art = "item" },
  { titel = T("sp_regel"), art = "text", breite = 72 },
  { titel = T("sp_zettel"), art = "zahl", breite = 92 },
  { titel = T("sp_bis"), art = "geld", breite = 100 },
  { titel = T("sp_selber_tag"), art = "zahl", breite = 140 },
}
local SPALTEN_RUNDEN = {
  { titel = T("sp_taetigkeit"), art = "text" },
  { titel = T("sp_runden"), art = "zahl", breite = 44 },
  { titel = T("sp_aktiv"), art = "text", breite = 72 },
  { titel = T("sp_muenzen"), art = "geld", breite = 60 },
  { titel = T("sp_beute"), art = "geld", breite = 60, tipp = T("sp_beute_tipp") },
  { titel = T("sp_je_stunde"), art = "geld", breite = 92 },
}
local SPALTEN_EMPF = {
  { titel = T("sp_ausgang"), art = "text" },
  { titel = T("sp_zahl"), art = "zahl", breite = 56 },
}
local SPALTEN_VERBRAUCHT = {
  { titel = T("sp_item"), art = "item" },
  { titel = T("sp_benutzt"), art = "zahl", breite = 56 },
}
local SPALTEN_NACH = {
  { titel = T("sp_item"), art = "item" },
  { titel = T("sp_menge"), art = "zahl", breite = 48 },
  { titel = T("sp_bis"), art = "geld", breite = 84 },
  { titel = T("sp_einsatz"), art = "geld", breite = 76 },
  { titel = T("sp_erwartet"), art = "geld", breite = 76 },
}
local ZEIGE_C = { "gekauft", "ohne", "rest", "alle" }
local EMPF = { "verkauft", "ausgefuehrt", "erledigt", "eingestellt", "spaeter", "teilweise", "offen", "nicht_ausgefuehrt", "gehalten", "verfallen",
               "abgelehnt", "sonst" }

-- Eine Karte mit einer Tabelle darin; zeilen: so viele, wie in die Hoehe passen (hoechstens ITEM_ZEILEN_MAX).
local function BaueTabellenKarte(eltern, titel, breite, hoehe, spalten, zeilenHoch, o)
  local k = GB.BaueKarte(eltern, titel, "", { breite = breite, hoehe = hoehe })
  local x, y, w = GB.KartenInnen(k)
  local n = math.floor((hoehe - GB.KartenHoehe(0) - TAB_KOPF - TAB_FUSS) / zeilenHoch)
  n = math.max(1, math.min(ITEM_ZEILEN_MAX, n))
  local opt = { breite = w, zeilen = n, hoehe = zeilenHoch, fussUnten = true }
  for name, wert in pairs(o or {}) do
    opt[name] = wert
  end
  k.tabelle = GB.BaueTabelle(k, spalten, opt)
  k.tabelle:SetPoint("TOPLEFT", k, "TOPLEFT", x, y)
  k.zeilen = n
  return k
end

local function BilanzGruppen()
  local zr, zg = {}, {}
  for _, n in ipairs(ZEITRAEUME) do
    table.insert(zr, { schluessel = n, text = T("zr_" .. n) })
  end
  for _, n in ipairs(ZEIGE) do
    table.insert(zg, { schluessel = n, text = TF("zg_" .. n, 0) })
  end
  return { { schluessel = "zeitraum", titel = T("f_zeitraum"), wahl = zr }, { schluessel = "zeige", titel = T("f_zeige"), wahl = zg } }
end

local function BaueBilanz(p, w, h)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.breite, r.hoehe = w, h
  -- wie die Seite: Kacheln, darunter der Filter Zeige (hier mit dem Zeitraum), dann die Tabelle Je Item
  r.kacheln = GB.BaueKachelReihe(r, 5, w, { bezug = r, punkt = "TOPLEFT", x = 0, y = 0 })
  local y = -(KACHEL_HOCH + ABSTAND)
  r.filter = GB.BaueFilterLeiste(r, BilanzGruppen(), FilterKlick, { breite = w })
  r.filter:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  y = y - FILTER_HOCH - ABSTAND
  local hUnten = GB.KartenHoehe(TAB_KOPF + UNTEN_ZEILEN * ZEILE_HOCH + TAB_FUSS)
  local hItem = h + y - ABSTAND - hUnten
  r.itemKarte = BaueTabellenKarte(r, T("t_je_item"), w, hItem, SPALTEN_ITEM, ITEM_HOCH, { itemMin = 180,
    beimBlaettern = function(seite)
      zustand.seite.item = seite
    end })
  r.itemKarte:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  y = y - hItem - ABSTAND
  -- "Weitere Auswertungen" der Seite: Je Woche, dazu die Goldaenderung je Charakter
  r.wocheKarte = BaueTabellenKarte(r, T("t_je_woche"), LINKS, hUnten, SPALTEN_WOCHE, ZEILE_HOCH, {
    beimBlaettern = function(seite)
      zustand.seite.woche = seite
    end })
  r.wocheKarte:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  r.goldKarte = BaueTabellenKarte(r, T("t_gold"), w - LINKS - ABSTAND, hUnten, SPALTEN_GOLD, ZEILE_HOCH)
  r.goldKarte:SetPoint("TOPLEFT", r, "TOPLEFT", LINKS + ABSTAND, y)
  -- Mit bilanz im Paket: Umschalter Quelle (rechts in der Filterzeile) und die Bilanz der Seite (realisiert nach FIFO)
  r.filterY = -(KACHEL_HOCH + ABSTAND)
  r.quelle = GB.BaueFilterLeiste(r, { { schluessel = "quelle", titel = "", wahl = { { schluessel = "companion", text = T("q_companion") },
                                                                                  { schluessel = "addon", text = T("q_addon") } } } },
                                 FilterKlick, { breite = w })
  r.quelle:SetPoint("TOPLEFT", r, "TOPLEFT", 0, r.filterY)
  r.quelle:Hide()
  local c = CreateFrame("Frame", nil, r)
  c:SetAllPoints(r)
  c:Hide()
  r.c = c
  c.kacheln = GB.BaueKachelReihe(c, 5, w, { bezug = c, punkt = "TOPLEFT", x = 0, y = 0 })
  local zc = {}
  for _, n in ipairs(ZEIGE_C) do
    table.insert(zc, { schluessel = n, text = TF("zc_" .. n, 0) })
  end
  c.filter = GB.BaueFilterLeiste(c, { { schluessel = "zeigeC", titel = T("f_zeige"), wahl = zc } }, FilterKlick, { breite = w })
  c.filter:SetPoint("TOPLEFT", c, "TOPLEFT", 0, r.filterY)
  local yc = r.filterY - FILTER_HOCH - ABSTAND
  c.itemKarte = BaueTabellenKarte(c, T("t_je_item"), w, hItem, SPALTEN_C_ITEM, ITEM_HOCH, { itemMin = 180,
    beimBlaettern = function(seite)
      zustand.seite.citem = seite
    end })
  c.itemKarte:SetPoint("TOPLEFT", c, "TOPLEFT", 0, yc)
  c.wocheKarte = BaueTabellenKarte(c, T("t_je_woche"), w, hUnten, SPALTEN_C_WOCHE, ZEILE_HOCH, {
    beimBlaettern = function(seite)
      zustand.seite.cwoche = seite
    end })
  c.wocheKarte:SetPoint("TOPLEFT", c, "TOPLEFT", 0, yc - hItem - ABSTAND)
  return r
end

local function TagGruppen()
  local wahl = { { schluessel = "vortag", text = T("vortag") } }
  for i = KACHELN_TAG - 1, 0, -1 do
    table.insert(wahl, { schluessel = "t" .. i, text = TagName(i) })
  end
  return { { schluessel = "tag", titel = T("f_tag"), wahl = wahl } }
end

local function BaueTag(p, w, h)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.breite, r.hoehe = w, h
  -- wie die Seite: Filter Tag, Ueberschrift "Tagesabschluss ...", Kacheln, dann die Tabellen
  r.filter = GB.BaueFilterLeiste(r, TagGruppen(), FilterKlick, { breite = w })
  r.filter:SetPoint("TOPLEFT", r, "TOPLEFT", 0, 0)
  local y = -(FILTER_HOCH + ABSTAND)
  local kopf, halter = GB.BaueTippText(r, "GameFontHighlight")
  halter:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  halter:SetWidth(w)
  GB.SetzeFarbe(kopf, GB.WEISS)
  r.kopf = kopf
  r.kopfHalter = halter
  y = y - KOPF_HOCH - 4
  r.kacheln = GB.BaueKachelReihe(r, 5, w, { bezug = r, punkt = "TOPLEFT", x = 0, y = y })
  y = y - KACHEL_HOCH - ABSTAND
  local rest = h + y
  -- zwei gleich breite Spalten (376 px), damit Gold (Morgen, Abend, Unterschied) und Je Tag alle Spalten zeigen
  local links = math.floor((w - ABSTAND) / 2)
  local rechts = w - links - ABSTAND
  -- links: Verkauft am AH und Gekauft (je die halbe Hoehe)
  local hVerkauft = math.floor((rest - ABSTAND) / 2)
  r.verkauftKarte = BaueTabellenKarte(r, T("t_verkauft"), links, hVerkauft, SPALTEN_VERKAUFT, ITEM_HOCH)
  r.verkauftKarte:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  r.gekauftKarte = BaueTabellenKarte(r, T("t_gekauft"), links, rest - ABSTAND - hVerkauft, SPALTEN_GEKAUFT, ITEM_HOCH)
  r.gekauftKarte:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y - hVerkauft - ABSTAND)
  -- rechts: Gold je Charakter, darunter Je Tag (Klick waehlt den Tag)
  local hGold = GB.KartenHoehe(TAB_KOPF + UNTEN_ZEILEN * ZEILE_HOCH + TAB_FUSS)
  r.goldKarte = BaueTabellenKarte(r, T("t_gold_tag"), rechts, hGold, SPALTEN_GOLD_TAG, ZEILE_HOCH)
  r.goldKarte:SetPoint("TOPLEFT", r, "TOPLEFT", links + ABSTAND, y)
  r.tageKarte = BaueTabellenKarte(r, T("t_je_tag"), rechts, rest - ABSTAND - hGold, SPALTEN_TAGE, ZEILE_HOCH, {
    klick = function(zeile)
      if type(zeile) == "table" and zeile.zurueck then
        zustand.tag = zeile.zurueck
        Neu()
      end
    end,
    beimBlaettern = function(seite)
      zustand.seite.tage = seite
    end })
  r.tageKarte:SetPoint("TOPLEFT", r, "TOPLEFT", links + ABSTAND, y - hGold - ABSTAND)
  -- Mit tagesabschluss im Paket (heute und gestern): Umschalter rechts in der Zeile "Tagesabschluss ..." und die weiteren Bloecke der Seite
  r.kopfY = -(FILTER_HOCH + ABSTAND)
  r.teil = GB.BaueFilterLeiste(r, { { schluessel = "teil", titel = T("f_teil"), wahl = { { schluessel = "ueberblick", text = T("teil_ueberblick") },
                                                                                     { schluessel = "mehr", text = T("teil_mehr") } } } },
                               FilterKlick, { breite = w })
  r.teil:SetPoint("TOPLEFT", r, "TOPLEFT", 0, r.kopfY)
  r.teil:Hide()
  local m = CreateFrame("Frame", nil, r)
  m:SetAllPoints(r)
  m:Hide()
  r.mehr = m
  local hZettel = GB.KartenHoehe(TAB_KOPF + 3 * ITEM_HOCH + TAB_FUSS)
  local hRunden = GB.KartenHoehe(TAB_KOPF + 3 * ZEILE_HOCH + TAB_FUSS)
  local hUnten = rest - hZettel - hRunden - 2 * ABSTAND
  local links2 = 300
  m.zettelKarte = BaueTabellenKarte(m, T("t_zettel"), w, hZettel, SPALTEN_ZETTEL, ITEM_HOCH)
  m.zettelKarte:SetPoint("TOPLEFT", m, "TOPLEFT", 0, y)
  local y2 = y - hZettel - ABSTAND
  m.rundenKarte = BaueTabellenKarte(m, T("t_runden"), LINKS, hRunden, SPALTEN_RUNDEN, ZEILE_HOCH)
  m.rundenKarte:SetPoint("TOPLEFT", m, "TOPLEFT", 0, y2)
  m.empfKarte = BaueTabellenKarte(m, T("t_empf"), w - LINKS - ABSTAND, hRunden, SPALTEN_EMPF, ZEILE_HOCH)
  m.empfKarte:SetPoint("TOPLEFT", m, "TOPLEFT", LINKS + ABSTAND, y2)
  local y3 = y2 - hRunden - ABSTAND
  m.verbrauchtKarte = BaueTabellenKarte(m, T("t_verbraucht"), links2, hUnten, SPALTEN_VERBRAUCHT, ITEM_HOCH)
  m.verbrauchtKarte:SetPoint("TOPLEFT", m, "TOPLEFT", 0, y3)
  m.nachKarte = BaueTabellenKarte(m, T("t_nach"), w - links2 - ABSTAND, hUnten, SPALTEN_NACH, ITEM_HOCH)
  m.nachKarte:SetPoint("TOPLEFT", m, "TOPLEFT", links2 + ABSTAND, y3)
  return r
end

-- ---------------------------------------------------------------------------
-- Zeitstrahl (S12) wie die Seite /zeitstrahl: Kacheln, Filter (Zeitraum 7/30/90, Linien, Ereignisse als Aufklappliste; darunter die
-- Charaktere), Legende, grosser Graph mit Tagesstreifen, Hilfslinien, Linien je Charakter, Summe, Lagerwert und Vermoegen
-- (GB.BaueLinienGraph wie der Graph der Uebersicht), darueber die Marken als Symbole an der Linie ihres Tages (Tooltip: was war) mit
-- einer feinen senkrechten Ereignislinie vom Fuss bis zur untersten Marke. Alles entsteht hier einmal; Zeichnen setzt nur Lage, Text,
-- Bild und Sichtbarkeit. Am AH (schmale Flaeche) gibt es den Zeitstrahl nicht (Analysen meldet sich nicht als schmal an).
-- Die Ereignis-Arten sind eine Aufklappliste (GB.BaueAuswahl), weil sieben Knoepfe mit Namen nicht mehr in eine Zeile passen
-- (deutsch etwa 765 px bei 6,5 px je Zeichen); ein Klick auf eine Art blendet sie ein oder aus, "Alle zeigen" alle ein.
-- ---------------------------------------------------------------------------

local function ZsGruppen()
  local zeit = {}
  for _, n in ipairs(ZS.ZEITRAEUME) do
    table.insert(zeit, { schluessel = tostring(n), text = TF("zs_tage", n) })
  end
  return { { schluessel = "zsZeit", titel = T("zs_zeitraum"), wahl = zeit },
           { schluessel = "zl_summe", titel = T("zs_linien"), wahl = { { schluessel = "summe", text = T("zs_summe") } } },
           { schluessel = "zl_lager", titel = "", wahl = { { schluessel = "lager", text = T("zs_lager") } } },
           { schluessel = "zl_verm", titel = "", wahl = { { schluessel = "verm", text = T("zs_verm") } } } }
end

-- Aufklappliste der Ereignis-Arten: "Alle zeigen", dann je Art Symbol, Name und rechts "gezeigt" oder "aus".
local function ZsArtenListe()
  local liste = { { wert = "alle", text = T("zs_arten_zeigen") } }
  for _, a in ipairs(ZS.ARTEN) do
    local text = T("za_" .. a)
    local sym = ZS.ART_SYMBOL[a] or ZS.FILTER_SYMBOL[a]
    if sym and type(GB.Sym) == "function" and GB.Sym(sym, 0) ~= "" then
      text = GB.Sym(sym, 0) .. " " .. text
    end
    local zusatz = GB.Farbig(GB.GRAU, T("zs_art_aus"))
    if zustand.zsArten[a] then
      zusatz = GB.Farbig(GB.GRUEN, T("zs_art_an"))
    end
    table.insert(liste, { wert = a, text = text, zusatz = zusatz })
  end
  return liste
end

local function ZsArtGewaehlt(wert)
  if wert == "alle" then
    for _, a in ipairs(ZS.ARTEN) do
      zustand.zsArten[a] = true
    end
  elseif zustand.zsArten[wert] ~= nil then
    zustand.zsArten[wert] = not zustand.zsArten[wert]
  end
  Neu()
end

local function ZsArtKnopf(k)
  local r = k.zeitstrahl
  if not r or not r.auswahl then
    return
  end
  GB.ZeigeAuswahl(r.auswahl, ZsArtenListe(), { x = k.lx or 0, y = k.ly or 0, h = FILTER_HOCH, breite = 170, von = "zsArt", klick = ZsArtGewaehlt })
end

-- Je Charakter eine eigene Gruppe mit einem Knopf (jeder schaltet fuer sich ein und aus); die Namen setzt das Zeichnen.
local function ZsCharGruppen()
  local g = {}
  for i = 1, ZS.CHARAKTERE do
    local titel = ""
    if i == 1 then
      titel = T("zs_charaktere")
    end
    table.insert(g, { schluessel = "zl_c" .. i, titel = titel, wahl = { { schluessel = "c" .. i, text = "" } } })
  end
  return g
end

-- Tooltip einer Marke: m.tipp = { Kopfzeile, { Text, Farbe } ... } (beim Zeichnen gesetzt).
local function ZeichneZsTipp(m)
  if not GameTooltip or type(m.tipp) ~= "table" or not m.tipp[1] then
    return
  end
  GameTooltip:SetOwner(m, "ANCHOR_TOP")
  GB.TippText(m.tipp[1])
  for i = 2, #m.tipp do
    GB.TippZeile(m.tipp[i][1], m.tipp[i][2], true)
  end
  GameTooltip:Show()
end

-- Eine Marke: Rand, Grund, Bild (Item oder Symbol), Zeichen (Symbol als Schrift, Zahl eines Buendels), kleine Zahl oben rechts.
local function BaueZsMarke(eltern, graph)
  local m = CreateFrame("Frame", nil, eltern)
  m:SetSize(ZS.SYMBOL + 2, ZS.SYMBOL + 2)
  if graph.GetFrameLevel and m.SetFrameLevel then
    local stufe = tonumber(graph:GetFrameLevel())
    if stufe then
      m:SetFrameLevel(stufe + 5)                       -- ueber den Feldern fuer die Maus je Tag
    end
  end
  m.rand = m:CreateTexture(nil, "BACKGROUND")
  m.rand:SetAllPoints(m)
  m.grund = m:CreateTexture(nil, "BORDER")
  m.grund:SetPoint("TOPLEFT", m, "TOPLEFT", 1, -1)
  m.grund:SetPoint("BOTTOMRIGHT", m, "BOTTOMRIGHT", -1, 1)
  GB.Faerbe(m.grund, GB.RGBA(GB.KARTE, 1))
  m.bild = m:CreateTexture(nil, "ARTWORK")
  m.bild:SetPoint("TOPLEFT", m, "TOPLEFT", 1, -1)
  m.bild:SetPoint("BOTTOMRIGHT", m, "BOTTOMRIGHT", -1, 1)
  m.zeichen = m:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  m.zeichen:SetPoint("CENTER", m, "CENTER", 0, 0)
  m.zahlGrund = m:CreateTexture(nil, "OVERLAY")
  m.zahlGrund:SetSize(11, 11)
  m.zahlGrund:SetPoint("CENTER", m, "TOPRIGHT", 0, 0)
  GB.Faerbe(m.zahlGrund, GB.RGBA(GB.GOLD, 1))
  m.zahl = m:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  m.zahl:SetPoint("CENTER", m.zahlGrund, "CENTER", 0, 0)
  GB.SetzeFarbe(m.zahl, GB.HINTERGRUND)
  m:EnableMouse(true)
  m:SetScript("OnEnter", function(self)
    RH.Sicher("GROB Zeitstrahl", ZeichneZsTipp, self)
  end)
  m:SetScript("OnLeave", function()
    if GameTooltip then
      GameTooltip:Hide()
    end
  end)
  m:Hide()
  return m
end

local function BaueZeitstrahl(p, w, h)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.breite, r.hoehe = w, h
  -- wie die Seite: Kacheln, Filter, Legende, Graph
  r.kacheln = GB.BaueKachelReihe(r, 4, w, { bezug = r, punkt = "TOPLEFT", x = 0, y = 0 })
  local y = -(KACHEL_HOCH + ABSTAND)
  r.filter = GB.BaueFilterLeiste(r, ZsGruppen(), FilterKlick, { breite = w })
  r.filter:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  y = y - FILTER_HOCH - ABSTAND
  -- Ereignisse: leises Wort und Knopf mit Aufklappliste, rechts neben dem Filter (Lage setzt das Zeichnen)
  r.artTitel = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(r.artTitel, GB.GRAU)
  r.artTitel:Hide()
  r.artKnopf = GB.BaueKnopf(r, 60, FILTER_HOCH, ZsArtKnopf)
  -- Rahmen und Grund wie BaueRahmenKnopf (GrobListen.lua): ein Knopf, kein bloßer Text
  local knopfRand = r.artKnopf:CreateTexture(nil, "BACKGROUND", nil, -8)
  knopfRand:SetAllPoints(r.artKnopf)
  GB.Faerbe(knopfRand, GB.RGBA(GB.GRAU, 0.45))
  local knopfGrund = r.artKnopf:CreateTexture(nil, "BACKGROUND", nil, -7)
  knopfGrund:SetPoint("TOPLEFT", r.artKnopf, "TOPLEFT", 1, -1)
  knopfGrund:SetPoint("BOTTOMRIGHT", r.artKnopf, "BOTTOMRIGHT", -1, 1)
  GB.Faerbe(knopfGrund, GB.FarbeRGB(GB.RAND))
  r.artKnopf.text:ClearAllPoints()
  r.artKnopf.text:SetPoint("LEFT", r.artKnopf, "LEFT", 6, 0)
  r.artKnopf.text:SetPoint("RIGHT", r.artKnopf, "RIGHT", -6, 0)
  r.artKnopf.text:SetJustifyH("CENTER")
  r.artKnopf.zeitstrahl = r
  r.artKnopf.ly = KACHEL_HOCH + ABSTAND
  r.artKnopf:Hide()
  r.chars = GB.BaueFilterLeiste(r, ZsCharGruppen(), FilterKlick, { breite = w })
  r.chars:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  y = y - FILTER_HOCH - ABSTAND
  -- Legende: Strich und Name mit letztem Wert je gezeigter Linie (Summe, Vermoegen, Lagerwert, Charaktere)
  r.legende = {}
  for i = 1, 3 + ZS.CHARAKTERE do
    local strich = r:CreateTexture(nil, "ARTWORK")
    strich:SetSize(14, 2)
    strich:Hide()
    local text = r:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    text:SetJustifyH("LEFT")
    if text.SetWordWrap then
      text:SetWordWrap(false)
    end
    text:Hide()
    r.legende[i] = { strich = strich, text = text }
  end
  r.legendeY = y - ZS.LEGENDE_HOCH / 2
  y = y - ZS.LEGENDE_HOCH - 6
  -- Ueber der Flaeche der Linien ein Streifen fuer die Marken, darunter die Tage
  local plot = h + y - ZS.STREIFEN - ZS.TAGE_HOCH
  r.graph = GB.BaueLinienGraph(r, w - ZS.ACHSE, plot, { punkte = ZS.ZEITRAEUME[#ZS.ZEITRAEUME], reihen = 3 + ZS.CHARAKTERE, maus = true,
                                                      streifen = true, hilfslinien = 3, achse = ZS.ACHSE })
  r.graph:SetPoint("TOPLEFT", r, "TOPLEFT", ZS.ACHSE, y - ZS.STREIFEN)
  -- Ereignislinien: je Tag eine feine senkrechte Linie vom Fuss bis zur untersten Marke (unter den Linien des Graphen)
  r.stiele = {}
  for i = 1, ZS.ZEITRAEUME[#ZS.ZEITRAEUME] do
    local st = r.graph:CreateTexture(nil, "BORDER")
    st:SetWidth(1)
    st:Hide()
    r.stiele[i] = st
  end
  r.tage = {}
  for i = 1, ZS.ZEITRAEUME[#ZS.ZEITRAEUME] do
    local t = r:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    t:SetJustifyH("CENTER")
    t:Hide()
    r.tage[i] = t
  end
  r.marken = {}
  for i = 1, ZS.MARKEN do
    r.marken[i] = BaueZsMarke(r, r.graph)
  end
  -- leer: keine Werte in den gezeigten Linien (mitten in der Flaeche); ohne Abschnitt: ein ruhiger Satz oben
  r.leer = GB.BaueLeer(r)
  r.leer:SetPoint("CENTER", r.graph, "CENTER", 0, 0)
  r.leer:SetWidth(w - ZS.ACHSE - 40)
  r.leer:Hide()
  r.hinweis = GB.BaueLeer(r)
  r.hinweis:SetPoint("TOPLEFT", r, "TOPLEFT", 0, 0)
  r.hinweis:SetWidth(w)
  r.hinweis:SetJustifyH("LEFT")
  r.hinweis:Hide()
  -- zuletzt: die Aufklappliste der Ereignis-Arten liegt ueber allem
  r.auswahl = GB.BaueAuswahl(r, { breite = w, hoehe = h, spalten = 1, zeilen = 1 + #ZS.ARTEN, klick = ZsArtGewaehlt })
  return r
end

-- ---------------------------------------------------------------------------
-- Erfolgsquote (Welle 7) wie die Seite /analysen?r=erfolg: Kacheln (Arten mit Quote, Abgeschlossen, Noch offen, Engine, Von dir
-- umgesetzt; eine Reihe), Karte "Erfolgsquote je Art" (je Art eine Zeile: Empfohlen, Abgeschlossen, Richtig, Von dir getan, Richtig,
-- getan, Offen; Messweg, Zaehler und Nenner im Tooltip der Zeile; unten links "Faelle der letzten 45 Tage, Stand ..." mit der Zeit des
-- Pakets) und Karte "Was du umgesetzt hast". Gezaehlt sind nur Faelle, deren Zeitfenster vorbei ist (das rechnet das Programm).
-- Ohne Abschnitt "erfolg" ein ruhiger Satz. Alles entsteht in BaueErfolg; ZeichneErfolg setzt nur Texte und Sichtbarkeit.
-- Breiten (Englisch, 6,5 px je Zeichen): feste Spalten 496 + 6 x 6 Abstand, die Art behaelt 212 px; "zu wenig Faelle" (91 px) passt
-- in 96. Die Geldregel braucht es nicht: die Seite zeigt hier keine Betraege.
-- ---------------------------------------------------------------------------

ER.SPALTEN_ART = {
  { titel = T("er_sp_art"), art = "aktion" },
  { titel = T("er_sp_empfohlen"), art = "zahl", breite = 76, tipp = T("er_sp_empfohlen_tipp") },
  { titel = T("er_sp_ab"), art = "zahl", breite = 88, tipp = T("er_sp_ab_tipp") },
  { titel = T("er_sp_richtig"), art = "zahl", breite = 96, tipp = TF("er_sp_richtig_tipp", ER.MIN_FAELLE) },
  { titel = T("er_sp_getan"), art = "zahl", breite = 88, tipp = T("er_sp_getan_tipp") },
  { titel = T("er_sp_richtig_getan"), art = "zahl", breite = 96, tipp = T("er_sp_richtig_getan_tipp") },
  { titel = T("er_sp_offen"), art = "zahl", breite = 52, tipp = T("er_sp_offen_tipp") },
}
ER.SPALTEN_UM = {
  { titel = T("er_sp_art"), art = "aktion" },
  { titel = T("er_sp_empfohlen"), art = "zahl", breite = 76 },
  { titel = T("er_sp_umgesetzt"), art = "zahl", breite = 76 },
  { titel = T("er_sp_teilweise"), art = "zahl", breite = 64 },
  { titel = T("er_sp_nicht"), art = "zahl", breite = 52, tipp = T("er_sp_nicht_tipp") },
  { titel = T("er_sp_offen"), art = "zahl", breite = 52 },
  { titel = T("er_sp_anteil"), art = "zahl", breite = 96, tipp = T("er_sp_anteil_tipp") },
}

local function BaueErfolg(p, w, h)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.breite, r.hoehe = w, h
  r.kacheln = GB.BaueKachelReihe(r, 5, w, { bezug = r, punkt = "TOPLEFT", x = 0, y = 0 })
  local y = -(KACHEL_HOCH + ABSTAND)
  local hArten = GB.KartenHoehe(TAB_KOPF + ER.ZEILEN * ZEILE_HOCH + TAB_FUSS)
  r.artKarte = BaueTabellenKarte(r, T("er_t_arten"), w, hArten, ER.SPALTEN_ART, ZEILE_HOCH)
  r.artKarte:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  y = y - hArten - ABSTAND
  r.umKarte = BaueTabellenKarte(r, T("er_t_um"), w, h + y, ER.SPALTEN_UM, ZEILE_HOCH, {
    beimBlaettern = function(seite)
      zustand.seite.erUm = seite
    end })
  r.umKarte:SetPoint("TOPLEFT", r, "TOPLEFT", 0, y)
  -- ohne Abschnitt: ein ruhiger Satz oben
  r.hinweis = GB.BaueLeer(r)
  r.hinweis:SetPoint("TOPLEFT", r, "TOPLEFT", 0, 0)
  r.hinweis:SetWidth(w)
  r.hinweis:SetJustifyH("LEFT")
  r.hinweis:Hide()
  return r
end

local function BaueAnalysen(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  local w, h = Flaeche()
  p.bilanz = BaueBilanz(p, w, h)
  p.tag = BaueTag(p, w, h)
  p.zeitstrahl = BaueZeitstrahl(p, w, h)
  p.erfolg = BaueErfolg(p, w, h)
  return p
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Bilanz
-- ---------------------------------------------------------------------------

local function ItemTipp(x)
  local z = {}
  if (x.gekauft_ah or 0) > 0 then
    table.insert(z, TF("tipp_ah_kauf", x.gekauft_ah, GB.Geld(x.einkauf_ah)))
  end
  if (x.gekauft_haendler or 0) > 0 then
    table.insert(z, TF("tipp_haendler_kauf", x.gekauft_haendler, GB.Geld(x.einkauf_haendler)))
  end
  if (x.verkauft_haendler or 0) > 0 or (x.erloes_haendler or 0) > 0 then
    table.insert(z, TF("tipp_haendler", x.verkauft_haendler or 0, GB.Geld(x.erloes_haendler)))
  end
  if (x.provision or 0) > 0 then
    table.insert(z, TF("tipp_provision", GB.Geld(x.provision)))
  end
  if (x.gebuehr or 0) > 0 or (x.zurueck or 0) > 0 then
    table.insert(z, TF("tipp_gebuehr", GB.Geld(x.gebuehr), GB.Geld(x.zurueck)))
  end
  table.insert(z, TF("tipp_ein_aus", GB.Geld(x.ein), GB.Geld(x.aus)))
  return z
end

local function Zahl0(n)
  if (tonumber(n) or 0) == 0 then
    return nil
  end
  return n
end

local function BilanzKacheln(s)
  local kosten = (s.reparatur or 0) + (s.porto or 0)
  local farbe = nil
  if s.netto > 0 then
    farbe = "gruen"
  elseif s.netto < 0 then
    farbe = "rot"
  end
  return {
    { titel = T("k_erloes"), wert = GB.Geld(s.ah_verkauf), klein = TF("k_erloes_klein", s.verkaeufe_ah), symbol = "aktion_verkaufen",
      tipp = TF("k_erloes_tipp", GB.Geld(s.haendler_verkauf)) },
    { titel = T("k_provision"), wert = GB.Geld(s.provision), klein = T("k_provision_klein"), tipp = T("k_provision_tipp") },
    { titel = T("k_gekauft"), wert = GB.Geld(s.ah_kauf + s.haendler_kauf), klein = TF("k_gekauft_klein", s.kaeufe), symbol = "aktion_kaufen",
      tipp = TF("k_gekauft_tipp", GB.Geld(s.ah_kauf), GB.Geld(s.haendler_kauf)) },
    { titel = T("k_gebuehr"), wert = GB.Geld(s.gebuehr), klein = TF("k_gebuehr_klein", GB.Kurz(s.gebuehr_zurueck)),
      tipp = TF("k_gebuehr_tipp", GB.Geld(s.gebuehr), GB.Geld(s.gebuehr_zurueck), s.abgelaufen, s.abgebrochen) },
    { titel = T("k_netto"), wert = Vorzeichen(s.netto), klein = TF("k_netto_klein", GB.Kurz(kosten)), farbe = farbe,
      tipp = TF("k_netto_tipp", GB.Geld(kosten)) },
  }
end

local function NachErloes(a, b)
  if a.erloes_ah ~= b.erloes_ah then
    return a.erloes_ah > b.erloes_ah
  end
  if a.aus ~= b.aus then
    return a.aus > b.aus
  end
  return a.item < b.item
end

local function ZeichneItemKarte(r, stand, s)
  local k = r.itemKarte
  local liste, zahlen = {}, { gekauft = 0, verkauft = 0, alle = 0 }
  for i = 1, #(s and s.items or {}) do
    local x = s.items[i]
    local gekauft = (x.gekauft_ah + x.gekauft_haendler) > 0
    local verkauft = (x.verkauft_ah + x.verkauft_haendler) > 0
    zahlen.alle = zahlen.alle + 1
    if gekauft then
      zahlen.gekauft = zahlen.gekauft + 1
    end
    if verkauft then
      zahlen.verkauft = zahlen.verkauft + 1
    end
    if zustand.zeige == "alle" or (zustand.zeige == "gekauft" and gekauft) or (zustand.zeige == "verkauft" and verkauft) then
      table.insert(liste, x)
    end
  end
  table.sort(liste, NachErloes)
  local zeilen = {}
  for _, x in ipairs(liste) do
    table.insert(zeilen, { zellen = { { item = x.item }, Zahl0(x.gekauft_ah + x.gekauft_haendler), Zahl0(x.einkauf), Zahl0(x.verkauft_ah),
                                      Zahl0(x.erloes_ah), Vorzeichen(x.netto) }, tipp = ItemTipp(x) })
  end
  local leer = T("item_leer")
  local fuss = ""
  if not stand.seit then
    leer = T("leer") .. " " .. T("leer_hinweis")
  elseif #zeilen > 0 then
    fuss = TF("item_fuss", #zeilen)
  end
  GB.FuelleKarte(k, { titel = T("t_je_item"), verweis = SeitText(stand), tipp = Hinweise(stand, T("realisiert_fehlt")) })
  local alle = GB.FuelleTabelle(k.tabelle, zeilen, { zeilen = k.zeilen, seite = zustand.seite.item, leer = leer, fuss = fuss })
  return alle, zahlen
end

local function ZeichneWochen(r, stand, wochen)
  local zeilen = {}
  for _, x in ipairs(wochen or {}) do
    table.insert(zeilen, { zellen = { TF("woche", x.jahr, x.woche), Zahl0(x.erloes_ah), Zahl0(x.einkauf), Zahl0(x.verkaeufe), Vorzeichen(x.ein - x.aus) },
                           tipp = TF("woche_tipp", GB.Geld(x.ein), GB.Geld(x.aus), GB.Geld(x.erloes_haendler)) })
  end
  GB.FuelleKarte(r.wocheKarte, { verweis = "", tipp = Hinweise(stand) })
  GB.FuelleTabelle(r.wocheKarte.tabelle, zeilen, { zeilen = r.wocheKarte.zeilen, seite = zustand.seite.woche, leer = T("woche_leer") })
end

local function ZeichneGoldBilanz(r, s)
  local liste = {}
  for i = 1, #s.gold do
    table.insert(liste, s.gold[i])
  end
  table.sort(liste, function(a, b)
    if math.abs(a.delta) ~= math.abs(b.delta) then
      return math.abs(a.delta) > math.abs(b.delta)
    end
    return a.char < b.char
  end)
  local summe, zeilen = 0, {}
  for _, x in ipairs(liste) do
    summe = summe + x.delta
    table.insert(zeilen, { zellen = { x.char, Vorzeichen(x.delta) }, tipp = { x.char, TF("gold_seit", GB.Wann(x.seit)),
                           GB.Geld(x.start) .. " > " .. GB.Geld(x.ende) } })
  end
  local fuss = ""
  if #liste > 1 then
    fuss = TF("gold_summe", Vorzeichen(summe))
  end
  GB.FuelleKarte(r.goldKarte, { verweis = "" })
  GB.FuelleTabelle(r.goldKarte.tabelle, zeilen, { zeilen = r.goldKarte.zeilen, leer = T("gold_leer"), fuss = fuss })
end

local function ZeichneBilanzAddon(r)
  local stand, _, wochen = Stand()
  local von = 0
  if ZEITRAUM_TAGE[zustand.zeitraum] then
    von = Tagesbeginn(ZEITRAUM_TAGE[zustand.zeitraum])
  end
  local s = nil
  if stand.seit then
    s = Summe(stand, von, nil, Live())
    GB.FuelleKachelReihe(r.kacheln, BilanzKacheln(s), { breite = r.breite })
  else
    GB.FuelleKachelReihe(r.kacheln, {}, { breite = r.breite })
  end
  local alle, zahlen = ZeichneItemKarte(r, stand, s)
  local texte = {}
  for _, n in ipairs(ZEIGE) do
    texte[n] = TF("zg_" .. n, zahlen[n] or 0)
  end
  Beschrifte(r.filter, "zeige", texte)
  GB.FuelleFilterLeiste(r.filter, { zeitraum = zustand.zeitraum, zeige = zustand.zeige })
  r.filter:Show()
  if s then
    ZeichneWochen(r, stand, wochen)
    ZeichneGoldBilanz(r, s)
  else
    GB.FuelleKarte(r.wocheKarte, nil)
    GB.FuelleKarte(r.goldKarte, nil)
  end
  return alle
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Bilanz aus dem Paket (bilanz: Summen s, Items i, Summenzeile x, Wochen w; Nullen fehlen). Ohne bilanz bleibt alles wie oben.
-- ---------------------------------------------------------------------------

local function N(x)
  return tonumber(x) or 0
end

local function Liste(x)
  if type(x) == "table" then
    return x
  end
  return {}
end

local function PaketBilanz()
  local b = GB.Daten("bilanz")
  if type(b) == "table" and type(b.s) == "table" then
    return b
  end
  return nil
end

local function BilanzKachelnC(s)
  local farbe = nil
  if N(s.r) > 0 then
    farbe = "gruen"
  elseif N(s.r) < 0 then
    farbe = "rot"
  end
  return {
    { titel = T("kc_real"), wert = Vorzeichen(s.r), klein = TF("kc_real_klein", GB.Kurz(N(s.oe))), farbe = farbe, tipp = TF("kc_real_tipp", GB.Geld(N(s.oe))) },
    { titel = T("k_erloes"), wert = GB.Geld(N(s.e)), klein = T("kc_erloes_klein"), symbol = "aktion_verkaufen", tipp = TF("kc_erloes_tipp", GB.Geld(N(s.eh))) },
    { titel = T("k_provision"), wert = GB.Geld(N(s.pv)), klein = T("kc_provision_klein"), tipp = T("kc_provision_tipp") },
    { titel = T("kc_gebuehr"), wert = GB.Geld(N(s.gv)), klein = TF("kc_gebuehr_klein", N(s.ab)), tipp = TF("kc_gebuehr_tipp", N(s.ab)) },
    { titel = T("kc_rest"), wert = GB.Geld(N(s.rw)), klein = TF("kc_rest_klein", GB.Zahl(N(s.rs))),
      tipp = TF("kc_rest_tipp", GB.Geld(N(s.re)), GB.Zahl(N(s.ro))) },
  }
end

local function ItemTippC(x)
  local z = {}
  if N(x.g) > 0 then
    table.insert(z, TF("c_tipp_kauf", N(x.g), GB.Geld(N(x.ek))))
  end
  if N(x.v) > 0 or N(x.e) > 0 then
    table.insert(z, TF("c_tipp_verkauf", N(x.v), GB.Geld(N(x.e))))
  end
  if N(x.eh) > 0 then
    table.insert(z, TF("c_tipp_haendler", GB.Geld(N(x.eh))))
  end
  if N(x.os) > 0 then
    table.insert(z, TF("c_tipp_ohne", N(x.os), GB.Geld(N(x.oe))))
  end
  if N(x.rs) > 0 then
    local wert = T("c_keine_daten")
    if x.rw ~= nil then
      wert = GB.Geld(N(x.rw))
    end
    table.insert(z, TF("c_tipp_rest", N(x.rs), wert))
  end
  if N(x.ab) > 0 then
    table.insert(z, TF("c_tipp_ab", N(x.ab)))
  end
  if x.va then
    table.insert(z, T("c_tipp_variante"))
  end
  return z
end

local function ZeichneBilanzC(r, b)
  local c = r.c
  GB.FuelleKachelReihe(c.kacheln, BilanzKachelnC(b.s), { breite = r.breite })
  local zahlen = { gekauft = 0, ohne = 0, rest = 0, alle = 0 }
  local zeilen = {}
  for _, x in ipairs(Liste(b.i)) do
    if type(x) == "table" and tonumber(x.id) then
      local passt = { gekauft = N(x.g) > 0, ohne = N(x.os) > 0, rest = N(x.rs) > 0, alle = true }
      for n, ja in pairs(passt) do
        if ja then
          zahlen[n] = zahlen[n] + 1
        end
      end
      if passt[zustand.zeigeC] then
        local real = false
        if x.r ~= nil then
          real = Vorzeichen(x.r)
        elseif N(x.os) > 0 then
          real = GB.Farbig(GB.GRAU, T("c_offen"))                     -- wie die Seite: ohne Einstand kein Betrag
        end
        local wert = false
        if x.rw ~= nil then
          wert = N(x.rw)
        elseif N(x.rs) > 0 then
          wert = GB.Farbig(GB.GRAU, T("c_keine_daten"))
        end
        table.insert(zeilen, { zellen = { { item = tonumber(x.id) }, Zahl0(x.g), Zahl0(x.ek), Zahl0(x.v), Zahl0(x.e), real, Zahl0(x.rs), wert },
                               tipp = ItemTippC(x) })
      end
    end
  end
  local x = b.x
  if zustand.zeigeC == "alle" and type(x) == "table" and N(x.n) > 0 then
    local real = false
    if N(x.r) ~= 0 then
      real = Vorzeichen(x.r)
    end
    table.insert(zeilen, { zellen = { TF("c_weitere", N(x.n)), false, Zahl0(x.ek), false, Zahl0(x.e), real, false, Zahl0(x.rw) },
                           tipp = { TF("c_weitere", N(x.n)), T("c_weitere_tipp") }, leise = true })
  end
  local texte = {}
  for _, n in ipairs(ZEIGE_C) do
    texte[n] = TF("zc_" .. n, zahlen[n])
  end
  Beschrifte(c.filter, "zeigeC", texte)
  GB.FuelleFilterLeiste(c.filter, { zeigeC = zustand.zeigeC })
  c.filter:Show()
  GB.FuelleKarte(c.itemKarte, { titel = T("t_je_item"), verweis = "", tipp = T("c_item_tipp") })
  local alle = GB.FuelleTabelle(c.itemKarte.tabelle, zeilen, { zeilen = c.itemKarte.zeilen, seite = zustand.seite.citem, leer = T("item_leer"),
                                                              fuss = TF("c_fuss", zahlen.alle, math.max(N(b.s.n), zahlen.alle)) })
  local wz = {}
  for _, w in ipairs(Liste(b.w)) do
    if type(w) == "table" then
      local real = false
      if w.r ~= nil then
        real = Vorzeichen(w.r)
      end
      local name = TF("woche", N(w.j), N(w.k))
      table.insert(wz, { zellen = { name, Zahl0(w.e), Zahl0(w.eh), Zahl0(N(w.ka) + N(w.kh)), real, Zahl0(w.oe), Zahl0(w.v), Zahl0(w.ab) },
                         tipp = { name, TF("c_woche_tipp", GB.Geld(N(w.ka)), GB.Geld(N(w.kh))) } })
    end
  end
  GB.FuelleKarte(c.wocheKarte, { verweis = "", tipp = T("c_item_tipp") })
  GB.FuelleTabelle(c.wocheKarte.tabelle, wz, { zeilen = c.wocheKarte.zeilen, seite = zustand.seite.cwoche, leer = T("woche_leer") })
  c:Show()
  return alle
end

local function ZeichneBilanz(r)
  local b = PaketBilanz()
  local alle
  if b and zustand.quelle ~= "addon" then
    GB.FuelleKachelReihe(r.kacheln, {}, { breite = r.breite })
    r.filter:Hide()
    GB.FuelleKarte(r.itemKarte, nil)
    GB.FuelleKarte(r.wocheKarte, nil)
    GB.FuelleKarte(r.goldKarte, nil)
    alle = ZeichneBilanzC(r, b)
  else
    r.c:Hide()
    alle = ZeichneBilanzAddon(r)
  end
  if b then
    local wahl = "companion"
    if zustand.quelle == "addon" then
      wahl = "addon"
    end
    local breite = GB.FuelleFilterLeiste(r.quelle, { quelle = wahl })
    r.quelle:ClearAllPoints()
    r.quelle:SetPoint("TOPLEFT", r, "TOPLEFT", r.breite - breite, r.filterY)
    r.quelle:Show()
  else
    r.quelle:Hide()
  end
  return alle
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Tag (Tagesabschluss)
-- ---------------------------------------------------------------------------

local function TagKopf(zurueck)
  local mittag = Tagesbeginn(zurueck, 12)
  local name = T(WOCHENTAGE_LANG[date("*t", mittag).wday] or "wl_so") .. " " .. Datum(mittag, true)
  if zurueck == 0 then
    name = TF("tag_laeuft", name, date("%H:%M"))
  end
  return TF("tag_kopf", name)
end

-- "Woher der Unterschied kommt" (wie die Tabelle der Seite), als Zeilen fuer einen Tooltip.
local function Woher(s, diff)
  local z = { T("woher") }
  local erklaert = s.ah_verkauf + s.haendler_verkauf + s.gebuehr_zurueck - s.ah_kauf - s.haendler_kauf - s.gebuehr - s.reparatur - s.porto
  local posten = { { "w_verkauft", s.ah_verkauf }, { "w_haendler", s.haendler_verkauf }, { "w_zurueck", s.gebuehr_zurueck },
                   { "w_gekauft", -(s.ah_kauf + s.haendler_kauf) }, { "w_gebuehr", -s.gebuehr }, { "w_kosten", -(s.reparatur + s.porto) } }
  for _, x in ipairs(posten) do
    if x[2] ~= 0 then
      table.insert(z, TF(x[1], Vorzeichen(x[2])))
    end
  end
  table.insert(z, TF("w_erklaert", Vorzeichen(erklaert)))
  if diff then
    table.insert(z, TF("w_rest", Vorzeichen(diff - erklaert)))
  end
  return z
end

local function TagKacheln(s, gold, heute)
  local anfang, ende, n = 0, 0, 0
  for _, g in ipairs(gold) do
    anfang, ende, n = anfang + g.anfang, ende + g.ende, n + 1
  end
  local diff = nil
  if n > 0 then
    diff = ende - anfang
  end
  local farbe = nil
  if diff and diff > 0 then
    farbe = "gruen"
  elseif diff and diff < 0 then
    farbe = "rot"
  end
  local titelGold, kleinDiff = T("k_gold_abend"), T("k_unterschied_abend")
  if heute then
    titelGold, kleinDiff = T("k_gold_jetzt"), T("k_unterschied_jetzt")
  end
  local woher = table.concat(Woher(s, diff), "\n")
  local k = {
    { titel = titelGold, wert = (n > 0 and GB.Geld(ende)) or "-", klein = (n > 0 and TF("k_gold_klein", GB.Kurz(anfang))) or "",
      tipp = T("k_gold_tipp") },
    { titel = T("k_unterschied"), wert = (diff and Vorzeichen(diff)) or "-", klein = kleinDiff, farbe = farbe, tipp = woher },
    { titel = T("k_verkauft"), wert = GB.Geld(s.ah_verkauf), klein = TF("k_erloes_klein", s.verkaeufe_ah), symbol = "aktion_verkaufen",
      tipp = TF("k_erloes_tipp", GB.Geld(s.haendler_verkauf)) },
    { titel = T("k_gekauft"), wert = GB.Geld(s.ah_kauf + s.haendler_kauf), klein = TF("k_gekauft_klein", s.kaeufe), symbol = "aktion_kaufen",
      tipp = TF("k_gekauft_tipp", GB.Geld(s.ah_kauf), GB.Geld(s.haendler_kauf)) },
    { titel = T("k_gebuehr"), wert = GB.Geld(s.gebuehr), klein = TF("k_gebuehr_klein_tag", s.abgelaufen),
      tipp = TF("k_gebuehr_tipp", GB.Geld(s.gebuehr), GB.Geld(s.gebuehr_zurueck), s.abgelaufen, s.abgebrochen) },
  }
  return k, woher
end

local function ZeichneTagTabellen(r, s, a)
  local verkauft, gekauft = {}, {}
  local stueck, haendler = 0, 0
  -- mit dem Tagesabschluss des Pakets: Zweck je gekauftem Item (Versorgung oder anderes) im Tooltip
  local zweck = {}
  for _, x in ipairs(Liste(a and a.ki)) do
    if type(x) == "table" and tonumber(x.id) then
      zweck[tonumber(x.id)] = x.z
    end
  end
  local function KaufTipp(x)
    local z = ItemTipp(x)
    if zweck[tonumber(x.item)] == "v" then
      table.insert(z, 1, T("zweck_v"))
    elseif zweck[tonumber(x.item)] == "a" then
      table.insert(z, 1, T("zweck_a"))
    end
    return z
  end
  for _, x in ipairs(s.items) do
    if x.verkauft_ah > 0 or x.erloes_ah > 0 then
      stueck = stueck + x.verkauft_ah
      table.insert(verkauft, { zellen = { { item = x.item }, x.verkauft_ah, x.erloes_ah }, tipp = ItemTipp(x), wert = x.erloes_ah, item = x.item })
    end
    haendler = haendler + x.erloes_haendler
    if x.gekauft_ah > 0 or x.einkauf_ah > 0 then
      table.insert(gekauft, { zellen = { { item = x.item }, T("wo_ah"), x.gekauft_ah, x.einkauf_ah }, tipp = KaufTipp(x), wert = x.einkauf_ah, item = x.item })
    end
    if x.gekauft_haendler > 0 or x.einkauf_haendler > 0 then
      table.insert(gekauft, { zellen = { { item = x.item }, T("wo_haendler"), x.gekauft_haendler, x.einkauf_haendler }, tipp = KaufTipp(x),
                              wert = x.einkauf_haendler, item = x.item })
    end
  end
  local function NachWert(a, b)
    if a.wert ~= b.wert then
      return a.wert > b.wert
    end
    return a.item < b.item
  end
  table.sort(verkauft, NachWert)
  table.sort(gekauft, NachWert)
  local fuss = ""
  if haendler > 0 then
    fuss = TF("verkauft_fuss", GB.Kurz(haendler))
  end
  GB.FuelleKarte(r.verkauftKarte, { verweis = "", tipp = TF("verkauft_tipp", s.verkaeufe_ah, stueck, GB.Geld(s.provision), GB.Geld(s.ah_verkauf)) })
  local alle = GB.FuelleTabelle(r.verkauftKarte.tabelle, verkauft, { zeilen = r.verkauftKarte.zeilen, leer = T("verkauft_leer"), fuss = fuss })
  local verweis = ""
  local k = a and type(a.k) == "table" and a.k
  if k then
    verweis = TF("gekauft_zweck", GB.Kurz(N(type(k.v) == "table" and k.v.k)), GB.Kurz(N(type(k.a) == "table" and k.a.k)))
  end
  GB.FuelleKarte(r.gekauftKarte, { verweis = verweis })
  if not GB.FuelleTabelle(r.gekauftKarte.tabelle, gekauft, { zeilen = r.gekauftKarte.zeilen, leer = T("gekauft_leer") }) then
    alle = false
  end
  return alle
end

-- Der Tagesabschluss des Pakets fuer diesen Tag (tagesabschluss: nur heute und gestern), sonst nil.
local function PaketTag(zurueck)
  local d = date("%Y-%m-%d", Tagesbeginn(zurueck, 12))
  for _, a in ipairs(Liste(GB.Daten("tagesabschluss"))) do
    if type(a) == "table" and a.d == d then
      return a
    end
  end
  return nil
end

-- Die weiteren Bloecke der Seite: Einkaufszettel, Runden, Empfehlungen, Verbraucht, Nachrechnung.
local function ZeichneMehr(m, a)
  local alle = true
  local zeilen = {}
  for _, x in ipairs(Liste(a.ze)) do
    if type(x) == "table" and tonumber(x.id) then
      local bis = false
      if x.g ~= nil then
        bis = GB.GeldGenau(N(x.g))                                     -- Preisgrenze: genau
      end
      table.insert(zeilen, { zellen = { { item = tonumber(x.id) }, (x.r and tostring(x.r)) or false, Zahl0(x.m), bis, Zahl0(x.gk) } })
    end
  end
  GB.FuelleKarte(m.zettelKarte, { verweis = "", tipp = T("abschluss_tipp") })
  if not GB.FuelleTabelle(m.zettelKarte.tabelle, zeilen, { zeilen = m.zettelKarte.zeilen, leer = T("zettel_leer") }) then
    alle = false
  end
  zeilen = {}
  for _, x in ipairs(Liste(a.ru)) do
    if type(x) == "table" then
      local name = tostring(x.a or "")
      name = string.upper(string.sub(name, 1, 1)) .. string.sub(name, 2)
      local je = GB.Farbig(GB.GRAU, T("zu_kurz"))
      if x.h ~= nil then
        je = N(x.h)
      end
      table.insert(zeilen, { zellen = { name, Zahl0(x.n), GB.Dauer(N(x.s)), Zahl0(x.m), Zahl0(x.w), je },
                             tipp = { name, T("sp_beute_tipp") .. ": " .. GB.Geld(N(x.w)) } })
    end
  end
  GB.FuelleKarte(m.rundenKarte, { verweis = "" })
  GB.FuelleTabelle(m.rundenKarte.tabelle, zeilen, { zeilen = m.rundenKarte.zeilen, leer = T("runden_leer") })
  zeilen = {}
  local summe = 0
  local em = type(a.em) == "table" and a.em or {}
  for _, k in ipairs(EMPF) do
    local n = N(em[k])
    if n > 0 then
      summe = summe + n
      table.insert(zeilen, { zellen = { T("em_" .. k), n }, n = n, k = k })
    end
  end
  table.sort(zeilen, function(p, q)
    if p.n ~= q.n then
      return p.n > q.n
    end
    return p.k < q.k
  end)
  local fuss = ""
  if summe > 0 then
    fuss = TF("empf_fuss", summe)
  end
  GB.FuelleKarte(m.empfKarte, { verweis = "" })
  GB.FuelleTabelle(m.empfKarte.tabelle, zeilen, { zeilen = m.empfKarte.zeilen, leer = T("empf_leer"), fuss = fuss })
  zeilen = {}
  for _, x in ipairs(Liste(a.vb)) do
    if type(x) == "table" and tonumber(x.id) then
      table.insert(zeilen, { zellen = { { item = tonumber(x.id) }, Zahl0(x.n) } })
    end
  end
  GB.FuelleKarte(m.verbrauchtKarte, { verweis = "", tipp = T("verbraucht_tipp") })
  if not GB.FuelleTabelle(m.verbrauchtKarte.tabelle, zeilen, { zeilen = m.verbrauchtKarte.zeilen, leer = T("verbraucht_leer") }) then
    alle = false
  end
  zeilen = {}
  for _, x in ipairs(Liste(a.un)) do
    if type(x) == "table" and tonumber(x.id) then
      local bis = false
      if x.kg ~= nil then
        bis = GB.GeldGenau(N(x.kg))
      end
      table.insert(zeilen, { zellen = { { item = tonumber(x.id) }, Zahl0(x.m), bis, Zahl0(x.ei), Zahl0(x.er) } })
    end
  end
  GB.FuelleKarte(m.nachKarte, { verweis = "", tipp = T("nach_tipp") })
  if not GB.FuelleTabelle(m.nachKarte.tabelle, zeilen, { zeilen = m.nachKarte.zeilen, leer = T("nach_leer") }) then
    alle = false
  end
  m:Show()
  return alle
end

local function ZeichneGoldTag(r, gold, woher, heute)
  local zeilen = {}
  for _, g in ipairs(gold) do
    local tipp = { g.char }
    if g.ohneAnfang then
      table.insert(tipp, T("gold_erster"))
    end
    table.insert(zeilen, { zellen = { g.char, g.anfang, g.ende, Vorzeichen(g.diff) }, tipp = tipp })
  end
  local t = r.goldKarte.tabelle
  if t.kopf and t.kopf[3] then
    if heute then
      t.kopf[3]:SetText(T("sp_jetzt_kopf"))
    else
      t.kopf[3]:SetText(T("sp_abend"))
    end
  end
  GB.FuelleKarte(r.goldKarte, { verweis = "", tipp = woher })
  GB.FuelleTabelle(t, zeilen, { zeilen = r.goldKarte.zeilen, leer = T("gold_tag_leer") })
end

local function ZeichneTage(r, stand, tage, spanne)
  local k = r.tageKarte
  local zeilen = {}
  for zurueck = 0, spanne - 1 do
    local x = tage[date("%Y-%m-%d", Tagesbeginn(zurueck, 12))]
    local name = TagName(zurueck)
    local zelle = name
    if zurueck == zustand.tag then
      zelle = { text = name, farbe = GB.GOLD }
    end
    local z = { zellen = { zelle }, zurueck = zurueck, tipp = { name } }
    if x then
      z.zellen = { zelle, Zahl0(x.verkaeufe), Zahl0(x.ein), Zahl0(x.aus), Vorzeichen(x.ein - x.aus) }
      table.insert(z.tipp, TF("je_tag_zeile", GB.Geld(x.ein), GB.Geld(x.aus), Vorzeichen(x.ein - x.aus)))
    end
    table.insert(z.tipp, T("je_tag_tipp"))
    table.insert(zeilen, z)
  end
  if zustand.tagFolgen then
    zustand.seite.tage = math.floor(zustand.tag / math.max(1, k.zeilen)) + 1
    zustand.tagFolgen = false
  end
  GB.FuelleKarte(k, { verweis = "", tipp = Hinweise(stand, T("tag_tipp")) })
  GB.FuelleTabelle(k.tabelle, zeilen, { zeilen = k.zeilen, seite = zustand.seite.tage })
end

local function ZeichneTagAnsicht(r)
  local stand, tage = Stand()
  local spanne = 1
  if stand.seit then
    spanne = math.floor((Tagesbeginn(0, 12) - stand.seit) / 86400) + 1
  end
  spanne = math.max(KACHELN_TAG, math.min(BLAETTER_HOECHSTENS * TAGE, spanne))
  zustand.tag = math.max(0, math.min(spanne - 1, math.floor(tonumber(zustand.tag) or 0)))
  -- Filter Tag: Vortag, die letzten sieben Tage (heute zuletzt)
  local texte = {}
  for i = 0, KACHELN_TAG - 1 do
    texte["t" .. i] = TagName(i)
  end
  Beschrifte(r.filter, "tag", texte)
  local wahl = "t" .. zustand.tag
  if zustand.tag >= KACHELN_TAG then
    wahl = nil
  end
  GB.FuelleFilterLeiste(r.filter, { tag = wahl })
  r.filter:Show()
  r.kopf:SetText(TagKopf(zustand.tag))
  -- Tagesabschluss des Pakets (heute und gestern): Umschalter rechts in der Kopfzeile; aeltere Tage wie bisher
  local a = nil
  if stand.seit then
    a = PaketTag(zustand.tag)
  end
  local mehr = false
  if a then
    local breite = GB.FuelleFilterLeiste(r.teil, { teil = zustand.teil })
    r.teil:ClearAllPoints()
    r.teil:SetPoint("TOPLEFT", r, "TOPLEFT", r.breite - breite, r.kopfY)
    r.teil:Show()
    r.kopfHalter:SetWidth(r.breite - breite - ABSTAND)
    mehr = zustand.teil == "mehr"
  else
    r.teil:Hide()
    r.kopfHalter:SetWidth(r.breite)
  end
  if not mehr then
    r.mehr:Hide()
  end
  if not stand.seit then
    GB.FuelleKachelReihe(r.kacheln, {}, { breite = r.breite })
    GB.FuelleKarte(r.verkauftKarte, { verweis = "", tipp = T("leer_hinweis") })
    GB.FuelleTabelle(r.verkauftKarte.tabelle, {}, { zeilen = r.verkauftKarte.zeilen, leer = T("leer") .. " " .. T("leer_hinweis") })
    GB.FuelleKarte(r.gekauftKarte, nil)
    GB.FuelleKarte(r.goldKarte, nil)
    GB.FuelleKarte(r.tageKarte, nil)
    return true
  end
  local heute = zustand.tag == 0
  local von, bis = Tagesbeginn(zustand.tag), Tagesbeginn(zustand.tag - 1)
  local live = nil
  if heute then
    live = Live()
  end
  local s = Summe(stand, von, bis, live)
  local gold = GoldJe(stand, von, bis, live)
  local kacheln, woher = TagKacheln(s, gold, heute)
  if a and type(a.gb) == "table" and N(a.gb.k) > 0 then
    kacheln[5].tipp = kacheln[5].tipp .. "\n" .. TF("k_gebuehr_verloren", GB.Geld(N(a.gb.k)))
  end
  GB.FuelleKachelReihe(r.kacheln, kacheln, { breite = r.breite })
  if mehr then
    GB.FuelleKarte(r.verkauftKarte, nil)
    GB.FuelleKarte(r.gekauftKarte, nil)
    GB.FuelleKarte(r.goldKarte, nil)
    GB.FuelleKarte(r.tageKarte, nil)
    return ZeichneMehr(r.mehr, a)
  end
  local alle = ZeichneTagTabellen(r, s, a)
  ZeichneGoldTag(r, gold, woher, heute)
  ZeichneTage(r, stand, tage, spanne)
  return alle
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Zeitstrahl
-- ---------------------------------------------------------------------------

-- Zahl aus kopf.tage (-1 = kein Wert) -> Kupfer oder nil.
local function ZsZahl(x)
  x = tonumber(x)
  if x == nil or x < 0 then
    return nil
  end
  return x
end

-- "2026-12-03" -> Mittag dieses Tages (Ortszeit; Sommerzeit verschiebt nichts) oder nil.
local function ZsMittag(iso)
  local j, m, d = string.match(tostring(iso or ""), "^(%d%d%d%d)%-(%d%d)%-(%d%d)$")
  if not j then
    return nil
  end
  return time({ year = tonumber(j), month = tonumber(m), day = tonumber(d), hour = 12, min = 0, sec = 0 })
end

-- Gold je Tag eines Charakters aus dem Export (",0,3,1": ganzes Gold, leer = kein Stand) -> { Kupfer oder false }.
local function ZsReihe(s)
  local aus = {}
  if type(s) ~= "string" then
    return aus
  end
  local i = 0
  for teil in string.gmatch(s .. ",", "([^,]*),") do
    i = i + 1
    local w = tonumber(teil)
    if w then
      aus[i] = w * 10000
    else
      aus[i] = false
    end
  end
  return aus
end

-- Die Daten der letzten n Tage: { n, zeit = {Mittag}, iso = {}, summe = {}, lager = {} (vs/vl, dann kopf.tage), chars = { { name, werte } },
-- gruppen = { { e = Gruppe des Exports, j = Tag } }, alle = Zahl der Marken (alle Arten), mab = erster Tag mit allen Marken (nur wenn
-- der Export aeltere weglassen musste) }; nil ohne Abschnitt zeitstrahl (altes Programm).
local function ZsDaten(n)
  local zs = GB.Daten("zeitstrahl")
  if type(zs) ~= "table" then
    return nil
  end
  local gesamt = math.floor(tonumber(zs.n) or 0)
  local ab = ZsMittag(zs.ab)
  if gesamt < 1 or not ab then
    return nil
  end
  n = math.max(1, math.min(tonumber(n) or gesamt, gesamt))
  local vorn = gesamt - n
  local d = { n = n, zeit = {}, iso = {}, summe = {}, lager = {}, chars = {}, gruppen = {}, alle = 0 }
  local platz = {}
  for j = 1, n do
    local t = ab + (vorn + j - 1) * ZS.TAG
    d.zeit[j] = t
    d.iso[j] = date("%Y-%m-%d", t)
    platz[d.iso[j]] = j
    d.summe[j], d.lager[j] = false, false
  end
  -- Summe und Lagerwert der Tage vor dem Kopf (ganzes Gold), dann der Kopf der Uebersicht (dieselben Tage, nicht doppelt im Export)
  local vs, vl = ZsReihe(zs.vs), ZsReihe(zs.vl)
  for i = 1, math.max(#vs, #vl) do
    local j = i - vorn
    if j >= 1 and j <= n then
      d.summe[j] = vs[i] or false
      d.lager[j] = vl[i] or false
    end
  end
  local kopf = GB.Daten("kopf")
  local kt = type(kopf) == "table" and type(kopf.tage) == "table" and kopf.tage or nil
  if kt and tonumber(kt.von) then
    local g = type(kt.g) == "table" and kt.g or {}
    local l = type(kt.l) == "table" and kt.l or {}
    for i = 1, math.max(#g, #l) do
      local j = platz[date("%Y-%m-%d", tonumber(kt.von) + (i - 1) * ZS.TAG + ZS.TAG / 2)]
      if j then
        d.summe[j] = ZsZahl(g[i]) or false
        d.lager[j] = ZsZahl(l[i]) or false
      end
    end
  end
  local namen = type(zs.c) == "table" and zs.c or {}
  local gold = type(zs.g) == "table" and zs.g or {}
  for i = 1, math.min(#namen, ZS.CHARAKTERE) do
    local alle = ZsReihe(gold[i])
    local werte = {}
    for j = 1, n do
      werte[j] = alle[vorn + j] or false
    end
    d.chars[i] = { name = tostring(namen[i]), werte = werte }
  end
  for _, e in ipairs(type(zs.m) == "table" and zs.m or {}) do
    if type(e) == "table" then
      local j = math.floor(tonumber(e.d) or 0) - vorn
      if j >= 1 and j <= n then
        table.insert(d.gruppen, { e = e, j = j })
        d.alle = d.alle + math.max(1, math.floor(tonumber(e.n) or 1))
      end
    end
  end
  if n == gesamt and tonumber(zs.alle) then
    d.alle = math.max(d.alle, math.floor(tonumber(zs.alle)))        -- ganzer Zeitraum: auch die Marken, die der Export weglassen musste
  end
  local mab = tonumber(zs.mab)
  if mab and mab - vorn > 1 then
    d.mab = math.min(n, math.floor(mab - vorn))
  end
  return d
end

local function ZsN(e)
  return math.max(1, math.floor(tonumber(e.n) or 1))
end

-- Was gezeigt wird, gebuendelt wie die Seite (zeitstrahl.je_tag) nach dem Filter der Arten: bis 30 Tage je Tag und Art eine Marke,
-- mehr als BUENDEL_MAX Arten an einem Tag werden eine gemischte; bei mehr Tagen wird jeder Tag mit mehr als einem Ereignis eine.
-- Gibt { { j, teile = { Gruppen des Exports }, n, gemischt } } und die Zahl der gezeigten Ereignisse je Tag zurueck.
local function ZsBuendel(d)
  local je = {}
  for _, x in ipairs(d.gruppen) do
    local a = tostring(x.e.a or "")
    if zustand.zsArten[a] ~= false then                                   -- unbekannte Arten (und "mix" aus Fassung 1) bleiben
      je[x.j] = je[x.j] or {}
      table.insert(je[x.j], x.e)
    end
  end
  local aus, zahl = {}, {}
  for j = 1, d.n do
    local gs = je[j]
    if gs then
      local summe = 0
      for _, e in ipairs(gs) do
        summe = summe + ZsN(e)
      end
      zahl[j] = summe
      local zusammen = (d.n > ZS.BUENDEL_LANG and summe > 1) or (d.n <= ZS.BUENDEL_LANG and #gs > ZS.BUENDEL_MAX)
      if zusammen and #gs > 1 then
        table.insert(aus, { j = j, teile = gs, n = summe, gemischt = true })
      else
        for _, e in ipairs(gs) do
          table.insert(aus, { j = j, teile = { e }, n = ZsN(e), gemischt = (e.a == "mix") })
        end
      end
    end
  end
  return aus, zahl
end

-- Dieselbe Hoehe wie GB.ZeichneLinienGraph (kleinster und groesster Wert der gezeigten Reihen, 10 % Luft, ab 0 nicht unter 0), damit
-- die Marken genau auf ihrer Linie sitzen: function(Kupfer) -> y ueber der Unterkante, oder nil ohne Wert.
local function ZsSkala(reihen, n, hoehe)
  local lo, hi = nil, nil
  for _, def in ipairs(reihen) do
    if type(def) == "table" then
      for i = 1, n do
        local w = def.werte[i]
        if type(w) == "number" then
          lo = (lo and math.min(lo, w)) or w
          hi = (hi and math.max(hi, w)) or w
        end
      end
    end
  end
  if not lo then
    return nil
  end
  if hi == lo then
    lo, hi = lo * 0.9, hi * 1.1 + 10000
  end
  local pad = (hi - lo) * 0.10
  if lo >= 0 then
    lo = math.max(0, lo - pad)
  else
    lo = lo - pad
  end
  hi = hi + pad
  local innen = hoehe - 2 * ZS.RAND
  return function(w)
    return math.floor(ZS.RAND + innen * (w - lo) / (hi - lo) + 0.5)
  end
end

local function ZsLetzt(werte, n)
  for j = n, 1, -1 do
    if type(werte[j]) == "number" then
      return werte[j]
    end
  end
  return nil
end

local function ZsKacheln(d, verm)
  local function Unter(werte)
    local a, z = nil, ZsLetzt(werte, d.n)
    for j = 1, d.n do
      if type(werte[j]) == "number" then
        a = werte[j]
        break
      end
    end
    if not a or not z then
      return T("zs_keine_werte")
    end
    return TF("zs_im_zeitraum", KurzVorzeichen(z - a))
  end
  local function Geld(x)
    if x then
      return GB.Geld(x)
    end
    return "–"
  end
  local klein = T("zs_k_ereignisse_klein")
  if d.mab then
    klein = TF("zs_k_ab", Datum(d.zeit[d.mab]))                       -- der Export musste aeltere Marken weglassen
  end
  return { { titel = T("zs_k_gold"), wert = Geld(ZsLetzt(d.summe, d.n)), klein = Unter(d.summe), tipp = T("zs_k_tipp") },
           { titel = T("zs_k_lager"), wert = Geld(ZsLetzt(d.lager, d.n)), klein = Unter(d.lager), tipp = T("zs_k_tipp") },
           { titel = T("zs_k_verm"), wert = Geld(ZsLetzt(verm, d.n)), klein = T("zs_k_verm_klein") },
           { titel = T("zs_k_ereignisse"), wert = tostring(d.alle), klein = klein } }
end

-- Legende: eintraege = { { farbe = {r, g, b, a}, name, wert, char = true } }. Passt die Zeile nicht in die Breite, fallen zuerst die
-- Werte der Charaktere weg, dann die hinteren Eintraege.
local function ZeichneZsLegende(r, eintraege)
  local function Setze(mitWert)
    local x = 0
    for i, l in ipairs(r.legende) do
      local le = eintraege[i]
      if le then
        local text = le.name
        if le.wert and (mitWert or not le.char) then
          text = text .. " " .. GB.Farbig(GB.WEISS, le.wert)
        end
        l.text:SetText(text)
        x = x + 18 + math.floor(GB.TextBreite(l.text)) + 12
        l.x = x
      end
    end
    return x
  end
  if Setze(true) > r.breite then
    Setze(false)
  end
  local x = 0
  for i, l in ipairs(r.legende) do
    local le = eintraege[i]
    if le and l.x <= r.breite then
      l.strich:ClearAllPoints()
      l.strich:SetPoint("LEFT", r, "TOPLEFT", x, r.legendeY)
      GB.Faerbe(l.strich, le.farbe[1], le.farbe[2], le.farbe[3], le.farbe[4] or 1)
      l.text:ClearAllPoints()
      l.text:SetPoint("LEFT", l.strich, "RIGHT", 4, 0)
      l.strich:Show()
      l.text:Show()
      x = l.x
    else
      l.strich:Hide()
      l.text:Hide()
    end
  end
end

-- Bild einer Marke: Item-Bild, sonst das Symbol (Begriff der Marke oder der Art), sonst ein Punkt; gemischt zeigt die Zahl.
local function ZeichneZsBild(m, x)
  local e = x.teile[1]
  local a = tostring(e.a or "")
  local n = x.n
  local bild, zeichen = nil, nil
  local l, rr, o, u = 0.08, 0.92, 0.08, 0.92               -- Item-Icons ohne ihren Rand
  if x.gemischt then
    zeichen = GB.Farbig(GB.WEISS, tostring(n))
  elseif tonumber(e.b) then
    bild = tonumber(e.b)
  else
    local s = e.s or ZS.ART_SYMBOL[a]
    if s and type(GB.SymPfad) == "function" then
      bild = GB.SymPfad(s)
      if bild and type(GB.SymKoord) == "function" then
        l, rr, o, u = GB.SymKoord(s)
      end
      if not bild and type(GB.Sym) == "function" and GB.Sym(s, 0) ~= "" then
        zeichen = GB.Sym(s, 0)
      end
    end
    if not bild and not zeichen then
      zeichen = GB.Farbig(GB.GOLD, "•")
    end
  end
  if x.gemischt then
    GB.Faerbe(m.rand, GB.RGBA(GB.GOLD, 1))
  else
    GB.Faerbe(m.rand, GB.RGBA(GB.RAND, 1))
  end
  if bild then
    m.bild:SetTexture(bild)
    m.bild:SetTexCoord(l or 0, rr or 1, o or 0, u or 1)
    m.bild:Show()
  else
    m.bild:Hide()
  end
  if zeichen then
    m.zeichen:SetText(zeichen)
    m.zeichen:Show()
  else
    m.zeichen:Hide()
  end
  if n > 1 and not x.gemischt then
    m.zahl:SetText(tostring(n))
    m.zahl:Show()
    m.zahlGrund:Show()
  else
    m.zahl:Hide()
    m.zahlGrund:Hide()
  end
end

-- Wer: der Name des Charakters einer Gruppe (Platz in c oder cn), sonst nil.
local function ZsWer(e, d)
  local ci = tonumber(e.k)
  if ci and d.chars[ci] then
    return d.chars[ci].name
  elseif e.cn then
    return tostring(e.cn)
  end
  return nil
end

-- Was war: Kopfzeile (Art, Zahl, Tag) und Zeilen { Text, Farbe } fuer ZeichneZsTipp. Ein gemischtes Buendel listet wie die Seite
-- "• Art: Text (Charakter)", hoechstens TIPP_ZEILEN, dann "… und n weitere".
local function ZsMarkeText(x, d)
  local j = x.j
  local e = x.teile[1]
  local a = tostring(e.a or "")
  local n = x.n
  local kopf = T("za_" .. a)
  if x.gemischt then
    kopf = TF("zs_ereignisse", n)
  elseif n > 1 then
    kopf = TF("zs_gruppe", T("za_" .. a), n)
  end
  local z = { kopf .. " · " .. WochentagKurz(d.zeit[j]) .. " " .. Datum(d.zeit[j]) }
  if x.gemischt and a ~= "mix" then
    local gezeigt = 0
    for _, g in ipairs(x.teile) do
      local art = T("za_" .. tostring(g.a or ""))
      local wer = ZsWer(g, d)
      for i = 1, ZS.TEXTE do
        local t = g.t
        if i > 1 then
          t = g["t" .. i]
        end
        if type(t) == "string" and t ~= "" and gezeigt < ZS.TIPP_ZEILEN then
          local zeile = "• " .. art .. ": " .. t
          if i == 1 and wer then
            zeile = zeile .. " (" .. wer .. ")"
          end
          table.insert(z, { zeile, GB.WEISS })
          gezeigt = gezeigt + 1
        end
      end
    end
    if n > gezeigt then
      table.insert(z, { TF("zs_mehr", n - gezeigt), GB.GRAU })
    end
    return z
  end
  local vorne = ""
  if n > 1 then
    vorne = "• "
  end
  local wer = ZsWer(e, d)
  local erste = vorne .. tostring(e.t or "")
  if wer then
    erste = erste .. " (" .. wer .. ")"
  end
  table.insert(z, { erste, GB.WEISS })
  local w = tonumber(e.w)
  if w and ZS.WERT[a] then
    table.insert(z, { TF(ZS.WERT[a], GB.Geld(w)), GB.GRAU })
  elseif w and a == "herstellen" then
    table.insert(z, { TF("zw_herstellen", w), GB.GRAU })
  end
  for i = 2, ZS.TEXTE do
    local t = e["t" .. i]
    if type(t) == "string" and t ~= "" then
      table.insert(z, { vorne .. t, GB.WEISS })
    end
  end
  if n > ZS.TEXTE then
    table.insert(z, { TF("zs_mehr", n - ZS.TEXTE), GB.GRAU })
  end
  return z
end

-- Marken an der Linie des Charakters (wenn sie gezeigt wird), sonst an der Summe, sonst oben; mehrere an einem Tag uebereinander.
-- Groesse wie die Seite: Tagesbreite - 3, zwischen 9 und 16 px. Darunter je Tag die Ereignislinie bis zur untersten Marke.
local function ZeichneZsMarken(r, d, liste, anker, Y)
  local sp = r.graph.breite / d.n
  local gr = math.max(9, math.min(ZS.SYMBOL, math.floor(sp - 3)))
  local stufe, unterste = {}, {}
  local k = 0
  if Y then
    for _, x in ipairs(liste) do
      if k >= #r.marken then
        break
      end
      k = k + 1
      local m, j = r.marken[k], x.j
      local a = nil                                      -- die hoechste Linie unter den Charakteren des Buendels
      for _, e in ipairs(x.teile) do
        local reihe = anker["c" .. tostring(tonumber(e.k) or 0)]
        local y = r.graph.hoehe
        if reihe and type(reihe[j]) == "number" then
          y = Y(reihe[j])
        elseif anker.summe and type(anker.summe[j]) == "number" then
          y = Y(anker.summe[j])
        end
        a = (a and math.max(a, y)) or y
      end
      local s = stufe[j] or 0
      stufe[j] = s + 1
      local cy = math.min(r.graph.hoehe + ZS.STREIFEN - gr / 2 - 1, a + gr / 2 + 5 + s * (gr + 4))
      unterste[j] = math.min(unterste[j] or cy, cy)
      m:SetSize(gr + 2, gr + 2)
      m:ClearAllPoints()
      m:SetPoint("CENTER", r.graph, "BOTTOMLEFT", math.floor(sp * (j - 0.5) + 0.5), cy)
      ZeichneZsBild(m, x)
      m.tipp = ZsMarkeText(x, d)
      m:Show()
    end
  end
  for i = k + 1, #r.marken do
    r.marken[i]:Hide()
  end
  for j, st in ipairs(r.stiele) do
    local u = unterste[j]
    local hoch = (u and math.floor(u - gr / 2 - 2)) or 0
    if hoch > 1 then
      st:ClearAllPoints()
      st:SetPoint("BOTTOM", r.graph, "BOTTOMLEFT", math.floor(sp * (j - 0.5) + 0.5), 0)
      st:SetSize(1, hoch)
      GB.Faerbe(st, ZS.STIEL[1], ZS.STIEL[2], ZS.STIEL[3], ZS.STIEL[4])
      st:Show()
    else
      st:Hide()
    end
  end
end

-- Leise Wort "Ereignisse" und der Knopf der Aufklappliste rechts neben dem Filter (x = belegte Breite des Filters).
local function ZeichneZsArten(r, x)
  local an = 0
  for _, a in ipairs(ZS.ARTEN) do
    if zustand.zsArten[a] then
      an = an + 1
    end
  end
  local text = TF("zs_arten_teil", an, #ZS.ARTEN)
  if an == #ZS.ARTEN then
    text = T("zs_arten_alle")
  elseif an == 0 then
    text = T("zs_arten_keine")
  end
  r.artTitel:SetText(T("zs_arten"))
  r.artTitel:ClearAllPoints()
  r.artTitel:SetPoint("LEFT", r.filter, "LEFT", x + 12, 0)
  r.artTitel:Show()
  local k = r.artKnopf
  k.text:SetText(text)
  local kx = x + 12 + math.floor(GB.TextBreite(r.artTitel) + 4)
  k:SetWidth(math.max(24, math.floor(GB.TextBreite(k.text) + 12)))
  k:ClearAllPoints()
  k:SetPoint("LEFT", r.filter, "LEFT", kx, 0)
  k.lx = kx
  GB.WaehleKnopf(k, an < #ZS.ARTEN)                        -- gefiltert: golden wie ein gewaehlter Filterknopf
  k:Show()
end

local function ZeichneZeitstrahl(r)
  ZS.Farben()
  r:Show()
  local d = ZsDaten(zustand.zsTage)
  if not d then
    -- altes Programm ohne Abschnitt zeitstrahl: ein ruhiger Satz statt eines Fehlers
    GB.FuelleKachelReihe(r.kacheln, {}, { breite = r.breite })
    GB.SchliesseAuswahl(r.auswahl)
    r.filter:Hide()
    r.artTitel:Hide()
    r.artKnopf:Hide()
    r.chars:Hide()
    r.graph:Hide()
    r.leer:Hide()
    for _, l in ipairs(r.legende) do
      l.strich:Hide()
      l.text:Hide()
    end
    for _, t in ipairs(r.tage) do
      t:Hide()
    end
    for _, m in ipairs(r.marken) do
      m:Hide()
    end
    r.hinweis:SetText(T("zs_ohne"))
    r.hinweis:Show()
    return true
  end
  r.hinweis:Hide()
  local verm = {}                                          -- Vermoegen: Gold und Lagerwert, nur wenn beides bekannt ist (wie die Seite)
  for j = 1, d.n do
    verm[j] = (type(d.summe[j]) == "number" and type(d.lager[j]) == "number" and d.summe[j] + d.lager[j]) or false
  end
  GB.FuelleKachelReihe(r.kacheln, ZsKacheln(d, verm), { breite = r.breite })
  -- Filter: Zeitraum, Linien und Ereignisse (Aufklappliste), darunter die Charaktere (nur die, die es gibt)
  local linien = zustand.zsLinien
  local gewaehlt = { zsZeit = tostring(d.n) }
  for _, l in ipairs({ "summe", "lager", "verm" }) do
    if linien[l] then
      gewaehlt["zl_" .. l] = l
    end
  end
  local fx = GB.FuelleFilterLeiste(r.filter, gewaehlt)
  r.filter:Show()
  ZeichneZsArten(r, fx)
  local namen, gc = {}, {}
  for i = 1, ZS.CHARAKTERE do
    namen["c" .. i] = (d.chars[i] and d.chars[i].name) or ""
    if d.chars[i] and linien["c" .. i] then
      gc["zl_c" .. i] = "c" .. i
    end
  end
  for i = 1, ZS.CHARAKTERE do
    Beschrifte(r.chars, "zl_c" .. i, namen)
  end
  GB.FuelleFilterLeiste(r.chars, gc)
  for i, g in ipairs(r.chars.gruppen) do
    for _, k in ipairs(g.knoepfe) do
      if d.chars[i] then
        k:Show()
      else
        k:Hide()
      end
    end
  end
  if #d.chars > 0 then
    r.chars:Show()
  else
    r.chars:Hide()
  end
  -- Reihen: Charaktere unten, dann Lagerwert, Vermoegen, die Summe oben (wie die Seite); Legende in der Reihenfolge der Seite
  local reihen, anker, legende = {}, {}, {}
  if linien.summe then
    anker.summe = d.summe
    table.insert(legende, { farbe = ZS.GOLD, name = T("zs_summe"), wert = ZsLetzt(d.summe, d.n) })
  end
  if linien.verm then
    table.insert(legende, { farbe = ZS.VERM, name = T("zs_verm"), wert = ZsLetzt(verm, d.n) })
  end
  if linien.lager then
    table.insert(legende, { farbe = ZS.LAGER, name = T("zs_lager"), wert = ZsLetzt(d.lager, d.n) })
  end
  for i = 1, ZS.CHARAKTERE do
    local c = d.chars[i]
    if c and linien["c" .. i] then
      local st = ZS.STIL[i]
      local farbe = { st.farbe[1], st.farbe[2], st.farbe[3], st.a }
      reihen[i] = { werte = c.werte, farbe = farbe, dicke = st.dicke, punkte = st.punkte }
      anker["c" .. i] = c.werte
      table.insert(legende, { farbe = farbe, name = c.name, wert = ZsLetzt(c.werte, d.n), char = true })
    else
      reihen[i] = false
    end
  end
  local punkte = d.n <= ZS.BUENDEL_LANG                    -- bei 90 Tagen nur Linien (die Punkte waeren dichter als die Tage)
  reihen[ZS.CHARAKTERE + 1] = (linien.lager and { werte = d.lager, farbe = ZS.LAGER, dicke = 1.5, punkte = punkte }) or false
  reihen[ZS.CHARAKTERE + 2] = (linien.verm and { werte = verm, farbe = ZS.VERM, dicke = 1.5, punkte = punkte }) or false
  reihen[ZS.CHARAKTERE + 3] = (linien.summe and { werte = d.summe, farbe = ZS.GOLD, dicke = 2, punkte = punkte }) or false
  for _, l in ipairs(legende) do
    if l.wert then
      l.wert = GB.Kurz(l.wert)
    end
  end
  ZeichneZsLegende(r, legende)
  local liste, zahl = ZsBuendel(d)
  -- Tagesstreifen (heute gold, Wochenende etwas heller) und je Tag der Tooltip mit allen gezeigten Linien und der Zahl der Ereignisse
  local heute = date("%Y-%m-%d")
  local hell = ZS.STIL[1].farbe
  local streifen, tipps = {}, {}
  for j = 1, d.n do
    local t = d.zeit[j]
    local wt = date("*t", t).wday
    if d.iso[j] == heute then
      streifen[j] = { ZS.GOLD[1], ZS.GOLD[2], ZS.GOLD[3], 0.10 }
    elseif wt == 1 or wt == 7 then
      streifen[j] = { hell[1], hell[2], hell[3], 0.06 }
    elseif j % 2 == 1 then
      streifen[j] = { hell[1], hell[2], hell[3], 0.03 }
    else
      streifen[j] = false
    end
    local kopf = WochentagKurz(t) .. " " .. Datum(t)
    if d.iso[j] == heute then
      kopf = kopf .. " (" .. T("zs_heute") .. ")"
    end
    local z = { kopf }
    local werte = {}
    if linien.summe then
      table.insert(werte, { T("zs_summe"), d.summe[j] })
    end
    if linien.verm then
      table.insert(werte, { T("zs_verm"), verm[j] })
    end
    if linien.lager then
      table.insert(werte, { T("zs_lager"), d.lager[j] })
    end
    for i = 1, ZS.CHARAKTERE do
      if reihen[i] then
        table.insert(werte, { d.chars[i].name, d.chars[i].werte[j] })
      end
    end
    for _, x in ipairs(werte) do
      if type(x[2]) == "number" then
        table.insert(z, TF("zs_wert", x[1], GB.Geld(x[2])))
      else
        table.insert(z, TF("zs_wert", x[1], T("zs_unbekannt")))
      end
    end
    if zahl[j] == 1 then
      table.insert(z, TF("zs_ereignis", 1))
    elseif zahl[j] then
      table.insert(z, TF("zs_ereignisse", zahl[j]))
    end
    tipps[j] = table.concat(z, "\n")
  end
  local Y = ZsSkala(reihen, d.n, r.graph.hoehe)
  r.graph:Show()
  GB.ZeichneLinienGraph(r.graph, { n = d.n, reihen = reihen, streifen = streifen, hilfslinien = true, einheit = 10000, tipps = tipps })
  if Y then
    r.leer:Hide()
  else
    r.leer:SetText(T("zs_leer"))
    r.leer:Show()
  end
  ZeichneZsMarken(r, d, liste, anker, Y)
  -- Tage darunter wie die Seite: bei 7 jeder mit Wochentag, bei 30 jeder fuenfte, bei 90 jeder vierzehnte, von heute rueckwaerts
  local schritt = 14
  if d.n <= 7 then
    schritt = 1
  elseif d.n <= 14 then
    schritt = 2
  elseif d.n <= 31 then
    schritt = 5
  elseif d.n <= 62 then
    schritt = 7
  end
  local sp = r.graph.breite / d.n
  for i, fs in ipairs(r.tage) do
    if i <= d.n and (d.n - i) % schritt == 0 then
      local text = Datum(d.zeit[i])
      if d.n <= 14 then
        text = WochentagKurz(d.zeit[i]) .. "\n" .. text
      end
      if d.iso[i] == heute then
        text = GB.Farbig(GB.WEISS, text)
      end
      fs:ClearAllPoints()
      fs:SetPoint("TOP", r.graph, "BOTTOMLEFT", math.floor(sp * (i - 0.5) + 0.5), -2)
      fs:SetText(text)
      fs:Show()
    else
      fs:Hide()
    end
  end
  return true
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Erfolgsquote (Abschnitt "erfolg"; Felder im Kopf von handel\grobexport\erfolgsquote.py)
-- ---------------------------------------------------------------------------

-- Quote in ganzen Prozent (wie die Seite gerundet, aus dem Paket) oder leise "zu wenig Fälle"; ohne Messweg (nil) "-".
function ER.Quote(q, mitMessweg)
  if not mitMessweg then
    return false
  end
  if type(q) == "number" then
    return TF("er_prozent", q)
  end
  return GB.Farbig(GB.GRAU, T("er_zu_wenig"))
end

function ER.Art(x)
  local wort = tostring(x.n or x.k or "")
  return { wort = wort, symbol = ER.SYMBOL[x.k] }
end

-- Die Kacheln wie _reiter_erfolg der Seite, aus den Zeilen gerechnet (uj, ua, uq rechnet das Programm, weil u gekuerzt sein kann).
function ER.Kacheln(d, arten)
  local mitQuote, abgeschlossen, nm, offen, naechster, eFertig, eNaechster = 0, 0, 0, 0, nil, 0, nil
  for _, a in ipairs(arten) do
    if type(a.q) == "number" or type(a.gq) == "number" then
      mitQuote = mitQuote + 1
    end
    abgeschlossen = abgeschlossen + N(a.f)
    if a.e == nil then
      abgeschlossen = abgeschlossen + N(a.gf)
    end
    nm = nm + N(a.nm)
    offen = offen + N(a.o)
    if N(a.nx) > 0 and (not naechster or N(a.nx) < naechster) then
      naechster = N(a.nx)
    end
    if a.w == "engine" then
      eFertig = eFertig + N(a.f) + N(a.nm)
      if N(a.nx) > 0 and (not eNaechster or N(a.nx) < eNaechster) then
        eNaechster = N(a.nx)
      end
    end
  end
  local mf = N(d.mf)
  local k = {}
  local farbe = nil
  if mitQuote > 0 then
    farbe = "gruen"
  end
  table.insert(k, { titel = T("er_k_arten"), wert = TF("er_von", mitQuote, #arten), klein = TF("er_ab_faellen", mf), farbe = farbe,
                    tipp = TF("er_k_arten_tipp", mf) })
  local klein = T("er_alle_messbar")
  if nm > 0 then
    klein = TF("er_nicht_messbar", GB.Zahl(nm))
  end
  table.insert(k, { titel = T("er_k_ab"), wert = GB.Zahl(abgeschlossen), klein = klein, tipp = TF("er_k_ab_tipp", N(d.t)) })
  klein = T("er_nichts_offen")
  if naechster then
    klein = TF("er_naechster", Datum(naechster))
  end
  table.insert(k, { titel = T("er_k_offen"), wert = GB.Zahl(offen), klein = klein, tipp = T("er_k_offen_tipp") })
  local wert, farbeE = T("er_noch_nichts"), "gelb"
  if eFertig > 0 then
    wert, farbeE = TF("er_fertig", GB.Zahl(eFertig)), nil
  elseif eNaechster then
    wert = TF("er_ab", Datum(eNaechster))
  end
  table.insert(k, { titel = T("er_k_engine"), wert = wert, klein = T("er_nach_tagen"), farbe = farbeE, tipp = TF("er_k_engine_tipp", GB.Zahl(N(d.un))) })
  wert = T("er_zu_wenig")
  if type(d.uq) == "number" then
    wert = TF("er_prozent", d.uq)
  end
  table.insert(k, { titel = T("er_k_um"), wert = wert, klein = TF("er_von", GB.Zahl(N(d.uj)), GB.Zahl(N(d.ua))),
                    tipp = TF("er_k_um_tipp", GB.Zahl(N(d.uj)), GB.Zahl(N(d.ua))) })
  return k
end

-- Tooltip einer Art: Name, Messweg, Zaehler und Nenner, getan, offen, nicht messbar, Mindestzahl (wie das Info-Zeichen der Seite)
function ER.ArtTipp(a, mf)
  local z = { tostring(a.n or a.k or "") }
  if ER.MESSWEG[a.w] then
    table.insert(z, T(ER.MESSWEG[a.w]))
  end
  if a.e ~= nil then
    table.insert(z, TF("er_tipp_richtig", GB.Zahl(N(a.r)), GB.Zahl(N(a.f))))
  end
  if a.gf ~= nil then
    table.insert(z, TF("er_tipp_getan", GB.Zahl(N(a.gf)), GB.Zahl(N(a.gr))))
  else
    table.insert(z, T("er_tipp_ohne_getan"))
  end
  if N(a.o) > 0 and N(a.nx) > 0 then
    table.insert(z, TF("er_tipp_offen", GB.Zahl(N(a.o)), Datum(N(a.nx))))
  elseif N(a.o) > 0 then
    table.insert(z, TF("er_tipp_offen_n", GB.Zahl(N(a.o))))
  end
  if N(a.nm) > 0 then
    table.insert(z, TF("er_tipp_nm", GB.Zahl(N(a.nm))))
  end
  table.insert(z, TF("er_tipp_min", mf))
  return z
end

local function ZeichneErfolg(r)
  r:Show()
  local d = GB.Daten("erfolg")
  local arten = type(d) == "table" and Liste(d.a) or {}
  if #arten == 0 then
    -- altes Programm ohne Abschnitt erfolg: ein ruhiger Satz statt eines Fehlers
    GB.FuelleKachelReihe(r.kacheln, {}, { breite = r.breite })
    GB.FuelleKarte(r.artKarte, nil)
    GB.FuelleKarte(r.umKarte, nil)
    r.hinweis:SetText(T("er_ohne"))
    r.hinweis:Show()
    return true
  end
  r.hinweis:Hide()
  local gueltig = {}
  for _, a in ipairs(arten) do
    if type(a) == "table" then
      table.insert(gueltig, a)
    end
  end
  local mf = N(d.mf)
  GB.FuelleKachelReihe(r.kacheln, ER.Kacheln(d, gueltig), { breite = r.breite })
  local zeilen = {}
  for _, a in ipairs(gueltig) do
    local programm = a.e ~= nil
    local getan = a.gf ~= nil
    local zellen = { ER.Art(a), programm and N(a.e) or false, programm and N(a.f) or false, ER.Quote(a.q, programm),
                     getan and N(a.gf) or false, ER.Quote(a.gq, getan), N(a.o) > 0 and N(a.o) or false }
    table.insert(zeilen, { zellen = zellen, tipp = ER.ArtTipp(a, mf), leise = not (N(a.e) > 0 or N(a.gf) > 0 or N(a.o) > 0) or nil })
  end
  local stand = TF("er_tage", N(d.t))
  local lage = GB.CompanionLage()
  if N(lage.erzeugt) > 0 then
    stand = TF("er_stand", N(d.t), GB.Wann(lage.erzeugt))
  end
  GB.FuelleKarte(r.artKarte, { verweis = "", tipp = T("er_t_arten_tipp") })
  local fertig = GB.FuelleTabelle(r.artKarte.tabelle, zeilen, { zeilen = r.artKarte.zeilen, leer = T("er_leer"), fuss = stand })
  zeilen = {}
  for _, x in ipairs(Liste(d.u)) do
    if type(x) == "table" then
      table.insert(zeilen, { zellen = { ER.Art(x), N(x.e), N(x.j), N(x.tw) > 0 and N(x.tw) or false, N(x.nn), N(x.o) > 0 and N(x.o) or false,
                                        ER.Quote(x.q, true) }, tipp = { tostring(x.n or x.k or ""), T("er_t_um_tipp") } })
    end
  end
  GB.FuelleKarte(r.umKarte, { verweis = "", tipp = T("er_t_um_tipp") })
  GB.FuelleTabelle(r.umKarte.tabelle, zeilen, { zeilen = r.umKarte.zeilen, seite = zustand.seite.erUm or 1, leer = T("er_um_leer") })
  return fertig ~= false
end

-- Gibt false zurueck, wenn noch Itemnamen fehlen (dann zeichnet Grob.lua nach GET_ITEM_INFO_RECEIVED neu).
local function ZeichneAnalysen(p, reiter)
  if GB.Kampf() then
    return true
  end
  if reiter == "erfolg" then
    p.bilanz:Hide()
    p.tag:Hide()
    p.zeitstrahl:Hide()
    return ZeichneErfolg(p.erfolg)
  end
  p.erfolg:Hide()
  if reiter == "zeitstrahl" then
    p.bilanz:Hide()
    p.tag:Hide()
    return ZeichneZeitstrahl(p.zeitstrahl)
  end
  p.zeitstrahl:Hide()
  if reiter == "tag" then
    p.bilanz:Hide()
    p.tag:Show()
    return ZeichneTagAnsicht(p.tag)
  end
  p.tag:Hide()
  p.bilanz:Show()
  return ZeichneBilanz(p.bilanz)
end

-- ===========================================================================
-- Abschnitt System (Bereich "system", Reiter status und datenstand)
-- Grob.lua kennt den Bereich schon (Liste der Bereiche) und zeigt "kommt", solange sich niemand fuer ihn anmeldet. Dieser Abschnitt
-- meldet ihn unten mit RH.GrobBereich an. Er liest nur das Paket (GB.Daten("datenstand"), GB.CompanionLage; dazu datenstandTab,
-- sysStatus und quittung) und nichts aus den Analysen oben. Ohne sysStatus bleibt Status der ruhige Satz "kommt".
-- ===========================================================================

local SPALTEN_DS = {
  { titel = T("ds_sp_bereich"), art = "text" },
  { titel = T("ds_sp_zustand"), art = "zustand", breite = 110 },
  { titel = T("ds_sp_grund"), art = "text", breite = 430 },
}
-- mit Fortschritt (datenstand.bereiche[].f): wie die Seite, Quellen im Tooltip der Zeile
local SPALTEN_DS_F = {
  { titel = T("ds_sp_bereich"), art = "text" },
  { titel = T("ds_sp_zustand"), art = "zustand", breite = 100 },
  { titel = T("ds_sp_grund"), art = "text", breite = 300 },
  { titel = T("ds_sp_fortschritt"), art = "zustand", breite = 140 },
}
local SPALTEN_DS_CHAR = {
  { titel = T("ds_sp_char"), art = "text" },
  { titel = T("ds_sp_login"), art = "zustand", breite = 64 },
  { titel = T("ds_sp_bank"), art = "zustand", breite = 48 },
  { titel = T("ds_sp_post"), art = "zustand", breite = 76 },
  { titel = T("ds_sp_auktion"), art = "zustand", breite = 64 },
  { titel = T("ds_sp_beruf"), art = "zustand", breite = 96 },
  { titel = T("ds_sp_haendler"), art = "zustand", breite = 56 },
}
local SPALTEN_DS_THEMA = {
  { titel = T("ds_sp_thema"), art = "text" },
  { titel = T("ds_sp_gegen"), art = "text", breite = 120 },
  { titel = T("ds_sp_urteil"), art = "zustand", breite = 140 },
  { titel = T("ds_sp_eigen"), art = "zustand", breite = 100 },
}
local SPALTEN_ST_QUELLEN = {
  { titel = T("st_sp_inhalt"), art = "text" },
  { titel = T("st_sp_takt"), art = "text", breite = 70 },
  { titel = T("st_sp_staende"), art = "zahl", breite = 64 },
  { titel = T("st_sp_neu"), art = "text", breite = 100 },
  { titel = T("st_sp_alter"), art = "zustand", breite = 90 },
  { titel = T("st_sp_pruefung"), art = "zustand", breite = 90 },
}
local SPALTEN_ST_SPEICHER = {
  { titel = T("st_sp_was"), art = "text" },
  { titel = T("st_sp_stand"), art = "zustand", breite = 300 },
}
local DS_ZEIGE = { "bereich", "char", "thema" }
local AMPEL = { gruen = "ok", gelb = "alt", rot = "nein", grau = "fehlt" }
local PRUEFUNG = { ok = { "ok", "st_p_ok" }, kein = { "fehlt", "st_p_kein" }, auff = { "nein", "st_p_auff" } }
local URTEIL_FARBE = { gruen = GB.GRUEN, gelb = GB.GELB, rot = GB.ROT, blau = GB.WEISS, grau = GB.GRAU }

-- Text zu einem Schluessel aus dem Paket (Einheit, Quelle, Thema ...); unbekannte Schluessel: nil
local function Wort(vorne, schluessel)
  local k = vorne .. tostring(schluessel or "")
  return TEXTE[k] or DE[k]
end

local function BaueSystem(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  local w, h = Flaeche()
  p.breite, p.hoehe = w, h
  -- Status ohne sysStatus: ruhiger Satz wie der Platzhalter in Grob.lua
  p.kommt = GB.BaueText(p, "GameFontNormal")
  p.kommt:SetPoint("TOPLEFT", p, "TOPLEFT", 4, -40)
  p.kommt:SetWidth(w - 8)
  p.kommtHinweis = GB.BaueLeer(p)
  p.kommtHinweis:SetPoint("TOPLEFT", p.kommt, "BOTTOMLEFT", 0, -8)
  p.kommtHinweis:SetWidth(w - 8)
  -- Datenstand wie /datenstand: Satz, Kacheln, Tipp, Was das Programm schon weiss (Je Bereich), mit datenstandTab auch Je Charakter und Je Thema
  local ds = CreateFrame("Frame", nil, p)
  ds:SetAllPoints(p)
  ds:Hide()
  p.ds = ds
  local satz, halter = GB.BaueTippText(ds, "GameFontHighlightSmall")
  halter:SetPoint("TOPLEFT", ds, "TOPLEFT", 0, 0)
  halter:SetWidth(w)
  GB.SetzeFarbe(satz, GB.GRAU)
  ds.satz = satz
  ds.kacheln = GB.BaueKachelReihe(ds, 3, w, { bezug = ds, punkt = "TOPLEFT", x = 0, y = -(KOPF_HOCH + 4) })
  ds.tippKarte = GB.BaueKarte(ds, nil, nil, { breite = w, hoehe = GB.KartenHoehe(14, false) })
  local x, y, iw = GB.KartenInnen(ds.tippKarte)
  local tipp, tippHalter = GB.BaueTippText(ds.tippKarte, "GameFontHighlightSmall")
  tippHalter:SetPoint("TOPLEFT", ds.tippKarte, "TOPLEFT", x, y)
  tippHalter:SetWidth(iw)
  GB.SetzeFarbe(tipp, GB.WEISS)
  ds.tipp = tipp
  local wahl = {}
  for _, n in ipairs(DS_ZEIGE) do
    table.insert(wahl, { schluessel = n, text = T("ds_z_" .. n) })
  end
  ds.filter = GB.BaueFilterLeiste(ds, { { schluessel = "dsZeige", titel = T("f_zeige"), wahl = wahl } }, FilterKlick, { breite = w })
  ds.filter:SetPoint("TOPLEFT", ds, "TOPLEFT", 0, 0)
  ds.filter:Hide()
  local oben = KOPF_HOCH + 4 + KACHEL_HOCH + ABSTAND + GB.KartenHoehe(14, false) + ABSTAND
  ds.wissen = BaueTabellenKarte(ds, T("ds_t_wissen"), w, h - oben, SPALTEN_DS, ZEILE_HOCH)
  ds.wissenF = BaueTabellenKarte(ds, T("ds_t_wissen"), w, h - oben, SPALTEN_DS_F, ZEILE_HOCH)
  ds.charKarte = BaueTabellenKarte(ds, T("ds_t_char"), w, h - oben, SPALTEN_DS_CHAR, ZEILE_HOCH)
  ds.themaKarte = BaueTabellenKarte(ds, T("ds_t_thema"), w, h - oben, SPALTEN_DS_THEMA, ZEILE_HOCH)
  -- Status aus sysStatus: Kacheln, Quellen: Alter und Zustand, Speicher und Meldungen
  local st = CreateFrame("Frame", nil, p)
  st:SetAllPoints(p)
  st:Hide()
  p.st = st
  st.kacheln = GB.BaueKachelReihe(st, 5, w, { bezug = st, punkt = "TOPLEFT", x = 0, y = 0 })
  local yq = -(KACHEL_HOCH + ABSTAND)
  local hSpeicher = GB.KartenHoehe(TAB_KOPF + 3 * ZEILE_HOCH + TAB_FUSS)
  local hQuellen = h + yq - ABSTAND - hSpeicher
  st.quellenKarte = BaueTabellenKarte(st, T("st_t_quellen"), w, hQuellen, SPALTEN_ST_QUELLEN, ZEILE_HOCH)
  st.quellenKarte:SetPoint("TOPLEFT", st, "TOPLEFT", 0, yq)
  st.speicherKarte = BaueTabellenKarte(st, T("st_t_speicher"), w, hSpeicher, SPALTEN_ST_SPEICHER, ZEILE_HOCH)
  st.speicherKarte:SetPoint("TOPLEFT", st, "TOPLEFT", 0, yq - hQuellen - ABSTAND)
  return p
end

local function DsWort(z)
  if z == "voll" then
    return T("ds_voll")
  elseif z == "eingeschraenkt" then
    return T("ds_eingeschraenkt")
  end
  return T("ds_noch_nicht")
end

local function DsKacheln(d, tab)
  local k = {}
  local zahl = { voll = 0, eingeschraenkt = 0, noch_nicht = 0 }
  local bereiche = type(d) == "table" and type(d.bereiche) == "table" and d.bereiche or {}
  for _, b in ipairs(bereiche) do
    if type(b) == "table" and zahl[b.z] then
      zahl[b.z] = zahl[b.z] + 1
    end
  end
  if #bereiche > 0 then
    local farbe = "gelb"
    if zahl.voll == #bereiche then
      farbe = "gruen"
    end
    table.insert(k, { titel = T("ds_wissen"), wert = TF("ds_wissen_wert", zahl.voll, #bereiche), farbe = farbe, symbol = "bereich_system",
                      klein = TF("ds_wissen_klein", zahl.eingeschraenkt, zahl.noch_nicht), tipp = T("ds_t_wissen_tipp") })
  end
  -- wie die Seite: Eigene Erfassung (Je Thema, gruen = bestaetigt)
  local themen = Liste(tab and tab.t)
  if #themen > 0 then
    local bestaetigt, ohne = 0, 0
    for _, x in ipairs(themen) do
      if type(x) == "table" then
        if x.f == "gruen" then
          bestaetigt = bestaetigt + 1
        end
        if N(x.e) <= 0 then
          ohne = ohne + 1
        end
      end
    end
    local klein = T("ds_erfassung_alle")
    if ohne > 0 then
      klein = TF("ds_erfassung_klein", ohne)
    end
    local farbe = nil
    if bestaetigt == #themen then
      farbe = "gruen"
    elseif bestaetigt > 0 then
      farbe = "gelb"
    end
    table.insert(k, { titel = T("ds_erfassung"), wert = TF("ds_erfassung_wert", bestaetigt, #themen), klein = klein, farbe = farbe,
                      tipp = T("ds_thema_tipp") })
  end
  local lage = GB.CompanionLage()
  if lage.erzeugt > 0 then
    local quittung = tonumber(GB.Daten("quittung")) or 0
    local wert, farbe = GB.Farbig(GB.GRUEN, T("ds_addon_da")), "gruen"
    if quittung <= 0 or lage.ungesehen then
      wert, farbe = GB.Farbig(GB.ROT, T("ds_addon_nicht")), "rot"
    elseif lage.alt then
      wert, farbe = GB.Farbig(GB.GELB, T("ds_addon_alt")), "gelb"
    end
    table.insert(k, { titel = T("ds_addon"), wert = wert, klein = TF("ds_addon_klein", GB.Wann(lage.erzeugt)), farbe = farbe,
                      tipp = T("ds_addon_tipp") })
  end
  return k
end

-- Fortschritt { wert, ziel, einheit } wie die Seite: "3 von 14 Tage" oder (erreicht) "64 Items, genug ab 10"
local function DsFortschritt(f)
  if type(f) ~= "table" or N(f[2]) <= 0 then
    return false
  end
  local wert, ziel = N(f[1]), N(f[2])
  local einheit = Wort("ds_e_", f[3]) or tostring(f[3] or "")
  if wert >= ziel then
    return { text = TF("ds_f_genug", GB.Zahl(wert), einheit, GB.Zahl(ziel)), farbe = GB.GRUEN }
  end
  return { text = TF("ds_f_von", GB.Zahl(wert), GB.Zahl(ziel), einheit), farbe = GB.GELB }
end

-- Eine Tabellenkarte des Datenstands an y zeigen, so hoch wie der Rest der Flaeche.
local function DsKarte(p, k, y, zeilen, tipp, leer)
  local hoehe = p.hoehe + y
  local sichtbar = math.max(1, math.min(DS_ZEILEN, math.floor((hoehe - GB.KartenHoehe(0) - TAB_KOPF - TAB_FUSS) / ZEILE_HOCH)))
  GB.FuelleKarte(k, { hoehe = hoehe, verweis = "", tipp = tipp })
  k:ClearAllPoints()
  k:SetPoint("TOPLEFT", p.ds, "TOPLEFT", 0, y)
  GB.FuelleTabelle(k.tabelle, zeilen, { zeilen = math.min(sichtbar, k.zeilen), leer = leer })
end

local function DsBereiche(d)
  local zeilen, mitF = {}, false
  for _, b in ipairs(type(d) == "table" and type(d.bereiche) == "table" and d.bereiche or {}) do
    if type(b) == "table" then
      local name = tostring(b.n or "")
      local grund = b.g
      if type(grund) ~= "string" or grund == "" then
        grund = nil
        if b.z == "voll" then
          grund = T("ds_alle_da")
        end
      end
      local tipp = { name .. ": " .. DsWort(b.z), grund or "" }
      local quellen = {}
      for _, q in ipairs(Liste(b.q)) do
        table.insert(quellen, Wort("dsq_", q) or tostring(q))
      end
      if #quellen > 0 then
        table.insert(tipp, TF("ds_quellen", table.concat(quellen, ", ")))
      end
      local f = DsFortschritt(b.f)
      if f then
        mitF = true
        table.insert(tipp, f.text)
      end
      table.insert(zeilen, { zellen = { name, { status = DS_STATUS[b.z] or "fehlt", text = DsWort(b.z) }, grund or false, f },
                             tipp = tipp, rang = DS_RANG[b.z] or 2 })
    end
  end
  return zeilen, mitF
end

local function DsJa(v)
  if N(v) > 0 then
    return { text = T("ds_erledigt"), farbe = GB.GRUEN }
  end
  return { text = T("ds_offen"), farbe = GB.GELB }
end

local function DsCharaktere(tab)
  local zeilen = {}
  for _, c in ipairs(Liste(tab.c)) do
    if type(c) == "table" then
      local name = tostring(c.n or "")
      local beruf = false
      if N(c.bg) > 0 then
        beruf = DsJa(1)
        if N(c.bf) > 0 then
          beruf = { text = TF("ds_beruf_offen", N(c.bf), N(c.bg)), farbe = GB.GELB }
        end
      end
      table.insert(zeilen, { zellen = { name, DsJa(c.l), DsJa(c.ba), DsJa(c.po), DsJa(c.au), beruf, DsJa(c.h) }, tipp = { name, T("ds_char_tipp") } })
    end
  end
  return zeilen
end

local function DsThemen(tab)
  local zeilen = {}
  for _, x in ipairs(Liste(tab.t)) do
    if type(x) == "table" then
      local name = Wort("ds_th_", x.k) or tostring(x.k or "")
      local farbe = URTEIL_FARBE[x.f] and x.f or "grau"
      local eigen = { text = T("ds_eigen_nein"), farbe = GB.GRAU }
      if N(x.e) > 0 then
        eigen = { text = T("ds_eigen_ja"), farbe = GB.WEISS }
      end
      table.insert(zeilen, { zellen = { name, Wort("ds_g_", x.k) or false, { text = T("ds_u_" .. farbe), farbe = URTEIL_FARBE[farbe] }, eigen },
                             tipp = { name, T("ds_thema_tipp") } })
    end
  end
  return zeilen
end

local function ZeichneDatenstand(p)
  local ds = p.ds
  local d = GB.Daten("datenstand")
  local tab = GB.Daten("datenstandTab")
  if type(tab) ~= "table" or (#Liste(tab.c) == 0 and #Liste(tab.t) == 0) then
    tab = nil
  end
  local satz = ""
  if type(d) == "table" and type(d.satz) == "string" then
    satz = d.satz
  end
  ds.satz:SetText(satz)
  local y = -(KOPF_HOCH + 4)
  local n = GB.FuelleKachelReihe(ds.kacheln, DsKacheln(d, tab), { breite = p.breite })
  if n > 0 then
    y = y - KACHEL_HOCH - ABSTAND
  end
  local tipp = type(d) == "table" and type(d.tipp) == "string" and d.tipp ~= "" and d.tipp
  if tipp then
    if type(d.tippT) == "string" and d.tippT ~= "" then
      ds.tipp:SetText(TF("ds_tipp_titel", tipp, d.tippT))              -- wie die Seite: Tipp: ... (Titel des Bereichs)
    else
      ds.tipp:SetText(TF("ds_tipp", tipp))
    end
    GB.FuelleKarte(ds.tippKarte, {})
    ds.tippKarte:ClearAllPoints()
    ds.tippKarte:SetPoint("TOPLEFT", ds, "TOPLEFT", 0, y)
    y = y - ds.tippKarte.hoehe - ABSTAND
  else
    GB.FuelleKarte(ds.tippKarte, nil)
  end
  local zeige = "bereich"
  if tab then
    GB.FuelleFilterLeiste(ds.filter, { dsZeige = zustand.dsZeige })
    ds.filter:ClearAllPoints()
    ds.filter:SetPoint("TOPLEFT", ds, "TOPLEFT", 0, y)
    ds.filter:Show()
    y = y - FILTER_HOCH - ABSTAND
    zeige = zustand.dsZeige
  else
    ds.filter:Hide()
  end
  for _, k in ipairs({ ds.wissen, ds.wissenF, ds.charKarte, ds.themaKarte }) do
    GB.FuelleKarte(k, nil)
  end
  if zeige == "char" then
    DsKarte(p, ds.charKarte, y, DsCharaktere(tab), T("ds_char_tipp"), T("ds_char_leer"))
  elseif zeige == "thema" then
    DsKarte(p, ds.themaKarte, y, DsThemen(tab), T("ds_thema_tipp"), T("ds_thema_leer"))
  else
    local zeilen, mitF = DsBereiche(d)
    if mitF then
      DsKarte(p, ds.wissenF, y, zeilen, T("ds_t_wissen_tipp"), T("ds_leer"))
    else
      for _, z in ipairs(zeilen) do
        z.zellen[4] = nil                                              -- ohne Fortschritt: die drei Spalten wie bisher
      end
      DsKarte(p, ds.wissen, y, zeilen, T("ds_t_wissen_tipp"), T("ds_leer"))
    end
  end
  ds:Show()
end

local function StKacheln(st)
  local k = {}
  if N(st.sl) > 0 then
    local klein = ""
    if N(st.ss) > 0 then
      klein = TF("st_seit", GB.Wann(st.ss))
    end
    table.insert(k, { titel = T("st_sammler"), wert = T("st_laeuft"), klein = klein, farbe = "gruen", tipp = T("st_sammler_tipp") })
  else
    table.insert(k, { titel = T("st_sammler"), wert = T("st_laeuft_nicht"), klein = "", farbe = "rot", tipp = T("st_sammler_tipp") })
  end
  local q = nil
  for _, x in ipairs(Liste(st.q)) do
    if type(x) == "table" and x.k == "non_commodity_data" then
      q = x
    end
  end
  if q and N(q.z) > 0 then
    local farbe = (AMPEL[q.a] and q.a) or "grau"
    table.insert(k, { titel = T("st_stunde"), wert = GB.Alter(q.z), klein = GB.Wann(q.z), farbe = farbe, tipp = TF("st_stunde_tipp", GB.Wann(q.z)) })
  else
    table.insert(k, { titel = T("st_stunde"), wert = "-", klein = "", farbe = "grau", tipp = TF("st_stunde_tipp", "-") })
  end
  local app = type(st.app) == "table" and st.app or {}
  if N(app.z) > 0 then
    local alt = time() - N(app.z)
    local farbe = "rot"
    if N(app.ok) > 0 and alt < 30 * 60 then
      farbe = "gruen"
    elseif N(app.ok) > 0 and alt < 90 * 60 then
      farbe = "gelb"
    end
    local klein = T("st_app_fehler")
    if N(app.ok) > 0 then
      klein = T("st_app_ok")
    end
    table.insert(k, { titel = T("st_app"), wert = GB.Alter(app.z), klein = klein, farbe = farbe, tipp = TF("st_app_tipp", GB.Wann(app.z)) })
  else
    table.insert(k, { titel = T("st_app"), wert = "-", klein = "", farbe = "grau", tipp = TF("st_app_tipp", "-") })
  end
  local l = N(st.l)
  local farbe, wert, klein = "gruen", T("st_keine"), T("st_luecke_klein")
  if N(st.lo) > 0 then
    farbe, klein = "rot", T("st_luecke_laeuft")
  elseif l > 0 then
    farbe = "gelb"
  end
  if l > 0 then
    wert = GB.Zahl(l)
  end
  table.insert(k, { titel = T("st_luecken"), wert = wert, klein = klein, farbe = farbe, tipp = T("st_luecken_tipp") })
  local fp, ab = N(st.fp), N(st.ab)
  wert, klein, farbe = T("st_format_ok"), T("st_nichts_abgewiesen"), "gruen"
  if fp > 0 then
    wert = TF("st_format_offen", fp)
  end
  if ab > 0 then
    klein = TF("st_abgewiesen", ab)
  end
  if fp > 0 or ab > 0 then
    farbe = "gelb"
  end
  table.insert(k, { titel = T("st_format"), wert = wert, klein = klein, farbe = farbe, tipp = TF("st_format_tipp", fp, ab) })
  return k
end

local function ZeichneStatus(p, st)
  local s = p.st
  GB.FuelleKachelReihe(s.kacheln, StKacheln(st), { breite = p.breite })
  local zeilen = {}
  for _, x in ipairs(Liste(st.q)) do
    if type(x) == "table" then
      local name = Wort("stq_", x.k) or tostring(x.k or "")
      local takt = false
      if x.t == "h" then
        takt = T("st_stuendlich")
      elseif x.t == "d" then
        takt = T("st_taeglich")
      end
      local neu, alter = false, false
      if N(x.z) > 0 then
        neu = GB.Wann(x.z)
        alter = { status = AMPEL[x.a] or "fehlt", text = GB.Alter(x.z) }
      end
      local pruefung = false
      if PRUEFUNG[x.p] then
        pruefung = { status = PRUEFUNG[x.p][1], text = T(PRUEFUNG[x.p][2]) }
      end
      table.insert(zeilen, { zellen = { name, takt, Zahl0(x.n), neu, alter, pruefung }, tipp = { name } })
    end
  end
  GB.FuelleKarte(s.quellenKarte, { verweis = "", tipp = T("st_quellen_tipp") })
  GB.FuelleTabelle(s.quellenKarte.tabelle, zeilen, { zeilen = s.quellenKarte.zeilen, leer = T("st_quellen_leer") })
  zeilen = {}
  if N(st.db) > 0 then
    table.insert(zeilen, { zellen = { T("st_db"), TF("st_mb", GB.Zahl(N(st.db) / 1048576, 1)) } })
  end
  local mw, mf = N(st.mw), N(st.mf)
  local farbe = GB.GRUEN
  if mf > 0 then
    farbe = GB.ROT
  elseif mw > 0 then
    farbe = GB.GELB
  end
  table.insert(zeilen, { zellen = { T("st_meldungen"), { text = TF("st_meldungen_wert", mw, mf), farbe = farbe } } })
  local l = N(st.l)
  local luecken = { text = T("st_keine"), farbe = GB.GRUEN }
  if N(st.lo) > 0 then
    luecken = { text = TF("st_luecken_wert", l), farbe = GB.ROT }
  elseif l > 0 then
    luecken = { text = GB.Zahl(l), farbe = GB.GELB }
  end
  table.insert(zeilen, { zellen = { T("st_luecken_zeile"), luecken }, tipp = { T("st_luecken_tipp") } })
  GB.FuelleKarte(s.speicherKarte, { verweis = "" })
  GB.FuelleTabelle(s.speicherKarte.tabelle, zeilen, { zeilen = s.speicherKarte.zeilen })
  s:Show()
end

local function ZeichneSystem(p, reiter)
  if GB.Kampf() then
    return true
  end
  if reiter == "datenstand" then
    p.kommt:Hide()
    p.kommtHinweis:Hide()
    p.st:Hide()
    ZeichneDatenstand(p)
    return true
  end
  p.ds:Hide()
  local st = GB.Daten("sysStatus")
  if type(st) == "table" then
    p.kommt:Hide()
    p.kommtHinweis:Hide()
    ZeichneStatus(p, st)
    return true
  end
  p.st:Hide()
  p.kommt:SetText(RH.LF("kommt", L["reiter_" .. tostring(reiter or "status")] or tostring(reiter)))
  p.kommtHinweis:SetText(L["kommt_hinweis"])
  p.kommt:Show()
  p.kommtHinweis:Show()
  return true
end

if RH.GrobBereich then
  RH.GrobBereich("analysen", BaueAnalysen, ZeichneAnalysen, EREIGNISSE)
  RH.GrobBereich("system", BaueSystem, ZeichneSystem)
end
