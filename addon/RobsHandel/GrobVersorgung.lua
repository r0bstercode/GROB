-- RobsHandel, GROB-Bereich "Versorgung" (Welle 2; S2d: gebaut wie die Seite /versorgung, doku\Gestaltung-Regeln.md Abschnitt 8).
--
-- Flaeche RH.Grob.Flaeche() (760 x 500), Kacheln in EINER Kachelreihe, Listen als GB.BaueTabelle in Karten,
-- Gruende und Rechnungen im Tooltip der Zeile. Reiter:
--  - Vorrat: Kacheln Posten gedeckt, Rest kostet, Raid reicht fuer, Ein Raidabend kostet (je Woche), Plaetze; Filter Profil
--    (versorgung.pf, items[].pr; ab zwei Profilen); darunter "Was eine Raidstunde kostet" (versorgung.raidstunde); Tabelle Platz, Item, Bestand (mit
--    Vorratsbalken), Min., Ziel, Max., fehlt, bis Ziel, Zustand, Aktion (Paket: versorgung, uebersicht, versVerbrauch). "Bestand"
--    zaehlt das Addon selbst nach: Bestand laut Stand ohne das, was dieser Charakter damals in Taschen und Bank hatte, plus was er jetzt
--    hat (gold, wenn es abweicht); "unterwegs" sind bestaetigte Kaeufe seit dem Stand (RH.Kauf.Gekauft, KaufLage.lua).
--    Ohne Paket: die eigene Vorratsliste als Summe (RH.ListenLage aus KaufLage.lua).
--  - Einkauf (Ein Fenster): gekauft wird in der einen Kaufliste "Am AH". Oben der Verweis (Posten fuer den Vorrat, Summe, wie viele
--    jetzt unter dem Limit liegen; RH.Kauf.Liste({ art = "vorrat" }), sonst kaufliste) mit dem Knopf "Zur Kaufliste" ->
--    RH.Grob.Springe("am_ah", "kaufen", { art = "vorrat" }); darunter zum Lesen "Heute kaufen" (Paket: einkauf, Beleg aus auftraege),
--    "Herstellen" (Paket: versorgung.herstellen mit Kosten, gegen fertig kaufen, Regel; sonst auftraege mit Aktion herstellen) und
--    "Noch warten" (Paket: versorgung, Aktion warten, mit Preislage und Warum). Die drei Tabellen teilen sich die Hoehe nach Bedarf.
--  - Verbrauch: Kacheln (Raidabende gemessen, ein Abend kostet, laut Katalog), der Taschencheck (Paket: raid, raidCharakter; Taschen
--    live gezaehlt) und "Gemessen gegen Katalog" (Paket: versVerbrauch), wie die Seite erst ab dem ersten gemessenen Raidabend.
--  - Buffs: "Verbrauchsgueter und ihr Buff" und "Gesehene Benutzungen" (Paket: versBuffs).
--  - Raidzettel: Kacheln Offene Raids, Raidkasse, Danach frei und je offenem Raid eine Tabelle (Paket: versRaid); ohne offenen Raid
--    ein ruhiger Satz und der Weg zum Taschencheck unter Verbrauch.
-- Hier wird nichts gerechnet, was der Companion rechnet; gekauft wird nichts. Neu gezeichnet wird auf BAG_UPDATE_DELAYED (gedrosselt
-- im Fenster, nur wenn dieser Bereich offen ist). Alle Rahmen entstehen in BaueVersorgung; Blaettern macht jede Tabelle selbst.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local KACHEL_HOCH = 42
local ABSTAND = 8                  -- zwischen Kacheln, Reihen und Karten (GB.KARTE_ABSTAND)
local ZEILE_HOCH = 24              -- Vorrat und Einkauf: Itemzeile (Bild 20)
local KLEIN_HOCH = 22              -- Verbrauch und Buffs: zwei Tabellen uebereinander
local TAB_KOPF, TAB_FUSS = 14, 18
local FILTER_HOCH = 16             -- Hoehe der Filterleiste (GB.BaueFilterLeiste)
local BALKEN_BREITE = 44           -- Vorratsbalken in der Spalte Bestand, die Zahl steht rechts daneben
local ITEM_MIN = 160
local VERWEIS_HOCH = 68             -- Einkauf: Karte mit dem Knopf "Zur Kaufliste"
local EINKAUF_ZEILEN = 7            -- Einkauf: so viele Zeilen hat eine der drei Tabellen hoechstens (die drei teilen sich die Hoehe)
local STUNDE_ZEILEN = 6             -- Vorrat: "Was eine Raidstunde kostet" hoechstens so viele Zeilen (Rest blaettern)
local PROFILE_MAX = 4               -- Vorrat: Knoepfe fuer Profile im Filter
local RAIDS_MAX = 3                 -- Raidzettel: so viele offene Raids schickt das Paket hoechstens (grobexport\raidzettel.MAX_RAIDS)
local zustandVorrat = { profil = nil, slot = {} }

-- ---------------------------------------------------------------------------
-- Eigene Texte (de + en), gleiches Muster wie GrobSprache.lua. Die deutschen Woerter sind die der Seite.
-- ---------------------------------------------------------------------------

local DE = {
  f_alle = "alle",
  f_profil = "Profil",
  vorrat_profil_leer = "Kein Posten mit Verbrauch in diesem Profil.",
  k_heutige = "zu heutigen Preisen",
  k_woche = "je Woche %s",
  k_woche_abende = "je Woche %s bei %s Abenden",
  k_plaetze = "Plätze",
  k_plaetze_klein = "Taschen und Bank für das Ziel",
  rs_titel = "Was eine Raidstunde kostet",
  rs_hinweis = "Diese Buffs ersetzen sich wahrscheinlich gegenseitig: Du zahlst nur für einen, der billigere kann genügen.",
  rs_tipp_gruppe = "Ausschlussgruppe: %s",
  rs_tipp_je = "je Raidstunde: aufgerundet 60 / Dauer Stück mal Preis.",
  rs_keine_daten = "keine Daten",
  rs_geplant = "geplant",
  rs_stapelt = "stapelt",
  rs_ueberschreibt = "überschreibt",
  rs_widerspruch = "widersprüchlich",
  rs_vermutet = "vermutet",
  spalte_gruppe = "Gruppe",
  spalte_preis = "Preis",
  spalte_je_stunde = "je Raidstunde",
  spalte_geplant = "geplant",
  spalte_belegt = "Gruppe belegt",
  spalte_fertig = "gegen fertig kaufen",
  spalte_hkosten_tipp = "Zutaten kaufen plus entgangener Erlös der Zutaten aus dem Lager.",
  spalte_fertig_tipp = "Was dieselbe Menge fertig am AH kostete, nach dem Orderbuch.",
  spalte_warum = "Warum",
  spalte_warum_tipp = "Warum der Posten noch wartet; der ganze Satz steht im Tooltip der Zeile.",
  spalte_spanne = "Spanne",
  hz_keine_daten = "keine Daten",
  hz_nicht_zu_haben = "nicht zu haben",
  hz_ersparnis = "Selbst herstellen spart %s.",
  warten_abst = "%s %%",
  warum_farmen = "farmen",
  warum_quest = "Quest",
  warum_gebunden = "gebunden",
  warum_unbekannt = "unbekannt",
  warum_kein_preis = "kein Preis",
  warum_teuer = "teuer",
  warum_abwarten = "abwarten",
  warum_tipp_farmen = "Kommt vom Farmen, nicht vom Auktionshaus.",
  warum_tipp_quest = "Kommt aus einer Quest, nicht vom Auktionshaus.",
  warum_tipp_gebunden = "Gebunden, nicht im Auktionshaus zu kaufen.",
  warum_tipp_unbekannt = "Item unbekannt: es gibt keinen Preis.",
  warum_tipp_kein_preis = "Es gibt keinen Preis.",
  warum_tipp_teuer = "Der Preis liegt über der Grenze.",
  warum_tipp_abwarten = "Der Rest bis zum Ziel kostet mehr als die Grenze für sofort.",
  k_offen = "Offene Raids",
  k_offen_klein = "%d Zeilen mit Fehlmenge",
  k_kasse = "Raidkasse",
  k_kasse_klein = "günstigster Weg je Zeile",
  k_teils = "teils geschätzt",
  k_ohne_preis = "ohne Preis: %d",
  k_danach = "Danach frei",
  k_danach_klein = "von %s, Gold aller Charaktere",
  rz_hinweis = "Die Raidkasse ist kein Handelskapital: Erst das Gold danach steht für anderes zur Verfügung.",
  rz_frist = "Frist %s",
  rz_heute = "heute %s",
  rz_ausgegeben = "ausgegeben %s",
  rz_leer = "Noch keine Zeile.",
  rz_tipp_gekauft = "Seit dem Anlegen gekauft: %d, bezahlt %s",
  rz_tipp_verbrauch = "Verbrauch: %d",
  spalte_soll = "Soll",
  spalte_im_lager = "Im Lager",
  spalte_fuer_raid = "Für diesen Raid",
  spalte_weg = "Weg",
  spalte_gekauft = "gekauft",
  spalte_bezahlt = "bezahlt",
  spalte_verbrauch = "Verbrauch",
  weg_k = "kaufen",
  weg_h = "herstellen",
  weg_x = "kein Preis",
  k_gedeckt = "Posten gedeckt",
  k_gedeckt_wert = "%d von %d",
  k_unter_mindest = "Unter Mindest: %d",
  k_nichts_fehlt = "nichts fehlt",
  k_rest = "Rest kostet",
  k_bis_ziel = "bis Ziel %s",
  k_raid = "Raid reicht für",
  k_knapp = "knapp: %s",
  k_abend = "Ein Raidabend kostet",
  k_abend_klein = "laut Katalog",
  k_abende = "Raidabende gemessen",
  k_runs = "Dungeon-Runs gemessen: %d",
  k_gemessen = "Ein Abend kostet, gemessen",
  k_kein_abend = "noch kein Abend gemessen",
  k_katalog = "Laut Katalog",
  k_katalog_klein = "was versorgung.toml annimmt",
  vorrat_titel = "Profil %s: %d von %d Posten gedeckt",
  vorrat_titel_ohne_profil = "%d von %d Posten gedeckt",
  vorrat_eigene = "Vorratsliste %s: %d von %d unter dem Ziel",
  vorrat_eigene_ohne_name = "Vorratsliste: %d von %d unter dem Ziel",
  vorrat_eigene_hinweis = "Einzelheiten im Fenster am Auktionshaus, Reiter Vorrat.",
  vorrat_leer = "Noch kein Vorrat eingerichtet.",
  vorrat_jetzt = "„Bestand“ zählt diesen Charakter live (gold); Stand, Orte und Höchst im Tooltip der Zeile.",

  spalte_platz = "Platz",
  spalte_bestand = "Bestand",
  spalte_min = "Min.",
  spalte_ziel = "Ziel",
  spalte_max = "Max.",
  spalte_fehlt = "fehlt",
  spalte_bis_ziel = "bis Ziel",
  spalte_zustand = "Zustand",
  spalte_aktion = "Aktion",
  spalte_grenze = "Grenze",
  spalte_kosten = "Kosten",
  spalte_preislage = "Preislage",
  spalte_regel = "Regel",
  spalte_beleg = "Beleg",
  spalte_produkt = "Produkt",
  spalte_je_abend = "je Abend",
  spalte_taschen = "in den Taschen",
  spalte_sonst = "liegt sonst wo",
  spalte_katalog = "Katalog",
  spalte_gemessen = "gemessen",
  spalte_abende = "Abende",
  spalte_vorschlag = "Vorschlag",
  spalte_urteil = "Urteil",
  spalte_buff = "Buff",
  spalte_dauer = "Dauer",
  spalte_im_raid = "im Raid",
  spalte_tod = "nach dem Tod",
  spalte_benutzt = "benutzt",
  spalte_davon_raid = "davon im Raid",
  spalte_grenze_tipp = "Höchstpreis je Stück. Eine Preisgrenze ist eine Grenze, kein Preis von jetzt.",

  zustand_fehlt = "Fehlt",
  zustand_unter_mindest = "Unter Mindest",
  zustand_unter_ziel = "Unter Ziel",
  zustand_gedeckt = "Gedeckt",
  zustand_ueber_hoechst = "Über Höchst",
  tun_kaufen = "Kaufen",
  tun_warten = "Warten",
  tun_farmen = "Farmen",
  tun_quest = "Quest",
  tun_ueberschuss = "Zu viel",
  lage_guenstig = "günstig",
  lage_normal = "normal",
  lage_teuer = "teuer",
  lage_wenig = "zu wenig Daten",
  regel_mindest = "Mindest",
  regel_billig = "Billig",
  regel_guenstig = "Günstig",
  regel_horten = "Horten",

  tipp_platz = "Platz: %s",
  tipp_grenzen = "Mindest %d · Ziel %d · Höchst %d",
  tipp_bestand = "Bestand laut Stand: %d (alle Charaktere)",
  tipp_jetzt = "jetzt: %d (dieser Charakter live gezählt)",
  tipp_ort = "%s: Taschen %d, Bank %d",
  tipp_ohne_preis = "Kein Preis bekannt.",
  tipp_unterwegs = "unterwegs: %d gekauft, noch nicht im Bestand (Post)",

  kl_kopf = "Posten für den Vorrat in der Kaufliste: %d",
  kl_summe = "zusammen %s",
  kl_teilsumme = "Teilsumme %s (nicht alle Posten haben einen Preis)",
  kl_unter = "%d jetzt unter deinem Limit",
  kl_verweis = "Gekauft wird aus der einen Kaufliste: am Auktionshaus zum Kaufen, sonst zum Ansehen.",
  kl_leer = "Für den Vorrat ist gerade nichts zu kaufen.",
  kl_kein_springen = "Die Kaufliste gibt es in diesem Addon noch nicht.",
  einkauf_frist = "Frist: %s",
  heute_titel = "Heute kaufen",
  heute_verweis = "zum Lesen, gekauft wird in der Kaufliste",
  heute_summe = "zusammen %s",
  heute_leer = "Heute ist nichts zu kaufen.",
  herstellen_titel = "Herstellen",
  herstellen_leer = "Nichts herzustellen.",
  herstellen_ziel = "Bestand %d · Ziel %d",
  warten_titel = "Noch warten",
  warten_leer = "Nichts wartet.",

  raid_kopf = "Taschencheck",
  raid_fuer = "Taschencheck (gerechnet für %s)",
  raid_fehlen = "Es fehlen %d Posten in den Taschen.",
  raid_alles = "Alles für einen Abend ist in den Taschen.",
  raid_genug = "genug",
  raid_sonst = "Sonst: %s",
  raid_leer = "Noch keine Raidliste.",
  gemessen_titel = "Gemessen gegen Katalog",
  vb_kein_abend = "Noch kein Raidabend gemessen. Nach dem ersten Abend steht hier, was du wirklich verbraucht hast.",
  vb_letzter = "Letzter Raidabend: %s",
  vb_hinweis = "Nur gesehene Benutzungen zählen.",
  vb_leer = "Noch keine Verbrauchszahlen.",
  urteil_passt = "passt",
  urteil_hoch = "Katalog hoch",
  urteil_niedrig = "Katalog niedrig",
  urteil_wenig = "zu wenig",
  urteil_nie = "nie benutzt",
  tipp_katalog_je = "Katalog: %s je Abend",
  tipp_gemessen_je = "Gemessen: %s je Abend an %d Abenden",
  tipp_letzter = "Am letzten Abend benutzt: %d",
  tipp_vorschlag = "Vorschlag: %d je Abend (übernehmen auf der Seite Listen)",
  tipp_reicht = "Bestand %d reicht für %s",
  vb_abend = "1 Abend",
  vb_abende = "%d Abende",

  bf_titel = "Verbrauchsgüter und ihr Buff",
  bf_benutzt_titel = "Gesehene Benutzungen",
  bf_verweis = "%d Raidabende gemessen",
  bf_hinweis = "Nur im Spiel Gesehenes (Journal des Addons), keine Annahmen.",
  bf_leer = "Noch keine Buff-Daten.",
  bf_benutzt_leer = "Noch keine Benutzung gesehen.",
  imraid_haelt = "hält",
  imraid_faellt = "fällt ab",
  imraid_beides = "beides",
  tod_bleibt = "bleibt",
  tod_verloren = "weg",
  tod_beides = "beides",
  nicht_gesehen = "nicht gesehen",
  tipp_buff = "Buff: %s",
  tipp_raidabende = "An %d von %d gemessenen Raidabenden benutzt",
  tipp_ersetzt = "Ersetzt sich mit: %s",
  tipp_kein_buff = "Noch kein Buff gesehen.",

  zettel_titel = "Raidzettel",
  zettel_verweis = "Taschencheck ›",
  zettel_leer = "Kein offener Raid. Einen neuen Raid legst du auf der Seite Versorgung › Raidzettel an. Was für einen Abend in die Taschen gehört, steht unter Verbrauch (Taschencheck).",
}

