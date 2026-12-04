-- RobsHandel, GROB-Bereich "Produktion" (S2d; Vorbild die Seite /produktion, handel\fenster\produktionseiten.py; Muster die Uebersicht).
--
-- Gerechnet wird im Companion; das Paket bringt Schluessel und Zahlen (handel\grobexport\produktion.py), die Saetze baut diese Datei in
-- Deutsch und Englisch. Aufbau wie die Seite in der Flaeche RH.Grob.Flaeche() (760 x 500): Kennzahlen als Kachelreihe, Filter als
-- Filterleisten, Listen als Tabellen in Karten; Gruende und Rechnungen im Tooltip der Zeile (statt Aufklappen).
--   Rezepte                 Paket prodRezepte: Kacheln (Rezepte bekannt, Aus dem Lager herstellbar, Lohnt) · Filter (Beruf, Charakter,
--                           Zutaten, Potenzial) · Karte "Rezepte · Handel": Produkt, Kosten, Erlös nach Abzug, Potenzial, Menge, fehlt,
--                           Urteil. Ohne Paket: was das Addon selbst weiss (Berufe.lua): wer welches Rezept kann und welche Farbe es hat.
--   Chargen                 Paket prodChargen: Kacheln (Offene Chargen, Gebunden im Rest, Geldüberschuss bisher) · Karte "Deine Chargen"
--                           (Produkt, Menge, Einsatz, Erlös bisher, Stand, Datum) · Karte "Charge anlegen" (Produkte mit eigenem Absatz).
--                           Angelegt wird eine Charge nur auf der Seite. Ohne Paket "kommt".
--   Kaufen oder herstellen  Paket prodWege: Karte "Kaufen oder herstellen · je Woche" (Item, je Woche, Kaufen, Herstellen, Herstellen
--                           lassen, Farmen, Urteil; Deine Stunde rechts im Kopf) und der Verweis aufs Farm-Radar. Ohne Paket "kommt".
--   Rezept oder Beruf       Paket prodBeruf: Kacheln je Beruf · Karte "Rezepte, die dir fehlen" (Rezept, Beruf, Ersparnis je Woche,
--                           Rezeptpreis, bezahlt in Wochen) · nur im Spiel dahinter "Lernschritte" (je Charakter und Beruf unter dem
--                           Hoechstrang die naechsten Schritte). Ohne Paket: Rang und Rezepte je Beruf aus Berufe.lua.
-- Nicht im Paket (darum nicht im Spiel): Rezepte Zweck Eigenbedarf, auch unbekannte Rezepte, Beleg je Rezept und die Kachel "Mit
-- gekauften Zutaten im Plus"; bei den Chargen die Kachel "Produkte" steht als Zahl im Kopf der zweiten Karte.
-- Nur Anzeige: kein Herstellen, kein Kauf. Alle Rahmen entstehen einmal in BaueProduktion.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local FLAECHE_W, FLAECHE_H = 760, 500   -- RH.Grob.Flaeche() ausserhalb des AH (Rueckfall)
local ZEILE_HOCH = 22
local ZEILEN_MAX = 16
local ITEM_MIN = 180
local FILTER_HOCH, FILTER_LUECKE, FILTER_ABSTAND = 16, 4, 12
local TAB_RAND = 14 + 18                -- Kopf und Fuss einer Tabelle
local VERWEIS_HOCH = 16
local BERUFE_MAX, CHARAKTERE_MAX = 5, 4
local G = 10000
local MINDEST = { { "alle", "f_alle" }, { "0", "f_ueber_null" }, { "1", "f_ab_1" }, { "5", "f_ab_5" }, { "20", "f_ab_20" } }   -- wie MINDEST der Seite

local URTEIL_FARBE = { lohnt = GB.GRUEN, pruefen = GB.GELB, klein = GB.GRAU, nicht = GB.GRAU, offen = GB.GRAU,
                       kaufen = GB.WEISS, herstellen = GB.GRUEN, lassen = GB.GRUEN, farmen = GB.GRUEN }
local STAND_FARBE = { offen = GB.GELB, teilweise = GB.GELB, verkauft = GB.GRUEN, storniert = GB.GRAU }
-- Skillfarben: Paket (berufleveln) und Berufe.lua (Client) auf dieselben Schluessel
local FARBE = { orange = "orange", gelb = "gelb", gruen = "gruen", grau = "grau", yellow = "gelb", green = "gruen", grey = "grau" }
local FARBE_WERT = { orange = "ff8040", gelb = "ffff00", gruen = "40c040", grau = "808080" }
local FARBE_RANG = { orange = 1, gelb = 2, gruen = 3, grau = 4 }
local LERNEN = { bekannt = true, lehrer = true, haendler = true, ah = true }
local WEGE = { "k", "h", "l", "f" }
local REZEPT_QUELLE = { nicht = true, unbekannt = true }
-- Symbol des Berufs (Symbolsatz beruf_...) nach der Kennung der Fertigkeit
local BERUF_SYMBOL = { [164] = "blacksmithing", [165] = "leatherworking", [171] = "alchemy", [182] = "herbalism", [185] = "cooking", [186] = "mining",
                       [197] = "tailoring", [202] = "engineering", [333] = "enchanting", [356] = "fishing", [393] = "skinning", [129] = "first_aid",
                       [40] = "poisons" }

-- ---------------------------------------------------------------------------
-- Eigene Texte (de + en); die Woerter sind die der Seite
-- ---------------------------------------------------------------------------

