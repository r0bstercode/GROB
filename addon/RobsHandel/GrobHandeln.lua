-- RobsHandel, GROB-Bereich "Handeln" (S2d; Vorbild die Seite /handeln, handel\fenster\handelnseiten.py; Muster die Uebersicht in Grob.lua).
--
-- Quelle ist der Abschnitt "auftraege" des Pakets (Daten.lua, handel\addon_export.py auftragsliste): die geordnete Liste der Engine
-- (wie die Seite), hoechstens 60 Zeilen, mit a (Aktion), item, name, q, menge, grenze (je Stueck), einsatz (Hoechsteinsatz), pot
-- (Potenzial), charakter, zweck, topf, rang, grund, bis, frist, beleg, bestand, ziel, bezahlbar/fg und ds/dg.
-- Aufbau wie die Seite, in der Flaeche RH.Grob.Flaeche() (760 x 500), Bloecke in Karten (GB.BaueKarte):
--  - Alle, Verkaufen, Herstellen, Pruefen: Filterleiste (Zweck, Charakter, Mindestens, Zeigen; je Gruppe ein GB.BaueFilterLeiste, die
--    Gruppen fliessen in Zeilen) und eine Karte mit der Tabelle des Reiters (GB.BaueTabelle, Spalten wie _spalten der Seite, soweit das
--    Paket die Zahlen hat). Veraltete Zeilen (bis vorbei) leise und unten. Grund, Bestand, Frist, Datenstand im Tooltip der Zeile (ersetzt
--    die Aufklappzeile). Unter der Tabelle "Gold dafür" (Abschnitt uebersicht.toepfe) und die Zahl der Zeilen.
--    Herstellen zeigt auch die Aufgaben "herstellen statt kaufen" (Aktion herstellen, Zweck Versorgung); ihr Grund steht im Tooltip.
--  - Kaufen (Ein Fenster): keine eigene Liste, sondern Kennzahlen der einen Kaufliste (RH.Kauf.Liste, sonst Abschnitt kaufliste, sonst die
--    Kaufzeilen der Engine) und der Knopf "Zur Kaufliste" -> RH.Grob.Springe("am_ah", "kaufen", {}).
--  - Chancen: Tabelle Marktchancen (Paket handelnChancen, handel\grobexport\luecken.py): Item, Art, Menge, Einsatz, Zielerlös, Potenzial,
--    Ergebnis (immer "prüfen"), Beleg, Zeitraum. Ohne bestandene Ankerpruefung (g = 0) keine Zeile. Investition, Schmiede, Raidkorb und
--    Prüfliste bleiben im Browser.
-- Freiwillige Felder (doku\Spielfenster-Exportfelder-2026-12-03.md, Teil A; fehlen sie, bleibt alles wie ohne sie):
--  - auftraege[]: frei, einstand, markt, chance (Verkaufen), kosten, erloes, fehlt (Herstellen), erledigt (leise; "nur Ausführbares"
--    blendet sie aus), zt (Schritt im Zeitplan 5/15/30), bn (Nr. im Besuch am AH).
--  - handelnWeg: Karte "Verdrängt (n)" unten, zugeklappt; ein Klick auf die Titelzeile klappt sie auf. Grund als Schluessel -> Wort.
--  - handelnPlan: Filter Zeit (5/15/30 min; Kacheln Plan/Gebraucht/Je Minute/Schritte, Spalte "Schritt", "Nicht im Plan") und Ansicht
--    "Besuch am AH" (handelnPlan.besuch: Kacheln Besuch lohnt sich/Bringt/Dauert/Je Minute/Kasse; Zeilen Einstellen nach bn).
--    Wie die Seite: Zeit waehlen setzt die Ansicht auf Liste, Besuch setzt die Zeit auf alle und springt nach Verkaufen.
-- Nur Anzeige: kein Kaufen, Einstellen oder Abbrechen. Hier wird nichts gerechnet, was die Engine rechnet; das Addon filtert, zaehlt und
-- summiert. Das Paket aendert sich erst mit /reload, deshalb keine Ereignisse. Alle Rahmen entstehen einmal in BaueHandeln.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local FLAECHE_W, FLAECHE_H = 760, 500   -- RH.Grob.Flaeche() ausserhalb des AH (Rueckfall, wenn es sie nicht gibt)
local ZEILEN_MAX = 18                   -- gebaute Tabellenzeilen; gezeigt wird, was unter die Filter passt
local ZEILE_HOCH = 22                   -- wie "Heute handeln" der Uebersicht (Bild 18)
local ITEM_MIN = 180                    -- so breit bleibt der Itemname, bevor eine weg-Spalte stehen darf
local FILTER_HOCH, FILTER_LUECKE, FILTER_ABSTAND = 16, 4, 12
local TAB_RAND = 14 + 18                -- Kopf und Fuss einer Tabelle
local CHARAKTERE_MAX = 4                -- so viele Charaktere bekommen einen Filterknopf
local MINDESTENS = { 1, 5, 10, 50 }     -- wie BETRAEGE der Seite (Gold)
local G = 10000

-- Welche Aktionen der Engine in welchem Reiter stehen (wie AKTIONEN in handel\fenster\handelnseiten.py). Alle: jede Zeile.
local FILTER = {
  kaufen = { kaufen = true, farmen = true },
  verkaufen = { einstellen = true, haendler = true },
  herstellen = { herstellen = true },
  pruefen = { pruefen = true },
}
local AKTIONEN = { kaufen = true, einstellen = true, herstellen = true, behalten = true, haendler = true, farmen = true, pruefen = true }
local ZWECKE = { versorgung = true, handel = true, lager = true, berufe = true }
local ZWECK_FILTER = { "versorgung", "handel", "lager" }   -- wie ZWECK_WORT der Seite
local DATENSTAND = { eingeschraenkt = true, noch_nicht = true }

-- ---------------------------------------------------------------------------
-- Eigene Texte (de + en), gleiches Muster wie GrobSprache.lua; die Woerter sind die der Seite
-- ---------------------------------------------------------------------------