local EN = {
  f_alle = "all",
  f_profil = "Profile",
  vorrat_profil_leer = "No item with usage in this profile.",
  k_heutige = "at today's prices",
  k_woche = "per week %s",
  k_woche_abende = "per week %s at %s nights",
  k_plaetze = "Slots",
  k_plaetze_klein = "bags and bank for the target",
  rs_titel = "What a raid hour costs",
  rs_hinweis = "These buffs probably replace each other: you only pay for one, the cheaper one may do.",
  rs_tipp_gruppe = "Exclusion group: %s",
  rs_tipp_je = "per raid hour: 60 / duration rounded up, times the price.",
  rs_keine_daten = "no data",
  rs_geplant = "planned",
  rs_stapelt = "stacks",
  rs_ueberschreibt = "overwrites",
  rs_widerspruch = "contradictory",
  rs_vermutet = "assumed",
  spalte_gruppe = "Group",
  spalte_preis = "Price",
  spalte_je_stunde = "per raid hour",
  spalte_geplant = "planned",
  spalte_belegt = "Group evidence",
  spalte_fertig = "buy ready-made",
  spalte_hkosten_tipp = "Buying the reagents plus the lost sale value of reagents from storage.",
  spalte_fertig_tipp = "What the same amount cost ready-made at the AH, from the order book.",
  spalte_warum = "Why",
  spalte_warum_tipp = "Why the item is still waiting; the full sentence is in the row tooltip.",
  spalte_spanne = "Range",
  hz_keine_daten = "no data",
  hz_nicht_zu_haben = "not available",
  hz_ersparnis = "Crafting it yourself saves %s.",
  warten_abst = "%s %%",
  warum_farmen = "farm",
  warum_quest = "quest",
  warum_gebunden = "soulbound",
  warum_unbekannt = "unknown",
  warum_kein_preis = "no price",
  warum_teuer = "expensive",
  warum_abwarten = "wait",
  warum_tipp_farmen = "Comes from farming, not from the auction house.",
  warum_tipp_quest = "Comes from a quest, not from the auction house.",
  warum_tipp_gebunden = "Soulbound, cannot be bought at the auction house.",
  warum_tipp_unbekannt = "Unknown item: there is no price.",
  warum_tipp_kein_preis = "There is no price.",
  warum_tipp_teuer = "The price is above the limit.",
  warum_tipp_abwarten = "The rest up to the target costs more than the limit for buying now.",
  k_offen = "Open raids",
  k_offen_klein = "%d rows missing items",
  k_kasse = "Raid fund",
  k_kasse_klein = "cheapest way per row",
  k_teils = "partly estimated",
  k_ohne_preis = "no price: %d",
  k_danach = "Free afterwards",
  k_danach_klein = "of %s, gold of all characters",
  rz_hinweis = "The raid fund is not trading capital: only the gold left afterwards is free for other things.",
  rz_frist = "deadline %s",
  rz_heute = "today %s",
  rz_ausgegeben = "spent %s",
  rz_leer = "No row yet.",
  rz_tipp_gekauft = "Bought since it was created: %d, paid %s",
  rz_tipp_verbrauch = "Usage: %d",
  spalte_soll = "Target",
  spalte_im_lager = "In storage",
  spalte_fuer_raid = "For this raid",
  spalte_weg = "Way",
  spalte_gekauft = "bought",
  spalte_bezahlt = "paid",
  spalte_verbrauch = "Usage",
  weg_k = "buy",
  weg_h = "craft",
  weg_x = "no price",
  k_gedeckt = "Items covered",
  k_gedeckt_wert = "%d of %d",
  k_unter_mindest = "Below minimum: %d",
  k_nichts_fehlt = "nothing missing",
  k_rest = "Rest costs",
  k_bis_ziel = "to target %s",
  k_raid = "Raid lasts",
  k_knapp = "tight: %s",
  k_abend = "One raid night costs",
  k_abend_klein = "according to the catalog",
  k_abende = "Raid nights measured",
  k_runs = "Dungeon runs measured: %d",
  k_gemessen = "One night costs, measured",
  k_kein_abend = "no night measured yet",
  k_katalog = "Catalog says",
  k_katalog_klein = "what versorgung.toml assumes",
  vorrat_titel = "Profile %s: %d of %d items covered",
  vorrat_titel_ohne_profil = "%d of %d items covered",
  vorrat_eigene = "Supply list %s: %d of %d below target",
  vorrat_eigene_ohne_name = "Supply list: %d of %d below target",
  vorrat_eigene_hinweis = "Details in the auction house window, tab Supplies.",
  vorrat_leer = "No supplies set up yet.",
  vorrat_jetzt = "\"Stock\" counts this character live (gold); data time, places and maximum in the row tooltip.",

  spalte_platz = "Slot",
  spalte_bestand = "Stock",
  spalte_min = "Min",
  spalte_ziel = "Target",
  spalte_max = "Max",
  spalte_fehlt = "missing",
  spalte_bis_ziel = "to target",
  spalte_zustand = "State",
  spalte_aktion = "Action",
  spalte_grenze = "Limit",
  spalte_kosten = "Cost",
  spalte_preislage = "Price level",
  spalte_regel = "Rule",
  spalte_beleg = "Evidence",
  spalte_produkt = "Product",
  spalte_je_abend = "per night",
  spalte_taschen = "in bags",
  spalte_sonst = "elsewhere",
  spalte_katalog = "Catalog",
  spalte_gemessen = "measured",
  spalte_abende = "Nights",
  spalte_vorschlag = "Suggestion",
  spalte_urteil = "Verdict",
  spalte_buff = "Buff",
  spalte_dauer = "Duration",
  spalte_im_raid = "in raid",
  spalte_tod = "after death",
  spalte_benutzt = "used",
  spalte_davon_raid = "of these in raid",
  spalte_grenze_tipp = "Highest price per item. A price limit is a limit, not a current price.",

  zustand_fehlt = "Missing",
  zustand_unter_mindest = "Below minimum",
  zustand_unter_ziel = "Below target",
  zustand_gedeckt = "Covered",
  zustand_ueber_hoechst = "Above maximum",
  tun_kaufen = "Buy",
  tun_warten = "Wait",
  tun_farmen = "Farm",
  tun_quest = "Quest",
  tun_ueberschuss = "Surplus",
  lage_guenstig = "cheap",
  lage_normal = "normal",
  lage_teuer = "expensive",
  lage_wenig = "too little data",
  regel_mindest = "Minimum",
  regel_billig = "Cheap",
  regel_guenstig = "Good price",
  regel_horten = "Hoard",

  tipp_platz = "Slot: %s",
  tipp_grenzen = "Minimum %d · target %d · maximum %d",
  tipp_bestand = "Stock at data time: %d (all characters)",
  tipp_jetzt = "now: %d (counted live on this character)",
  tipp_ort = "%s: bags %d, bank %d",
  tipp_ohne_preis = "No price known.",
  tipp_unterwegs = "on the way: %d bought, not in stock yet (mail)",

  kl_kopf = "Supply items in the buy list: %d",
  kl_summe = "together %s",
  kl_teilsumme = "partial sum %s (not every item has a price)",
  kl_unter = "%d below your limit right now",
  kl_verweis = "You buy from the one buy list: at the auction house to buy, elsewhere to look at.",
  kl_leer = "Nothing to buy for your supplies right now.",
  kl_kein_springen = "The buy list is not available in this addon yet.",
  einkauf_frist = "Deadline: %s",
  heute_titel = "Buy today",
  heute_verweis = "to read, you buy in the buy list",
  heute_summe = "together %s",
  heute_leer = "Nothing to buy today.",
  herstellen_titel = "Craft",
  herstellen_leer = "Nothing to craft.",
  herstellen_ziel = "Stock %d · target %d",
  warten_titel = "Still waiting",
  warten_leer = "Nothing is waiting.",

  raid_kopf = "Bag check",
  raid_fuer = "Bag check (calculated for %s)",
  raid_fehlen = "%d items are missing from your bags.",
  raid_alles = "Everything for one night is in your bags.",
  raid_genug = "enough",
  raid_sonst = "Elsewhere: %s",
  raid_leer = "No raid list yet.",
  gemessen_titel = "Measured against the catalog",
  vb_kein_abend = "No raid night measured yet. After the first night this shows what you really used.",
  vb_letzter = "Last raid night: %s",
  vb_hinweis = "Only uses the addon saw count.",
  vb_leer = "No usage numbers yet.",
  urteil_passt = "fits",
  urteil_hoch = "catalog high",
  urteil_niedrig = "catalog low",
  urteil_wenig = "too few",
  urteil_nie = "never used",
  tipp_katalog_je = "Catalog: %s per night",
  tipp_gemessen_je = "Measured: %s per night over %d nights",
  tipp_letzter = "Used last night: %d",
  tipp_vorschlag = "Suggestion: %d per night (apply on the Lists page)",
  tipp_reicht = "Stock %d lasts %s",
  vb_abend = "1 night",
  vb_abende = "%d nights",

  bf_titel = "Consumables and their buff",
  bf_benutzt_titel = "Uses seen",
  bf_verweis = "%d raid nights measured",
  bf_hinweis = "Only what was seen in game (addon journal), no assumptions.",
  bf_leer = "No buff data yet.",
  bf_benutzt_leer = "No use seen yet.",
  imraid_haelt = "holds",
  imraid_faellt = "drops",
  imraid_beides = "both",
  tod_bleibt = "stays",
  tod_verloren = "lost",
  tod_beides = "both",
  nicht_gesehen = "not seen",
  tipp_buff = "Buff: %s",
  tipp_raidabende = "Used on %d of %d measured raid nights",
  tipp_ersetzt = "Replaces each other with: %s",
  tipp_kein_buff = "No buff seen yet.",

  zettel_titel = "Raid sheet",
  zettel_verweis = "Bag check ›",
  zettel_leer = "No open raid. You create a new raid on the page Supplies › Raid sheet. What goes into your bags for one night is under Usage (bag check).",
}