local DE = {
  stand = "Stand %s",
  sp_produkt = "Produkt",
  sp_wer = "Wer",
  sp_kosten = "Kosten",
  sp_erloes = "Erlös nach Abzug",
  sp_potenzial = "Potenzial",
  sp_menge = "Menge",
  sp_fehlt = "fehlt",
  sp_urteil = "Urteil",
  sp_beruf = "Beruf",
  sp_farbe = "Farbe",
  sp_item = "Item",
  sp_woche = "je Woche",
  sp_kaufen = "Kaufen",
  sp_herstellen = "Herstellen",
  sp_lassen = "Herstellen lassen",
  sp_farmen = "Farmen",
  tipp_sp_kosten = "Eigene Zutaten zu dem, was sie sonst brächten, fehlende zum Kaufpreis.",
  tipp_sp_erloes = "Modellwert zum Normalpreis, nach Provision und erwarteten verlorenen Gebühren.",
  tipp_sp_potenzial = "Erlös nach Abzug minus Kosten. Kein Gewinn, solange nichts verkauft ist.",
  tipp_sp_menge = "Stück aus so vielen Herstellungen, wie die freien Zutaten im Lager hergeben; sonst aus einer.",
  tipp_sp_fehlt = "Zutaten, die am AH gekauft werden müssten. Händlerware zählt nicht.",
  tipp_sp_urteil = "„lohnt“ heißt: Potenzial mindestens 1 g und 10 % der Kosten, regionale Verkaufsquote mindestens 25 % und mindestens ein Verkauf je Tag in der Region.",
  u_lohnt = "lohnt",
  u_klein = "zu klein",
  u_nicht = "lohnt nicht",
  u_pruefen = "Preis prüfen",
  u_offen = "offen",
  u_pruefen_voll = "Urteil: Verkaufspreis prüfen",
  r_lohnt = "%s mehr als die Zutaten, nach Provision und erwarteten Gebühren.",
  r_kein_preis = "Für das Produkt fehlt ein Preis oder die Verkaufsquote; erst am AH nachsehen.",
  r_zutat = "Kein Preis für: %s. Das Potenzial ist offen.",
  r_minus = "Das Produkt brächte nach Provision und Gebühren %s, die Zutaten kosten %s.",
  r_klein = "Nur %s mehr als die Zutaten; „lohnt“ ab 1 g und 10 %% der Kosten (%s).",
  r_selten = "Verkauft sich zu selten: regionale Quote %d %%, %s Stück je Tag (nötig: 25 %% und 1 je Tag).",
  r_billiger = "Das billigste Angebot heute (%s) liegt unter dem Preis, ab dem sich das Herstellen lohnt (%s je Stück).",
  t_menge = "%d Stück aus %d Herstellungen",
  t_lager = "Aus freien Zutaten im Lager: %d Herstellungen",
  t_fehlt = "Am AH zu kaufen: %d Zutaten",
  t_eigen = "Auch Eigenbedarf (Versorgung)",
  t_beruf = "Beruf: %s",
  t_wer = "Rezept: %s",
  k_bekannt = "Rezepte bekannt",
  k_bekannt_klein = "deiner Charaktere",
  k_lager = "Aus dem Lager herstellbar",
  k_lager_klein = "alle Zutaten liegen frei im Lager",
  k_lohnt = "Lohnt",
  k_lohnt_klein = "zusammen %s Potenzial",
  k_lohnt_keins = "nach der Regel bei keinem",
  rez_titel = "Rezepte · Handel",
  rez_fuss = "Die besten %d nach Potenzial · zu klein %d · lohnt nicht %d · Preis prüfen %d",
  rez_tipp = "Für jedes Rezept, das einer deiner Charaktere kann: Was bringt das Produkt am AH, verglichen mit dem, was die Zutaten sonst brächten?",
  rez_leer = "Noch kein Rezept bekannt. Öffne im Spiel einmal das Berufsfenster.",
  rez_leer_filter = "Kein Rezept passt zu diesen Filtern.",
  f_beruf = "Beruf",
  f_charakter = "Charakter",
  f_zutaten = "Zutaten",
  f_potenzial = "Potenzial",
  f_alle = "alle",
  f_herstellbar = "nur Herstellbares",
  f_ueber_null = "über 0",
  f_ab_1 = "ab 1g",
  f_ab_5 = "ab 5g",
  f_ab_20 = "ab 20g",
  f_zweck = "Zweck",
  f_handel = "Handel",
  f_eigen = "Eigenbedarf",
  sp_beleg = "Beleg",
  tipp_sp_beleg = "Beleg der Kosten: gemessen, geschätzt oder keine Daten.",
  k_plus = "Mit gekauften Zutaten im Plus",
  k_plus_wert = "%s von %s",
  k_plus_klein = "nur Auskunft, keine Empfehlung",
  k_plus_tipp = "Von %s Rezepten mit vollständigen Preisen haben %s mit gekauften Zutaten ein Plus; %s erfüllten die Hürde wie beim Verarbeiten. Ein Kauf von Zutaten wäre ein Kauf wie jeder andere.",
  eig_titel = "Rezepte · Eigenbedarf",
  eig_tipp = "Nur Produkte aus deinem Versorgungskatalog (versorgung.toml). Was ein Weg je Woche kostet, steht unter „Kaufen oder herstellen“.",
  eig_leer = "Kein Rezept für ein Verbrauchsgut aus deinem Katalog passt zu diesen Filtern.",
  eig_fuss = "Mit gekauften Zutaten: nur Auskunft, keine Empfehlung",
  sp_herstellung = "Herstellung",
  sp_ahkauf = "AH-Kauf",
  sp_ersparnis = "Ersparnis",
  sp_aktion = "Aktion",
  tipp_sp_herstellung = "Je Stück: eigene Zutaten zu dem, was sie sonst brächten, fehlende zum Kaufpreis.",
  tipp_sp_ahkauf = "Je Stück fertig gekauft: Händler, geprüftes Orderbuch oder Mindestpreis der Preisdatei.",
  tipp_sp_ersparnis = "AH-Kauf minus Herstellung, je Stück.",
  e_herstellen = "Herstellen",
  e_kaufen = "Kaufen",
  e_gebunden = "gebunden",
  e_spart = "Selbst herstellen spart %s je Stück gegenüber dem Kauf am AH.",
  e_billiger = "Am AH kostet es %s je Stück weniger, als die Zutaten sonst bringen oder kosten.",
  e_nicht_fertig = "Fertig zu kaufen gibt es das nicht (gebunden oder zurzeit nicht im AH).",
  e_kein_preis = "Für die Zutaten fehlt ein Preis.",
  lokal_titel = "Rezepte",
  lokal_info = "%d Rezepte bei %d Charakteren, aus den gelesenen Berufsfenstern",
  lokal_info2 = "Farbe: was das Rezept beim Herstellen an Fertigkeit bringt. Kosten, Erlös und Urteil kommen mit dem Paket.",
  lokal_tipp = "%s: %s",
  k_offen = "Offene Chargen",
  k_offen_klein = "von %d angelegten",
  k_gebunden = "Gebunden im Rest",
  k_gebunden_klein = "%d Stück noch nicht verkauft",
  k_ueberschuss = "Geldüberschuss bisher",
  k_ueberschuss_klein = "aus %d Chargen mit Verkauf",
  k_ueberschuss_keine = "noch keine Charge mit Verkauf",
  ch_eigene = "Deine Chargen",
  ch_eigene_stand = "Verkäufe aus der TSM-Buchhaltung",
  ch_naechste = "Charge anlegen",
  ch_produkte = "%d Produkte mit eigenem Absatz",
  ch_anlegen = "Anlegen auf der Seite im Browser.",
  ch_leer_eigene = "Noch keine Charge angelegt.",
  ch_einsatz = "Einsatz",
  ch_erloes = "Erlös bisher",
  ch_stand = "Stand",
  ch_datum = "Datum",
  ch_verkauft = "verkauft",
  ch_mitte = "Preis Mitte",
  ch_bestand = "Bestand",
  ch_aus_lager = "aus Lager",
  ch_vorschlag = "Vorschlag",
  tipp_ch_einsatz = "Was die Zutaten beim Anlegen wert waren: eigene zu dem, was sie sonst gebracht hätten, plus Zukauf.",
  tipp_ch_erloes = "Netto aus der TSM-Buchhaltung, nach dem Anlegen verkauft.",
  tipp_ch_aus_lager = "Herstellungen aus freien Zutaten ohne Zukauf am AH.",
  tipp_ch_potenzial = "Ein weiteres Stück: mehr als der Rohverkauf der Zutaten, nach Provision und erwarteten Gebühren.",
  tipp_ch_vorschlag = "Herstellungen für die nächste Charge.",
  s_offen = "offen",
  s_teilweise = "teilweise",
  s_verkauft = "verkauft",
  s_storniert = "storniert",
  s_teilweise_voll = "Stand: teilweise verkauft",
  ch_tipp = "Charge %d: %d Stück, davon verkauft %d",
  ch_tipp_einsatz = "Einsatz beim Anlegen %s",
  ch_tipp_erwartet = "Erwartet: %s mehr als der Rohverkauf der Zutaten",
  ch_tipp_erloes = "Erlös %s · Überschuss %s",
  ch_tipp_gebunden = "Gebunden im Rest %s",
  pr_tipp_absatz = "Selbst verkauft: %d Stück (%s je Woche)",
  pr_tipp_mitte = "Mitte deiner Verkaufspreise: %s je Stück",
  pr_tipp_bestand = "Im Lager und in Auktionen %d · aus freien Zutaten %d Herstellungen",
  pr_tipp_potenzial = "Ein weiteres Stück: %s mehr als der Rohverkauf der Zutaten",
  pr_tipp_vorschlag = "Vorschlag: %d Herstellungen, klein anfangen",
  pr_tipp_kein = "Gerade kein Vorschlag: Dein Bestand deckt den Absatz einer Woche.",
  ch_leer = "Noch kein herstellbares Produkt mit mindestens drei eigenen Verkäufen am AH.",
  wege_titel = "Kaufen oder herstellen · je Woche",
  wege_stunde = "Deine Stunde %s",
  wege_stunde_offen = "Deine Stunde: noch nicht bewertet",
  wege_info2 = "Kosten je Woche; Zeit mit dem Wert deiner Stunde bewertet. ~ geschätzt, grau vermutet (nie empfohlen).",
  wege_leer = "Noch kein Verbrauchsgut mit Verbrauch je Woche; der Verbrauch kommt aus deinem Profil (Listen).",
  wege_fuss = "%d Verbrauchsgüter",
  farm_radar = "Farm-Radar: was eine Stunde an jedem Ort bringt ›",
  w_kaufen = "Kaufen",
  w_herstellen = "Herstellen",
  w_lassen = "Herstellen lassen",
  w_farmen = "Farmen",
  w_offen = "offen",
  weg_k = "Kaufen",
  weg_h = "Herstellen",
  weg_l = "Herstellen lassen",
  weg_f = "Farmen",
  b_g = "gemessen",
  b_s = "geschätzt",
  b_v = "vermutet",
  gebunden = "gebunden",
  minuten = "%d min",
  t_woche = "Verbrauch %s je Woche",
  t_weg = "%s: %s je Woche (%s)",
  t_weg_zeit = "%s: %s Zeit je Woche, bewertet %s (%s)",
  t_weg_ohne = "%s: ohne Zahl (%s)",
  t_urteil = "Urteil: der billigste Weg mit Zahlen, die keine Vermutung sind.",
  lv_titel = "Lernschritte",
  lv_kopf = "%s · %s %d/%d",
  lv_jetzt = " (jetzt %d)",
  lv_wer = "Wer",
  lv_skill = "Skill",
  lv_farbe = "Farbe",
  lv_lernen = "Lernen",
  lv_mal = "Mal",
  lv_punkt = "je Punkt",
  lv_summe = "Gesamt etwa %s (%s bis %s) · etwa %d Herstellungen",
  lv_summe_eins = "Gesamt etwa %s · etwa %d Herstellungen",
  lv_summe_null = "Nichts zu kaufen · etwa %d Herstellungen",
  lv_mehr = " · noch %d Schritte",
  lv_info = "%d Berufe unter dem Höchstrang",
  lv_tipp_luecke = "Für %d Skillpunkte ab %d gibt es kein erreichbares Rezept mit Preisen.",
  lv_tipp_neu = "Neu zu lernen: %d Rezepte (Kosten sind eingerechnet).",
  lv_tipp_farbe = "Skillfarbe ist nur eine Wahrscheinlichkeit, kein garantierter Punkt.",
  lv_tipp_schritt = "Skill %d bis %d: etwa %d × herstellen, %s je Punkt",
  lv_tipp_lernen = "Lernen: %s, %s",
  l_bekannt = "gelernt",
  l_lehrer = "Lehrer",
  l_haendler = "Händler",
  l_ah = "AH",
  f_orange = "orange",
  f_gelb = "gelb",
  f_gruen = "grün",
  f_grau = "grau",
  fe_kopf = "Rezepte, die dir fehlen",
  fe_rezept = "Rezept",
  fe_spart = "Ersparnis je Woche",
  fe_preis = "Rezeptpreis",
  fe_wochen = "bezahlt in Wochen",
  tipp_fe_beruf = "Beruf und nötige Fertigkeit.",
  tipp_fe_spart = "Kaufpreis minus Zutaten, je Stück, mal Verbrauch je Woche.",
  tipp_fe_preis = "Das Rezept-Item am AH.",
  tipp_fe_wochen = "Rezeptpreis geteilt durch die Ersparnis je Woche.",
  fe_nicht = "nicht im AH",
  fe_unbekannt = "Lehrer?",
  fe_leer = "Kein Verbrauchsgut, dessen Rezept dir fehlt.",
  fe_tipp_produkt = "Produkt: %s",
  fe_tipp_beruf = "%s, Fertigkeit %d",
  fe_tipp_spart = "Verbrauch %s je Woche, spart %s je Stück",
  fe_tipp_ohne = "Ohne Preis: %d Zutaten; die Ersparnis ist offen.",
  fe_tipp_nicht = "Das Rezept liegt zurzeit nicht im AH; sein Preis ist offen.",
  fe_tipp_unbekannt = "Kein Rezept-Item bekannt: vermutlich beim Lehrer oder aus einer Quest.",
  fe_tipp_vorbehalt = "Nicht eingerechnet: Leveln, Labor und Charakterstufe.",
  be_wert = "%s je Woche",
  be_klein = "Rezepte %s",
  be_wochen = " · %s Wochen",
  be_nichts = "spart nichts",
  be_nichts_klein = "bei heutigen Preisen",
  be_zeile = "%s %d: spart %s je Woche · %d Items",
  be_zeile_nichts = "%s: spart bei heutigen Preisen nichts",
  lo_kopf = "Deine Berufe",
  lo_wer = "Charakter · Beruf",
  lo_rang = "Rang",
  lo_rezepte = "Rezepte",
  lo_punkte = "bringen Pkt.",
  lo_tipp = "orange %d · gelb %d · grün %d · grau %d",
  lo_gelesen = "Berufsfenster gelesen: %s",
  lo_nie = "Berufsfenster noch nicht gelesen",
  lo_kommt = "Die nächsten Schritte zum Leveln (Rezept, Kosten je Punkt) kommen mit dem Paket.",
  lo_leer = "Noch keine Berufe gelesen. Öffne im Spiel einmal das Berufsfenster.",
  kommt_chargen = "Chargen kommen: deine Chargen und Vorschläge für die nächste.",
  kommt_wege = "Kaufen oder herstellen kommt: je Verbrauchsgut der billigste Weg je Woche.",
  beruf_164 = "Schmiedekunst",
  beruf_165 = "Lederverarbeitung",
  beruf_171 = "Alchemie",
  beruf_182 = "Kräuterkunde",
  beruf_185 = "Kochkunst",
  beruf_186 = "Bergbau",
  beruf_197 = "Schneiderei",
  beruf_202 = "Ingenieurskunst",
  beruf_333 = "Verzauberkunst",
  beruf_356 = "Angeln",
  beruf_393 = "Kürschnerei",
  beruf_129 = "Erste Hilfe",
  beruf_40 = "Gifte",
}