local DE = {
  spalte_rang = "Rang",
  spalte_produkt = "Produkt",
  spalte_einsatz = "Einsatz",
  spalte_potenzial = "Potenzial",
  spalte_charakter = "Charakter",
  spalte_ab = "ab",
  spalte_art = "Art",
  spalte_zielerloes = "Zielerlös",
  spalte_ergebnis = "Ergebnis",
  spalte_beleg = "Beleg",
  spalte_zeitraum = "Zeitraum",
  tipp_sp_einsatz = "Höchsteinsatz: so viel Gold geht für diese Zeile höchstens hinaus.",
  tipp_sp_potenzial = "Was die Zeile voraussichtlich mehr bringt als ihre Alternative. Geschätzt, kein Gewinn.",
  tipp_sp_ab = "Untergrenze je Stück beim Einstellen.",
  tipp_sp_zustand = "gemessen: am AH geprüft oder eigene Verkäufe. geschätzt: aus Preisdatei und Modell. veraltet: der Preisstand ist zu alt.",
  tipp_sp_art = "Händlerwert: unter dem Händlerpreis. Marktbreit: der ganze Markt unter Marktwert. Einzelangebote: einzelne billige Angebote.",
  tipp_sp_zielerloes = "Einsatz plus erwarteter Überschuss.",
  tipp_sp_ch_potenzial = "Erwarteter Überschuss; geschätzt, kein Gewinn.",
  tipp_sp_ergebnis = "Käufe zum Weiterverkaufen sind immer „prüfen“.",
  tipp_sp_zeitraum = "Wie lange der Verkauf dieser Menge dauert, geschätzt aus den Verkäufen je Tag.",
  spalte_frei = "frei",
  spalte_einstand = "Einstand",
  spalte_markt = "Markt",
  spalte_chance = "Chance",
  spalte_kosten = "Kosten",
  spalte_erloes = "Erlös",
  spalte_schritt = "Schritt",
  spalte_nr = "Nr.",
  spalte_grund = "Grund",
  tipp_sp_frei = "Handelbar im Lager, ohne laufende Auktionen und ohne Reservierung.",
  tipp_sp_einstand = "Was ein Stück dich gekostet hat (eigene Käufe laut Buchhaltung).",
  tipp_sp_markt = "Billigstes Angebot je Stück heute.",
  tipp_sp_chance = "Verkaufschance je Einstellung.",
  tipp_sp_kosten = "Zutaten roh verkauft plus Zukauf.",
  tipp_sp_erloes = "Erlös des Produkts nach Provision und Gebühren.",
  tipp_sp_fehlt = "Stück Zutaten, die noch zu kaufen sind.",
  tipp_sp_schritt = "Reihenfolge im Zeitplan: zuerst der Schritt, der je Minute am meisten bringt.",
  tipp_sp_nr = "Reihenfolge des Besuchs: der Charakter, der am meisten bringt, zuerst; je Charakter der wertvollste Posten zuerst.",
  tipp_sp_b_erloes = "Erwartet nach Provision und Gebühren.",
  tipp_sp_b_potenzial = "Mehr als beim Händler, gewichtet mit der Verkaufschance. Das zählt für den Besuch.",
  tipp_sp_grund = "Was vorging.",

  f_zweck = "Zweck",
  f_charakter = "Charakter",
  f_mindestens = "Mindestens",
  f_ab_1 = "1g",
  f_ab_5 = "5g",
  f_ab_10 = "10g",
  f_ab_50 = "50g",
  f_zeigen = "Zeigen",
  f_alle = "alle",
  f_alles = "alles",
  f_ausfuehrbar = "nur Ausführbares",
  f_zeit = "Zeit",
  f_min_5 = "5 min",
  f_min_15 = "15 min",
  f_min_30 = "30 min",
  f_ansicht = "Ansicht",
  f_liste = "Liste",
  f_besuch = "Besuch am AH",

  tipp_frei = "Frei im Lager: %d",
  tipp_einstand = "Einstand %s je Stück",
  tipp_markt = "Markt heute %s je Stück",
  tipp_chance = "Verkaufschance %d %%",
  tipp_kosten = "Kosten %s",
  tipp_erloes = "Erlös nach Abzug %s",
  tipp_fehlt = "Zutaten zu kaufen: %d Stück",
  tipp_erledigt = "Erledigt: die Engine sieht diese Zeile als getan.",
  tipp_schritt = "Schritt %d im Plan für %d Minuten",
  tipp_besuch_nr = "Nr. %d im Besuch am AH",

  -- Zeitplan (Kacheln und Saetze wie _zeit_kacheln und _schritt_text der Seite)
  z_titel = "Plan für %d Minuten",
  z_k_plan = "Plan %d Minuten",
  z_k_geschaetzt = "geschätzt",
  z_k_nichts = "nichts passt",
  z_k_gebraucht = "Gebraucht",
  z_k_min = "%s min",
  z_k_von = "von %d Minuten",
  z_k_je_minute = "Je Minute",
  z_k_schwelle_kurz = "Schwelle %s",
  z_k_schwelle = "Schwelle",
  z_k_je_min = "je Minute",
  z_k_schritte = "Schritte",
  z_art_ah = "AH",
  z_art_verarbeiten = "Herstellen",
  z_art_haendler = "Händler",
  z_draussen = "Nicht im Plan (%d)",
  z_leer = "In dieser Zeit bringt kein Schritt aus diesem Reiter genug je Minute. Weiterspielen.",
  z_kopf = "+%s in %s min, %s je Minute.",
  z_s_ah = "Auktionshaus %s: %d Posten einstellen. %s",
  z_s_ah_von = "Auktionshaus %s: %d Posten einstellen (die besten von %d). %s",
  z_s_verarbeiten = "Herstellen: %s %d-mal, ergibt %d Stück, danach einstellen. %s",
  z_s_haendler = "Händler: %d Posten verkaufen. %s",
  z_hinweis = "Jeder Plan füllt die Zeit der Reihe nach mit dem Schritt, der je Minute am meisten bringt; was unter der Schwelle bleibt, steht nicht im Plan. Gekauft wird nichts.",

  -- Besuch am AH (wie _besuch_kacheln der Seite)
  b_titel = "Besuch am AH",
  b_k_lohnt = "Besuch lohnt sich",
  b_ja = "JA",
  b_nein = "NEIN",
  b_schwelle = "ab %s je Minute, %s je Besuch",
  b_nichts = "nichts bringt am AH mehr als beim Händler",
  b_k_bringt = "Bringt",
  b_k_bringt_klein = "mehr als beim Händler",
  b_k_dauert = "Dauert",
  b_k_etwa = "etwa %d min",
  b_k_posten = "%d Posten einstellen",
  b_k_kasse = "Kasse",
  b_k_gebuehren = "%s für Gebühren nötig",
  b_leer = "Kein Posten, der am AH mehr brächte als beim Händler.",
  b_char = "%s: %d Posten, bringt %s, %s min, %s je Minute, Kasse %s",
  b_wartet = "%d wartet",
  b_lohnt = "lohnt",
  b_hinweis = "Gezählt wird je Posten: Verkaufschance × (erwarteter Erlös am AH – sicherer Erlös beim Händler). Ein Charakter kann nur einstellen, was er selbst bei sich hat.",

  -- Verdrängt (wie _verdraengt der Seite; Grund als Schluessel aus dem Export)
  weg_titel = "Verdrängt (%d)",
  weg_verweis = "Diese Zeilen stehen nicht in der Liste",
  weg_tipp = "Klick auf die Titelzeile: auf- oder zuklappen.",
  weg_mindest = "Mindestbestand der Versorgung",
  weg_verarbeiten = "Verarbeiten geht vor",
  weg_kaufzeile = "Eine Kaufzeile je Item",
  weg_rezept_topf = "Topf Handel voll für ein Rezept",
  weg_topf = "Topf Handel voll",
  weg_doppelt = "Doppelt",
  weg_engine = "Entscheidung der Engine",

  kl_titel = "Kaufliste",
  kl_k_posten = "Posten in der Kaufliste",
  kl_k_kosten = "Kosten zusammen",
  kl_k_unter = "Unter deinem Limit",
  kl_k_teil = "Teilsumme: nicht alle Posten haben einen Preis",
  kl_k_warten = "%d warten (Preis über Limit)",
  kl_k_keine_warten = "keiner wartet",
  kl_verweis = "Gekauft wird aus der einen Kaufliste: am Auktionshaus zum Kaufen, sonst zum Ansehen. Je Item eine Zeile mit Bedarf, Angebot unter deinem Limit und Preisstufen.",
  kl_engine = "Noch keine Kaufliste im Paket: gezählt sind die Kaufzeilen der Engine.",
  kl_leer = "Gerade ist nichts zu kaufen.",
  kl_kein_springen = "Die Kaufliste gibt es in diesem Addon noch nicht.",

  zeilen_zahl = "%d Zeilen",
  zeilen_eins = "1 Zeile",
  von_zahl = "%d von %d Zeilen",
  erzeugt = "erzeugt %s",
  hinweis = "Alles, was das Programm gerade empfiehlt, in einer Reihenfolge; Rang 1 kommt zuerst. Gekauft, eingestellt und hergestellt wird von Hand im Spiel. Eine Preisgrenze ist eine Grenze, kein Preis von jetzt.",
  bezahlbar = "bezahlbar jetzt %d · zurückgestellt %d",
  veraltet_zahl = "%d veraltet",
  hinweis_datenstand = "~ = Datenstand nicht voll (Tooltip)",
  leer = "Nichts zu tun. Keine Quelle empfiehlt gerade etwas.",
  leer_filter = "Keine Zeile passt zu diesen Filtern.",

  tipp_rang = "Rang %d",
  tipp_zweck = "Zweck: %s",
  tipp_charakter = "Charakter: %s",
  tipp_bestand = "Bestand %d, Ziel %d",
  tipp_grenze_kauf = "Höchstens %s je Stück",
  tipp_grenze_verkauf = "Mindestens %s je Stück",
  tipp_einsatz = "Höchsteinsatz %s",
  tipp_frist = "Frist: %s",
  aktion_raid_halten = "Halten",
  tipp_raidstart = "Raidstart: %s",
  tipp_raid_hinweis = "Ab dem Vorabend heißt es: jetzt einstellen (24 Std., über den Raidbeginn). „Trotzdem jetzt einstellen“ geht auf der Seite Handeln im Programm.",
  tipp_zurueck = "Zurückgestellt: mit deinem Gold jetzt nicht bezahlbar.",
  tipp_zurueck_fehlt = "Zurückgestellt: es fehlen %s.",
  tipp_veraltet = "Veraltet: der Preisstand ist zu alt. Erst wieder ansehen, wenn neue Preise da sind.",
  tipp_eingeschraenkt = "~ Daten eingeschränkt",
  tipp_noch_nicht = "~ noch keine Daten",
  tipp_nur_ansehen = "Gekauft, eingestellt und hergestellt wird von Hand.",

  zweck_versorgung = "Versorgung",
  zweck_handel = "Handel",
  zweck_lager = "Lager",
  zweck_berufe = "Beruf",

  ch_titel = "Marktchancen",
  ch_von = "die besten %d von %d",
  ch_alt = "älter als 2,5 Stunden",
  ch_hinweis = "Keine ist eine Kaufempfehlung ohne Prüfung: erst am AH scannen.",
  ch_leer = "Noch keine Marktchancen.",
  ch_keine = "Verzicht: Keine Ware übersteht die Regeln.",
  ch_anker = "Die Ankerprüfung des Markts ist nicht bestanden: keine Hinweise aus diesen Daten.",
  ch_browser = "Investition, Schmiede, Raidkorb und Prüfliste: Seite Handeln › Chancen im Browser.",
  ch_art_haendler = "Händlerwert",
  ch_art_breit = "Marktbreit",
  ch_art_duenn = "Einzelangebote",
  ch_tipp_haendler = "Händlerwert: unter dem Händlerpreis",
  ch_tipp_breit = "Marktbreit: der ganze Markt unter Marktwert",
  ch_tipp_duenn = "Einzelangebote: einzelne billige Angebote",
  ch_pruefen = "prüfen",
  ch_tipp_pruefen = "Kauf zum Weiterverkaufen: erst am AH prüfen.",
  ch_tag_unter = "< 1 Tag",
  ch_tag_eins = "1 Tag",
  ch_tage = "%d Tage",
  ch_tipp_orderbuch = "Menge aus dem Orderbuch",
  ch_tipp_orderbuch_alt = "Orderbuch älter als der Marktstand: erneut prüfen",
  ch_tipp_geschaetzt = "Menge geschätzt: erst der Scan am AH zeigt, was dasteht",
  ch_tipp_stand = "Stand %s",
}