local function Sprache()
  local ok, ort = pcall(GetLocale)
  if ok and ort == "deDE" then
    return DE
  end
  return EN
end
local TEXTE = Sprache()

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

local ZUSTAND_FARBE = { fehlt = GB.ROT, unter_mindest = GB.ROT, unter_ziel = GB.GELB, gedeckt = GB.GRUEN, ueber_hoechst = GB.GRAU }
local ZUSTAND_SYMBOL = { fehlt = "zustand_fehlt", unter_mindest = "zustand_unter_grenze", unter_ziel = "zustand_warnung", gedeckt = "zustand_ok",
                         ueber_hoechst = "zustand_variante" }
local TUN = { kaufen = true, warten = true, farmen = true, quest = true, ueberschuss = true }
local TUN_SYMBOL = { kaufen = "aktion_kaufen", warten = "zustand_warten", farmen = "aktion_farmen" }
local LAGE = { ["günstig"] = "guenstig", normal = "normal", teuer = "teuer", ["zu wenig Daten"] = "wenig" }
local LAGE_FARBE = { guenstig = GB.GRUEN, normal = GB.WEISS, teuer = GB.ROT, wenig = GB.GRAU }
local REGEL_WORT = { mindest = "regel_mindest", billig = "regel_billig", guenstig = "regel_guenstig", ["günstig"] = "regel_guenstig",
                     horten = "regel_horten" }
local URTEIL_FARBE = { passt = GB.GRUEN, hoch = GB.GELB, niedrig = GB.ROT, wenig = GB.GRAU, nie = GB.GELB }
local IMRAID = { haelt = GB.GRUEN, faellt = GB.ROT, beides = GB.GELB }
local TOD = { bleibt = GB.GRUEN, verloren = GB.ROT, beides = GB.GELB }
local BELEG_WORT = { stapelt = "stapelt", ueberschreibt = "ueberschreibt", widerspruch = "widerspruch", vermutet = "vermutet" }
local BELEG_FARBE = { stapelt = GB.GRUEN, ueberschreibt = GB.GELB, widerspruch = GB.ROT, vermutet = GB.GRAU }
local WARUM = { farmen = true, quest = true, gebunden = true, unbekannt = true, kein_preis = true, teuer = true, abwarten = true }
local WEG = { k = { "weg_k", "aktion_kaufen", GB.WEISS }, h = { "weg_h", "aktion_herstellen", GB.WEISS }, x = { "weg_x", nil, GB.GRAU } }

-- ---------------------------------------------------------------------------
-- Live zaehlen (was das Addon selbst weiss)
-- ---------------------------------------------------------------------------

local function Zaehle(item, mitBank)
  local zaehle = (C_Item and C_Item.GetItemCount) or GetItemCount
  if type(zaehle) ~= "function" then
    return nil
  end
  local ok, n = pcall(zaehle, item, mitBank)
  if not ok then
    return nil
  end
  return tonumber(GB.Klar(n))
end

-- Wie KaufLage.lua (EigeneZahl): Taschen und Bank des eingeloggten Charakters; zaehlt der Client die Bank gerade nicht mit,
-- gilt fuer die Bank der Stand aus der Aufnahme (bankAlt).
local function EigeneZahl(item, bankAlt)
  local taschen = Zaehle(item, false)
  local mitBank = Zaehle(item, true)
  if not taschen and not mitBank then
    return nil
  end
  return math.max(mitBank or 0, (taschen or 0) + (bankAlt or 0))
end

local function Ich()
  if not RH.Name then
    return nil
  end
  local ok, name = pcall(RH.Name)
  if ok then
    return GB.Klar(name)
  end
  return nil
end

-- Taschen und Bank dieses Charakters laut Aufnahme (orte aus dem Paket).
local function MeineOrte(orte, ich)
  if type(orte) == "table" and ich then
    for i = 1, #orte do
      local o = orte[i]
      if type(o) == "table" and o.n == ich then
        return tonumber(o.t) or 0, tonumber(o.b) or 0
      end
    end
  end
  return 0, 0
end

-- Bestand jetzt: Stand ohne das, was dieser Charakter damals hatte, plus was er jetzt hat. Ohne Zaehlfunktion: nil.
local function JetztBestand(v, ich)
  local t, b = MeineOrte(v.orte, ich)
  local selbst = EigeneZahl(tonumber(v.id), b)
  if not selbst then
    return nil
  end
  return math.max(0, (tonumber(v.bestand) or 0) - t - b) + selbst
end

-- Bestaetigte Kaeufe seit dem Stand (KaufLage.lua); ohne KaufLage 0.
local function Gekauft(item)
  if RH.Kauf and type(RH.Kauf.Gekauft) == "function" then
    local ok, n = pcall(RH.Kauf.Gekauft, item)
    if ok then
      return math.max(0, tonumber(n) or 0)
    end
  end
  return 0
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal)
-- ---------------------------------------------------------------------------

local function Flaeche()
  if RH.Grob and type(RH.Grob.Flaeche) == "function" then
    local ok, w, h = pcall(RH.Grob.Flaeche)
    if ok and tonumber(w) and tonumber(h) then
      return tonumber(w), tonumber(h)
    end
  end
  return 760, 500
end

-- Zeilen, die in eine Karte der Hoehe h passen (Kopf, Fuss, Titelzeile).
local function ZeilenFuer(h, zeilenHoch)
  return math.max(1, math.floor((h - GB.KartenHoehe(0) - TAB_KOPF - TAB_FUSS) / zeilenHoch))
end

-- Eine Karte mit Tabelle; gibt Karte und Tabelle zurueck. o.zeilen: so viele Zeilen bauen (sonst so viele, wie in hoehe passen).
local function BaueTabellenKarte(p, titel, breite, hoehe, spalten, zeilenHoch, o)
  local k = GB.BaueKarte(p, titel, "", { breite = breite, hoehe = hoehe, bereich = o and o.bereich, reiter = o and o.reiter })
  local x, y, innen = GB.KartenInnen(k)
  local t = GB.BaueTabelle(k, spalten, { breite = innen, zeilen = (o and o.zeilen) or ZeilenFuer(hoehe, zeilenHoch), hoehe = zeilenHoch,
                                         itemMin = (o and o.itemMin) or ITEM_MIN, fussUnten = true, beimBlaettern = o and o.beimBlaettern })
  t:SetPoint("TOPLEFT", k, "TOPLEFT", x, y)
  return k, t
end

-- Vorrat: in jeder Zeile ein Vorratsbalken links in der Spalte Bestand (die Zahl steht rechts in derselben Zelle).
local function BaueVorratBalken(t)
  local s = t.spalten[3]
  for _, z in ipairs(t.zeilen) do
    z.balken = GB.BaueBestandBalken(z, BALKEN_BREITE, false)
    z.balken:SetPoint("LEFT", z, "LEFT", s.x, 0)
  end