local EN = {
  stand = "as of %s",
  sp_produkt = "Product",
  sp_wer = "Who",
  sp_kosten = "Cost",
  sp_erloes = "Net revenue",
  sp_potenzial = "Potential",
  sp_menge = "Qty",
  sp_fehlt = "missing",
  sp_urteil = "Verdict",
  sp_beruf = "Profession",
  sp_farbe = "Colour",
  sp_item = "Item",
  sp_woche = "per week",
  sp_kaufen = "Buy",
  sp_herstellen = "Craft",
  sp_lassen = "Have it crafted",
  sp_farmen = "Farm",
  tipp_sp_kosten = "Own ingredients at what they would bring otherwise, missing ones at the buy price.",
  tipp_sp_erloes = "Model value at the normal price, after AH cut and expected lost fees.",
  tipp_sp_potenzial = "Net revenue minus cost. Not profit as long as nothing is sold.",
  tipp_sp_menge = "Pieces from as many crafts as the free ingredients in storage allow; otherwise from one.",
  tipp_sp_fehlt = "Ingredients you would have to buy at the AH. Vendor goods do not count.",
  tipp_sp_urteil = "\"worth it\" means: potential at least 1 g and 10 % of the cost, regional sell rate at least 25 % and at least one sale per day in the region.",
  u_lohnt = "worth it",
  u_klein = "too small",
  u_nicht = "not worth it",
  u_pruefen = "check price",
  u_offen = "open",
  u_pruefen_voll = "Verdict: check the selling price",
  r_lohnt = "%s more than the ingredients, after AH cut and expected fees.",
  r_kein_preis = "No price or sell rate for the product; check the AH first.",
  r_zutat = "No price for: %s. The potential is open.",
  r_minus = "After AH cut and fees the product would bring %s, the ingredients cost %s.",
  r_klein = "Only %s more than the ingredients; worth it from 1 g and 10 %% of the cost (%s).",
  r_selten = "Sells too rarely: regional sell rate %d %%, %s per day (needed: 25 %% and 1 per day).",
  r_billiger = "Today's cheapest offer (%s) is below the price at which crafting pays (%s each).",
  t_menge = "%d pieces from %d crafts",
  t_lager = "From free ingredients in storage: %d crafts",
  t_fehlt = "To buy at the AH: %d ingredients",
  t_eigen = "Also your own use (supply)",
  t_beruf = "Profession: %s",
  t_wer = "Recipe: %s",
  k_bekannt = "Recipes known",
  k_bekannt_klein = "of your characters",
  k_lager = "Craftable from storage",
  k_lager_klein = "all ingredients are free in storage",
  k_lohnt = "Worth it",
  k_lohnt_klein = "together %s potential",
  k_lohnt_keins = "none by the rule",
  rez_titel = "Recipes · trade",
  rez_fuss = "Best %d by potential · too small %d · not worth it %d · check price %d",
  rez_tipp = "For every recipe one of your characters knows: what does the product bring at the AH, compared with what the ingredients would bring otherwise?",
  rez_leer = "No recipe known yet. Open your profession window once in game.",
  rez_leer_filter = "No recipe matches these filters.",
  f_beruf = "Profession",
  f_charakter = "Character",
  f_zutaten = "Ingredients",
  f_potenzial = "Potential",
  f_alle = "all",
  f_herstellbar = "only craftable",
  f_ueber_null = "over 0",
  f_ab_1 = "from 1g",
  f_ab_5 = "from 5g",
  f_ab_20 = "from 20g",
  f_zweck = "Purpose",
  f_handel = "Trade",
  f_eigen = "Own use",
  sp_beleg = "Evidence",
  tipp_sp_beleg = "Evidence of the cost: measured, estimated or no data.",
  k_plus = "Plus with bought ingredients",
  k_plus_wert = "%s of %s",
  k_plus_klein = "information only, no recommendation",
  k_plus_tipp = "Of %s recipes with complete prices, %s are in the plus with bought ingredients; %s met the hurdle as for processing. Buying ingredients would be a purchase like any other.",
  eig_titel = "Recipes · own use",
  eig_tipp = "Only products from your supply catalogue (versorgung.toml). What a way costs per week is under \"Buy or craft\".",
  eig_leer = "No recipe for a consumable from your catalogue matches these filters.",
  eig_fuss = "With bought ingredients: information only, no recommendation",
  sp_herstellung = "Crafting",
  sp_ahkauf = "AH buy",
  sp_ersparnis = "Saving",
  sp_aktion = "Action",
  tipp_sp_herstellung = "Per piece: own ingredients at what they would bring otherwise, missing ones at the buy price.",
  tipp_sp_ahkauf = "Per piece bought ready-made: vendor, checked order book or minimum price of the price file.",
  tipp_sp_ersparnis = "AH buy minus crafting, per piece.",
  e_herstellen = "Craft",
  e_kaufen = "Buy",
  e_gebunden = "bound",
  e_spart = "Crafting it yourself saves %s each compared with buying at the AH.",
  e_billiger = "At the AH it costs %s less each than the ingredients would otherwise bring or cost.",
  e_nicht_fertig = "You cannot buy it ready-made (bound or not at the AH right now).",
  e_kein_preis = "A price for the ingredients is missing.",
  lokal_titel = "Recipes",
  lokal_info = "%d recipes on %d characters, from the profession windows read so far",
  lokal_info2 = "Colour: the skill the recipe gives when crafted. Cost, revenue and verdict come with the data package.",
  lokal_tipp = "%s: %s",
  k_offen = "Open batches",
  k_offen_klein = "of %d started",
  k_gebunden = "Tied up in the rest",
  k_gebunden_klein = "%d pieces not sold yet",
  k_ueberschuss = "Money surplus so far",
  k_ueberschuss_klein = "from %d batches with sales",
  k_ueberschuss_keine = "no batch with sales yet",
  ch_eigene = "Your batches",
  ch_eigene_stand = "Sales from TSM accounting",
  ch_naechste = "Start a batch",
  ch_produkte = "%d products you sell yourself",
  ch_anlegen = "Start a batch on the web page.",
  ch_leer_eigene = "No batch started yet.",
  ch_einsatz = "Input",
  ch_erloes = "Revenue so far",
  ch_stand = "Status",
  ch_datum = "Date",
  ch_verkauft = "sold",
  ch_mitte = "Mid price",
  ch_bestand = "Stock",
  ch_aus_lager = "from stock",
  ch_vorschlag = "Suggestion",
  tipp_ch_einsatz = "What the ingredients were worth when started: own ones at what they would have brought, plus purchases.",
  tipp_ch_erloes = "Net from TSM accounting, sold after the start.",
  tipp_ch_aus_lager = "Crafts from free ingredients without buying at the AH.",
  tipp_ch_potenzial = "One more piece: more than selling the ingredients, after AH cut and expected fees.",
  tipp_ch_vorschlag = "Crafts for the next batch.",
  s_offen = "open",
  s_teilweise = "partly sold",
  s_verkauft = "sold",
  s_storniert = "cancelled",
  s_teilweise_voll = "Status: partly sold",
  ch_tipp = "Batch %d: %d pieces, %d sold",
  ch_tipp_einsatz = "Input when started %s",
  ch_tipp_erwartet = "Expected: %s more than selling the ingredients",
  ch_tipp_erloes = "Revenue %s · surplus %s",
  ch_tipp_gebunden = "Tied up in the rest %s",
  pr_tipp_absatz = "Sold yourself: %d pieces (%s per week)",
  pr_tipp_mitte = "Middle of your sale prices: %s each",
  pr_tipp_bestand = "In storage and auctions %d · from free ingredients %d crafts",
  pr_tipp_potenzial = "One more piece: %s more than selling the ingredients",
  pr_tipp_vorschlag = "Suggestion: %d crafts, start small",
  pr_tipp_kein = "No suggestion right now: your stock covers a week of sales.",
  ch_leer = "No craftable product with at least three of your own AH sales yet.",
  wege_titel = "Buy or craft · per week",
  wege_stunde = "Your hour %s",
  wege_stunde_offen = "Your hour: not rated yet",
  wege_info2 = "Cost per week; time rated with the value of your hour. ~ estimated, grey assumed (never recommended).",
  wege_leer = "No supply with weekly usage yet; usage comes from your profile (Lists).",
  wege_fuss = "%d supplies",
  farm_radar = "Farm radar: what an hour brings at each place ›",
  w_kaufen = "Buy",
  w_herstellen = "Craft",
  w_lassen = "Have it crafted",
  w_farmen = "Farm",
  w_offen = "open",
  weg_k = "Buy",
  weg_h = "Craft",
  weg_l = "Have it crafted",
  weg_f = "Farm",
  b_g = "measured",
  b_s = "estimated",
  b_v = "assumed",
  gebunden = "bound",
  minuten = "%d min",
  t_woche = "Usage %s per week",
  t_weg = "%s: %s per week (%s)",
  t_weg_zeit = "%s: %s time per week, rated %s (%s)",
  t_weg_ohne = "%s: no figure (%s)",
  t_urteil = "Verdict: the cheapest way with figures that are not assumed.",
  lv_titel = "Levelling steps",
  lv_kopf = "%s · %s %d/%d",
  lv_jetzt = " (now %d)",
  lv_wer = "Who",
  lv_skill = "Skill",
  lv_farbe = "Colour",
  lv_lernen = "Learn",
  lv_mal = "Crafts",
  lv_punkt = "per point",
  lv_summe = "Total about %s (%s to %s) · about %d crafts",
  lv_summe_eins = "Total about %s · about %d crafts",
  lv_summe_null = "Nothing to buy · about %d crafts",
  lv_mehr = " · %d more steps",
  lv_info = "%d professions below their maximum",
  lv_tipp_luecke = "For %d skill points from %d there is no reachable recipe with prices.",
  lv_tipp_neu = "To learn: %d recipes (cost included).",
  lv_tipp_farbe = "Skill colour is only a chance, not a guaranteed point.",
  lv_tipp_schritt = "Skill %d to %d: craft about %d ×, %s per point",
  lv_tipp_lernen = "Learn: %s, %s",
  l_bekannt = "known",
  l_lehrer = "trainer",
  l_haendler = "vendor",
  l_ah = "AH",
  f_orange = "orange",
  f_gelb = "yellow",
  f_gruen = "green",
  f_grau = "grey",
  fe_kopf = "Recipes you are missing",
  fe_rezept = "Recipe",
  fe_spart = "Saving per week",
  fe_preis = "Recipe price",
  fe_wochen = "paid off in weeks",
  tipp_fe_beruf = "Profession and the skill needed.",
  tipp_fe_spart = "Buy price minus ingredients, each, times usage per week.",
  tipp_fe_preis = "The recipe item at the AH.",
  tipp_fe_wochen = "Recipe price divided by the saving per week.",
  fe_nicht = "not on AH",
  fe_unbekannt = "trainer?",
  fe_leer = "No supply whose recipe you are missing.",
  fe_tipp_produkt = "Product: %s",
  fe_tipp_beruf = "%s, skill %d",
  fe_tipp_spart = "Usage %s per week, saves %s each",
  fe_tipp_ohne = "No price for %d ingredients; the saving is open.",
  fe_tipp_nicht = "The recipe is not on the AH right now; its price is open.",
  fe_tipp_unbekannt = "No recipe item known: probably from a trainer or a quest.",
  fe_tipp_vorbehalt = "Not included: levelling, a lab and character level.",
  be_wert = "%s per week",
  be_klein = "recipes %s",
  be_wochen = " · %s weeks",
  be_nichts = "saves nothing",
  be_nichts_klein = "at today's prices",
  be_zeile = "%s %d: saves %s per week · %d items",
  be_zeile_nichts = "%s: saves nothing at today's prices",
  lo_kopf = "Your professions",
  lo_wer = "Character · profession",
  lo_rang = "Rank",
  lo_rezepte = "Recipes",
  lo_punkte = "give points",
  lo_tipp = "orange %d · yellow %d · green %d · grey %d",
  lo_gelesen = "Profession window read: %s",
  lo_nie = "Profession window not read yet",
  lo_kommt = "The next levelling steps (recipe, cost per point) come with the data package.",
  lo_leer = "No professions read yet. Open your profession window once in game.",
  kommt_chargen = "Batches are coming: your batches and suggestions for the next one.",
  kommt_wege = "Buy or craft is coming: the cheapest way per week for each supply.",
  beruf_164 = "Blacksmithing",
  beruf_165 = "Leatherworking",
  beruf_171 = "Alchemy",
  beruf_182 = "Herbalism",
  beruf_185 = "Cooking",
  beruf_186 = "Mining",
  beruf_197 = "Tailoring",
  beruf_202 = "Engineering",
  beruf_333 = "Enchanting",
  beruf_356 = "Fishing",
  beruf_393 = "Skinning",
  beruf_129 = "First Aid",
  beruf_40 = "Poisons",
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

-- Spalten je Tabelle wie die Seite: { Titel, Art, Breite, geldart, weg, tipp }; die Itemspalte (ohne Breite) nimmt den Rest.
-- Breiten fuer Englisch mit 6,5 px je Zeichen ("Herstellen lassen" 110 px, "Ersparnis je Woche" 118 px).
local PLAN = {
  rezepte = {
    { "sp_produkt", "item" },
    { "sp_kosten", "geld", 76, tipp = "tipp_sp_kosten" },
    { "sp_erloes", "geld", 108, tipp = "tipp_sp_erloes" },
    { "sp_potenzial", "geld", 76, tipp = "tipp_sp_potenzial" },
    { "sp_menge", "zahl", 40, tipp = "tipp_sp_menge" },
    { "sp_fehlt", "zahl", 48, tipp = "tipp_sp_fehlt" },
    { "sp_urteil", "text", 84, tipp = "tipp_sp_urteil" },
  },
  -- wie rezepte, mit der Spalte Beleg (prodRezepte.items[].bl; nur gebaut, wenn das Paket sie hat)
  rezepte_bl = {
    { "sp_produkt", "item" },
    { "sp_kosten", "geld", 76, tipp = "tipp_sp_kosten" },
    { "sp_erloes", "geld", 108, tipp = "tipp_sp_erloes" },
    { "sp_potenzial", "geld", 76, tipp = "tipp_sp_potenzial" },
    { "sp_menge", "zahl", 40, tipp = "tipp_sp_menge" },
    { "sp_fehlt", "zahl", 48, tipp = "tipp_sp_fehlt" },
    { "sp_urteil", "text", 84, tipp = "tipp_sp_urteil" },
    { "sp_beleg", "zustand", 16, kompakt = true, tipp = "tipp_sp_beleg" },
  },
  -- Zweck Eigenbedarf (prodRezepte.eigen): Herstellung gegen AH-Kauf je Stueck
  eigen = {
    { "sp_produkt", "item" },
    { "sp_herstellung", "geld", 80, tipp = "tipp_sp_herstellung" },
    { "sp_ahkauf", "geld", 80, tipp = "tipp_sp_ahkauf" },
    { "sp_ersparnis", "geld", 80, tipp = "tipp_sp_ersparnis" },
    { "sp_aktion", "aktion", 92 },
    { "sp_beleg", "zustand", 16, kompakt = true, tipp = "tipp_sp_beleg" },
  },
  lokal = {
    { "sp_item", "item" },
    { "sp_wer", "text", 120 },
    { "sp_beruf", "text", 120 },
    { "sp_farbe", "text", 70 },
  },
  chargen = {
    { "sp_produkt", "item" },
    { "sp_menge", "zahl", 40 },
    { "ch_einsatz", "geld", 76, tipp = "tipp_ch_einsatz" },
    { "ch_erloes", "geld", 96, tipp = "tipp_ch_erloes" },
    { "ch_stand", "text", 76 },
    { "ch_datum", "text", 48 },
  },
  produkte = {
    { "sp_produkt", "item" },
    { "ch_verkauft", "zahl", 52 },
    { "sp_woche", "zahl", 56 },
    { "ch_mitte", "geld", 76 },
    { "ch_bestand", "zahl", 52 },
    { "ch_aus_lager", "zahl", 68, tipp = "tipp_ch_aus_lager" },
    { "sp_potenzial", "geld", 76, tipp = "tipp_ch_potenzial" },
    { "ch_vorschlag", "zahl", 68, tipp = "tipp_ch_vorschlag" },
  },
  wege = {
    { "sp_item", "item" },
    { "sp_woche", "zahl", 56 },
    { "sp_kaufen", "geld", 80 },
    { "sp_herstellen", "geld", 80 },
    { "sp_lassen", "geld", 112 },
    { "sp_farmen", "geld", 80 },
    { "sp_urteil", "text", 112 },
  },
  fehlt = {
    { "fe_rezept", "item" },
    { "sp_beruf", "text", 120, tipp = "tipp_fe_beruf" },
    { "fe_spart", "geld", 118, tipp = "tipp_fe_spart" },
    { "fe_preis", "geld", 84, tipp = "tipp_fe_preis" },
    { "fe_wochen", "zahl", 112, tipp = "tipp_fe_wochen" },
  },
  lernen = {
    { "fe_rezept", "item" },
    { "lv_wer", "text", 110, weg = 1 },
    { "lv_skill", "text", 64 },
    { "lv_farbe", "text", 88 },
    { "lv_lernen", "text", 60 },
    { "lv_mal", "zahl", 40 },
    { "lv_punkt", "geld", 76 },
  },
  berufe = {
    { "lo_wer", "text" },
    { "lo_rang", "text", 64 },
    { "lo_rezepte", "zahl", 60 },
    { "lo_punkte", "zahl", 90 },
  },
}

-- ---------------------------------------------------------------------------
-- Zustand (nur fuer diese Sitzung) und kleine Helfer
-- ---------------------------------------------------------------------------

local wahl = { zweck = "handel", beruf = "alle", charakter = "alle", zutaten = "alle", potenzial = "alle" }
local BELEG = { g = "gemessen", s = "geschätzt", k = "keine Daten" }   -- prodRezepte bl
local neuGefiltert = false
local lokalCache = { zeichen = nil }

local function Flaeche()
  if RH.Grob and type(RH.Grob.Flaeche) == "function" then
    local ok, w, h = pcall(RH.Grob.Flaeche)
    if ok and tonumber(w) and tonumber(h) then
      return tonumber(w), tonumber(h)
    end
  end
  return FLAECHE_W, FLAECHE_H
end

-- Betrag (Geldregel: GB.Geld) oder nil (die Tabelle zeigt dann "-").
local function Betrag(k)
  return tonumber(k)
end

local function Komma(x)
  x = tonumber(x)
  if not x then
    return "-"
  end
  if x == math.floor(x) then
    return GB.Zahl(x)
  end
  return GB.Zahl(x, 1)
end

local function Stand()
  local erzeugt = tonumber(GB.Daten("erzeugt")) or 0
  if erzeugt > 0 then
    return TF("stand", GB.Wann(erzeugt))
  end
  return ""
end

-- Name eines Berufs: aus der Kennung der Fertigkeit (sprachunabhaengig), sonst der mitgelieferte Name.
local function Beruf(linie, name)
  local l = tonumber(linie)
  if l and texte["beruf_" .. l] then
    return T("beruf_" .. l)
  end
  if type(name) == "string" and name ~= "" then
    return name
  end
  return "?"
end

local function BerufSymbol(linie)
  local s = BERUF_SYMBOL[tonumber(linie) or 0]
  if s then
    return "beruf_" .. s
  end
  return nil
end

local function Farbwort(f)
  local k = FARBE[tostring(f or "")]
  if not k then
    return ""
  end
  return GB.Farbig(FARBE_WERT[k], T("f_" .. k))
end

local function Namen(liste)
  local n = {}
  if type(liste) == "table" then
    for i = 1, #liste do
      if type(liste[i]) == "string" then
        table.insert(n, liste[i])
      end
    end
  end
  return n
end

-- Alle Charaktere des Kontos aus Berufe.lua (RobsHandelDB.berufe): Rezepte je Produkt und Raenge je Beruf.
-- Neu gezaehlt nur, wenn sich eine Lesezeit geaendert hat.
local function Lokal()
  local db = RobsHandelDB
  local roh = {}
  if type(db) == "table" and type(db.berufe) == "table" then
    roh = db.berufe
  end
  local namen, zeichen = {}, {}
  for name, b in pairs(roh) do
    if type(name) == "string" and type(b) == "table" then
      table.insert(namen, name)
    end
  end
  table.sort(namen)
  for i = 1, #namen do
    table.insert(zeichen, namen[i])
    for beruf, e in pairs(roh[namen[i]]) do
      if type(e) == "table" then
        table.insert(zeichen, tostring(beruf) .. tostring(e.rzeit) .. "/" .. tostring(e.zeit) .. "/" .. tostring(e.rang))
      end
    end
  end
  local s = table.concat(zeichen, "|")
  if lokalCache.zeichen == s and lokalCache.rezepte then
    return lokalCache
  end
  local produkte, rezepte, berufe, chars = {}, {}, {}, {}
  for i = 1, #namen do
    local name = namen[i]
    local mit = false
    for beruf, e in pairs(roh[name]) do
      if type(beruf) == "string" and type(e) == "table" then
        local zahl = { orange = 0, gelb = 0, gruen = 0, grau = 0 }
        local n = 0
        local liste = type(e.rezepte) == "table" and e.rezepte or {}
        for j = 1, #liste do
          local r = liste[j]
          local id = type(r) == "table" and tonumber(r.item)
          if id then
            n = n + 1
            local f = FARBE[tostring(r.farbe or "")]
            if f then
              zahl[f] = zahl[f] + 1
            end
            local x = produkte[id]
            if not x then
              x = { id = id, rezept = type(r.name) == "string" and r.name or "", beruf = beruf, linie = e.linie, wer = {}, farbe = nil }
              produkte[id] = x
              table.insert(rezepte, x)
            end
            if not x.wer[name] then
              x.wer[name] = true
              table.insert(x.wer, name)
            end
            if f and (not x.farbe or FARBE_RANG[f] < FARBE_RANG[x.farbe]) then
              x.farbe = f
            end
          end
        end
        if n > 0 then
          mit = true
        end
        if tonumber(e.rang) or n > 0 then
          table.insert(berufe, { c = name, beruf = beruf, linie = e.linie, rang = tonumber(e.rang), max = tonumber(e.max), n = n, zahl = zahl,
                                 rzeit = tonumber(e.rzeit) })
        end
      end
    end
    if mit then
      table.insert(chars, name)
    end
  end
  table.sort(rezepte, function(a, b)
    if a.beruf ~= b.beruf then
      return a.beruf < b.beruf
    end
    if a.rezept ~= b.rezept then
      return a.rezept < b.rezept
    end
    return a.id < b.id
  end)
  table.sort(berufe, function(a, b)
    if a.c ~= b.c then
      return a.c < b.c
    end
    return a.beruf < b.beruf
  end)
  lokalCache = { zeichen = s, rezepte = rezepte, berufe = berufe, chars = chars }
  return lokalCache
end

-- Rang eines Charakters in einem Beruf laut Berufe.lua (fuer "jetzt N" in den Lernschritten), sonst nil.
local function LokalerRang(c, linie, name)
  local b = Lokal().berufe
  for i = 1, #b do
    local x = b[i]
    if x.c == c and ((tonumber(linie) and tonumber(x.linie) == tonumber(linie)) or x.beruf == name) then
      return x.rang
    end
  end
  return nil
end

-- Schluessel eines Berufs fuer den Filter: die Kennung der Fertigkeit, sonst der Name.
local function BerufSchluessel(x)
  if tonumber(x.l) then
    return tostring(tonumber(x.l))
  end
  return tostring(x.b or "?")
end

-- Freiwillige Felder von prodRezepte (doku\Spielfenster-Exportfelder-2026-12-03.md, Teil E): Beleg je Rezept und Eigenbedarf.
local function MitBeleg()
  local d = GB.Daten("prodRezepte")
  for _, x in ipairs(type(d) == "table" and type(d.items) == "table" and d.items or {}) do
    if type(x) == "table" and BELEG[tostring(x.bl or "")] then
      return true
    end
  end
  return false
end

local function Eigen()
  local d = GB.Daten("prodRezepte")
  if type(d) == "table" and type(d.eigen) == "table" then
    return d.eigen
  end
  return nil
end

local function BelegZelle(bl)
  local b = BELEG[tostring(bl or "")]
  if b then
    return { beleg = b }
  end
  return nil
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal)
-- ---------------------------------------------------------------------------