local EN = {
  spalte_rang = "Rank",
  spalte_produkt = "Product",
  spalte_einsatz = "Spend",
  spalte_potenzial = "Potential",
  spalte_charakter = "Character",
  spalte_ab = "from",
  spalte_art = "Kind",
  spalte_zielerloes = "Target",
  spalte_ergebnis = "Result",
  spalte_beleg = "Evidence",
  spalte_zeitraum = "Period",
  tipp_sp_einsatz = "Max spend: at most this much gold goes out for this row.",
  tipp_sp_potenzial = "What the row is expected to bring over its alternative. Estimated, not profit.",
  tipp_sp_ab = "Lower limit per piece when posting.",
  tipp_sp_zustand = "measured: checked at the AH or own sales. estimated: from price file and model. outdated: prices are too old.",
  tipp_sp_art = "Vendor value: below the vendor price. Market-wide: the whole market below market value. Single offers: a few cheap listings.",
  tipp_sp_zielerloes = "Spend plus expected surplus.",
  tipp_sp_ch_potenzial = "Expected surplus; estimated, not profit.",
  tipp_sp_ergebnis = "Buying to resell is always \"check\".",
  tipp_sp_zeitraum = "How long selling this amount takes, estimated from sales per day.",
  spalte_frei = "free",
  spalte_einstand = "Cost basis",
  spalte_markt = "Market",
  spalte_chance = "Chance",
  spalte_kosten = "Cost",
  spalte_erloes = "Revenue",
  spalte_schritt = "Step",
  spalte_nr = "No.",
  spalte_grund = "Reason",
  tipp_sp_frei = "Tradable in storage, without running auctions and without reservations.",
  tipp_sp_einstand = "What one piece cost you (own purchases in the books).",
  tipp_sp_markt = "Cheapest offer per piece today.",
  tipp_sp_chance = "Chance to sell per posting.",
  tipp_sp_kosten = "Ingredients sold raw plus extra purchases.",
  tipp_sp_erloes = "Revenue of the product after cut and fees.",
  tipp_sp_fehlt = "Ingredient pieces still to buy.",
  tipp_sp_schritt = "Order in the time plan: first the step that brings the most per minute.",
  tipp_sp_nr = "Order of the visit: the character that brings the most first; per character the most valuable posting first.",
  tipp_sp_b_erloes = "Expected after cut and fees.",
  tipp_sp_b_potenzial = "More than at the vendor, weighted with the chance to sell. This is what counts for the visit.",
  tipp_sp_grund = "What came first.",

  f_zweck = "Purpose",
  f_charakter = "Character",
  f_mindestens = "At least",
  f_ab_1 = "1g",
  f_ab_5 = "5g",
  f_ab_10 = "10g",
  f_ab_50 = "50g",
  f_zeigen = "Show",
  f_alle = "all",
  f_alles = "everything",
  f_ausfuehrbar = "only actionable",
  f_zeit = "Time",
  f_min_5 = "5 min",
  f_min_15 = "15 min",
  f_min_30 = "30 min",
  f_ansicht = "View",
  f_liste = "List",
  f_besuch = "AH visit",

  tipp_frei = "Free in storage: %d",
  tipp_einstand = "Cost basis %s each",
  tipp_markt = "Market today %s each",
  tipp_chance = "Chance to sell %d %%",
  tipp_kosten = "Cost %s",
  tipp_erloes = "Revenue after cut %s",
  tipp_fehlt = "Ingredients to buy: %d pieces",
  tipp_erledigt = "Done: the engine counts this row as done.",
  tipp_schritt = "Step %d in the plan for %d minutes",
  tipp_besuch_nr = "No. %d in the AH visit",

  z_titel = "Plan for %d minutes",
  z_k_plan = "Plan %d minutes",
  z_k_geschaetzt = "estimated",
  z_k_nichts = "nothing fits",
  z_k_gebraucht = "Used",
  z_k_min = "%s min",
  z_k_von = "of %d minutes",
  z_k_je_minute = "Per minute",
  z_k_schwelle_kurz = "threshold %s",
  z_k_schwelle = "Threshold",
  z_k_je_min = "per minute",
  z_k_schritte = "Steps",
  z_art_ah = "AH",
  z_art_verarbeiten = "Craft",
  z_art_haendler = "Vendor",
  z_draussen = "Not in the plan (%d)",
  z_leer = "In this time no step from this tab brings enough per minute. Keep playing.",
  z_kopf = "+%s in %s min, %s per minute.",
  z_s_ah = "Auction house %s: post %d items. %s",
  z_s_ah_von = "Auction house %s: post %d items (the best of %d). %s",
  z_s_verarbeiten = "Craft: %s %d times, makes %d pieces, then post. %s",
  z_s_haendler = "Vendor: sell %d items. %s",
  z_hinweis = "Each plan fills the time in order with the step that brings the most per minute; what stays below the threshold is not in the plan. Nothing is bought.",

  b_titel = "AH visit",
  b_k_lohnt = "Visit worth it",
  b_ja = "YES",
  b_nein = "NO",
  b_schwelle = "from %s per minute, %s per visit",
  b_nichts = "nothing brings more at the AH than at the vendor",
  b_k_bringt = "Brings",
  b_k_bringt_klein = "more than at the vendor",
  b_k_dauert = "Takes",
  b_k_etwa = "about %d min",
  b_k_posten = "post %d items",
  b_k_kasse = "Cash",
  b_k_gebuehren = "%s needed for fees",
  b_leer = "No posting that would bring more at the AH than at the vendor.",
  b_char = "%s: %d items, brings %s, %s min, %s per minute, cash %s",
  b_wartet = "%d waiting",
  b_lohnt = "worth it",
  b_hinweis = "Counted per posting: chance to sell × (expected AH revenue – safe vendor revenue). A character can only post what it carries.",

  weg_titel = "Displaced (%d)",
  weg_verweis = "These rows are not in the list",
  weg_tipp = "Click the title row: open or close.",
  weg_mindest = "Minimum stock of supplies",
  weg_verarbeiten = "Processing comes first",
  weg_kaufzeile = "One buy row per item",
  weg_rezept_topf = "Trade pot full for a recipe",
  weg_topf = "Trade pot full",
  weg_doppelt = "Duplicate",
  weg_engine = "Decision of the engine",

  kl_titel = "Buy list",
  kl_k_posten = "Items in the buy list",
  kl_k_kosten = "Cost in total",
  kl_k_unter = "Below your limit",
  kl_k_teil = "partial sum: not every item has a price",
  kl_k_warten = "%d waiting (price above limit)",
  kl_k_keine_warten = "none waiting",
  kl_verweis = "You buy from the one buy list: at the auction house to buy, elsewhere to look at. One row per item with need, offers below your limit and price tiers.",
  kl_engine = "No buy list in the data yet: counting the engine's buy rows.",
  kl_leer = "Nothing to buy right now.",
  kl_kein_springen = "The buy list is not available in this addon yet.",

  zeilen_zahl = "%d rows",
  zeilen_eins = "1 row",
  von_zahl = "%d of %d rows",
  erzeugt = "made %s",
  hinweis = "Everything the program recommends right now, in one order; rank 1 comes first. Buying, posting and crafting is done by hand in game. A price limit is a limit, not today's price.",
  bezahlbar = "affordable now %d · deferred %d",
  veraltet_zahl = "%d outdated",
  hinweis_datenstand = "~ = data status not complete (tooltip)",
  leer = "Nothing to do. No source recommends anything right now.",
  leer_filter = "No row matches these filters.",

  tipp_rang = "Rank %d",
  tipp_zweck = "Purpose: %s",
  tipp_charakter = "Character: %s",
  tipp_bestand = "Stock %d, target %d",
  tipp_grenze_kauf = "At most %s each",
  tipp_grenze_verkauf = "At least %s each",
  tipp_einsatz = "Max spend %s",
  tipp_frist = "Due: %s",
  aktion_raid_halten = "Hold",
  tipp_raidstart = "Raid start: %s",
  tipp_raid_hinweis = "From the evening before: post now (24 h, past the raid start). \"Post now anyway\" is on the Handeln page of the program.",
  tipp_zurueck = "Deferred: not affordable with your gold right now.",
  tipp_zurueck_fehlt = "Deferred: %s missing.",
  tipp_veraltet = "Outdated: prices are too old. Look again once new prices are in.",
  tipp_eingeschraenkt = "~ limited data",
  tipp_noch_nicht = "~ no data yet",
  tipp_nur_ansehen = "Buying, posting and crafting is done by hand.",

  zweck_versorgung = "Supplies",
  zweck_handel = "Trade",
  zweck_lager = "Storage",
  zweck_berufe = "Profession",

  ch_titel = "Market chances",
  ch_von = "the best %d of %d",
  ch_alt = "older than 2.5 hours",
  ch_hinweis = "None is a buy recommendation without a check: scan at the AH first.",
  ch_leer = "No market chances yet.",
  ch_keine = "Pass: no item passes the rules.",
  ch_anker = "The market anchor check did not pass: no hints from this data.",
  ch_browser = "Investment, smithing, raid basket and check list: page Trade › Chances in the browser.",
  ch_art_haendler = "Vendor value",
  ch_art_breit = "Market-wide",
  ch_art_duenn = "Single offers",
  ch_tipp_haendler = "Vendor value: below the vendor price",
  ch_tipp_breit = "Market-wide: the whole market below market value",
  ch_tipp_duenn = "Single offers: a few cheap listings",
  ch_pruefen = "check",
  ch_tipp_pruefen = "Buying to resell: check at the AH first.",
  ch_tag_unter = "< 1 day",
  ch_tag_eins = "1 day",
  ch_tage = "%d days",
  ch_tipp_orderbuch = "Amount from the order book",
  ch_tipp_orderbuch_alt = "Order book older than the market data: check again",
  ch_tipp_geschaetzt = "Amount estimated: only the AH scan shows what is listed",
  ch_tipp_stand = "As of %s",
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

-- Spalten je Reiter wie _spalten der Seite (Reihenfolge und Woerter), soweit das Paket die Zahlen hat. Breiten fuer Englisch mit
-- 6,5 px je Zeichen; Geld nach der Regel, Grenze und Einsatz genau (danach handelt Rob am AH: "≤ 123g 45s 67c" passt in 112 px).
-- weg: faellt bei Platzmangel in den Tooltip (hoeherer Rang zuerst).
local PLAN = {
  alle = {
    { "spalte_rang", "zahl", 28, weg = 2 },
    { "sp_aktion", "aktion", 104 },
    { "sp_item", "item" },
    { "sp_menge", "zahl", 40 },
    { "sp_grenze", "geld", 112, geldart = "genau", tipp = "sp_grenze_tipp" },
    { "spalte_einsatz", "geld", 100, geldart = "genau", tipp = "tipp_sp_einsatz" },
    { "spalte_potenzial", "geld", 76, tipp = "tipp_sp_potenzial" },
    { "sp_zweck", "text", 68, weg = 1 },
    { "spalte_charakter", "text", 104, weg = 3 },
    { "sp_zustand", "zustand", 16, kompakt = true, tipp = "tipp_sp_zustand" },
  },
  verkaufen = {
    { "sp_aktion", "aktion", 104 },
    { "sp_item", "item" },
    { "spalte_charakter", "text", 104, weg = 3 },
    { "sp_menge", "zahl", 40 },
    { "spalte_frei", "zahl", 32, tipp = "tipp_sp_frei" },
    { "spalte_einstand", "geld", 76, weg = 2, tipp = "tipp_sp_einstand" },
    { "spalte_markt", "geld", 100, geldart = "genau", weg = 1, tipp = "tipp_sp_markt" },
    { "spalte_ab", "geld", 112, geldart = "genau", tipp = "tipp_sp_ab" },
    { "spalte_potenzial", "geld", 68, tipp = "tipp_sp_potenzial" },
    { "spalte_chance", "zahl", 40, tipp = "tipp_sp_chance" },
    { "sp_zustand", "zustand", 16, kompakt = true, tipp = "tipp_sp_zustand" },
  },
  herstellen = {
    { "spalte_produkt", "item" },
    { "sp_menge", "zahl", 40 },
    { "spalte_kosten", "geld", 76, tipp = "tipp_sp_kosten" },
    { "spalte_erloes", "geld", 76, tipp = "tipp_sp_erloes" },
    { "spalte_potenzial", "geld", 76, tipp = "tipp_sp_potenzial" },
    { "sp_fehlt", "zahl", 48, tipp = "tipp_sp_fehlt" },
    { "spalte_charakter", "text", 104, weg = 1 },
    { "sp_zweck", "text", 68 },
    { "sp_zustand", "zustand", 16, kompakt = true, tipp = "tipp_sp_zustand" },
  },
  pruefen = {
    { "sp_item", "item" },
    { "sp_menge", "zahl", 40 },
    { "sp_grenze", "geld", 112, geldart = "genau", tipp = "sp_grenze_tipp" },
    { "spalte_einsatz", "geld", 100, geldart = "genau", tipp = "tipp_sp_einsatz" },
    { "spalte_potenzial", "geld", 76, tipp = "tipp_sp_potenzial" },
    { "sp_zweck", "text", 68 },
    { "sp_zustand", "zustand", 16, kompakt = true, tipp = "tipp_sp_zustand" },
  },
  chancen = {
    { "sp_item", "item" },
    { "spalte_art", "text", 92, weg = 1, tipp = "tipp_sp_art" },
    { "sp_menge", "zahl", 40 },
    { "spalte_einsatz", "geld", 100, geldart = "genau" },
    { "spalte_zielerloes", "geld", 76, tipp = "tipp_sp_zielerloes" },
    { "spalte_potenzial", "geld", 76, tipp = "tipp_sp_ch_potenzial" },
    { "spalte_ergebnis", "text", 60, tipp = "tipp_sp_ergebnis" },
    { "spalte_beleg", "zustand", 16, kompakt = true },
    { "spalte_zeitraum", "text", 60, weg = 2, tipp = "tipp_sp_zeitraum" },
  },
  -- Ansicht "Besuch am AH" (wie _spalten der Seite mit ansicht "besuch"; Preis, Gebuehr und Haendler hat das Paket nicht)
  besuch = {
    { "spalte_nr", "zahl", 36, tipp = "tipp_sp_nr" },
    { "spalte_charakter", "text", 104, weg = 1 },
    { "sp_item", "item" },
    { "sp_menge", "zahl", 40 },
    { "spalte_ab", "geld", 112, geldart = "genau", tipp = "tipp_sp_ab" },
    { "spalte_erloes", "geld", 76, tipp = "tipp_sp_b_erloes" },
    { "spalte_chance", "zahl", 40, tipp = "tipp_sp_chance" },
    { "spalte_potenzial", "geld", 76, tipp = "tipp_sp_b_potenzial" },
    { "sp_zustand", "zustand", 16, kompakt = true, tipp = "tipp_sp_zustand" },
  },
  -- Verdraengt (wie _verdraengt der Seite)
  weg = {
    { "sp_aktion", "aktion", 104 },
    { "sp_item", "item" },
    { "sp_menge", "zahl", 40 },
    { "sp_grenze", "geld", 112, geldart = "genau", tipp = "sp_grenze_tipp" },
    { "sp_zweck", "text", 68 },
    { "spalte_grund", "text", 204, tipp = "tipp_sp_grund" },
  },
}
local LISTEN = { "alle", "verkaufen", "herstellen", "pruefen" }   -- Reiter mit der Liste der Engine (Filter, Zeit, Besuch)
-- Was eine Zeile schon als Spalte zeigt (sonst steht es im Tooltip)
local IN_SPALTE = {
  alle = { rang = true, zweck = true, charakter = true, grenze = true, einsatz = true },
  verkaufen = { charakter = true, grenze = true, frei = true, einstand = true, markt = true, chance = true },
  herstellen = { charakter = true, zweck = true, kosten = true, erloes = true, fehlt = true },
  pruefen = { zweck = true, grenze = true, einsatz = true },
  besuch = { charakter = true, grenze = true, erloes = true, chance = true, besuch = true },
}
local ZEITEN = { 5, 15, 30 }        -- wie zeitplan.BUDGETS; zt[i] gehoert zu ZEITEN[i]
local SCHRITT_ART = { ah = true, verarbeiten = true, haendler = true }
local WEG_GRUND = { mindest = true, verarbeiten = true, kaufzeile = true, rezept_topf = true, topf = true, doppelt = true, engine = true }
local WEG_ZEILEN = 6                -- so viele Zeilen hat die aufgeklappte Karte "Verdrängt"
local CHANCE_ART = { haendler = true, breit = true, duenn = true }
local CHANCE_ALT = 150 * 60        -- wie marktdaten.ALT_AB: ein Marktstand aelter als 2,5 Stunden

-- Filter fuer diese Sitzung (wie die Adresse der Seite: gilt fuer alle Reiter der Liste)
-- zeit: "alle" oder "5"/"15"/"30" (Filter Zeit); ansicht: "liste" oder "besuch"
local wahl = { zweck = "alle", charakter = "alle", mindestens = "alle", zeigen = "alles", zeit = "alle", ansicht = "liste" }
local neuGefiltert = false
local wegOffen = false              -- Karte "Verdrängt" aufgeklappt
local aktReiter = "alle"            -- zuletzt gezeichneter Reiter (Ansicht Besuch springt nach Verkaufen)

-- ---------------------------------------------------------------------------
-- Kleine Helfer
-- ---------------------------------------------------------------------------

local function Text(v)
  if type(v) == "string" and v ~= "" then
    return v
  end
  return nil
end

local function Flaeche()
  if RH.Grob and type(RH.Grob.Flaeche) == "function" then
    local ok, w, h = pcall(RH.Grob.Flaeche)
    if ok and tonumber(w) and tonumber(h) then
      return tonumber(w), tonumber(h)
    end
  end
  return FLAECHE_W, FLAECHE_H
end

local function Veraltet(r, jetzt)
  local bis = tonumber(r.bis) or 0
  return bis > 0 and bis < jetzt
end

-- Das Wort der Aktion wie AKTION_WORT der Seite ("Zum Händler", "Nachsehen"), aus GrobSprache (ue_aktion_...).
-- "Halten bis Raidstart" (S16): Aktion behalten mit der Kennung behalten|<item>|raid|<tag> (handel\auswertung\empfehlungen.py,
-- RAID_KENNUNG). Steht als "Halten" auch im Reiter Verkaufen; Grund, Beleg und gebundenes Gold im Tooltip (Feld grund).
local function RaidHalten(r)
  return tostring(r.a or "") == "behalten" and type(r.id) == "string" and string.find(r.id, "|raid|", 1, true) ~= nil
end

local function Wort(r)
  local a = tostring(r.a or "")
  if RaidHalten(r) then
    return T("aktion_raid_halten")
  end
  if AKTIONEN[a] then
    return L["ue_aktion_" .. a]
  end
  return a
end

local function ZweckText(r)
  local z = Text(r.zweck) or Text(r.topf)
  if z and ZWECKE[z] then
    return T("zweck_" .. z)
  end
  return z
end

local function Charaktere(r)
  local aus = {}
  for n in string.gmatch(tostring(r.charakter or ""), "[^,]+") do
    local name = string.match(n, "^%s*(.-)%s*$")
    if name and name ~= "" then
      table.insert(aus, name)
    end
  end
  return aus
end

-- Betrag fuer den Filter "Mindestens": Potenzial, sonst Einsatz (wie _betrag der Seite).
local function Betrag(r)
  local p = tonumber(r.pot) or 0
  if p > 0 then
    return p
  end
  return tonumber(r.einsatz) or 0
end

local function Item(r)
  local item = tonumber(r.item)
  if item and item <= 0 then
    item = nil
  end
  return item
end

local function Liste()
  local liste = GB.Daten("auftraege")
  if type(liste) ~= "table" then
    return {}
  end
  return liste
end

-- Freiwillige Abschnitte: handelnPlan (Zeitplan und Besuch am AH) und handelnWeg (Verdraengt). nil/leer, wenn sie fehlen.
local function Plan()
  local d = GB.Daten("handelnPlan")
  if type(d) == "table" then
    return d
  end
  return nil
end

-- Der Plan fuer "5"/"15"/"30" Minuten und der Index in zt (nil ohne Plan).
local function ZeitPlan(zeit)
  local d = Plan()
  local min = tonumber(zeit)
  if not d or not min or type(d.p) ~= "table" then
    return nil
  end
  for i, m in ipairs(ZEITEN) do
    if m == min then
      for _, p in ipairs(d.p) do
        if type(p) == "table" and tonumber(p.min) == min then
          return p, i
        end
      end
      return nil, i
    end
  end
  return nil
end

local function MitZeitplan()
  local d = Plan()
  return d ~= nil and type(d.p) == "table" and #d.p > 0
end

local function MitBesuch()
  local d = Plan()
  return d ~= nil and type(d.besuch) == "table"
end

local function Weg()
  local d = GB.Daten("handelnWeg")
  if type(d) ~= "table" then
    return {}
  end
  return d
end

-- Minuten mit einer Nachkommastelle, im Deutschen mit Komma (wie _komma der Seite).
local function Komma(x)
  x = tonumber(x) or 0
  local s
  if x == math.floor(x) then
    s = tostring(math.floor(x))
  else
    s = string.format("%.1f", x)
  end
  if texte == DE then
    s = string.gsub(s, "%.", ",")
  end
  return s
end

local function Ganz(v)
  local n = tonumber(v)
  if n and n > 0 then
    return n
  end
  return nil
end

-- Die Charaktere aller Zeilen (fuer den Filter), sortiert, hoechstens CHARAKTERE_MAX.
local function AlleCharaktere()
  local da, aus = {}, {}
  for _, r in ipairs(Liste()) do
    if type(r) == "table" then
      for _, n in ipairs(Charaktere(r)) do
        if not da[n] then
          da[n] = true
          table.insert(aus, n)
        end
      end
    end
  end
  table.sort(aus)
  while #aus > CHARAKTERE_MAX do
    table.remove(aus)
  end
  return aus
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal)
-- ---------------------------------------------------------------------------