end

local function ZurKaufliste()
  if RH.Grob and type(RH.Grob.Springe) == "function" then
    RH.Grob.Springe("am_ah", "kaufen", { art = "vorrat" })
  end
end

local function ZeigeBalken(t)
  for _, z in ipairs(t.zeilen) do
    if z.balken then
      local r = z.daten
      if z:IsShown() and type(r) == "table" and type(r.balken) == "table" then
        GB.FuelleBestandBalken(z.balken, r.balken)
        z.balken.text:Hide()                    -- der Text "6 da · 2 unterwegs ..." steht im Tooltip der Zeile
      else
        GB.FuelleBestandBalken(z.balken, nil)
      end
    end
  end
end

-- Profil-Filter im Vorrat (Paket: versorgung.pf, items[].pr): Plaetze p1 ... p4 bekommen beim Zeichnen ihre Profilnamen.
local function ProfilKlick(_, wahl)
  if wahl == "alle" then
    zustandVorrat.profil = nil
  else
    zustandVorrat.profil = zustandVorrat.slot[tonumber(string.match(tostring(wahl), "^p(%d+)$")) or 0]
  end
  if RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

local function BaueVersorgung(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  local w, h = Flaeche()
  p.breite, p.hoehe = w, h
  p.reihe1 = GB.BaueKachelReihe(p, 5, w, { bezug = p, punkt = "TOPLEFT", x = 0, y = 0 })   -- eine Reihe (kein Mauerstein)
  p.karten = {}
  local oben = KACHEL_HOCH + ABSTAND

  -- Vorrat: eine Kachelreihe, der Profil-Filter, die Tabelle und darunter "Was eine Raidstunde kostet" (Hoehen beim Zeichnen)
  local wahl = { { "alle", T("f_alle") } }
  for i = 1, PROFILE_MAX do
    table.insert(wahl, { "p" .. i, "" })
  end
  p.profilLeiste = GB.BaueFilterLeiste(p, { { schluessel = "profil", titel = T("f_profil"), wahl = wahl } }, ProfilKlick, { breite = w })
  p.profilLeiste:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -oben)
  p.profilLeiste:Hide()
  p.vorratKarte, p.vorrat = BaueTabellenKarte(p, "", w, h - oben, {
    { titel = T("spalte_platz"), art = "text", breite = 60, weg = 1 },
    { titel = L["sp_item"], art = "item" },
    { titel = T("spalte_bestand"), art = "zahl", breite = 80 },
    { titel = T("spalte_min"), art = "zahl", breite = 32 },
    { titel = T("spalte_ziel"), art = "zahl", breite = 40 },
    { titel = T("spalte_max"), art = "zahl", breite = 32, weg = 2 },
    { titel = T("spalte_fehlt"), art = "zahl", breite = 48 },
    { titel = T("spalte_bis_ziel"), art = "geld", breite = 68 },
    { titel = T("spalte_zustand"), art = "zustand", breite = 104 },
    { titel = T("spalte_aktion"), art = "aktion", breite = 64 },
  }, ZEILE_HOCH, { beimBlaettern = function()
    ZeigeBalken(p.vorrat)
  end })
  p.vorratKarte:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -oben)
  BaueVorratBalken(p.vorrat)
  p.stundeKarte, p.stunde = BaueTabellenKarte(p, T("rs_titel"), w, GB.KartenHoehe(TAB_KOPF + STUNDE_ZEILEN * KLEIN_HOCH + TAB_FUSS), {
    { titel = T("spalte_gruppe"), art = "text", breite = 120 },
    { titel = L["sp_item"], art = "item" },
    { titel = T("spalte_dauer"), art = "text", breite = 64 },
    { titel = T("spalte_preis"), art = "geld", breite = 84 },
    { titel = T("spalte_je_stunde"), art = "geld", breite = 96 },
    { titel = T("spalte_geplant"), art = "zustand", breite = 72 },
    { titel = T("spalte_belegt"), art = "zustand", breite = 104, weg = 1 },
  }, KLEIN_HOCH, { zeilen = STUNDE_ZEILEN })
  p.stundeKarte:SetPoint("TOPLEFT", p.vorratKarte, "BOTTOMLEFT", 0, -ABSTAND)
  p.karten.vorrat = { p.vorratKarte, p.stundeKarte }

  -- Einkauf: Verweis auf die Kaufliste, darunter Heute kaufen, Herstellen und Noch warten in voller Breite (Hoehen beim Zeichnen)
  local hVerweis = VERWEIS_HOCH
  p.verweisKarte = GB.BaueKarte(p, "", "", { breite = w, hoehe = hVerweis })
  p.verweisKarte:SetPoint("TOPLEFT", p, "TOPLEFT", 0, 0)
  local x, y, innen = GB.KartenInnen(p.verweisKarte)
  p.zurKaufliste = GB.BaueAktion(p.verweisKarte, "zur_kaufliste", ZurKaufliste, 160)
  p.zurKaufliste:SetPoint("TOPLEFT", p.verweisKarte, "TOPLEFT", x, y)
  p.verweisText = GB.BaueLeer(p.verweisKarte)
  p.verweisText:SetPoint("TOPLEFT", p.verweisKarte, "TOPLEFT", x + 168, y - 4)
  p.verweisText:SetWidth(innen - 168)
  local hKlein = GB.KartenHoehe(TAB_KOPF + ZEILE_HOCH + TAB_FUSS)
  p.heuteKarte, p.heute = BaueTabellenKarte(p, T("heute_titel"), w, hKlein, {
    { titel = L["sp_item"], art = "item" },
    { titel = L["sp_menge"], art = "zahl", breite = 44 },
    { titel = T("spalte_grenze"), art = "geld", breite = 104, geldart = "genau", tipp = T("spalte_grenze_tipp") },
    { titel = T("spalte_kosten"), art = "geld", breite = 104, geldart = "genau" },
    { titel = T("spalte_preislage"), art = "text", breite = 84 },
    { titel = T("spalte_regel"), art = "text", breite = 72, weg = 1 },
    { titel = T("spalte_beleg"), art = "zustand", breite = 84 },
  }, ZEILE_HOCH, { zeilen = EINKAUF_ZEILEN })
  p.heuteKarte:SetPoint("TOPLEFT", p.verweisKarte, "BOTTOMLEFT", 0, -ABSTAND)
  p.herstellenKarte, p.herstellen = BaueTabellenKarte(p, T("herstellen_titel"), w, hKlein, {
    { titel = T("spalte_produkt"), art = "item" },
    { titel = L["sp_menge"], art = "zahl", breite = 44 },
    { titel = T("spalte_kosten"), art = "geld", breite = 104, geldart = "genau", tipp = T("spalte_hkosten_tipp") },
    { titel = T("spalte_fertig"), art = "geld", breite = 128, geldart = "genau", tipp = T("spalte_fertig_tipp") },
    { titel = T("spalte_regel"), art = "text", breite = 72 },
  }, ZEILE_HOCH, { zeilen = EINKAUF_ZEILEN })
  p.herstellenKarte:SetPoint("TOPLEFT", p.heuteKarte, "BOTTOMLEFT", 0, -ABSTAND)
  p.wartenKarte, p.warten = BaueTabellenKarte(p, T("warten_titel"), w, hKlein, {
    { titel = L["sp_item"], art = "item" },
    { titel = T("spalte_bestand"), art = "zahl", breite = 48 },
    { titel = T("spalte_min"), art = "zahl", breite = 36 },
    { titel = T("spalte_ziel"), art = "zahl", breite = 40 },
    { titel = T("spalte_fehlt"), art = "zahl", breite = 48 },
    { titel = T("spalte_preislage"), art = "text", breite = 104 },
    { titel = T("spalte_warum"), art = "text", breite = 84, tipp = T("spalte_warum_tipp") },
  }, ZEILE_HOCH, { zeilen = EINKAUF_ZEILEN })
  p.wartenKarte:SetPoint("TOPLEFT", p.herstellenKarte, "BOTTOMLEFT", 0, -ABSTAND)
  p.karten.einkauf = { p.verweisKarte, p.heuteKarte, p.herstellenKarte, p.wartenKarte }

  -- Verbrauch: eine Kachelreihe, Taschencheck, Gemessen gegen Katalog
  local hTaschen = GB.KartenHoehe(TAB_KOPF + 9 * KLEIN_HOCH + TAB_FUSS)
  p.taschenKarte, p.taschen = BaueTabellenKarte(p, T("raid_kopf"), w, hTaschen, {
    { titel = L["sp_item"], art = "item" },
    { titel = T("spalte_je_abend"), art = "zahl", breite = 64 },
    { titel = T("spalte_taschen"), art = "zahl", breite = 92 },
    { titel = L["sp_fehlt"], art = "zustand", breite = 72 },
    { titel = T("spalte_sonst"), art = "text", breite = 180, weg = 1 },
  }, KLEIN_HOCH)
  p.taschenKarte:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -oben)
  p.gemessenKarte, p.gemessen = BaueTabellenKarte(p, T("gemessen_titel"), w, h - oben - hTaschen - ABSTAND, {
    { titel = L["sp_item"], art = "item" },
    { titel = T("spalte_katalog"), art = "zahl", breite = 56 },
    { titel = T("spalte_gemessen"), art = "zahl", breite = 64 },
    { titel = T("spalte_spanne"), art = "text", breite = 56 },
    { titel = T("spalte_abende"), art = "zahl", breite = 56 },
    { titel = T("spalte_vorschlag"), art = "zahl", breite = 72 },
    { titel = T("spalte_urteil"), art = "zustand", breite = 104 },
  }, KLEIN_HOCH)
  p.gemessenKarte:SetPoint("TOPLEFT", p.taschenKarte, "BOTTOMLEFT", 0, -ABSTAND)
  p.karten.verbrauch = { p.taschenKarte, p.gemessenKarte }

  -- Buffs: zwei Tabellen
  local hBuff = GB.KartenHoehe(TAB_KOPF + 9 * KLEIN_HOCH + TAB_FUSS)
  p.buffKarte, p.buffs = BaueTabellenKarte(p, T("bf_titel"), w, hBuff, {
    { titel = L["sp_item"], art = "item" },
    { titel = T("spalte_buff"), art = "text", breite = 140 },
    { titel = T("spalte_dauer"), art = "text", breite = 64 },
    { titel = T("spalte_im_raid"), art = "zustand", breite = 72 },
    { titel = T("spalte_tod"), art = "zustand", breite = 84 },
  }, KLEIN_HOCH)
  p.buffKarte:SetPoint("TOPLEFT", p, "TOPLEFT", 0, 0)
  p.benutztKarte, p.benutzt = BaueTabellenKarte(p, T("bf_benutzt_titel"), w, h - hBuff - ABSTAND, {
    { titel = L["sp_item"], art = "item" },
    { titel = T("spalte_benutzt"), art = "zahl", breite = 64 },
    { titel = T("spalte_davon_raid"), art = "zahl", breite = 104 },
  }, KLEIN_HOCH)
  p.benutztKarte:SetPoint("TOPLEFT", p.buffKarte, "BOTTOMLEFT", 0, -ABSTAND)
  p.karten.buffs = { p.buffKarte, p.benutztKarte }

  -- Raidzettel: Kacheln und je offenem Raid eine Tabelle (Paket: versRaid); ohne Raid ein ruhiger Satz
  p.zettelKarte = GB.BaueKarte(p, T("zettel_titel"), T("zettel_verweis"), { breite = w, hoehe = GB.KartenHoehe(44), bereich = "versorgung",
                                                                           reiter = "verbrauch" })
  p.zettelKarte:SetPoint("TOPLEFT", p, "TOPLEFT", 0, 0)
  x, y, innen = GB.KartenInnen(p.zettelKarte)
  p.zettelText = GB.BaueLeer(p.zettelKarte)
  p.zettelText:SetPoint("TOPLEFT", p.zettelKarte, "TOPLEFT", x, y)
  p.zettelText:SetWidth(innen)
  p.karten.raidzettel = { p.zettelKarte }
  p.raidKarten, p.raidTabellen = {}, {}
  local maxZeilen = ZeilenFuer(h - oben, KLEIN_HOCH)
  for i = 1, RAIDS_MAX do
    p.raidKarten[i], p.raidTabellen[i] = BaueTabellenKarte(p, "", w, GB.KartenHoehe(TAB_KOPF + KLEIN_HOCH + TAB_FUSS), {
      { titel = L["sp_item"], art = "item" },
      { titel = T("spalte_soll"), art = "zahl", breite = 40 },
      { titel = T("spalte_im_lager"), art = "zahl", breite = 68 },
      { titel = T("spalte_fuer_raid"), art = "zahl", breite = 100 },
      { titel = T("spalte_fehlt"), art = "zahl", breite = 48 },
      { titel = T("spalte_weg"), art = "zustand", breite = 84 },
      { titel = T("spalte_kosten"), art = "geld", breite = 84 },
      { titel = T("spalte_gekauft"), art = "zahl", breite = 56, weg = 2 },
      { titel = T("spalte_bezahlt"), art = "geld", breite = 84, weg = 3 },
      { titel = T("spalte_verbrauch"), art = "zahl", breite = 72, weg = 1 },
    }, KLEIN_HOCH, { zeilen = maxZeilen })
    table.insert(p.karten.raidzettel, p.raidKarten[i])
  end
  return p