local function BaueSpalten(plan)
  local spalten = {}
  for i, s in ipairs(plan) do
    local tipp = nil
    if s.tipp then
      tipp = T(s.tipp)
    end
    spalten[i] = { titel = T(s[1]), art = s[2], breite = s[3], geldart = s.geldart, weg = s.weg, tipp = tipp, kompakt = s.kompakt }
  end
  return spalten
end

local function BaueKarteMitTabelle(p, titel, plan, w)
  local k = GB.BaueKarte(p, titel, "", { breite = w, hoehe = GB.KartenHoehe(TAB_RAND + ZEILE_HOCH) })
  local x, y, iw = GB.KartenInnen(k)
  k.tab = GB.BaueTabelle(k, BaueSpalten(PLAN[plan]), { breite = iw, zeilen = ZEILEN_MAX, hoehe = ZEILE_HOCH, itemMin = ITEM_MIN, fussUnten = true })
  k.tab:SetPoint("TOPLEFT", k, "TOPLEFT", x, y)
  return k
end

-- Filter fuer Rezepte (wie die Seite: Beruf, Charakter, Zutaten, Potenzial); Berufe und Charaktere aus dem Paket (aendert sich erst mit /reload).
local function BaueFilter(p)
  local function Klick(gruppe, w)
    if wahl[gruppe] ~= w then
      wahl[gruppe] = w
      neuGefiltert = true
    end
    if gruppe == "zweck" and w == "eigen" then
      wahl.potenzial = "alle"           -- wie die Seite: Eigenbedarf ohne Potenzial-Filter
    end
    RH.GrobZeichne()
  end
  local d = GB.Daten("prodRezepte")
  local items = type(d) == "table" and type(d.items) == "table" and d.items or {}
  local berufe, chars, da = {}, {}, {}
  for _, x in ipairs(items) do
    if type(x) == "table" then
      local b = BerufSchluessel(x)
      if not da["b" .. b] and #berufe < BERUFE_MAX then
        da["b" .. b] = true
        table.insert(berufe, { b, Beruf(x.l, x.b), BerufSymbol(x.l) })
      end
      for _, n in ipairs(Namen(x.wer)) do
        if not da["c" .. n] then
          da["c" .. n] = true
          table.insert(chars, n)
        end
      end
    end
  end
  table.sort(chars)
  while #chars > CHARAKTERE_MAX do
    table.remove(chars)
  end
  local gruppen = {}
  if Eigen() then
    table.insert(gruppen, { "zweck", T("f_zweck"), wahl = { { "handel", T("f_handel") }, { "eigen", T("f_eigen") } } })
  end
  if #berufe > 1 then
    local w = { { "alle", T("f_alle") } }
    for _, b in ipairs(berufe) do
      table.insert(w, { b[1], b[2], symbol = b[3] })
    end
    table.insert(gruppen, { "beruf", T("f_beruf"), wahl = w })
  end
  if #chars > 1 then
    local w = { { "alle", T("f_alle") } }
    for _, n in ipairs(chars) do
      table.insert(w, { n, n })
    end
    table.insert(gruppen, { "charakter", T("f_charakter"), wahl = w })
  end
  table.insert(gruppen, { "zutaten", T("f_zutaten"), wahl = { { "alle", T("f_alle") }, { "herstellbar", T("f_herstellbar") } } })
  local m = {}
  for _, x in ipairs(MINDEST) do
    table.insert(m, { x[1], T(x[2]) })
  end
  table.insert(gruppen, { "potenzial", T("f_potenzial"), wahl = m })
  p.filter = {}
  for i, g in ipairs(gruppen) do
    p.filter[i] = GB.BaueFilterLeiste(p, { g }, Klick)
    p.filter[i].gruppe = g[1]
    p.filter[i]:Hide()
  end