local function BaueSpalten(plan)
  local spalten = {}
  for i, s in ipairs(plan) do
    local titel = texte[s[1]] and T(s[1]) or L[s[1]]
    local tipp = nil
    if s.tipp then
      tipp = texte[s.tipp] and T(s.tipp) or L[s.tipp]
    end
    spalten[i] = { titel = titel, art = s[2], breite = s[3], geldart = s.geldart, weg = s.weg, kompakt = s.kompakt, tipp = tipp }
  end
  return spalten
end

local function BaueFilter(p)
  local function Klick(gruppe, w)
    if wahl[gruppe] ~= w then
      wahl[gruppe] = w
      neuGefiltert = true
    end
    -- wie die Adressen der Seite: eine Zeit setzt die Ansicht auf Liste, der Besuch setzt die Zeit zurueck und gehoert zu Verkaufen
    if gruppe == "zeit" and w ~= "alle" then
      wahl.ansicht = "liste"
    elseif gruppe == "ansicht" and w == "besuch" then
      wahl.zeit = "alle"
      if aktReiter ~= "verkaufen" and RH.Grob and type(RH.Grob.Springe) == "function" then
        RH.Grob.Springe("handeln", "verkaufen")
        return
      end
    end
    RH.GrobZeichne()
  end
  local gruppen = {}
  local zweck = { { "alle", T("f_alle") } }
  for _, z in ipairs(ZWECK_FILTER) do
    table.insert(zweck, { z, T("zweck_" .. z) })
  end
  table.insert(gruppen, { "zweck", T("f_zweck"), wahl = zweck })
  local namen = AlleCharaktere()
  if #namen > 0 then
    local c = { { "alle", T("f_alle") } }
    for _, n in ipairs(namen) do
      table.insert(c, { n, n })
    end
    table.insert(gruppen, { "charakter", T("f_charakter"), wahl = c })
  end
  local m = { { "alle", T("f_alle") } }
  for _, g in ipairs(MINDESTENS) do
    table.insert(m, { tostring(g), T("f_ab_" .. g) })                 -- Woerter der Seite ("1g"), keine Geldformel
  end
  if MitZeitplan() then
    local z = { { "alle", T("f_alle") } }
    for _, min in ipairs(ZEITEN) do
      table.insert(z, { tostring(min), T("f_min_" .. min) })
    end
    table.insert(gruppen, { "zeit", T("f_zeit"), wahl = z })
  end
  if MitBesuch() then
    table.insert(gruppen, { "ansicht", T("f_ansicht"), wahl = { { "liste", T("f_liste") }, { "besuch", T("f_besuch") } } })
  end
  table.insert(gruppen, { "mindestens", T("f_mindestens"), wahl = m })
  table.insert(gruppen, { "zeigen", T("f_zeigen"), wahl = { { "alles", T("f_alles") }, { "ausfuehrbar", T("f_ausfuehrbar") } } })
  -- je Gruppe eine eigene Leiste: so koennen die Gruppen in die naechste Zeile fliessen, wenn die Breite nicht reicht
  p.filter = {}
  for i, g in ipairs(gruppen) do
    p.filter[i] = GB.BaueFilterLeiste(p, { g }, Klick)
    p.filter[i]:Hide()
  end