end

-- ---------------------------------------------------------------------------
-- Zeichnen
-- ---------------------------------------------------------------------------

local function Tooltip(teile)
  local z = {}
  for i = 1, #teile do
    if type(teile[i]) == "string" and teile[i] ~= "" then
      table.insert(z, teile[i])
    end
  end
  return z
end

-- Eine Zahl mit hoechstens einer Nachkommastelle (das Paket schickt 2.5 oder 8).
local function Menge(x)
  x = tonumber(x)
  if not x then
    return nil
  end
  if x == math.floor(x) then
    return x
  end
  return math.floor(x * 10 + 0.5) / 10
end

local function MengeText(x)
  x = Menge(x)
  if not x then
    return ""
  end
  if x == math.floor(x) then
    return GB.Zahl(x)
  end
  return GB.Zahl(x, 1)
end

local function Abende(n)
  if n == 1 then
    return T("vb_abend")
  end
  return TF("vb_abende", n)
end

-- Vorrat aus dem Paket (versorgung), nach Item-ID.
local function VorratNachItem()
  local v = GB.Daten("versorgung")
  local aus = {}
  if type(v) == "table" and type(v.items) == "table" then
    for i = 1, #v.items do
      local x = v.items[i]
      if type(x) == "table" and tonumber(x.id) then
        aus[tonumber(x.id)] = x
      end
    end
  end
  return aus
end

-- Nur die Karten eines Reiters zeigen (die anderen verstecken).
local function ZeigeKarten(p, reiter)
  if reiter ~= "vorrat" then
    p.profilLeiste:Hide()
  end
  for r, liste in pairs(p.karten) do
    if r ~= reiter then
      for _, k in ipairs(liste) do
        GB.FuelleKarte(k, nil)
      end
    end
  end
end

local function Zustand(z)
  z = tostring(z or "")
  if ZUSTAND_FARBE[z] then
    return { text = T("zustand_" .. z), farbe = ZUSTAND_FARBE[z], symbol = ZUSTAND_SYMBOL[z] }
  end
  if z == "" then
    return nil
  end
  return z
end

local function Tun(a)
  a = tostring(a or "")
  if TUN[a] then
    local farbe = GB.WEISS
    if a == "kaufen" then
      farbe = GB.GOLD
    end
    return { wort = T("tun_" .. a), symbol = TUN_SYMBOL[a], farbe = farbe }
  end
  if a == "" then
    return nil
  end
  return a
end

local function Lage(wort)
  local k = LAGE[tostring(wort or "")]
  if not k then
    if wort == nil or wort == "" then
      return nil
    end
    return tostring(wort)
  end
  return { text = T("lage_" .. k), farbe = LAGE_FARBE[k] }
end

-- Knoepfe einer Leiste zeigen oder verstecken (wie GrobLager.lua): sichtbar[gruppe][wahl] = Text, nil: versteckt.
local function Waehlbar(f, sichtbar)
  for _, g in ipairs(f.gruppen) do
    if not g.alleKnoepfe then
      g.alleKnoepfe = g.knoepfe
    end
    local liste = {}
    for _, k in ipairs(g.alleKnoepfe) do
      local text = sichtbar[g.schluessel] and sichtbar[g.schluessel][k.wahlSchluessel]
      if text then
        k.inhalt = text
        k:Show()
        table.insert(liste, k)
      else
        k:Hide()
      end
    end
    g.knoepfe = liste
  end
end

-- Profil-Filter (versorgung.pf): erst ab zwei Profilen, wie die Seite. Gibt die Kennung des gewaehlten Profils zurueck (nil: alle).
local function ZeichneProfile(p, v)
  local pf = type(v) == "table" and type(v.pf) == "table" and v.pf or {}
  local liste = {}
  for _, x in ipairs(pf) do
    if type(x) == "table" and type(x.k) == "string" and x.k ~= "" and #liste < PROFILE_MAX then
      table.insert(liste, x)
    end
  end
  if #liste < 2 then
    zustandVorrat.profil = nil
    p.profilLeiste:Hide()
    return nil
  end
  local s = { profil = { alle = T("f_alle") } }
  local wahl, da = "alle", false
  zustandVorrat.slot = {}
  for i, x in ipairs(liste) do
    s.profil["p" .. i] = tostring(x.n or x.k)
    zustandVorrat.slot[i] = x.k
    if x.k == zustandVorrat.profil then
      wahl, da = "p" .. i, true
    end
  end
  if not da then
    zustandVorrat.profil = nil
  end
  Waehlbar(p.profilLeiste, s)
  GB.FuelleFilterLeiste(p.profilLeiste, { profil = wahl })
  p.profilLeiste:Show()
  return zustandVorrat.profil
end

-- Ein Posten gehoert zum Profil, wenn er dort Verbrauch hat (items[].pr); ohne pr zaehlt er nur bei "alle".
local function ImProfil(x, profil)
  if not profil then
    return true
  end
  for _, k in ipairs(type(x.pr) == "table" and x.pr or {}) do
    if k == profil then
      return true
    end
  end
  return false
end

-- "Was eine Raidstunde kostet" (versorgung.raidstunde): je Gruppe ihre Alternativen; Gruppe und Beleg stehen in jeder Zeile.
local function RaidstundeZeilen(v)
  local aus = {}
  local liste = type(v) == "table" and type(v.raidstunde) == "table" and v.raidstunde or {}
  for _, g in ipairs(liste) do
    if type(g) == "table" and type(g.z) == "table" then
      local beleg = BELEG_WORT[tostring(g.b or "")] or "vermutet"
      local belegZelle = { text = T("rs_" .. beleg), farbe = BELEG_FARBE[beleg] }
      for _, z in ipairs(g.z) do
        if type(z) == "table" and tonumber(z.id) then
          local dauer, preis, je = nil, nil, nil
          if (tonumber(z.d) or 0) > 0 then
            dauer = GB.Dauer(tonumber(z.d) * 60)
          end
          if tonumber(z.p) then
            preis = tonumber(z.p)
          else
            preis = GB.Farbig(GB.GRAU, T("rs_keine_daten"))
          end
          if tonumber(z.k) then
            je = tonumber(z.k)
          else
            je = GB.Farbig(GB.GRAU, T("rs_keine_daten"))
          end
          local geplant = nil
          if z.gp then
            geplant = { text = T("rs_geplant"), farbe = GB.GRUEN, symbol = "zustand_ok" }
          end
          local tipp = { TF("rs_tipp_gruppe", tostring(g.g or "")), T("rs_tipp_je") }
          table.insert(aus, { zellen = { tostring(g.g or ""), { item = tonumber(z.id) }, dauer, preis, je, geplant, belegZelle }, tipp = tipp })
        end
      end
    end
  end
  return aus
end

-- Kacheln Vorrat: Posten gedeckt, Rest kostet, Raid reicht fuer, Ein Raidabend kostet (laut Katalog).
local function VorratKacheln(p, v, gedeckt, posten, unterMindest)
  local eins, zwei = {}, {}
  if posten > 0 then
    local k = { titel = T("k_gedeckt"), wert = TF("k_gedeckt_wert", gedeckt, posten), symbol = "bereich_versorgung" }
    if unterMindest > 0 then
      k.klein, k.farbe = TF("k_unter_mindest", unterMindest), "rot"
    elseif gedeckt >= posten then
      k.klein, k.farbe = T("k_nichts_fehlt"), "gruen"
    end
    table.insert(eins, k)
  end
  if type(v) == "table" and tonumber(v.kostenMindest) then
    local k = { titel = T("k_rest"), wert = GB.Geld(tonumber(v.kostenMindest)) }
    if tonumber(v.kostenZiel) then
      k.klein = TF("k_bis_ziel", GB.Kurz(tonumber(v.kostenZiel)))
    end
    table.insert(eins, k)
  end
  local u = GB.Daten("uebersicht")
  local r = type(u) == "table" and u.raid
  local kopf = RH.GrobKopf
  if type(r) == "table" and type(kopf) == "table" and type(kopf.Reicht) == "function" then
    local ok, wert = pcall(kopf.Reicht, r.r, r.e)
    if ok and type(wert) == "string" then
      local k = { titel = T("k_raid"), wert = wert, symbol = "instanz_raid" }
      if type(r.en) == "string" and r.en ~= "" then
        k.klein = TF("k_knapp", r.en)
      end
      if (tonumber(r.r) or 0) < 10 then
        k.farbe = "rot"
      end
      table.insert(eins, k)
    end
  end
  -- Ein Raidabend kostet: wie die Seite aus versorgung.kostenAbend (je Woche, Abende je Woche); sonst der Katalog aus versVerbrauch
  local vb = GB.Daten("versVerbrauch")
  local abend = type(v) == "table" and tonumber(v.kostenAbend)
  if abend then
    local k = { titel = T("k_abend"), wert = GB.Geld(abend), klein = T("k_heutige") }
    local woche, abende = tonumber(v.kostenWoche), tonumber(v.abendeWoche)
    if woche and abende then
      k.klein = TF("k_woche_abende", GB.Kurz(woche), GB.Zahl(abende, abende == math.floor(abende) and 0 or 1))
    elseif woche then
      k.klein = TF("k_woche", GB.Kurz(woche))
    end
    table.insert(zwei, k)
  elseif type(vb) == "table" and tonumber(vb.kk) then
    table.insert(zwei, { titel = T("k_abend"), wert = GB.Geld(tonumber(vb.kk)), klein = T("k_abend_klein") })
  end
  if type(v) == "table" and tonumber(v.plaetze) then
    table.insert(zwei, { titel = T("k_plaetze"), wert = GB.Zahl(tonumber(v.plaetze)), klein = T("k_plaetze_klein") })
  end
  for _, k in ipairs(zwei) do
    table.insert(eins, k)
  end
  GB.FuelleKachelReihe(p.reihe1, eins, { breite = p.breite })