end

local function BaueProduktion(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  local w, h = Flaeche()
  p.breite, p.hoehe = w, h
  p.reihe = GB.BaueKachelReihe(p, 4, w, { bezug = p, punkt = "TOPLEFT", x = 0, y = 0 })
  BaueFilter(p)
  p.karten = {
    rezepte = BaueKarteMitTabelle(p, T("rez_titel"), MitBeleg() and "rezepte_bl" or "rezepte", w),
    lokal = BaueKarteMitTabelle(p, T("lokal_titel"), "lokal", w),
    chargen = BaueKarteMitTabelle(p, T("ch_eigene"), "chargen", w),
    produkte = BaueKarteMitTabelle(p, T("ch_naechste"), "produkte", w),
    wege = BaueKarteMitTabelle(p, T("wege_titel"), "wege", w),
    fehlt = BaueKarteMitTabelle(p, T("fe_kopf"), "fehlt", w),
    lernen = BaueKarteMitTabelle(p, T("lv_titel"), "lernen", w),
    berufe = BaueKarteMitTabelle(p, T("lo_kopf"), "berufe", w),
  }
  if Eigen() then
    p.karten.eigen = BaueKarteMitTabelle(p, T("eig_titel"), "eigen", w)
  end
  -- Verweis unter "Kaufen oder herstellen" (wie die Seite): Farm-Radar unter Aktivitaeten
  p.radar = CreateFrame("Button", nil, p)
  p.radar:SetSize(w, VERWEIS_HOCH)
  p.radar.text = p.radar:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  GB.SetzeFarbe(p.radar.text, GB.BLAU)
  p.radar.text:SetPoint("LEFT", p.radar, "LEFT", 0, 0)
  p.radar.text:SetText(T("farm_radar"))
  p.radar:SetScript("OnClick", function()
    if RH.Grob and type(RH.Grob.Springe) == "function" then
      RH.Sicher("GROB Produktion Sprung", RH.Grob.Springe, "aktivitaeten", "farm_radar")
    end
  end)
  p.radar:Hide()
  -- ohne Paket: ein ruhiger Satz ("kommt")
  p.kommt = GB.BaueText(p, "GameFontHighlight")
  GB.SetzeFarbe(p.kommt, GB.WEISS)
  p.kommt:SetPoint("TOPLEFT", p, "TOPLEFT", 4, -8)
  p.kommt:SetWidth(w - 8)
  p.leer = GB.BaueLeer(p)
  p.leer:SetPoint("TOPLEFT", p.kommt, "BOTTOMLEFT", 0, -8)
  p.leer:SetWidth(w - 8)
  return p
end

-- ---------------------------------------------------------------------------
-- Zeichnen: Lage der Bloecke
-- ---------------------------------------------------------------------------

-- Die Filterleisten fliessen in Zeilen; gibt die belegte Hoehe zurueck (0 ohne Filter).
local function LegeFilter(p, zeigen, oben)
  local x, zeile = 0, 0
  for _, f in ipairs(p.filter) do
    if zeigen and (wahl.zweck ~= "eigen" or f.gruppe == "zweck") then   -- Eigenbedarf: nur der Zweck (die Zeilen kennen Beruf und Zutaten nicht)
      local fw = GB.FuelleFilterLeiste(f, wahl)
      if x > 0 and x + FILTER_ABSTAND + fw > p.breite then
        zeile = zeile + 1
        x = 0
      end
      if x > 0 then
        x = x + FILTER_ABSTAND
      end
      f:ClearAllPoints()
      f:SetPoint("TOPLEFT", p, "TOPLEFT", x, -oben - zeile * (FILTER_HOCH + FILTER_LUECKE))
      f:Show()
      x = x + fw
    else
      f:Hide()
    end
  end
  if not zeigen then
    return 0
  end
  return (zeile + 1) * FILTER_HOCH + zeile * FILTER_LUECKE
end

-- Kacheln oben (hoechstens drei); gibt die belegte Hoehe mit Abstand zurueck.
local function LegeKacheln(p, liste)
  local n = GB.FuelleKachelReihe(p.reihe, liste or {}, { breite = p.breite })
  if n > 0 then
    return p.reihe.hoehe + GB.KARTE_ABSTAND
  end
  return 0
end

-- Zeilen, die in eine Karte mit Tabelle von `hoehe` px passen.
local function ZeilenFuer(hoehe)
  return math.max(1, math.min(ZEILEN_MAX, math.floor((hoehe - GB.KartenHoehe(TAB_RAND)) / ZEILE_HOCH)))
end

local function HoeheFuer(zeilen)
  return GB.KartenHoehe(TAB_RAND + zeilen * ZEILE_HOCH)
end

-- Eine Karte an `oben` legen, fuellen und ihre Tabelle zeigen. o = { hoehe, verweis, tipp, zeilen, leer, fuss }.
local function ZeigeKarte(p, k, oben, o, zeilen)
  k:ClearAllPoints()
  k:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -oben)
  GB.FuelleKarte(k, { hoehe = o.hoehe, verweis = o.verweis or "", tipp = o.tipp })
  local f = { zeilen = o.zeilen, leer = o.leer, fuss = o.fuss }
  if neuGefiltert then
    f.seite = 1
  end
  return GB.FuelleTabelle(k.tab, zeilen, f)