end

local function BaueKaufen(p, w)
  p.kaufen = {}
  p.kaufen.reihe = GB.BaueKachelReihe(p, 3, w, { bezug = p, punkt = "TOPLEFT", x = 0, y = 0 })
  local k = GB.BaueKarte(p, T("kl_titel"), "", { breite = w, hoehe = GB.KartenHoehe(80) })
  local x, y, iw = GB.KartenInnen(k)
  k.text = GB.BaueLeer(k)
  k.text:SetPoint("TOPLEFT", k, "TOPLEFT", x, y)
  k.text:SetWidth(iw)
  k.text2 = GB.BaueLeer(k)
  k.text2:SetPoint("TOPLEFT", k.text, "BOTTOMLEFT", 0, -6)
  k.text2:SetWidth(iw)
  k.knopf = GB.BaueAktion(k, "zur_kaufliste", function()
    if RH.Grob and type(RH.Grob.Springe) == "function" then
      RH.Grob.Springe("am_ah", "kaufen", {})
    end
  end, 160)
  k.knopf:SetPoint("BOTTOMLEFT", k, "BOTTOMLEFT", x, GB.KARTE_INNEN_Y)
  p.kaufen.karte = k
end

local function BaueHandeln(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  local w, h = Flaeche()
  p.breite, p.hoehe = w, h
  BaueFilter(p)
  -- je Reiter eine Karte mit ihrer Tabelle (gebaut einmal, gezeigt wird die des Reiters)
  p.karten = {}
  for _, reiter in ipairs({ "alle", "verkaufen", "herstellen", "pruefen", "chancen" }) do
    local titel = L["reiter_" .. reiter]
    if reiter == "chancen" then
      titel = T("ch_titel")
    end
    local k = GB.BaueKarte(p, titel, "", { breite = w, hoehe = h })
    local x, y, iw = GB.KartenInnen(k)
    k.tab = GB.BaueTabelle(k, BaueSpalten(PLAN[reiter]), { breite = iw, zeilen = ZEILEN_MAX, hoehe = ZEILE_HOCH, itemMin = ITEM_MIN,
                                                            fussUnten = true })
    k.tab:SetPoint("TOPLEFT", k, "TOPLEFT", x, y)
    p.karten[reiter] = k
  end
  -- Zeitplan (Spalte "Schritt" vorn), Besuch am AH und Verdraengt: nur, wenn das Paket die Abschnitte hat
  local function Karte(name, titel, plan, o)
    o = o or {}
    local k = GB.BaueKarte(p, titel, "", { breite = w, hoehe = h, klick = o.klick })
    local x, y, iw = GB.KartenInnen(k)
    k.tab = GB.BaueTabelle(k, BaueSpalten(plan), { breite = iw, zeilen = o.zeilen or ZEILEN_MAX, hoehe = ZEILE_HOCH, itemMin = ITEM_MIN,
                                                   fussUnten = true })
    k.tab:SetPoint("TOPLEFT", k, "TOPLEFT", x, y)
    p.karten[name] = k
  end
  if MitZeitplan() then
    for _, reiter in ipairs(LISTEN) do
      local plan = { { "spalte_schritt", "zahl", 48, tipp = "tipp_sp_schritt" } }
      for _, s in ipairs(PLAN[reiter]) do
        table.insert(plan, s)
      end
      Karte("zeit_" .. reiter, "", plan)
    end
  end
  if MitBesuch() then
    Karte("besuch", T("b_titel"), PLAN.besuch)
  end
  if #Weg() > 0 then
    Karte("weg", "", PLAN.weg, { zeilen = WEG_ZEILEN, klick = function()
      wegOffen = not wegOffen
      RH.GrobZeichne()
    end })
  end
  if MitZeitplan() or MitBesuch() then
    p.reihe = GB.BaueKachelReihe(p, 5, w, { bezug = p, punkt = "TOPLEFT", x = 0, y = 0 })
  end
  BaueKaufen(p, w)
  return p
end

-- ---------------------------------------------------------------------------
-- Zeichnen
-- ---------------------------------------------------------------------------

-- Die Filterleisten fliessen in Zeilen (FILTER_ABSTAND zwischen den Gruppen). Gibt die belegte Hoehe zurueck (0 ohne Filter).
local function LegeFilter(p, zeigen)
  local x, zeile = 0, 0
  for _, f in ipairs(p.filter) do
    if zeigen then
      local fw = GB.FuelleFilterLeiste(f, wahl)
      if x > 0 and x + FILTER_ABSTAND + fw > p.breite then
        zeile = zeile + 1
        x = 0
      end
      if x > 0 then
        x = x + FILTER_ABSTAND
      end
      f:ClearAllPoints()
      f:SetPoint("TOPLEFT", p, "TOPLEFT", x, -zeile * (FILTER_HOCH + FILTER_LUECKE))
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

local function Passt(r, jetzt)
  if wahl.zweck ~= "alle" and tostring(r.zweck or "") ~= wahl.zweck then
    return false
  end
  if wahl.charakter ~= "alle" then
    local drin = false
    for _, n in ipairs(Charaktere(r)) do
      drin = drin or n == wahl.charakter
    end
    if not drin then
      return false
    end
  end
  if wahl.mindestens ~= "alle" and Betrag(r) < (tonumber(wahl.mindestens) or 0) * G then
    return false
  end
  if wahl.zeigen == "ausfuehrbar" and (Veraltet(r, jetzt) or tonumber(r.erledigt) == 1) then
    return false
  end
  return true
end

local function Gefiltert()
  return wahl.zweck ~= "alle" or wahl.charakter ~= "alle" or wahl.mindestens ~= "alle" or wahl.zeigen ~= "alles"
end

-- Die Ansicht der Liste: "besuch", "zeit" oder nil (wie ansicht in _reiter_liste der Seite). Ohne Abschnitt im Paket keine.
local function Ansicht()
  if wahl.ansicht == "besuch" and MitBesuch() then
    return "besuch"
  end
  if wahl.zeit ~= "alle" and MitZeitplan() then
    return "zeit"
  end
  return nil
end

-- Schritt-Nr. einer Zeile im Zeitplan (zt[i]) bzw. Nr. im Besuch (bn); nil: nicht drin.
local function Nr(r, ansicht)
  if ansicht == "besuch" then
    return Ganz(r.bn)
  end
  local _, i = ZeitPlan(wahl.zeit)
  if i and type(r.zt) == "table" then
    return Ganz(r.zt[i])
  end
  return nil
end

-- Die Zeilen des Pakets fuer einen Reiter, in der Reihenfolge der Engine (veraltete stellt die Tabelle leise ans Ende); in den
-- Ansichten Zeit und Besuch nur die Zeilen mit Nummer, nach ihr sortiert. Gibt auch die Zahl aller Zeilen des Reiters zurueck.
local function Auswahl(reiter, jetzt, ansicht)
  local aus, alle = {}, 0
  local filter = FILTER[reiter]
  if ansicht == "besuch" then
    filter = { einstellen = true }
  end
  for i, r in ipairs(Liste()) do
    if type(r) == "table" and (not filter or filter[tostring(r.a or "")] or (filter.einstellen and ansicht ~= "besuch" and RaidHalten(r))) then
      alle = alle + 1
      local nr = nil
      if ansicht then
        nr = Nr(r, ansicht)
      end
      if Passt(r, jetzt) and (nr or not ansicht) then
        table.insert(aus, { r = r, nr = nr, i = i })
      end
    end
  end
  if ansicht then
    table.sort(aus, function(a, b)
      if a.nr ~= b.nr then
        return a.nr < b.nr
      end
      return a.i < b.i
    end)
  end
  return aus, alle
end

-- Tooltip der Zeile (ersetzt die Aufklappzeile der Seite): der Grund der Engine zuerst, dann was keine eigene Spalte hat.
local function TippZeile(reiter, r, jetzt)
  local spalte = IN_SPALTE[reiter] or {}
  local a = tostring(r.a or "")
  local verkauf = (a == "einstellen" or a == "haendler")
  local t = {}
  if Text(r.grund) then
    table.insert(t, r.grund)
  end
  if not spalte.rang and tonumber(r.rang) and tonumber(r.rang) > 0 then
    table.insert(t, TF("tipp_rang", tonumber(r.rang)))
  end
  local zweck = ZweckText(r)
  if not spalte.zweck and zweck then
    table.insert(t, TF("tipp_zweck", zweck))
  end
  if (not spalte.charakter or #Charaktere(r) > 1) and Text(r.charakter) then   -- mehrere: in der Spalte nur der erste und "+n"
    table.insert(t, TF("tipp_charakter", r.charakter))
  end
  if (tonumber(r.ziel) or 0) > 0 then
    table.insert(t, TF("tipp_bestand", tonumber(r.bestand) or 0, tonumber(r.ziel)))
  end
  local grenze = tonumber(r.grenze) or 0
  if not spalte.grenze and grenze > 0 then
    if verkauf then
      table.insert(t, TF("tipp_grenze_verkauf", GB.GeldGenau(grenze)))
    else
      table.insert(t, TF("tipp_grenze_kauf", GB.GeldGenau(grenze)))
    end
  end
  if not spalte.einsatz and (tonumber(r.einsatz) or 0) > 0 then
    table.insert(t, TF("tipp_einsatz", GB.GeldGenau(tonumber(r.einsatz))))
  end
  -- freiwillige Felder (Verkaufen, Herstellen), wo sie keine eigene Spalte haben
  if not spalte.frei and tonumber(r.frei) then
    table.insert(t, TF("tipp_frei", tonumber(r.frei)))
  end
  if not spalte.einstand and Ganz(r.einstand) then
    table.insert(t, TF("tipp_einstand", GB.GeldGenau(Ganz(r.einstand))))
  end
  if not spalte.markt and Ganz(r.markt) then
    table.insert(t, TF("tipp_markt", GB.GeldGenau(Ganz(r.markt))))
  end
  if not spalte.chance and tonumber(r.chance) then
    table.insert(t, TF("tipp_chance", tonumber(r.chance)))
  end
  if not spalte.kosten and Ganz(r.kosten) then
    table.insert(t, TF("tipp_kosten", GB.Geld(Ganz(r.kosten))))
  end
  if not spalte.erloes and Ganz(r.erloes) then
    table.insert(t, TF("tipp_erloes", GB.Geld(Ganz(r.erloes))))
  end
  if not spalte.fehlt and Ganz(r.fehlt) then
    table.insert(t, TF("tipp_fehlt", Ganz(r.fehlt)))
  end
  if not spalte.besuch and Ganz(r.bn) then
    table.insert(t, TF("tipp_besuch_nr", Ganz(r.bn)))
  end
  if tonumber(r.erledigt) == 1 then
    table.insert(t, GB.Farbig(GB.GRAU, T("tipp_erledigt")))
  end
  local frist = GB.Datum(r.frist)
  if RaidHalten(r) then
    if frist ~= "" then
      table.insert(t, TF("tipp_raidstart", frist))
    end
    table.insert(t, GB.Farbig(GB.GRAU, T("tipp_raid_hinweis")))
  elseif frist ~= "" then
    table.insert(t, TF("tipp_frist", frist))
  end
  if tonumber(r.bezahlbar) == 0 then
    if (tonumber(r.fg) or 0) > 0 then
      table.insert(t, GB.Farbig(GB.GELB, TF("tipp_zurueck_fehlt", GB.Geld(tonumber(r.fg)))))
    else
      table.insert(t, GB.Farbig(GB.GELB, T("tipp_zurueck")))
    end
  end
  if Veraltet(r, jetzt) then
    table.insert(t, GB.Farbig(GB.GELB, T("tipp_veraltet")))
  end
  if DATENSTAND[r.ds] then
    local d = T("tipp_" .. r.ds)
    if Text(r.dg) then
      d = d .. ": " .. r.dg
    end
    table.insert(t, GB.Farbig(GB.GRAU, d))
  end
  return t
end

-- Die Zellen einer Zeile, je nach Reiter (Reihenfolge wie PLAN).
local function Zellen(reiter, r, jetzt)
  local a = tostring(r.a or "")
  local wort = Wort(r)
  if DATENSTAND[r.ds] then
    wort = wort .. GB.Farbig(GB.GRAU, " ~")                 -- Datenstand nicht voll: Kennzeichen, das Wort steht im Tooltip
  end
  local aktion = { wort = wort, symbol = "aktion_" .. a }
  if tonumber(r.bezahlbar) == 0 then
    aktion = { wort = wort, symbol = "zustand_zurueckgestellt", farbe = GB.GRAU }   -- Wort und Grund im Tooltip
  end
  local grenze = nil
  if (tonumber(r.grenze) or 0) > 0 then
    local vor = "≤"
    if a == "einstellen" then
      vor = "≥"
    end
    grenze = { kupfer = tonumber(r.grenze), vor = vor }
  end
  local zustand = { beleg = Text(r.beleg) or "keine Daten" }
  if Veraltet(r, jetzt) then
    zustand = { beleg = "veraltet" }
  elseif tonumber(r.erledigt) == 1 then
    zustand = { text = "", symbol = "zustand_ok" }          -- erledigt: Haken, das Wort steht im Tooltip
  end
  local einsatz = nil
  if (tonumber(r.einsatz) or 0) > 0 then
    einsatz = tonumber(r.einsatz)
  end
  local pot = nil
  if (tonumber(r.pot) or 0) > 0 then
    pot = tonumber(r.pot)
  end
  local menge = tonumber(r.menge)
  if menge and menge <= 0 then
    menge = nil
  end
  local rang = tonumber(r.rang)
  if rang and rang <= 0 then
    rang = nil
  end
  local item = { item = Item(r), name = Text(r.name), q = r.q }
  local namen = Charaktere(r)
  local wer = namen[1]
  if #namen > 1 then
    wer = wer .. " +" .. (#namen - 1)
  end
  local ab = nil
  if a == "einstellen" and grenze then
    ab = grenze.kupfer
  end
  local chance = nil
  if tonumber(r.chance) then
    chance = tonumber(r.chance) .. " %"
  end
  if reiter == "besuch" then
    return { Ganz(r.bn), wer, item, menge, ab, Ganz(r.erloes), chance, pot, zustand }
  elseif reiter == "verkaufen" then
    return { aktion, item, wer, menge, tonumber(r.frei), Ganz(r.einstand), Ganz(r.markt), ab, pot, chance, zustand }
  elseif reiter == "herstellen" then
    return { item, menge, Ganz(r.kosten), Ganz(r.erloes), pot, Ganz(r.fehlt), wer, ZweckText(r), zustand }
  elseif reiter == "pruefen" then
    return { item, menge, grenze, einsatz, pot, ZweckText(r), zustand }
  end
  return { rang, aktion, item, menge, grenze, einsatz, pot, ZweckText(r), wer, zustand }
end

local function Datenstand()
  local z = {}
  local frist = nil
  for _, r in ipairs(Liste()) do
    if type(r) == "table" and (r.a == "kaufen" or r.a == "farmen") and Text(r.frist) then
      if frist and frist ~= r.frist then
        frist = false
      elseif frist == nil then
        frist = r.frist
      end
    end
  end
  if frist then
    table.insert(z, RH.LF("ue_frist_versorgung", GB.Datum(frist)))
  end
  local stand = tonumber(GB.Daten("preisstand"))
  if stand and stand > 0 then
    table.insert(z, RH.LF("ue_marktstand", GB.Wann(stand)))
  end
  return table.concat(z, " · ")
end

-- Unter der Tabelle: "Gold dafür" (kurz; voll im Tooltip der Karte) und die Zahl der Zeilen wie die Seite.
local function Fuss(gezeigt, alle)
  local teile, tipp = {}, {}
  local u = GB.Daten("uebersicht")
  local t = type(u) == "table" and u.toepfe or nil
  if type(t) == "table" then
    local hg, hgGenau = "-", "-"
    if tonumber(t.hg) then
      hg, hgGenau = GB.Kurz(tonumber(t.hg)), GB.Geld(tonumber(t.hg))
    end
    table.insert(teile, RH.LF("ue_gold_dafuer_kurz", GB.Kurz(tonumber(t.ve) or 0), GB.Kurz(tonumber(t.he) or 0), hg))
    table.insert(tipp, RH.LF("ue_gold_dafuer", GB.Geld(tonumber(t.ve) or 0), GB.Geld(tonumber(t.he) or 0), hgGenau))
  end
  if gezeigt ~= alle then
    table.insert(teile, TF("von_zahl", gezeigt, alle))
  elseif alle == 1 then
    table.insert(teile, T("zeilen_eins"))
  else
    table.insert(teile, TF("zeilen_zahl", alle))
  end
  local erzeugt = tonumber(GB.Daten("auftraegeErzeugt")) or tonumber(GB.Daten("erzeugt")) or 0
  if erzeugt > 0 then
    table.insert(teile, TF("erzeugt", GB.Wann(erzeugt)))
  end
  return GB.Farbig(GB.GRAU, table.concat(teile, " · ")), tipp
end

-- Karte und Tabelle unter die Filter legen; die Karte reicht bis an den unteren Rand der Flaeche (abzueglich `unten`).
local function LegeKarte(p, k, oben, unten)
  k:ClearAllPoints()
  k:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -oben)
  local hoehe = p.hoehe - oben - (unten or 0)
  local zeilen = math.floor((hoehe - GB.KartenHoehe(0) - TAB_RAND) / ZEILE_HOCH)
  return hoehe, math.max(1, math.min(ZEILEN_MAX, zeilen))
end

-- Der Satz zu einem Schritt des Zeitplans (wie _schritt_text der Seite, aus den Feldern von handelnPlan.p[].s[]).
local function SchrittText(s)
  if type(s) ~= "table" then
    return nil
  end
  local kopf = TF("z_kopf", GB.Geld(tonumber(s.w) or 0), Komma(s.m), GB.Geld(tonumber(s.jm) or 0))
  local art = tostring(s.a or "")
  if art == "ah" then
    local n, al = tonumber(s.n) or 0, tonumber(s.al) or 0
    if al > n then
      return TF("z_s_ah_von", tostring(s.c or ""), n, al, kopf)
    end
    return TF("z_s_ah", tostring(s.c or ""), n, kopf)
  elseif art == "verarbeiten" then
    local name = GB.ItemName(Ganz(s.i), "?")
    return TF("z_s_verarbeiten", tostring(name), tonumber(s.mal) or 0, tonumber(s.st) or 0, kopf)
  end
  return TF("z_s_haendler", tonumber(s.n) or 0, kopf)
end

-- Kacheln des Zeitplans (wie _zeit_kacheln der Seite).
local function ZeitKacheln(zp)
  local d = Plan() or {}
  local schwelle = tonumber(d.s) or 0
  local min = tonumber(zp.min) or 0
  local schritte = type(zp.s) == "table" and zp.s or {}
  if #schritte == 0 then
    return { { titel = TF("z_k_plan", min), wert = "–", klein = T("z_k_nichts") },
             { titel = T("z_k_schwelle"), wert = GB.Geld(schwelle), klein = T("z_k_je_min") } }
  end
  local arten = {}
  for _, s in ipairs(schritte) do
    if type(s) == "table" and SCHRITT_ART[tostring(s.a or "")] then
      table.insert(arten, T("z_art_" .. s.a))
    end
  end
  return { { titel = TF("z_k_plan", min), wert = "+" .. GB.Geld(tonumber(zp.w) or 0), klein = T("z_k_geschaetzt"), farbe = "gruen" },
           { titel = T("z_k_gebraucht"), wert = TF("z_k_min", Komma(zp.g)), klein = TF("z_k_von", min) },
           { titel = T("z_k_je_minute"), wert = GB.Geld(tonumber(zp.jm) or 0), klein = TF("z_k_schwelle_kurz", GB.Kurz(schwelle)) },
           { titel = T("z_k_schritte"), wert = GB.Zahl(#schritte), klein = table.concat(arten, " · "), tipp = table.concat(arten, " · ") } }
end

-- Kacheln und Kartentooltip des Besuchs am AH (wie _besuch_kacheln und die Charaktertabelle der Seite).
local function BesuchKacheln()
  local b = (Plan() or {}).besuch or {}
  local schwelle, mw = tonumber(b.s) or 0, tonumber(b.mw) or 0
  local satz = TF("b_schwelle", GB.Kurz(schwelle), GB.Kurz(mw))
  local c = nil
  local tipp = { T("b_hinweis") }
  for _, x in ipairs(type(b.c) == "table" and b.c or {}) do
    if type(x) == "table" then
      if c == nil and x.n ~= nil and x.n == b.b then
        c = x
      end
      local z = TF("b_char", tostring(x.n or ""), tonumber(x.p) or 0, GB.Geld(tonumber(x.w) or 0), Komma(x.m), GB.Geld(tonumber(x.jm) or 0),
                   GB.Geld(tonumber(x.k) or 0))
      if (tonumber(x.wa) or 0) > 0 then
        z = z .. ", " .. TF("b_wartet", tonumber(x.wa))
      end
      if tonumber(x.l) == 1 then
        z = z .. " · " .. GB.Farbig(GB.GRUEN, T("b_lohnt"))
      end
      table.insert(tipp, z)
    end
  end
  if c == nil or (tonumber(c.p) or 0) == 0 then
    return { { titel = T("b_k_lohnt"), wert = T("b_nein"), klein = T("b_nichts") },
             { titel = T("z_k_schwelle"), wert = GB.Geld(schwelle), klein = satz } }, tipp
  end
  local lohnt = tonumber(b.l) == 1
  local wort, farbe = T("b_nein"), "gelb"
  if lohnt then
    wort, farbe = T("b_ja"), "gruen"
  end
  local name = tostring(c.n or "")
  return { { titel = T("b_k_lohnt"), wert = wort, klein = name, farbe = farbe, tipp = name .. " · " .. satz },
           { titel = T("b_k_bringt"), wert = "+" .. GB.Geld(tonumber(c.w) or 0), klein = T("b_k_bringt_klein"), farbe = lohnt and "gruen" or nil },
           { titel = T("b_k_dauert"), wert = TF("b_k_etwa", math.max(1, math.floor((tonumber(c.m) or 0) + 0.5))), klein = TF("b_k_posten", tonumber(c.p) or 0) },
           { titel = T("z_k_je_minute"), wert = GB.Geld(tonumber(c.jm) or 0), klein = TF("z_k_schwelle_kurz", GB.Kurz(schwelle)) },
           { titel = T("b_k_kasse"), wert = GB.Geld(tonumber(c.k) or 0), klein = TF("b_k_gebuehren", GB.Kurz(tonumber(c.gb) or 0)) } }, tipp
end

-- Karte "Verdrängt" unten in der Flaeche (wie _verdraengt der Seite): zugeklappt nur die Titelzeile. Gibt die belegte Hoehe zurueck.
local function ZeichneWeg(p, reiter, ansicht)
  local k = p.karten.weg
  if not k then
    return 0
  end
  local filter = FILTER[reiter]
  if ansicht == "besuch" then
    filter = { einstellen = true }
  end
  local zeilen = {}
  for _, r in ipairs(Weg()) do
    local a = type(r) == "table" and tostring(r.a or "") or ""
    if a ~= "" and (not filter or filter[a]) then
      local w = tostring(r.w or "")
      local grund = T("weg_engine")
      if WEG_GRUND[w] then
        grund = T("weg_" .. w)
      end
      local grenze = nil
      if Ganz(r.grenze) then
        local vor = "≤"
        if a == "einstellen" then
          vor = "≥"
        end
        grenze = { kupfer = Ganz(r.grenze), vor = vor }
      end
      table.insert(zeilen, { zellen = { { wort = Wort(r), symbol = "aktion_" .. a }, { item = Item(r), name = Text(r.name), q = r.q }, Ganz(r.menge),
                                        grenze, ZweckText(r), grund },
                             tipp = { grund }, item = Item(r) })
    end
  end
  if #zeilen == 0 then
    k:Hide()
    return 0
  end
  local hoehe = GB.KartenHoehe(0)
  if wegOffen then
    local n = math.min(#zeilen, WEG_ZEILEN)
    hoehe = GB.KartenHoehe(TAB_RAND + n * ZEILE_HOCH)
    k.tab:Show()
    GB.FuelleTabelle(k.tab, zeilen, { zeilen = n })
  else
    k.tab:Hide()
  end
  k:ClearAllPoints()
  k:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -(p.hoehe - hoehe))
  local verweis = ""
  if wegOffen then
    verweis = T("weg_verweis")
  end
  GB.FuelleKarte(k, { hoehe = hoehe, titel = TF("weg_titel", #zeilen), verweis = verweis, tipp = T("weg_verweis") .. "\n" .. T("weg_tipp") })
  return hoehe + GB.KARTE_ABSTAND
end

local function ZeichneListe(p, reiter)
  local jetzt = time()
  local ansicht = Ansicht()
  local oben = LegeFilter(p, true)
  if oben > 0 then
    oben = oben + GB.KARTE_ABSTAND
  end
  local name, zreiter, titel = reiter, reiter, L["reiter_" .. reiter]
  local kacheln, ktipp, zp = nil, {}, nil
  if ansicht == "besuch" then
    name, zreiter, titel = "besuch", "besuch", T("b_titel")
    kacheln, ktipp = BesuchKacheln()
  elseif ansicht == "zeit" then
    name = "zeit_" .. reiter
    zp = ZeitPlan(wahl.zeit)
    titel = TF("z_titel", tonumber(wahl.zeit) or 0)
    if zp then
      kacheln = ZeitKacheln(zp)
    end
    ktipp = { T("z_hinweis") }
  end
  if p.reihe then
    p.reihe.y = -oben
    if GB.FuelleKachelReihe(p.reihe, kacheln or {}, { breite = p.breite }) > 0 then
      oben = oben + p.reihe.hoehe + GB.KARTE_ABSTAND
    end
  end
  local unten = ZeichneWeg(p, reiter, ansicht)
  local k = p.karten[name] or p.karten[reiter]
  local hoehe, sichtbar = LegeKarte(p, k, oben, unten)
  local auswahl, alle = Auswahl(reiter, jetzt, ansicht)
  local zeilen = {}
  local bezahlbar, zurueck, veraltet, nichtVoll = 0, 0, 0, 0
  for _, e in ipairs(auswahl) do
    local r = e.r
    local alt = Veraltet(r, jetzt)
    if DATENSTAND[r.ds] then
      nichtVoll = nichtVoll + 1
    end
    if alt then
      veraltet = veraltet + 1
    end
    if tonumber(r.bezahlbar) == 1 then
      bezahlbar = bezahlbar + 1
    elseif tonumber(r.bezahlbar) == 0 then
      zurueck = zurueck + 1
    end
    local zellen, tipp = Zellen(zreiter, r, jetzt), TippZeile(zreiter, r, jetzt)
    if ansicht == "zeit" then
      table.insert(zellen, 1, e.nr)
      local satz = zp and type(zp.s) == "table" and SchrittText(zp.s[e.nr])
      if satz then
        table.insert(tipp, 1, satz)
      end
      table.insert(tipp, 1, TF("tipp_schritt", e.nr, tonumber(wahl.zeit) or 0))
    end
    table.insert(zeilen, { zellen = zellen, tipp = tipp, item = Item(r), leise = (alt or tonumber(r.erledigt) == 1) or nil })
  end
  local fuss, tipp = Fuss(#zeilen, alle)
  table.insert(tipp, 1, T("hinweis"))
  for i, t in ipairs(ktipp) do
    table.insert(tipp, 1 + i, t)
  end
  if bezahlbar + zurueck > 0 then
    table.insert(tipp, TF("bezahlbar", bezahlbar, zurueck))
  end
  if veraltet > 0 then
    table.insert(tipp, TF("veraltet_zahl", veraltet))
  end
  if nichtVoll > 0 then
    table.insert(tipp, GB.Farbig(GB.GRAU, T("hinweis_datenstand")))
  end
  local verweis = Datenstand()
  if zp and (tonumber(zp.d) or 0) > 0 then
    local d = TF("z_draussen", tonumber(zp.d))
    if verweis ~= "" then
      verweis = d .. " · " .. verweis
    else
      verweis = d
    end
  end
  GB.FuelleKarte(k, { hoehe = hoehe, titel = titel, verweis = verweis, tipp = table.concat(tipp, "\n") })
  local leer = T("leer")
  if ansicht == "zeit" then
    leer = T("z_leer")
  elseif ansicht == "besuch" then
    leer = T("b_leer")
  elseif Gefiltert() then
    leer = T("leer_filter")
  end
  local o = { zeilen = sichtbar, leer = leer, fuss = fuss }
  if neuGefiltert then
    o.seite = 1
  end
  neuGefiltert = false
  return GB.FuelleTabelle(k.tab, zeilen, o)
end

local function ChanceTipp(c)
  local t = { T("ch_tipp_pruefen") }
  local art = tostring(c.a or "")
  if CHANCE_ART[art] then
    table.insert(t, T("ch_tipp_" .. art))
  end
  if (tonumber(c.g) or 0) > 0 then
    table.insert(t, TF("tipp_grenze_kauf", GB.GeldGenau(tonumber(c.g))))
  end
  local ob = tonumber(c.ob) or 0
  if ob == 1 then
    table.insert(t, T("ch_tipp_orderbuch"))
  elseif ob == 2 then
    table.insert(t, GB.Farbig(GB.GELB, T("ch_tipp_orderbuch_alt")))
  else
    table.insert(t, GB.Farbig(GB.GRAU, T("ch_tipp_geschaetzt")))
  end
  if tonumber(c.z) then
    table.insert(t, GB.Farbig(GB.GRAU, TF("ch_tipp_stand", GB.Wann(tonumber(c.z)))))
  end
  table.insert(t, T("tipp_nur_ansehen"))
  return t
end

-- Zeitraum wie _zeitraum der Seite: "< 1 Tag", "1 Tag", "3 Tage".
local function Zeitraum(tage)
  tage = tonumber(tage)
  if not tage then
    return nil
  end
  if tage < 1 then
    return T("ch_tag_unter")
  end
  local n = math.ceil(tage - 1e-9)
  if n == 1 then
    return T("ch_tag_eins")
  end
  return TF("ch_tage", n)
end

local function ZeichneChancen(p)
  LegeFilter(p, false)
  local k = p.karten.chancen
  local hoehe, sichtbar = LegeKarte(p, k, 0)
  local d = GB.Daten("handelnChancen")
  local zeilen, leer = {}, T("ch_leer")
  local verweis, tipp = {}, { T("ch_hinweis") }
  if type(d) == "table" then
    if tonumber(d.g) ~= 1 then
      leer = T("ch_anker")
    else
      leer = T("ch_keine")
      for _, c in ipairs(type(d.i) == "table" and d.i or {}) do
        local item = type(c) == "table" and tonumber(c.id)
        if item and item > 0 then
          local art = tostring(c.a or "")
          local wort = art
          if CHANCE_ART[art] then
            wort = T("ch_art_" .. art)
          end
          local e, pp = tonumber(c.e), tonumber(c.p)
          local ziel = nil
          if e and pp then
            ziel = e + pp
          end
          local beleg = { beleg = "geschätzt" }
          if tonumber(c.ob) == 2 then
            beleg = { beleg = "veraltet" }
          end
          table.insert(zeilen, { zellen = { { item = item, name = Text(c.name) }, wort, tonumber(c.m), e, ziel, pp,
                                            { text = T("ch_pruefen"), farbe = GB.GELB }, beleg, Zeitraum(c.t) },
                                 tipp = ChanceTipp(c), item = item })
        end
      end
      local gesamt = tonumber(d.n) or 0
      if gesamt > #zeilen and #zeilen > 0 then
        table.insert(verweis, TF("ch_von", #zeilen, gesamt))
      end
    end
    local z = tonumber(d.z) or 0
    if z > 0 then
      local stand = RH.LF("ue_marktstand", GB.Wann(z))
      if time() - z > CHANCE_ALT then
        stand = GB.Farbig(GB.GELB, stand .. " (" .. T("ch_alt") .. ")")
      end
      table.insert(verweis, stand)
    end
  end
  GB.FuelleKarte(k, { hoehe = hoehe, verweis = table.concat(verweis, " · "), tipp = table.concat(tipp, "\n") })
  return GB.FuelleTabelle(k.tab, zeilen, { zeilen = sichtbar, leer = leer, fuss = GB.Farbig(GB.GRAU, T("ch_browser")) })
end

-- Die eine Kaufliste: RH.Kauf.Liste() (offen jetzt), sonst der Abschnitt kaufliste. nil: keine von beiden.
local function Kaufliste()
  if RH.Kauf and type(RH.Kauf.Liste) == "function" then
    local ok, liste, kopf = pcall(RH.Kauf.Liste)
    if ok and type(liste) == "table" then
      -- Die Wartenden stehen im Kopf (kopf.warten), nicht in den Zeilen.
      local warten = type(kopf) == "table" and type(kopf.warten) == "table" and #kopf.warten or 0
      return (type(liste.zeilen) == "table" and liste.zeilen) or liste, nil, warten
    end
  end
  local kl = GB.Daten("kaufliste")
  if type(kl) == "table" and type(kl.zeilen) == "table" then
    local warten = type(kl.warten) == "table" and #kl.warten or 0
    return kl.zeilen, kl.teil, warten
  end
  return nil
end

-- Kaufen (Ein Fenster): Kennzahlen der einen Kaufliste und der Weg dorthin; keine zweite Liste.
local function ZeichneKaufen(p)
  LegeFilter(p, false)
  local liste, teil, warten = Kaufliste()
  warten = warten or 0
  local zahl, summe, unter = 0, 0, 0
  if liste then
    for _, kz in ipairs(liste) do
      if type(kz) == "table" then
        local offen = tonumber(kz.offenJetzt) or tonumber(kz.bedarf) or 0
        if offen > 0 then
          zahl = zahl + 1
          local kosten = tonumber(kz.kostenJetzt) or tonumber(kz.kosten)
          if kosten then
            summe = summe + kosten
          else
            teil = true
          end
          if (tonumber(kz.unterJetzt) or tonumber(kz.unter) or 0) > 0 then
            unter = unter + 1
          end
        end
      end
    end
  else
    -- aelteres Paket: die Kaufzeilen der Engine zaehlen (nichts wird hier gekauft)
    for _, r in ipairs(Liste()) do
      if type(r) == "table" and FILTER.kaufen[tostring(r.a or "")] then
        zahl = zahl + 1
        summe = summe + math.max(0, tonumber(r.einsatz) or 0)
      end
    end
  end
  local kauf = p.kaufen
  local k = kauf.karte
  local oben = 0
  if zahl > 0 or warten > 0 then
    local kosten = { titel = T("kl_k_kosten"), wert = GB.Geld(summe) }
    if teil then
      kosten.klein, kosten.farbe = T("kl_k_teil"), "gelb"
    end
    local unterK = { titel = T("kl_k_unter"), wert = GB.Zahl(unter), klein = T("kl_k_keine_warten") }
    if warten > 0 then
      unterK.klein, unterK.farbe = TF("kl_k_warten", warten), "gelb"
    end
    if not liste then
      unterK = nil
    end
    GB.FuelleKachelReihe(kauf.reihe, { { titel = T("kl_k_posten"), wert = GB.Zahl(zahl), symbol = "aktion_kaufen" }, kosten, unterK },
                         { breite = p.breite })
    oben = kauf.reihe.hoehe + GB.KARTE_ABSTAND
    k.text:SetText(T("kl_verweis"))
    if liste then
      k.text2:SetText("")
    else
      k.text2:SetText(T("kl_engine"))
    end
  else
    GB.FuelleKachelReihe(kauf.reihe, {}, { breite = p.breite })
    k.text:SetText(T("kl_leer"))
    k.text2:SetText("")
  end
  k:ClearAllPoints()
  k:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -oben)
  GB.FuelleKarte(k, {})
  k.knopf.text:SetText(GB.Aktion("zur_kaufliste") .. " (" .. zahl .. ")")
  if RH.Grob and type(RH.Grob.Springe) == "function" then
    GB.SetzeAktion(k.knopf, true, nil)
  else
    GB.SetzeAktion(k.knopf, false, T("kl_kein_springen"))
  end
  k.knopf:Show()
  return true
end

local function ZeichneHandeln(p, reiter)
  if GB.Kampf() then
    return true
  end
  local liste = false
  for _, r in ipairs(LISTEN) do
    liste = liste or r == reiter
  end
  if reiter ~= "kaufen" and reiter ~= "chancen" and not liste then
    reiter = "alle"
  end
  aktReiter = reiter
  for _, k in pairs(p.karten) do
    k:Hide()                       -- die Zeichnung zeigt die Karten, die sie braucht (GB.FuelleKarte)
  end
  if p.reihe then
    GB.FuelleKachelReihe(p.reihe, {}, { breite = p.breite })
  end
  if reiter ~= "kaufen" then
    GB.FuelleKachelReihe(p.kaufen.reihe, {}, { breite = p.breite })
    p.kaufen.karte:Hide()
  end
  if reiter == "kaufen" then
    return ZeichneKaufen(p)
  elseif reiter == "chancen" then
    return ZeichneChancen(p)
  end
  return ZeichneListe(p, reiter)
end

if RH.GrobBereich then
  RH.GrobBereich("handeln", BaueHandeln, ZeichneHandeln)
end