end

local function ZeichneVorrat(p)
  local v = GB.Daten("versorgung")
  local items = type(v) == "table" and type(v.items) == "table" and v.items or nil
  local kartenHoehe = p.hoehe - KACHEL_HOCH - ABSTAND
  GB.FuelleKarte(p.stundeKarte, nil)
  p.profilLeiste:Hide()
  p.vorratKarte:ClearAllPoints()
  p.vorratKarte:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -(KACHEL_HOCH + ABSTAND))
  if not items or #items == 0 then
    -- Ohne Paket: die eigene Vorratsliste als Summe (Stufe 0), sonst ein ruhiger Satz.
    local text = nil
    if RH.ListenLage then
      local ok, lage = pcall(RH.ListenLage)
      if ok and type(lage) == "table" and (tonumber(lage.vorratPosten) or 0) > 0 then
        if type(lage.vorratName) == "string" and lage.vorratName ~= "" then
          text = TF("vorrat_eigene", lage.vorratName, tonumber(lage.fehlen) or 0, tonumber(lage.vorratPosten) or 0)
        else
          text = TF("vorrat_eigene_ohne_name", tonumber(lage.fehlen) or 0, tonumber(lage.vorratPosten) or 0)
        end
      end
    end
    VorratKacheln(p, nil, 0, 0, 0)
    GB.FuelleKarte(p.vorratKarte, { titel = text or "", verweis = "", hoehe = kartenHoehe })
    local leer = T("vorrat_leer")
    if text then
      leer = T("vorrat_eigene_hinweis")
    end
    local fertig = GB.FuelleTabelle(p.vorrat, {}, { leer = leer })
    ZeigeBalken(p.vorrat)
    return fertig
  end
  local ich = Ich()
  local zeilen, gedeckt, unterMindest, posten = {}, 0, 0, 0
  local filter = ZeichneProfile(p, v)
  for i = 1, #items do
    local x = items[i]
    if type(x) == "table" and tonumber(x.id) then
      local zustand = tostring(x.zustand or "")
      posten = posten + 1
      if zustand == "gedeckt" or zustand == "ueber_hoechst" then
        gedeckt = gedeckt + 1
      elseif zustand == "fehlt" or zustand == "unter_mindest" then
        unterMindest = unterMindest + 1
      end
    end
  end
  for i = 1, #items do
    local x = items[i]
    if type(x) == "table" and tonumber(x.id) and ImProfil(x, filter) then
      local item = tonumber(x.id)
      local zustand = tostring(x.zustand or "")
      local bestand = tonumber(x.bestand) or 0
      local jetzt = JetztBestand(x, ich)
      local da = jetzt or bestand
      -- unterwegs: bestaetigte Kaeufe seit dem Stand, soweit sie nicht schon live im Bestand zaehlen (aus der Post geholt)
      local unterwegs = math.max(0, Gekauft(item) - math.max(0, da - bestand))
      local daText = da
      if jetzt and jetzt ~= bestand then
        daText = GB.Farbig(GB.GOLD, GB.Zahl(jetzt))
      end
      local kosten = nil
      if (tonumber(x.kosten) or 0) > 0 then
        kosten = tonumber(x.kosten)
      elseif (tonumber(x.fehlt) or 0) > 0 and x.ohnePreis then
        kosten = GB.Status("fehlt", T("tipp_ohne_preis"))
      end
      local balken = { da = da, unterwegs = unterwegs, min = x.min, ziel = x.ziel, max = x.max }
      local tipp = { TF("tipp_platz", tostring(x.platz or "")), TF("tipp_grenzen", tonumber(x.min) or 0, tonumber(x.ziel) or 0, tonumber(x.max) or 0),
                     GB.BestandText(balken), TF("tipp_bestand", bestand) }
      if jetzt then
        table.insert(tipp, TF("tipp_jetzt", jetzt))
      end
      if unterwegs > 0 then
        table.insert(tipp, TF("tipp_unterwegs", unterwegs))
      end
      if type(x.orte) == "table" then
        for j = 1, #x.orte do
          local o = x.orte[j]
          if type(o) == "table" then
            table.insert(tipp, TF("tipp_ort", tostring(o.n or "?"), tonumber(o.t) or 0, tonumber(o.b) or 0))
          end
        end
      end
      if x.ohnePreis then
        table.insert(tipp, T("tipp_ohne_preis"))
      end
      table.insert(zeilen, { zellen = { x.platz, { item = item, name = x.name }, daText, tonumber(x.min), tonumber(x.ziel), tonumber(x.max),
                                        tonumber(x.fehlt) or 0, kosten, Zustand(zustand), Tun(x.aktion) },
                             tipp = Tooltip(tipp), balken = balken })
    end
  end
  VorratKacheln(p, v, gedeckt, posten, unterMindest)
  local profil = type(v.profil) == "string" and v.profil ~= "" and v.profil or nil
  local titel
  if profil then
    titel = TF("vorrat_titel", profil, gedeckt, posten)
  else
    titel = TF("vorrat_titel_ohne_profil", gedeckt, posten)
  end
  local oben = KACHEL_HOCH + ABSTAND
  if p.profilLeiste:IsShown() then
    oben = oben + FILTER_HOCH + ABSTAND
  end
  p.vorratKarte:ClearAllPoints()
  p.vorratKarte:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -oben)
  -- "Was eine Raidstunde kostet" unten, so hoch wie noetig (hoechstens STUNDE_ZEILEN); die Vorratstabelle bekommt den Rest
  local stunde = RaidstundeZeilen(v)
  local hStunde = 0
  if #stunde > 0 then
    hStunde = GB.KartenHoehe(TAB_KOPF + math.min(#stunde, STUNDE_ZEILEN) * KLEIN_HOCH + TAB_FUSS)
  end
  kartenHoehe = p.hoehe - oben
  if hStunde > 0 then
    kartenHoehe = kartenHoehe - hStunde - ABSTAND
  end
  GB.FuelleKarte(p.vorratKarte, { titel = titel, verweis = "", tipp = T("vorrat_jetzt"), hoehe = kartenHoehe })
  local leer = T("vorrat_leer")
  if filter then
    leer = T("vorrat_profil_leer")
  end
  local fertig = GB.FuelleTabelle(p.vorrat, zeilen, { leer = leer, fuss = T("vorrat_jetzt"), zeilen = ZeilenFuer(kartenHoehe, ZEILE_HOCH) })
  ZeigeBalken(p.vorrat)
  if hStunde > 0 then
    GB.FuelleKarte(p.stundeKarte, { tipp = T("rs_hinweis"), hoehe = hStunde })
    fertig = GB.FuelleTabelle(p.stunde, stunde, { zeilen = math.min(#stunde, STUNDE_ZEILEN) }) and fertig
  end
  return fertig
end

-- Die Zeilen der einen Kaufliste fuer den Vorrat: RH.Kauf.Liste({ art = "vorrat" }) (offen jetzt), sonst der Abschnitt kaufliste
-- (Zeilen mit einem Vorrat-Teil). nil: weder noch.
local function KauflisteVorrat()
  if RH.Kauf and type(RH.Kauf.Liste) == "function" then
    local ok, liste = pcall(RH.Kauf.Liste, { art = "vorrat" })
    if ok and type(liste) == "table" then
      return (type(liste.zeilen) == "table" and liste.zeilen) or liste, nil
    end
  end
  local kl = GB.Daten("kaufliste")
  if type(kl) ~= "table" or type(kl.zeilen) ~= "table" then
    return nil
  end
  local aus = {}
  for _, kz in ipairs(kl.zeilen) do
    local vorrat = false
    for _, teil in ipairs(type(kz) == "table" and type(kz.teile) == "table" and kz.teile or {}) do
      if type(teil) == "table" and teil.art == "vorrat" then
        vorrat = true
      end
    end
    if vorrat then
      table.insert(aus, kz)
    end
  end
  return aus, kl.teil
end

-- Beleg der Kaufempfehlung je Item (Paket: auftraege, Aktion kaufen); Herstell-Auftraege fuer die Tabelle "Herstellen".
local function Auftraege()
  local beleg, herstellen = {}, {}
  local liste = GB.Daten("auftraege")
  if type(liste) == "table" then
    for i = 1, #liste do
      local a = liste[i]
      if type(a) == "table" and tonumber(a.item) then
        if a.a == "kaufen" and a.beleg then
          beleg[tonumber(a.item)] = a.beleg
        elseif a.a == "herstellen" then
          table.insert(herstellen, a)
        end
      end
    end
  end
  return beleg, herstellen
end

-- Zeilen fuer Tabellen, die sich die Hoehe teilen: jede wenigstens eine, dann reihum nach Bedarf, je hoechstens max, zusammen gesamt.
local function Verteile(bedarf, gesamt, max)
  local n, frei = {}, gesamt
  for i = 1, #bedarf do
    n[i] = 1
    frei = frei - 1
  end
  local weiter = true
  while frei > 0 and weiter do
    weiter = false
    for i = 1, #bedarf do
      if frei > 0 and n[i] < bedarf[i] and n[i] < max then
        n[i] = n[i] + 1
        frei = frei - 1
        weiter = true
      end
    end
  end
  return n
end

local function Vorzeichen(x)
  if x > 0 then
    return "+" .. GB.Zahl(x)
  end
  return GB.Zahl(x)
end

-- Einkauf (Ein Fenster): oben der Verweis in die eine Kaufliste, darunter zum Lesen Heute kaufen, Herstellen und Noch warten.
local function ZeichneEinkauf(p)
  local liste, teil = KauflisteVorrat()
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
  end
  -- Heute kaufen: der Einkaufszettel des Pakets (einkauf, einkaufSumme, einkaufFrist), Beleg aus den Auftraegen
  local beleg, herstellen = Auftraege()
  local alt = GB.Daten("einkauf")
  local heute = {}
  if type(alt) == "table" then
    for i = 1, #alt do
      local e = alt[i]
      if type(e) == "table" and tonumber(e.id) and (tonumber(e.menge) or 0) > 0 then
        local grenze, kosten = nil, nil
        if (tonumber(e.grenze) or 0) > 0 then
          grenze = { kupfer = tonumber(e.grenze), vor = "≤" }
        end
        if (tonumber(e.kosten) or 0) > 0 then
          kosten = tonumber(e.kosten)
        end
        local regel = nil
        if REGEL_WORT[tostring(e.regel or "")] then
          regel = T(REGEL_WORT[e.regel])
        elseif type(e.regel) == "string" and e.regel ~= "" then
          regel = e.regel
        end
        local b = beleg[tonumber(e.id)]
        local belegZelle = nil
        if b then
          belegZelle = { beleg = b }
        end
        local tipp = {}
        if type(e.grund) == "string" and e.grund ~= "" then
          table.insert(tipp, e.grund)
        end
        table.insert(heute, { zellen = { { item = tonumber(e.id), name = e.name }, tonumber(e.menge), grenze, kosten, Lage(e.lage), regel,
                                         belegZelle }, tipp = tipp })
      end
    end
  end
  if not liste then
    zahl = #heute                    -- aelteres Paket ohne kaufliste: der Einkaufszettel als Zahl und Summe
    summe = tonumber(GB.Daten("einkaufSumme")) or 0
  end
  local kopf = T("kl_leer")
  local zweite = {}
  if zahl > 0 then
    kopf = TF("kl_kopf", zahl)
    if summe > 0 and teil then
      kopf = kopf .. " · " .. GB.Status("teil", TF("kl_teilsumme", GB.Geld(summe)))
    elseif summe > 0 then
      kopf = kopf .. " · " .. TF("kl_summe", GB.Geld(summe))
    end
    if liste then
      table.insert(zweite, TF("kl_unter", unter))
    end
  end
  local frist = GB.Datum(GB.Daten("einkaufFrist"))
  if frist ~= "" then
    table.insert(zweite, TF("einkauf_frist", frist))
  end
  table.insert(zweite, T("kl_verweis"))
  GB.FuelleKarte(p.verweisKarte, { titel = kopf, verweis = "" })
  p.verweisText:SetText(table.concat(zweite, " · "))
  p.zurKaufliste.text:SetText(GB.Aktion("zur_kaufliste") .. " (" .. zahl .. ")")
  if RH.Grob and type(RH.Grob.Springe) == "function" then
    GB.SetzeAktion(p.zurKaufliste, true, nil)
  else
    GB.SetzeAktion(p.zurKaufliste, false, T("kl_kein_springen"))
  end
  p.zurKaufliste:Show()
  local summeHeute = tonumber(GB.Daten("einkaufSumme")) or 0
  local verweis = T("heute_verweis")
  if summeHeute > 0 then
    verweis = TF("heute_summe", GB.Geld(summeHeute)) .. " · " .. verweis
  end
  -- Herstellen: versorgung.herstellen (wie die Seite: Kosten, gegen fertig kaufen, Regel); sonst die Auftraege mit Aktion herstellen
  local v = GB.Daten("versorgung")
  local grund = {}
  for _, a in ipairs(herstellen) do
    grund[tonumber(a.item)] = a
  end
  local hz = {}
  local liste = type(v) == "table" and type(v.herstellen) == "table" and v.herstellen or nil
  if liste then
    for _, x in ipairs(liste) do
      if type(x) == "table" and tonumber(x.id) then
        local a = grund[tonumber(x.id)] or {}
        local kosten = GB.Farbig(GB.GRAU, T("hz_keine_daten"))
        if tonumber(x.kosten) then
          kosten = tonumber(x.kosten)
        end
        local fertigKauf = GB.Farbig(GB.GRAU, T("hz_nicht_zu_haben"))
        if tonumber(x.fertig) then
          fertigKauf = tonumber(x.fertig)
        end
        local regel = nil
        if REGEL_WORT[tostring(x.regel or "")] then
          regel = T(REGEL_WORT[x.regel])
        elseif type(x.regel) == "string" and x.regel ~= "" then
          regel = x.regel
        end
        local tipp = {}
        if type(a.grund) == "string" and a.grund ~= "" then
          table.insert(tipp, a.grund)
        end
        if tonumber(x.kosten) and tonumber(x.fertig) and tonumber(x.fertig) > tonumber(x.kosten) then
          table.insert(tipp, TF("hz_ersparnis", GB.GeldGenau(tonumber(x.fertig) - tonumber(x.kosten))))
        end
        table.insert(hz, { zellen = { { item = tonumber(x.id), name = a.name, q = a.q }, tonumber(x.menge), kosten, fertigKauf, regel }, tipp = tipp })
      end
    end
  else
    for _, a in ipairs(herstellen) do
      local kosten = nil
      if (tonumber(a.einsatz) or 0) > 0 then
        kosten = tonumber(a.einsatz)
      end
      local tipp = {}
      if type(a.grund) == "string" and a.grund ~= "" then
        table.insert(tipp, a.grund)
      end
      if tonumber(a.bestand) and tonumber(a.ziel) then
        table.insert(tipp, TF("herstellen_ziel", tonumber(a.bestand), tonumber(a.ziel)))
      end
      if a.beleg then
        table.insert(tipp, GB.Beleg(a.beleg))
      end
      table.insert(hz, { zellen = { { item = tonumber(a.item), name = a.name, q = a.q }, tonumber(a.menge), kosten }, tipp = tipp })
    end
  end
  -- Noch warten: Posten des Vorrats mit Aktion warten; Preislage (mit Abstand zur Mitte) und Warum wie die Seite
  local wz = {}
  if type(v) == "table" and type(v.items) == "table" then
    for i = 1, #v.items do
      local x = v.items[i]
      if type(x) == "table" and tonumber(x.id) and x.aktion == "warten" then
        local lage = Lage(x.lage)
        if type(lage) == "table" and tonumber(x.abst) then
          lage = { text = lage.text .. " " .. TF("warten_abst", Vorzeichen(tonumber(x.abst))), farbe = lage.farbe }
        end
        local warum, tipp = nil, { TF("tipp_grenzen", tonumber(x.min) or 0, tonumber(x.ziel) or 0, tonumber(x.max) or 0) }
        if WARUM[tostring(x.warum or "")] then
          warum = T("warum_" .. x.warum)
          table.insert(tipp, T("warum_tipp_" .. x.warum))
        end
        table.insert(wz, { zellen = { { item = tonumber(x.id), name = x.name }, tonumber(x.bestand) or 0, tonumber(x.min), tonumber(x.ziel),
                                      tonumber(x.fehlt) or 0, lage, warum }, tipp = tipp })
      end
    end
  end
  -- Die drei Tabellen teilen sich die Hoehe unter dem Verweis: jede wenigstens eine Zeile, der Rest nach Bedarf
  local n = Verteile({ #heute, #hz, #wz }, math.floor((p.hoehe - VERWEIS_HOCH - 3 * ABSTAND - 3 * GB.KartenHoehe(TAB_KOPF + TAB_FUSS)) / ZEILE_HOCH),
                     EINKAUF_ZEILEN)
  GB.FuelleKarte(p.heuteKarte, { verweis = verweis, hoehe = GB.KartenHoehe(TAB_KOPF + n[1] * ZEILE_HOCH + TAB_FUSS) })
  local fertig = GB.FuelleTabelle(p.heute, heute, { leer = T("heute_leer"), zeilen = n[1] })
  GB.FuelleKarte(p.herstellenKarte, { hoehe = GB.KartenHoehe(TAB_KOPF + n[2] * ZEILE_HOCH + TAB_FUSS) })
  fertig = GB.FuelleTabelle(p.herstellen, hz, { leer = T("herstellen_leer"), zeilen = n[2] }) and fertig
  GB.FuelleKarte(p.wartenKarte, { hoehe = GB.KartenHoehe(TAB_KOPF + n[3] * ZEILE_HOCH + TAB_FUSS) })
  fertig = GB.FuelleTabelle(p.warten, wz, { leer = T("warten_leer"), zeilen = n[3] }) and fertig
  return fertig
end

-- Taschencheck (wie die Seite unter Verbrauch): was fuer einen Raidabend in die Taschen gehoert; Taschen live gezaehlt.
local function ZeichneTaschencheck(p)
  local liste = GB.Daten("raid")
  local zeilen, fehlen = {}, 0
  if type(liste) == "table" then
    for i = 1, #liste do
      local r = liste[i]
      local item = type(r) == "table" and tonumber(r.id)
      if item then
        local je = tonumber(r.je) or 0
        local da = Zaehle(item, false)
        local status = nil
        if da then
          if da >= je then
            status = { text = T("raid_genug"), farbe = GB.GRUEN, symbol = "zustand_ok" }
          else
            fehlen = fehlen + 1
            status = { text = GB.Zahl(je - da), farbe = GB.ROT, symbol = "zustand_fehlt" }
          end
        end
        local sonst = nil
        local tipp = {}
        if type(r.anderswo) == "string" and r.anderswo ~= "" then
          sonst = r.anderswo
          table.insert(tipp, TF("raid_sonst", r.anderswo))
        end
        table.insert(zeilen, { zellen = { { item = item, name = r.name }, je, da, status, sonst }, tipp = tipp })
      end
    end
  end
  local wer = GB.Daten("raidCharakter")
  local titel = T("raid_kopf")
  if type(wer) == "string" and wer ~= "" and wer ~= Ich() then
    titel = TF("raid_fuer", wer)
  end
  local verweis = ""
  if #zeilen > 0 and fehlen > 0 then
    verweis = GB.Farbig(GB.ROT, TF("raid_fehlen", fehlen))
  elseif #zeilen > 0 then
    verweis = GB.Farbig(GB.GRUEN, T("raid_alles"))
  end
  GB.FuelleKarte(p.taschenKarte, { titel = titel, verweis = verweis })
  return GB.FuelleTabelle(p.taschen, zeilen, { leer = T("raid_leer") })
end

local function ZeichneVerbrauch(p)
  local d = GB.Daten("versVerbrauch")
  local items = type(d) == "table" and type(d.i) == "table" and d.i or {}
  local n = type(d) == "table" and tonumber(d.n) or 0
  -- Kacheln wie die Seite: Raidabende gemessen, Ein Abend kostet (gemessen), Laut Katalog
  local kacheln = {}
  if type(d) == "table" then
    local k = { titel = T("k_abende"), wert = GB.Zahl(n) }
    if (tonumber(d.runs) or 0) > 0 then
      k.klein = TF("k_runs", tonumber(d.runs))
    end
    table.insert(kacheln, k)
    if tonumber(d.k) then
      table.insert(kacheln, { titel = T("k_gemessen"), wert = GB.Geld(tonumber(d.k)) })
    else
      table.insert(kacheln, { titel = T("k_gemessen"), wert = "-", klein = T("k_kein_abend") })
    end
    if tonumber(d.kk) then
      table.insert(kacheln, { titel = T("k_katalog"), wert = GB.Geld(tonumber(d.kk)), klein = T("k_katalog_klein") })
    end
  end
  GB.FuelleKachelReihe(p.reihe1, kacheln, { breite = p.breite })
  local fertig = ZeichneTaschencheck(p)
  -- Gemessen gegen Katalog: wie die Seite erst ab dem ersten gemessenen Raidabend
  local vorrat = VorratNachItem()
  local ich = Ich()
  local zeilen = {}
  if n > 0 then
    for i = 1, #items do
      local x = items[i]
      local item = type(x) == "table" and tonumber(x.id)
      if item then
        local kat, m = tonumber(x.kat) or 0, tonumber(x.m)
        local b = tonumber(x.b) or 0
        local r = tonumber(x.r)
        -- Bestand jetzt wie im Reiter Vorrat; "reicht" dann mit demselben Wert je Abend wie im Paket
        local jetzt = nil
        if vorrat[item] then
          jetzt = JetztBestand(vorrat[item], ich)
        end
        local je = nil
        if x.rq == "m" then
          je = m
        elseif x.rq == "k" then
          je = kat
        end
        if jetzt and je and je > 0 then
          b = jetzt
          r = math.floor(jetzt / je + 1e-9)
        end
        local urteil = nil
        if URTEIL_FARBE[x.u] then
          urteil = { text = T("urteil_" .. x.u), farbe = URTEIL_FARBE[x.u] }
        end
        local tipp = { TF("tipp_katalog_je", MengeText(kat)) }
        if m then
          table.insert(tipp, TF("tipp_gemessen_je", MengeText(m), tonumber(x.a) or 0))
        end
        if tonumber(x.l) then
          table.insert(tipp, TF("tipp_letzter", tonumber(x.l)))
        end
        if tonumber(x.v) then
          table.insert(tipp, TF("tipp_vorschlag", tonumber(x.v)))
        end
        if r then
          table.insert(tipp, TF("tipp_reicht", b, Abende(r)))
        end
        local spanne = nil
        if type(x.sp) == "table" and tonumber(x.sp[1]) and tonumber(x.sp[2]) then
          spanne = MengeText(x.sp[1]) .. "–" .. MengeText(x.sp[2])
        end
        table.insert(zeilen, { zellen = { { item = item, name = x.name }, Menge(kat), Menge(m), spanne, tonumber(x.a), tonumber(x.v), urteil },
                               tipp = Tooltip(tipp) })
      end
    end
  end
  local verweis = ""
  if type(d) == "table" and tonumber(d.letzt) then
    verweis = TF("vb_letzter", GB.Wann(tonumber(d.letzt)))
  end
  GB.FuelleKarte(p.gemessenKarte, { verweis = verweis, tipp = T("vb_hinweis") })
  local leer = T("vb_leer")
  if type(d) == "table" and n <= 0 then
    leer = T("vb_kein_abend")
  end
  fertig = GB.FuelleTabelle(p.gemessen, zeilen, { leer = leer }) and fertig
  return fertig
end

local function ZeichneBuffs(p)
  local d = GB.Daten("versBuffs")
  local items = type(d) == "table" and type(d.i) == "table" and d.i or {}
  local n = type(d) == "table" and tonumber(d.n) or 0
  local zeilen, benutzt = {}, {}
  local alle = true
  for i = 1, #items do
    local x = items[i]
    local item = type(x) == "table" and tonumber(x.id)
    if item then
      local tipp = {}
      local buff = nil
      if type(x.buff) == "string" and x.buff ~= "" then
        buff = x.buff
        table.insert(tipp, TF("tipp_buff", x.buff))
      else
        table.insert(tipp, T("tipp_kein_buff"))
      end
      local dauer = nil
      if (tonumber(x.d) or 0) > 0 then
        dauer = GB.Dauer(tonumber(x.d))
      end
      if n > 0 then
        table.insert(tipp, TF("tipp_raidabende", tonumber(x.ab) or 0, n))
      end
      if type(x.x) == "table" and #x.x > 0 then
        local namen = {}
        for j = 1, #x.x do
          local name, geladen = GB.ItemName(tonumber(x.x[j]))
          if not geladen then
            alle = false
          end
          table.insert(namen, name)
        end
        table.insert(tipp, TF("tipp_ersetzt", table.concat(namen, ", ")))
      end
      local raid = { text = T("nicht_gesehen"), farbe = GB.GRAU }
      if IMRAID[x.raid] then
        raid = { text = T("imraid_" .. x.raid), farbe = IMRAID[x.raid] }
      end
      local tod = { text = T("nicht_gesehen"), farbe = GB.GRAU }
      if TOD[x.tod] then
        tod = { text = T("tod_" .. x.tod), farbe = TOD[x.tod] }
      end
      table.insert(zeilen, { zellen = { { item = item, name = x.name }, buff, dauer, raid, tod }, tipp = Tooltip(tipp) })
      if (tonumber(x.nz) or 0) > 0 then
        table.insert(benutzt, { zellen = { { item = item, name = x.name }, tonumber(x.nz), tonumber(x.nr) or 0 } })
      end
    end
  end
  local verweis = ""
  if type(d) == "table" then
    verweis = TF("bf_verweis", n)
  end
  GB.FuelleKarte(p.buffKarte, { verweis = verweis, tipp = T("bf_hinweis") })
  GB.FuelleKarte(p.benutztKarte, { tipp = T("bf_hinweis") })
  local fertig = GB.FuelleTabelle(p.buffs, zeilen, { leer = T("bf_leer") })
  fertig = GB.FuelleTabelle(p.benutzt, benutzt, { leer = T("bf_benutzt_leer") }) and fertig
  return fertig and alle
end

-- Datum "JJJJ-MM-TT" als "TT.MM."; sonst der Text, wie er kam.
local function Frist(fr)
  local j, m, t = string.match(tostring(fr or ""), "^(%d+)-(%d+)-(%d+)$")
  if j then
    return t .. "." .. m .. "."
  end
  return tostring(fr or "")
end

-- Raidzettel wie die Seite (Paket: versRaid): Kacheln Offene Raids, Raidkasse, Danach frei; je offenem Raid eine Tabelle.
-- Ohne Abschnitt (kein offener Raid): der ruhige Satz und der Weg zum Taschencheck.
local function ZeichneRaidzettel(p)
  local d = GB.Daten("versRaid")
  local raids = type(d) == "table" and type(d.r) == "table" and d.r or {}
  if #raids == 0 then
    GB.FuelleKachelReihe(p.reihe1, {}, { breite = p.breite })
    for i = 1, RAIDS_MAX do
      GB.FuelleKarte(p.raidKarten[i], nil)
    end
    GB.FuelleKarte(p.zettelKarte, {})
    p.zettelText:SetText(T("zettel_leer"))
    return true
  end
  GB.FuelleKarte(p.zettelKarte, nil)
  local kasse, gold = tonumber(d.k) or 0, tonumber(d.g)
  local klein = T("k_kasse_klein")
  if d.gs then
    klein = klein .. " · " .. T("k_teils")
  end
  if (tonumber(d.op) or 0) > 0 then
    klein = klein .. " · " .. TF("k_ohne_preis", tonumber(d.op))
  end
  local kacheln = { { titel = T("k_offen"), wert = GB.Zahl(tonumber(d.o) or #raids), klein = TF("k_offen_klein", tonumber(d.f) or 0),
                      symbol = "instanz_raid" },
                    { titel = T("k_kasse"), wert = GB.Geld(kasse), klein = klein, tipp = T("rz_hinweis") } }
  if kasse > 0 then
    kacheln[2].farbe = "gelb"
  end
  if gold then
    local frei = { titel = T("k_danach"), wert = GB.Geld(gold - kasse), klein = TF("k_danach_klein", GB.Kurz(gold)) }
    if gold < kasse then
      frei.farbe = "rot"
    end
    table.insert(kacheln, frei)
  end
  GB.FuelleKachelReihe(p.reihe1, kacheln, { breite = p.breite })
  -- je Raid eine Karte; die Karten teilen sich die Hoehe unter den Kacheln
  local bedarf = {}
  for i = 1, RAIDS_MAX do
    local r = raids[i]
    bedarf[i] = 0
    if type(r) == "table" then
      bedarf[i] = type(r.z) == "table" and #r.z or 0
    end
  end
  local zahl = math.min(#raids, RAIDS_MAX)
  local frei = p.hoehe - KACHEL_HOCH - ABSTAND - zahl * GB.KartenHoehe(TAB_KOPF + TAB_FUSS) - (zahl - 1) * ABSTAND
  local b = {}
  for i = 1, zahl do
    b[i] = bedarf[i]
  end
  local n = Verteile(b, math.floor(frei / KLEIN_HOCH), #p.raidTabellen[1].zeilen)
  local y = -(KACHEL_HOCH + ABSTAND)
  local fertig = true
  for i = 1, RAIDS_MAX do
    local r = raids[i]
    local k = p.raidKarten[i]
    if i <= zahl and type(r) == "table" then
      local zeilen = {}
      for _, z in ipairs(type(r.z) == "table" and r.z or {}) do
        if type(z) == "table" and tonumber(z.id) then
          local weg = nil
          local w = WEG[tostring(z.w or "")]
          if w then
            weg = { text = T(w[1]), symbol = w[2], farbe = w[3] }
          end
          local kosten = nil
          if tonumber(z.k) then
            kosten = tonumber(z.k)
          end
          local tipp = {}
          if (tonumber(z.gk) or 0) > 0 then
            table.insert(tipp, TF("rz_tipp_gekauft", tonumber(z.gk), GB.Geld(tonumber(z.gb) or 0)))
          end
          if (tonumber(z.vb) or 0) > 0 then
            table.insert(tipp, TF("rz_tipp_verbrauch", tonumber(z.vb)))
          end
          local fehlt = tonumber(z.f) or 0
          local fehltZelle = fehlt
          if fehlt > 0 then
            fehltZelle = GB.Farbig(GB.ROT, GB.Zahl(fehlt))
          end
          table.insert(zeilen, { zellen = { { item = tonumber(z.id) }, tonumber(z.s), tonumber(z.v), tonumber(z.d), fehltZelle, weg, kosten,
                                            tonumber(z.gk), tonumber(z.gb), tonumber(z.vb) }, tipp = tipp })
        end
      end
      local verweis = {}
      if r.fr then
        table.insert(verweis, TF("rz_frist", Frist(r.fr)))
      end
      table.insert(verweis, TF("rz_heute", GB.Geld(tonumber(r.k) or 0)))
      if (tonumber(r.a) or 0) > 0 then
        table.insert(verweis, TF("rz_ausgegeben", GB.Geld(tonumber(r.a))))
      end
      local h = GB.KartenHoehe(TAB_KOPF + n[i] * KLEIN_HOCH + TAB_FUSS)
      GB.FuelleKarte(k, { titel = tostring(r.n or ""), verweis = table.concat(verweis, " · "), hoehe = h })
      k:ClearAllPoints()
      k:SetPoint("TOPLEFT", p, "TOPLEFT", 0, y)
      y = y - h - ABSTAND
      fertig = GB.FuelleTabelle(p.raidTabellen[i], zeilen, { leer = T("rz_leer"), zeilen = n[i] }) and fertig
    else
      GB.FuelleKarte(k, nil)
    end
  end
  return fertig
end

local function ZeichneVersorgung(p, reiter)
  if GB.Kampf() then
    return true
  end
  if reiter ~= "einkauf" and reiter ~= "raidzettel" and reiter ~= "verbrauch" and reiter ~= "buffs" then
    reiter = "vorrat"
  end
  ZeigeKarten(p, reiter)
  if reiter == "einkauf" or reiter == "buffs" then
    GB.FuelleKachelReihe(p.reihe1, {}, { breite = p.breite })
  end
  if reiter == "einkauf" then
    return ZeichneEinkauf(p)
  elseif reiter == "raidzettel" then
    return ZeichneRaidzettel(p)
  elseif reiter == "verbrauch" then
    GB.FuelleKarte(p.taschenKarte, {})
    return ZeichneVerbrauch(p)
  elseif reiter == "buffs" then
    return ZeichneBuffs(p)
  end
  return ZeichneVorrat(p)
end

RH.GrobBereich("versorgung", BaueVersorgung, ZeichneVersorgung, { "BAG_UPDATE_DELAYED" })