end

local function Verstecke(p, ausser)
  for name, k in pairs(p.karten) do
    if not (ausser and ausser[name]) then
      k:Hide()
    end
  end
  p.radar:Hide()
  p.kommt:Hide()
  p.leer:Hide()
end

local function Kommt(p, text)
  Verstecke(p)
  LegeKacheln(p, nil)
  LegeFilter(p, false, 0)
  p.kommt:SetText(text)
  p.kommt:Show()
  p.leer:SetText(L["kommt_hinweis"])
  p.leer:Show()
  return true
end

-- ---------------------------------------------------------------------------
-- Reiter "Rezepte"
-- ---------------------------------------------------------------------------

local function RezeptGrund(x)
  local r = tostring(x.r or "")
  local u = tostring(x.u or "")
  if u == "lohnt" then
    return TF("r_lohnt", GB.Geld(tonumber(x.p) or 0))
  elseif r == "kein_preis" then
    return T("r_kein_preis")
  elseif r == "zutat" then
    return TF("r_zutat", table.concat(Namen(x.ohne), ", "))
  elseif r == "minus" then
    return TF("r_minus", GB.Geld(tonumber(x.e) or 0), GB.Geld(tonumber(x.k) or 0))
  elseif r == "klein" then
    return TF("r_klein", GB.Geld(tonumber(x.p) or 0), GB.Geld(tonumber(x.gr) or 0))
  elseif r == "selten" then
    return TF("r_selten", tonumber(x.vq) or 0, Komma(x.vpt))
  elseif r == "billiger" then
    return TF("r_billiger", GB.GeldGenau(tonumber(x.min) or 0), GB.GeldGenau(tonumber(x.ab) or 0))   -- AH-Preis und Schwelle: genau
  end
  return ""
end

local function RezeptTipp(x)
  local z = { RezeptGrund(x) }
  if tostring(x.u or "") == "pruefen" then
    table.insert(z, T("u_pruefen_voll"))
  end
  if (tonumber(x.n) or 1) > 1 or (tonumber(x.m) or 1) > 1 then
    table.insert(z, TF("t_menge", tonumber(x.n) or 1, tonumber(x.m) or 1))
  end
  if (tonumber(x.al) or 0) > 0 then
    table.insert(z, TF("t_lager", tonumber(x.al)))
  end
  if (tonumber(x.f) or 0) > 0 then
    table.insert(z, TF("t_fehlt", tonumber(x.f)))
  end
  if x.eig then
    table.insert(z, T("t_eigen"))
  end
  table.insert(z, TF("t_beruf", Beruf(x.l, x.b)))
  local wer = Namen(x.wer)
  if #wer > 0 then
    table.insert(z, TF("t_wer", table.concat(wer, ", ")))
  end
  return z
end

local function RezeptPasst(x)
  if wahl.beruf ~= "alle" and BerufSchluessel(x) ~= wahl.beruf then
    return false
  end
  if wahl.charakter ~= "alle" then
    local drin = false
    for _, n in ipairs(Namen(x.wer)) do
      drin = drin or n == wahl.charakter
    end
    if not drin then
      return false
    end
  end
  if wahl.zutaten == "herstellbar" and ((tonumber(x.f) or 0) > 0 or tostring(x.u or "") == "offen") then
    return false
  end
  if wahl.potenzial ~= "alle" then
    local pot = tonumber(x.p)
    local grenze = (tonumber(wahl.potenzial) or 0) * G
    if not pot or (grenze <= 0 and pot <= 0) or (grenze > 0 and pot < grenze) then
      return false
    end
  end
  return true
end

local function Gefiltert()
  return wahl.beruf ~= "alle" or wahl.charakter ~= "alle" or wahl.zutaten ~= "alle" or wahl.potenzial ~= "alle"
end

-- Kachel "Mit gekauften Zutaten im Plus" (plus/plusVon/plusHuerde; nur Auskunft) und der Satz dazu; nil ohne die Felder.
local function PlusKachel(d)
  local von = tonumber(d.plusVon)
  if not von then
    return nil, nil
  end
  local plus, huerde = tonumber(d.plus) or 0, tonumber(d.plusHuerde) or 0
  local tipp = TF("k_plus_tipp", GB.Zahl(von), GB.Zahl(plus), GB.Zahl(huerde))
  return { titel = T("k_plus"), wert = TF("k_plus_wert", GB.Zahl(plus), GB.Zahl(von)), klein = T("k_plus_klein"), farbe = "gelb", tipp = tipp }, tipp
end

-- Zweck Eigenbedarf (wie _rezepte_zeilen_eigen der Seite): Herstellung gegen AH-Kauf je Stueck, Aktion mit Grund im Tooltip.
local function EigenZeilen(eigen)
  local zeilen = {}
  for _, x in ipairs(eigen) do
    local id = type(x) == "table" and tonumber(x.id)
    if id then
      local hs, kp = tonumber(x.hs), tonumber(x.kp)
      local ersparnis = nil
      if hs and kp then
        ersparnis = kp - hs
      end
      local aktion, grund
      if not hs then
        aktion, grund = { wort = GB.Beleg("keine Daten") }, T("e_kein_preis")
      elseif not kp then
        aktion, grund = { wort = T("e_herstellen"), symbol = "aktion_herstellen" }, T("e_nicht_fertig")
      elseif ersparnis > 0 then
        aktion, grund = { wort = T("e_herstellen"), symbol = "aktion_herstellen" }, TF("e_spart", GB.Geld(ersparnis))
      else
        aktion, grund = { wort = T("e_kaufen"), symbol = "aktion_kaufen" }, TF("e_billiger", GB.Geld(-ersparnis))
      end
      local ah = kp
      if not kp then
        if x.gb then
          ah = GB.Farbig(GB.GRAU, T("e_gebunden"))
        else
          ah = GB.Beleg("keine Daten")
        end
      end
      table.insert(zeilen, { zellen = { { item = id, name = x.name, q = x.q }, hs, ah, ersparnis, aktion, BelegZelle(x.bl) }, tipp = { grund }, item = id })
    end
  end
  return zeilen
end

local function ZeichneRezepte(p, d)
  local eigen = wahl.zweck == "eigen" and Eigen() and p.karten.eigen
  if eigen then
    Verstecke(p, { eigen = true })
  else
    Verstecke(p, { rezepte = true })
  end
  local zahl = type(d.zahl) == "table" and d.zahl or {}
  local items = type(d.items) == "table" and d.items or {}
  local lohnt = tonumber(zahl.lohnt) or 0
  local lohntK = { titel = T("k_lohnt"), wert = GB.Zahl(lohnt), klein = T("k_lohnt_keins") }
  if lohnt > 0 then
    lohntK.klein, lohntK.farbe = TF("k_lohnt_klein", GB.Kurz(tonumber(d.lohntSumme) or 0)), "gruen"
  end
  local plusK, plusTipp = PlusKachel(d)
  local oben = LegeKacheln(p, {
    { titel = T("k_bekannt"), wert = GB.Zahl(tonumber(d.anzahl) or #items), klein = T("k_bekannt_klein"), symbol = "taetigkeit_herstellen" },
    { titel = T("k_lager"), wert = GB.Zahl(tonumber(d.ausLager) or 0), klein = T("k_lager_klein") },
    lohntK,
    plusK,
  })
  oben = oben + LegeFilter(p, true, oben) + GB.KARTE_ABSTAND
  if eigen then
    local hoehe = p.hoehe - oben
    local fuss = ""
    local tipp = T("eig_tipp")
    if plusTipp then
      fuss = GB.Farbig(GB.GRAU, T("eig_fuss"))
      tipp = tipp .. "\n" .. T("eig_fuss") .. ": " .. plusTipp
    end
    local ok = ZeigeKarte(p, p.karten.eigen, oben, { hoehe = hoehe, verweis = Stand(), tipp = tipp, zeilen = ZeilenFuer(hoehe), leer = T("eig_leer"),
                                                     fuss = fuss }, EigenZeilen(Eigen()))
    neuGefiltert = false
    return ok
  end
  local zeilen = {}
  for _, x in ipairs(items) do
    if type(x) == "table" and tonumber(x.id) and RezeptPasst(x) then
      local u = tostring(x.u or "offen")
      local menge = tonumber(x.n)
      local fehlt = tonumber(x.f)
      table.insert(zeilen, { zellen = { { item = tonumber(x.id), name = x.name, q = x.q }, Betrag(x.k), Betrag(x.e), Betrag(x.p), menge, fehlt,
                                        { text = T("u_" .. u), farbe = URTEIL_FARBE[u] }, BelegZelle(x.bl) },
                             tipp = RezeptTipp(x), item = tonumber(x.id) })
    end
  end
  local hoehe = p.hoehe - oben
  local leer = T("rez_leer")
  if Gefiltert() then
    leer = T("rez_leer_filter")
  end
  local fuss = GB.Farbig(GB.GRAU, TF("rez_fuss", #items, tonumber(zahl.klein) or 0, tonumber(zahl.nicht) or 0, tonumber(zahl.pruefen) or 0))
  local tipp = T("rez_tipp") .. "\n" .. T("tipp_sp_urteil")
  if plusTipp then
    tipp = tipp .. "\n" .. T("eig_fuss") .. ": " .. plusTipp
  end
  local ok = ZeigeKarte(p, p.karten.rezepte, oben, { hoehe = hoehe, verweis = Stand(), tipp = tipp,
                                                     zeilen = ZeilenFuer(hoehe), leer = leer, fuss = fuss }, zeilen)
  neuGefiltert = false
  return ok
end

-- Ohne Paket: was Berufe.lua weiss (wer kann welches Rezept, Farbe).
local function ZeichneRezepteLokal(p)
  Verstecke(p, { lokal = true })
  LegeKacheln(p, nil)
  LegeFilter(p, false, 0)
  local a = Lokal()
  local zeilen = {}
  for i = 1, #a.rezepte do
    local x = a.rezepte[i]
    local werText = x.wer[1] or ""
    if #x.wer > 1 then
      werText = werText .. " +" .. tostring(#x.wer - 1)
    end
    table.insert(zeilen, { zellen = { { item = x.id, name = x.rezept }, werText, { text = Beruf(x.linie, x.beruf), symbol = BerufSymbol(x.linie) },
                                      Farbwort(x.farbe) },
                           tipp = TF("lokal_tipp", Beruf(x.linie, x.beruf), table.concat(x.wer, ", ")), item = x.id })
  end
  return ZeigeKarte(p, p.karten.lokal, 0, { hoehe = p.hoehe, verweis = TF("lokal_info", #zeilen, #a.chars), tipp = T("lokal_info2"),
                                            zeilen = ZeilenFuer(p.hoehe), leer = T("rez_leer"), fuss = GB.Farbig(GB.GRAU, T("lokal_info2")) }, zeilen)
end

-- ---------------------------------------------------------------------------
-- Reiter "Chargen"
-- ---------------------------------------------------------------------------

local function ChargeTipp(c, s)
  local z = { TF("ch_tipp", tonumber(c.nr) or 0, tonumber(c.n) or 0, tonumber(c.v) or 0) }
  if s == "teilweise" then
    table.insert(z, T("s_teilweise_voll"))
  end
  table.insert(z, TF("ch_tipp_einsatz", GB.Geld(tonumber(c.ein) or 0)))
  if tonumber(c.erw) then
    table.insert(z, TF("ch_tipp_erwartet", GB.Geld(tonumber(c.erw))))
  end
  if tonumber(c.erl) then
    table.insert(z, TF("ch_tipp_erloes", GB.Geld(tonumber(c.erl)), GB.Geld(tonumber(c.ue) or 0)))
  end
  if tonumber(c.geb) then
    table.insert(z, TF("ch_tipp_gebunden", GB.Geld(tonumber(c.geb))))
  end
  return z
end

local function ProduktTipp(x)
  local z = { TF("pr_tipp_absatz", tonumber(x.verk) or 0, Komma(x.woche)) }
  if tonumber(x.mitte) then
    table.insert(z, TF("pr_tipp_mitte", GB.Geld(tonumber(x.mitte))))
  end
  table.insert(z, TF("pr_tipp_bestand", tonumber(x.best) or 0, tonumber(x.mgl) or 0))
  if tonumber(x.p) then
    table.insert(z, TF("pr_tipp_potenzial", GB.Geld(tonumber(x.p))))
  end
  if (tonumber(x.vs) or 0) > 0 then
    table.insert(z, TF("pr_tipp_vorschlag", tonumber(x.vs)))
  else
    table.insert(z, T("pr_tipp_kein"))
  end
  return z
end

local function ZeichneChargen(p, d)
  Verstecke(p, { chargen = true, produkte = true })
  LegeFilter(p, false, 0)
  local chargen = type(d.chargen) == "table" and d.chargen or {}
  local produkte = type(d.produkte) == "table" and d.produkte or {}
  local rest = 0
  for _, c in ipairs(chargen) do
    if type(c) == "table" and tonumber(c.geb) then
      rest = rest + math.max(0, (tonumber(c.n) or 0) - (tonumber(c.v) or 0))
    end
  end
  local offen = tonumber(d.offen) or 0
  local gebunden = { titel = T("k_gebunden"), wert = "-", klein = TF("k_gebunden_klein", rest) }
  if tonumber(d.gebunden) then
    gebunden.wert = GB.Geld(tonumber(d.gebunden))
  end
  local ueber = { titel = T("k_ueberschuss"), wert = "-", klein = T("k_ueberschuss_keine") }
  if tonumber(d.ueberschuss) then
    ueber.wert = GB.Geld(tonumber(d.ueberschuss))
    ueber.klein = TF("k_ueberschuss_klein", tonumber(d.mitVerkauf) or 0)
  end
  local offenK = { titel = T("k_offen"), wert = GB.Zahl(offen), klein = TF("k_offen_klein", tonumber(d.angelegt) or 0) }
  if offen > 0 then
    offenK.farbe = "gelb"
  end
  local oben = LegeKacheln(p, { offenK, gebunden, ueber })
  -- zwei Karten untereinander; die eigenen Chargen bekommen so viele Zeilen, wie sie brauchen (hoechstens 6), der Rest die Vorschlaege
  local frei = p.hoehe - oben - GB.KARTE_ABSTAND
  local gesamt = math.max(2, math.floor((frei - 2 * GB.KartenHoehe(TAB_RAND)) / ZEILE_HOCH))
  local n1 = math.max(1, math.min(6, #chargen, gesamt - 1))
  local n2 = math.max(1, gesamt - n1)
  local zeilen = {}
  for _, c in ipairs(chargen) do
    if type(c) == "table" then
      local s = tostring(c.s or "offen")
      if not STAND_FARBE[s] then
        s = "offen"
      end
      local datum = nil
      if tonumber(c.t) and date then
        datum = date("%d.%m.", tonumber(c.t))
      end
      local erl = nil
      if (tonumber(c.v) or 0) > 0 then
        erl = tonumber(c.erl)
      end
      table.insert(zeilen, { zellen = { { item = tonumber(c.id), name = c.name }, tonumber(c.n), tonumber(c.ein), erl,
                                        { text = T("s_" .. s), farbe = STAND_FARBE[s] }, datum },
                             tipp = ChargeTipp(c, s), item = tonumber(c.id), leise = (s == "storniert") or nil })
    end
  end
  local h1 = HoeheFuer(n1)
  local ok = ZeigeKarte(p, p.karten.chargen, oben, { hoehe = h1, verweis = T("ch_eigene_stand"), zeilen = n1, leer = T("ch_leer_eigene") }, zeilen)
  zeilen = {}
  for _, x in ipairs(produkte) do
    if type(x) == "table" and tonumber(x.id) then
      local vs = tonumber(x.vs) or 0
      local vsZelle = GB.Zahl(vs)
      if vs > 0 then
        vsZelle = GB.Farbig(GB.GRUEN, vsZelle)
      end
      table.insert(zeilen, { zellen = { { item = tonumber(x.id), name = x.name }, tonumber(x.verk), tonumber(x.woche), Betrag(x.mitte),
                                        tonumber(x.best), tonumber(x.mgl), Betrag(x.p), vsZelle },
                             tipp = ProduktTipp(x), item = tonumber(x.id) })
    end
  end
  local oben2 = oben + h1 + GB.KARTE_ABSTAND
  local h2 = p.hoehe - oben2
  local ok2 = ZeigeKarte(p, p.karten.produkte, oben2, { hoehe = h2, verweis = TF("ch_produkte", tonumber(d.produkteAlle) or #produkte),
                                                        zeilen = math.min(n2, ZeilenFuer(h2)), leer = T("ch_leer"),
                                                        fuss = GB.Farbig(GB.GRAU, T("ch_anlegen")) }, zeilen)
  return ok and ok2
end

-- ---------------------------------------------------------------------------
-- Reiter "Kaufen oder herstellen"
-- ---------------------------------------------------------------------------

local function Minuten(m)
  return TF("minuten", math.max(1, math.floor((tonumber(m) or 0) + 0.5)))
end

-- Ein Weg als Zelle: Kosten je Woche (Zeit bewertet); ohne Goldwert die Zeit; vermutet grau, geschaetzt mit "~".
local function WegZelle(w)
  if type(w) ~= "table" then
    return nil
  end
  local farbe = nil
  if w.b == "v" then
    farbe = GB.GRAU
  end
  local vor = nil
  if w.b == "s" then
    vor = "~"
  end
  if tonumber(w.g) then
    return { kupfer = tonumber(w.g), vor = vor, farbe = farbe }
  end
  local s = "?"
  if tonumber(w.z) then
    s = Minuten(w.z)
  end
  if vor then
    s = vor .. " " .. s
  end
  if farbe then
    s = GB.Farbig(farbe, s)
  end
  return s
end

local function WegeTipp(x)
  local z = { TF("t_woche", Komma(x.wo)) }
  local w = type(x.w) == "table" and x.w or {}
  for i = 1, #WEGE do
    local k = WEGE[i]
    local e = w[k]
    if type(e) == "table" then
      local beleg = T("b_" .. tostring(e.b or "v"))
      if tonumber(e.z) and tonumber(e.g) then
        table.insert(z, TF("t_weg_zeit", T("weg_" .. k), Minuten(e.z), GB.Geld(tonumber(e.g)), beleg))
      elseif tonumber(e.g) or tonumber(e.kw) then
        table.insert(z, TF("t_weg", T("weg_" .. k), GB.Geld(tonumber(e.g) or tonumber(e.kw)), beleg))
      elseif tonumber(e.z) then
        table.insert(z, TF("t_weg", T("weg_" .. k), Minuten(e.z), beleg))
      else
        table.insert(z, TF("t_weg_ohne", T("weg_" .. k), beleg))
      end
    end
  end
  table.insert(z, T("t_urteil"))
  return z
end

local function ZeichneWege(p, d)
  Verstecke(p, { wege = true })
  LegeKacheln(p, nil)
  LegeFilter(p, false, 0)
  local items = type(d.items) == "table" and d.items or {}
  local stunde = T("wege_stunde_offen")
  if tonumber(d.stunde) then
    stunde = TF("wege_stunde", GB.Geld(tonumber(d.stunde)))
  end
  local zeilen = {}
  for _, x in ipairs(items) do
    if type(x) == "table" then
      local w = type(x.w) == "table" and x.w or {}
      local kaufen = WegZelle(w.k)
      if not w.k and x.geb then
        kaufen = GB.Farbig(GB.GRAU, T("gebunden"))
      end
      local u = tostring(x.u or "offen")
      if not URTEIL_FARBE[u] then
        u = "offen"
      end
      table.insert(zeilen, { zellen = { { item = tonumber(x.id), name = x.name, q = x.q }, tonumber(x.wo), kaufen, WegZelle(w.h), WegZelle(w.l),
                                        WegZelle(w.f), { text = T("w_" .. u), farbe = URTEIL_FARBE[u] or GB.GRAU } },
                             tipp = WegeTipp(x), item = tonumber(x.id), leise = (u == "offen") or nil })
    end
  end
  local hoehe = p.hoehe - VERWEIS_HOCH - GB.KARTE_ABSTAND
  local ok = ZeigeKarte(p, p.karten.wege, 0, { hoehe = hoehe, verweis = stunde, tipp = T("wege_info2"), zeilen = ZeilenFuer(hoehe),
                                               leer = T("wege_leer"), fuss = GB.Farbig(GB.GRAU, TF("wege_fuss", tonumber(d.anzahl) or #items)) },
                       zeilen)
  p.radar:ClearAllPoints()
  p.radar:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -(hoehe + GB.KARTE_ABSTAND))
  p.radar:Show()
  return ok
end

-- ---------------------------------------------------------------------------
-- Reiter "Rezept oder Beruf"
-- ---------------------------------------------------------------------------

-- Farbe eines Schritts: am Anfang (f) und, wenn sie wechselt, am Ende (f2).
local function Farben(s)
  if s.f2 then
    return Farbwort(s.f) .. "-" .. Farbwort(s.f2)
  end
  return Farbwort(s.f)
end

local function Lernen(s)
  local w = tostring(s.w or "bekannt")
  if not LERNEN[w] then
    w = "bekannt"
  end
  return w
end

-- Die Lernschritte eines Charakters und Berufs: eine Zeile je Schritt; Kopf und Summe stehen im Tooltip jeder Zeile.
local function LevelZeilen(e, zeilen)
  local c = tostring(e.c or "?")
  local name = Beruf(e.l, e.b)
  local kopf = TF("lv_kopf", c, name, tonumber(e.r) or 0, tonumber(e.mx) or tonumber(e.bis) or 0)
  local jetzt = LokalerRang(c, e.l, e.b)
  if jetzt and jetzt > (tonumber(e.r) or 0) then
    kopf = kopf .. TF("lv_jetzt", jetzt)
  end
  local k, kg, ks = tonumber(e.k) or 0, tonumber(e.kg) or 0, tonumber(e.ks) or 0
  local summe
  if k <= 0 and ks <= 0 then
    summe = TF("lv_summe_null", tonumber(e.n) or 0)
  elseif kg == ks then
    summe = TF("lv_summe_eins", GB.Geld(k), tonumber(e.n) or 0)
  else
    summe = TF("lv_summe", GB.Geld(k), GB.Geld(kg), GB.Geld(ks), tonumber(e.n) or 0)
  end
  if (tonumber(e.mehr) or 0) > 0 then
    summe = summe .. TF("lv_mehr", tonumber(e.mehr))
  end
  local schritte = type(e.s) == "table" and e.s or {}
  for i = 1, #schritte do
    local s = schritte[i]
    if type(s) == "table" then
      local w = Lernen(s)
      local tipp = { kopf, TF("lv_tipp_schritt", tonumber(s.v) or 0, tonumber(s.bis) or 0, tonumber(s.h) or 0, GB.Geld(tonumber(s.jp) or 0)) }
      if w ~= "bekannt" then
        table.insert(tipp, TF("lv_tipp_lernen", T("l_" .. w), GB.Geld(tonumber(s.x) or 0)))
      end
      table.insert(tipp, GB.Farbig(GB.GRAU, summe))
      if tonumber(e.lu) then
        table.insert(tipp, TF("lv_tipp_luecke", tonumber(e.lu), tonumber(e.lu1) or 0))
      end
      if tonumber(e.neu) then
        table.insert(tipp, TF("lv_tipp_neu", tonumber(e.neu)))
      end
      table.insert(tipp, GB.Farbig(GB.GRAU, T("lv_tipp_farbe")))
      table.insert(zeilen, { zellen = { { item = tonumber(s.id), name = s.name }, { text = c, symbol = BerufSymbol(e.l) },
                                        tostring(tonumber(s.v) or 0) .. "-" .. tostring(tonumber(s.bis) or 0), Farben(s), T("l_" .. w),
                                        "~" .. tostring(tonumber(s.h) or 0), Betrag(s.jp) },
                             tipp = tipp, item = tonumber(s.id) })
    end
  end
end

local function FehltTipp(x)
  local z = { TF("fe_tipp_beruf", Beruf(x.l, x.b), tonumber(x.fert) or 0) }
  if tonumber(x.rid) and type(x.name) == "string" then
    table.insert(z, 1, TF("fe_tipp_produkt", x.name))
  end
  if tonumber(x.sps) then
    table.insert(z, TF("fe_tipp_spart", Komma(x.wo), GB.Geld(tonumber(x.sps))))
  end
  if tonumber(x.ohne) then
    table.insert(z, TF("fe_tipp_ohne", tonumber(x.ohne)))
  end
  if x.rq == "nicht" then
    table.insert(z, T("fe_tipp_nicht"))
  elseif x.rq == "unbekannt" then
    table.insert(z, T("fe_tipp_unbekannt"))
  end
  table.insert(z, GB.Farbig(GB.GRAU, T("fe_tipp_vorbehalt")))
  return z
end

-- Kacheln je Beruf wie die Seite: Ersparnis je Woche, Rezeptpreis und nach wie vielen Wochen bezahlt.
local function BerufKacheln(berufe)
  local aus = {}
  for _, y in ipairs(berufe) do
    if type(y) == "table" and #aus < 3 then
      local titel = Beruf(y.l, y.b)
      if tonumber(y.fert) then
        titel = titel .. " " .. tonumber(y.fert)
      end
      local spart = tonumber(y.spart) or 0
      if spart > 0 then
        local klein = TF("be_klein", (tonumber(y.rp) and GB.Kurz(tonumber(y.rp))) or "-")
        if tonumber(y.rp) then
          klein = klein .. TF("be_wochen", GB.Zahl(tonumber(y.rp) / spart, 1))
        end
        table.insert(aus, { titel = titel, wert = TF("be_wert", GB.Geld(spart)), klein = klein, farbe = "gruen", symbol = BerufSymbol(y.l) })
      else
        table.insert(aus, { titel = Beruf(y.l, y.b), wert = T("be_nichts"), klein = T("be_nichts_klein"), symbol = BerufSymbol(y.l) })
      end
    end
  end
  return aus
end

local function BerufZeilenText(berufe)
  local z = {}
  for _, y in ipairs(berufe) do
    if type(y) == "table" then
      if (tonumber(y.spart) or 0) > 0 then
        table.insert(z, TF("be_zeile", Beruf(y.l, y.b), tonumber(y.fert) or 0, GB.Geld(tonumber(y.spart)), tonumber(y.n) or 0))
      else
        table.insert(z, TF("be_zeile_nichts", Beruf(y.l, y.b)))
      end
    end
  end
  return z
end

local function ZeichneBeruf(p, d)
  Verstecke(p, { fehlt = true, lernen = true })
  LegeFilter(p, false, 0)
  local level = type(d.level) == "table" and d.level or {}
  local fehlt = type(d.fehlt) == "table" and d.fehlt or {}
  local berufe = type(d.berufe) == "table" and d.berufe or {}
  local oben = LegeKacheln(p, BerufKacheln(berufe))
  local zeilen = {}
  for _, x in ipairs(fehlt) do
    if type(x) == "table" then
      local item, name = tonumber(x.rid), nil
      if not item then
        item, name = tonumber(x.id), x.name
      end
      local rezept = Betrag(x.rp)
      if not rezept then
        if x.rq == "nicht" then
          rezept = GB.Farbig(GB.GRAU, T("fe_nicht"))
        else
          rezept = GB.Beleg("keine Daten")
        end
      end
      local spart = Betrag(x.spart)
      if not spart then
        spart = GB.Beleg("keine Daten")
      end
      local beruf = Beruf(x.l, x.b)
      if tonumber(x.fert) then
        beruf = beruf .. " " .. tonumber(x.fert)
      end
      table.insert(zeilen, { zellen = { { item = item, name = name }, { text = beruf, symbol = BerufSymbol(x.l) }, spart, rezept, tonumber(x.am) },
                             tipp = FehltTipp(x), item = item, leise = not ((tonumber(x.spart) or 0) > 0) or nil })
    end
  end
  local lernen = {}
  for _, e in ipairs(level) do
    if type(e) == "table" then
      LevelZeilen(e, lernen)
    end
  end
  local tipp = { T("fe_tipp_vorbehalt") }
  for _, s in ipairs(BerufZeilenText(berufe)) do
    table.insert(tipp, s)
  end
  local frei = p.hoehe - oben
  local ok, ok2 = true, true
  if #lernen > 0 then
    local gesamt = math.max(2, math.floor((frei - GB.KARTE_ABSTAND - 2 * GB.KartenHoehe(TAB_RAND)) / ZEILE_HOCH))
    local n1 = math.max(1, math.min(7, #zeilen, gesamt - 1))
    local h1 = HoeheFuer(n1)
    ok = ZeigeKarte(p, p.karten.fehlt, oben, { hoehe = h1, verweis = Stand(), tipp = table.concat(tipp, "\n"), zeilen = n1, leer = T("fe_leer") },
                    zeilen)
    local oben2 = oben + h1 + GB.KARTE_ABSTAND
    local h2 = p.hoehe - oben2
    local n = 0
    for _, e in ipairs(level) do
      if type(e) == "table" then
        n = n + 1
      end
    end
    ok2 = ZeigeKarte(p, p.karten.lernen, oben2, { hoehe = h2, verweis = TF("lv_info", n), tipp = T("lv_tipp_farbe"), zeilen = ZeilenFuer(h2) },
                     lernen)
  else
    p.karten.lernen:Hide()
    ok = ZeigeKarte(p, p.karten.fehlt, oben, { hoehe = frei, verweis = Stand(), tipp = table.concat(tipp, "\n"), zeilen = ZeilenFuer(frei),
                                               leer = T("fe_leer") }, zeilen)
  end
  return ok and ok2
end

-- Ohne Paket: Rang und Rezepte je Charakter und Beruf aus Berufe.lua.
local function ZeichneBerufLokal(p)
  Verstecke(p, { berufe = true })
  LegeKacheln(p, nil)
  LegeFilter(p, false, 0)
  local a = Lokal()
  local zeilen = {}
  for i = 1, #a.berufe do
    local b = a.berufe[i]
    local rang = nil
    if b.rang then
      rang = tostring(b.rang) .. "/" .. tostring(b.max or "?")
    end
    local tipp = { TF("lo_tipp", b.zahl.orange, b.zahl.gelb, b.zahl.gruen, b.zahl.grau) }
    if b.rzeit then
      table.insert(tipp, TF("lo_gelesen", GB.Wann(b.rzeit)))
    else
      table.insert(tipp, T("lo_nie"))
    end
    table.insert(zeilen, { zellen = { { text = b.c .. " · " .. Beruf(b.linie, b.beruf), symbol = BerufSymbol(b.linie) }, rang, b.n,
                                      b.zahl.orange + b.zahl.gelb + b.zahl.gruen },
                           tipp = tipp })
  end
  return ZeigeKarte(p, p.karten.berufe, 0, { hoehe = p.hoehe, zeilen = ZeilenFuer(p.hoehe), leer = T("lo_leer"),
                                             fuss = GB.Farbig(GB.GRAU, T("lo_kommt")) }, zeilen)
end

-- ---------------------------------------------------------------------------
-- Einstieg
-- ---------------------------------------------------------------------------

local function ZeichneProduktion(p, reiter)
  if GB.Kampf() then
    return true
  end
  if reiter == "rezepte" then
    local d = GB.Daten("prodRezepte")
    if type(d) == "table" then
      return ZeichneRezepte(p, d)
    end
    return ZeichneRezepteLokal(p)
  elseif reiter == "chargen" then
    local d = GB.Daten("prodChargen")
    if type(d) == "table" then
      return ZeichneChargen(p, d)
    end
    return Kommt(p, T("kommt_chargen"))
  elseif reiter == "kaufen_oder_herstellen" then
    local d = GB.Daten("prodWege")
    if type(d) == "table" then
      return ZeichneWege(p, d)
    end
    return Kommt(p, T("kommt_wege"))
  end
  local d = GB.Daten("prodBeruf")
  if type(d) == "table" then
    return ZeichneBeruf(p, d)
  end
  return ZeichneBerufLokal(p)
end

if RH.GrobBereich then
  RH.GrobBereich("produktion", BaueProduktion, ZeichneProduktion)
end
