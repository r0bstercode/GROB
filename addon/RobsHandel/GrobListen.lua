-- RobsHandel, GROB-Bereich "Listen" (Welle 3, Ein Fenster EF4; doku\GROB-Ein-Fenster-Plan-2026-12-02.md Abschnitt 3.3).
--
-- Listen ist der Ort, an dem Listen angelegt und bearbeitet werden. Geschrieben wird nur ueber RH.Liste (ListenEdit.lua), also mit
-- denselben Journal-Eintraegen wie im alten Fenster am Auktionshaus; hier wird nur angezeigt und weitergereicht.
-- S2d (wie die Seite /listen, Woerter der Seite: Wagen / Vorrat / Wunsch, Markt, hast, Charakter, Level, Account): ganze Flaeche
-- RH.Grob.Flaeche() (760 x 500), oben eine Kachelreihe, darunter Karten mit GB.BaueTabelle.
--   Übersicht   Kacheln Offene Listen, Wagen auffüllen, Vorrat bis Ziel, Gekauft offene Wagen; Karte "Alle Listen" (Tabelle wie die
--               Seite: Liste, Art, Für, Zweck, Zeilen, offen, kostet, Frist; Klick waehlt, "+ Neue Liste" im Kopf); darunter eine
--               Karte mit der gewaehlten Liste (Titel = Name, Tooltip = Satz zur Art): Abschliessen (nur Wagen) und Loeschen mit
--               zweitem Klick; ein Feld fuer neue Items (Shift-Klick, Ziehen, ID oder Name) mit
--               Menge (Stueck) und Limit (g s c); darunter die Zeilen. Jede Zeile hat Knoepfe fuer ihre Felder (Menge bzw.
--               Min/Ziel/Max, Limit bzw. Zielpreis, Notiz): Klick oeffnet die Eingabe direkt in der Zeile, der gelesene Wert steht
--               vor dem Speichern in der Meldezeile, Ungueltiges erklaert sich und aendert nichts. Jede Zeile sagt, was sie gerade
--               bewirkt ("wird gekauft (unter Limit)", "wartet: Preis ueber Limit", "fertig", "zurueckgestellt: Gold reicht
--               nicht"), aus RH.Kauf.Liste (KaufLage.lua), wenn es sie gibt, sonst grob aus Markt und Limit. Spalten der
--               Zeile: hast (Wagen: gekauft), fehlt, Markt, Kosten (fehlt x Markt, nur bis zum Limit).
--               Ein Sprung RH.Grob.Springe("listen", "listen_uebersicht", { liste = id, item = 13510 }) oeffnet Liste und Zeile
--               (Zustand als drittes Argument von zeichne, ueber RH.Grob.Zustand("listen") oder RH.GrobListenSprung(zustand));
--               danach bietet der Kopf "Zurueck zur Kaufliste" (RH.Grob.Zurueck).
--   Profile     der Profilassistent als Reiter (GrobProfile.lua); fehlt die Datei, steht dort ruhig "kommt".
--   Charaktere  Karte mit Tabelle: die eigenen Charaktere aus RobsHandelDB.bestand (Bestand.lua: ident, gold, Zeiten der
--               Erfassung), dazu die Charaktere des Pakets ("charaktere"), die das Addon noch nicht gesehen hat. Klasse so, wie
--               die Daten sie nennen (ueber die Uebersetzung des Clients, sonst die Kennung). Klick: "Profil anlegen".
--   Ziel        (Welle 4) die gespeicherten Ziele des Zielmodus ("20 x Flask herstellen", Wagen mit Herkunft ziel:...), gerechnet
--               vom Companion wie die Seite Listen > Ziel (Paket listenZiele, handel\grobexport\luecken.py): Karte "Ziele", dann
--               Kacheln des gewaehlten Ziels und seine Zutaten (Zeilen seines Wagens). Neue Ziele legt die Seite an.
--   Itemsuche   (Welle 4) Suche nach Teilen des Namens (gross/klein egal) unter den Items, die das Addon schon kennt: Zeilen der
--               Listen, Vorrat, Einkauf, Raidzettel, Auftraege und listenBestand. Je Treffer die Listen, die es enthalten, der
--               Bestand (andere Charaktere laut Paket plus dieser live; ohne Paketbestand nur dieser Charakter, grau) und der
--               Markt. Klick "+ Liste": das Item steht im Feld fuer neue Items der Uebersicht (gespeichert wird erst dort).
-- Gezaehlt wird ohne Scan: "hast" bei Vorrat und Wunsch = Bestand der anderen Charaktere laut Paket (listenBestand) plus was
-- dieser Charakter jetzt live hat plus Gekauftes unterwegs; bei Wagen = gekauft laut Programm plus hier gemeldete Kaeufe.
-- Neu gezeichnet wird bei BAG_UPDATE_DELAYED (Anmeldung ueber Grob.lua, gedrosselt), nach jeder eigenen Aenderung und, wenn das alte
-- AH-Fenster eine Liste geaendert hat: Es zeichnet nach jeder Aenderung RH.Zeichne; ein Nachhaken darauf (hooksecurefunc, aendert
-- nichts) prueft nur, ob RobsHandelDB.nr seit dem letzten Zeichnen gewachsen ist, und zeichnet dann hoechstens einmal je 0,5 s neu.
-- Kein OnUpdate; Rueckfragen verfallen ueber RH.Spaeter. Nichts hier kauft oder spricht mit dem Auktionshaus.

local _, RH = ...
local GB = RH.GB
local L = RH.L

local KACHEL_HOCH = 42             -- GB.BaueKachelReihe
local ABSTAND = 8                  -- zwischen Kacheln und Karten (GB.KARTE_ABSTAND)
local ALLE_ZEILEN = 4              -- Tabelle "Alle Listen"
local KOPF_KNOPF_HOCH = 18         -- "+ Neue Liste" und "Fuer Beruf leveln einkaufen" im Kopf von "Alle Listen" (Titelzeile 16 hoch)
local PLUS_BREITE = 110
local BERUF_KNOPF_BREITE = 220     -- "Für Beruf leveln einkaufen (12)" mit 6,5 px je Zeichen
local BUDGET_BREITE = 300          -- Karte "Budget" rechts neben "Alle Listen" (nur mit listenBudget)
local BUDGET_GELD = 76             -- Geldspalten des Budgets (Regel 5: Tabellen nie kurz, "1.430g 30s"); "frei" faellt in den Tooltip
local ED_ZEILEN = 5
local ED_HOCH = 32                 -- zwei Textzeilen: Name mit Zahlen, darunter Feldknoepfe und Wirkung
local ED_Y = -76                   -- erste Zeile der Liste in ihrer Karte (darueber Kopf, Itemfeld, Meldung, Spaltenkoepfe)
local SCHARF_SEKUNDEN = 6
local CHAR_ZEILEN = 20
local ZIEL_ZEILEN = 5
local ZUTAT_ZEILEN = 8
local SUCHE_ZEILEN = 16
local SUCHE_FELD = 28              -- Suchfeld ueber der Karte "Treffer"
local NACHHAKEN = 0.5
local ARTEN = { wagen = true, vorrat = true, wunsch = true }
local ARTEN_FOLGE = { "wunsch", "vorrat", "wagen" }       -- wie die Seite (Kachel "Wunsch 1 · Vorrat 2 · Wagen 0")
local ZWECKE = { "versorgung", "raid", "produktion", "verkauf", "beruf", "frei" }
local FELDER = { vorrat = { "min", "ziel", "max", "kauflimit", "notiz" }, wagen = { "menge", "kauflimit", "notiz" },
                 wunsch = { "menge", "zielpreis", "notiz" } }
local GELD = { kauflimit = true, zielpreis = true }
local TEILE = { "ident", "gold", "taschen", "bank", "post", "auktionen" }

-- Spalten einer Listenzeile (Zeile 1, rechts vom Namen): Schluessel, Abstand des linken Rands von rechts, Breite (Englisch 6,5 px je
-- Zeichen: "missing" 46, "Market" 39). Ganz rechts 20 px fuer "x" (entfernen).
local SP_ED = {
  { "hast", 314, 56 },
  { "fehlt", 252, 46 },
  { "markt", 200, 84 },
  { "kosten", 110, 84 },
}
local NAME_RECHTS = 320            -- der Name endet so weit vor dem rechten Rand

-- ---------------------------------------------------------------------------
-- Eigene Texte (de + en, gleiche Schluessel; Muster wie GrobLager.lua)
-- ---------------------------------------------------------------------------

local DE = {
  art_wagen = "Wagen",
  art_vorrat = "Vorrat",
  art_wunsch = "Wunsch",
  erkl_wagen = "Wagen: einmal kaufen. Bedarf ist einmal die Menge jeder Zeile; Gekauftes ist für dich zurückgelegt; erledigt, wenn alles gekauft ist.",
  erkl_vorrat = "Vorrat: dauerhaft halten. Bedarf entsteht, wenn der Bestand unter Mindest fällt; Gekauftes bleibt als Vorrat zurückgelegt; ein Vorrat füllt immer wieder auf.",
  erkl_wunsch = "Wunsch: beobachten. Bedarf entsteht nur, wenn der Markt unter deinem Zielpreis liegt; Gekauftes ist nicht zurückgelegt; erledigt, wenn die Menge da ist.",
  konto = "Account",
  zweck_versorgung = "Versorgung",
  zweck_raid = "Raid",
  zweck_produktion = "Produktion",
  zweck_verkauf = "Verkauf",
  zweck_beruf = "Beruf",
  zweck_frei = "frei",
  neue_liste = "+ Neue Liste",
  neu_titel = "Neue Liste",
  neu_name = "Name",
  neu_zweck = "Zweck: %s",
  neu_fuer = "Für: %s",
  neu_hinweis = "Art wählen, Namen prüfen, dann „Anlegen“. Die Liste steht sofort hier und geht beim /reload an das Programm. Eine Frist setzt die Seite.",
  anlegen = "Anlegen",
  abbrechen = "Abbrechen",
  angelegt = "Liste angelegt. Wartet auf Abgleich (/reload).",
  keine_listen = "Noch keine Listen. Lege mit „+ Neue Liste“ eine an.",
  alle_listen = "Alle Listen",
  alle_tipp = "Klick auf eine Zeile: die Liste unten bearbeiten. * = Änderung wartet auf Abgleich (/reload).",
  sp_liste = "Liste",
  sp_art = "Art",
  sp_art_tipp = "Wunsch: beobachten. Vorrat: dauerhaft halten. Wagen: einmal kaufen.",
  sp_fuer = "Für",
  sp_zweck = "Zweck",
  sp_zeilen = "Zeilen",
  sp_offen = "offen",
  sp_offen_tipp = "Zeilen, in denen noch Stück fehlen: beim Wagen noch nicht gekauft, beim Vorrat unter Ziel, beim Wunsch noch nicht da.",
  sp_kostet = "kostet",
  sp_kostet_tipp = "Fehlende Stück × Markt, nur bis zum Limit. „mind.“: Zeilen ohne Markt oder über dem Limit sind nicht mitgerechnet.",
  sp_frist = "Frist",
  mindestens = "mind.",
  tipp_ohne_preis = "%d Zeilen ohne Markt oder über dem Limit: Kosten mindestens",
  k_offen = "Offene Listen",
  k_offen_klein = "Wunsch %d · Vorrat %d · Wagen %d",
  k_wagen = "Wagen auffüllen",
  k_vorrat = "Vorrat bis Ziel",
  k_stueck_offen = "%d Stück offen",
  k_stueck_fehlen = "%d Stück fehlen",
  k_kosten_tipp = "Fehlende Stück × Markt, nur wo der Markt nicht über dem Limit liegt. „mind.“: Zeilen ohne Markt oder über dem Limit fehlen in der Summe.",
  k_gekauft = "Gekauft, offene Wagen",
  k_belege = "laut Kaufbelegen",
  k_gekauft_tipp = "Stück, die in offenen Wagen schon gekauft sind (laut Programm plus hier gemeldete Käufe).",
  det_frist = "bis %s",
  det_zweck = "Zweck: %s",
  det_budget = "Budget %s · ausgegeben %s · frei %s",
  det_fuer = "füllt „%s“ auf",
  det_wartet = "Änderung wartet auf Abgleich",
  warten = "%d Änderungen warten auf Abgleich (/reload)",
  abschliessen = "Erledigt",
  loeschen = "Liste löschen",
  sicher = "Sicher?",
  frage_abschliessen = "Nochmal klicken: „%s“ wirklich als erledigt abschließen.",
  frage_loeschen = "Nochmal klicken: „%s“ wirklich löschen.",
  frage_entfernen = "Nochmal klicken: %s wirklich von der Liste nehmen.",
  abgeschlossen = "Wagen erledigt. Wartet auf Abgleich (/reload).",
  geloescht = "Liste gelöscht. Wartet auf Abgleich (/reload).",
  entfernt = "Zeile entfernt. Wartet auf Abgleich (/reload).",
  gespeichert = "Gespeichert. Wartet auf Abgleich (/reload).",
  nichts_geaendert = "Nichts geändert.",
  zurueck_kauf = "< Zurück zur Kaufliste",
  zurueck = "< Zurück",
  hinzufuegen = "Hinzufügen",
  einheit_stueck = "Stück",
  einheit_geld = "g s c",
  einheit_text = "Text",
  add_hinweis = "Neues Item: ins Itemfeld klicken, dann Shift-Klick auf ein Item (oder hineinziehen, oder ID und Enter).",
  item_erkannt = "%s: Menge in Stück und Limit in g s c eintragen, dann Enter oder „Hinzufügen“.",
  item_fehlt = "Kein Item erkannt: Shift-Klick auf das Item, hineinziehen oder die Item-ID tippen.",
  vorschau_menge = "= %d Stück",
  vorschau_geld = "= %s",
  vorschau_enter = "Enter speichert, Esc bricht ab.",
  geld_bestaetigen = "Jetzt mit Einheit im Feld: prüfen, dann Enter speichert.",
  ohne_edit = "Bearbeiten braucht ListenEdit.lua (kommt mit dem nächsten Addon-Stand).",
  f_menge = "Menge %s",
  f_min = "Min %s",
  f_ziel = "Ziel %s",
  f_max = "Max %s",
  f_kauflimit = "Limit %s",
  f_zielpreis = "Zielpreis %s",
  f_notiz = "Notiz",
  w_kauf = "wird gekauft (unter Limit)",
  w_wartet = "wartet: Markt über Limit",
  w_fertig = "fertig",
  w_zurueck = "zurückgestellt: Gold reicht nicht",
  w_abgleich = "geändert, das Programm rechnet beim /reload",
  w_beobachtet = "beobachtet: gekauft wird erst unter dem Zielpreis",
  w_vorrat_voll = "kein Bedarf: Bestand nicht unter Mindest",
  w_kein_bedarf = "nicht in der Kaufliste (Programm rechnet beim /reload)",
  w_offen = "offen: noch zu kaufen",
  z_unterwegs = "unterwegs %d",
  sp_hast = "hast",
  sp_gekauft = "gekauft",
  sp_fehlt = "fehlt",
  sp_markt = "Markt",
  tipp_grund = "Grund: %s",
  tipp_gerechnet = "Menge aus dem Profil gerechnet",
  tipp_preis = "Markt %s je Stück",
  tipp_kosten = "Kosten: %d × %s = %s",
  tipp_unterwegs = "%d unterwegs",
  tipp_post = "In der Post",
  tipp_unbekannt = "Ankunft unbekannt",
  tipp_klick = "Klick auf den Namen: im AH suchen (AH offen) oder Marktprofil.",
  seite = "%d/%d",
  chars = "Charaktere",
  chars_info = "%d Charaktere",
  chars_leer = "Noch keine Charaktere erfasst. Das Addon merkt sich jeden Charakter beim Einloggen.",
  sp_char_name = "Charakter",
  sp_realm = "Realm",
  sp_stufe = "Level",
  sp_klasse = "Klasse",
  sp_rasse = "Rasse",
  sp_fraktion = "Fraktion",
  sp_gold = "Gold",
  sp_gesehen = "zuletzt gesehen",
  sp_profil = "Profil",
  profil_anlegen = "Profil anlegen",
  profil_oeffnen = "Profil öffnen",
  tipp_profil = "Klick: Profil dieses Charakters im Reiter Profile.",
  jetzt = "jetzt",
  du = "(du)",
  nur_paket = "nur aus dem Paket",
  tipp_gilde = "Gilde: %s",
  tipp_erfasst = "Erfasst",
  teil_ident = "Anmeldung",
  teil_gold = "Gold",
  teil_taschen = "Taschen",
  teil_bank = "Bank",
  teil_post = "Post",
  teil_auktionen = "Auktionen",
  chars_hinweis = "Level und Gold vom letzten Einloggen des Charakters. Berufe zeigt die Seite.",
  ziel_titel = "Ziele",
  ziel_info = "%d Ziele, gerechnet wie die Seite Listen › Ziel",
  ziel_leer = "Noch kein Ziel gespeichert. Ziele wie „20 × Fläschchen herstellen“ legst du auf der Seite Listen › Ziel an.",
  ziel_hinweis = "Kosten = Zukauf plus Wert eigener Zutaten. Einkaufen: der Wagen des Ziels unter Übersicht. Klick wählt ein Ziel, Rechtsklick öffnet seinen Wagen.",
  sp_ziel_art = "Ziel",
  sp_kosten = "Kosten",
  sp_fertig = "Fertig kaufen",
  sp_gewinn = "Potenzial",
  ziel_h = "Herstellen",
  ziel_v = "Verkaufen",
  kz_zutaten = "Zutaten kaufen",
  kz_eigene = "Eigene Zutaten",
  kz_erloes = "Erlös erwartet",
  kz_herstellungen = "für %d Stück",
  zutaten_titel = "Zutaten",
  zutaten_leer = "Der Wagen dieses Ziels hat keine Zeilen.",
  zutaten_hinweis = "Die Zeilen des Wagens dieses Ziels. Bedarf, frei und Weg je Zutat zeigt die Seite Listen › Ziel.",
  sp_zutat = "Zutat",
  sp_limit = "Limit",
  tipp_liste = "Wagen: %s",
  tipp_herstellungen = "%d Herstellungen",
  tipp_zukauf = "Zukauf %s",
  tipp_zutaten = "%d Zutaten fehlen",
  tipp_ohne_angebot = "%d Zutaten ohne genug Angebot: Kosten unvollständig",
  tipp_kein_rezept = "Kein Rezept bekannt: nur kaufen.",
  tipp_kann_nicht = "Kein eigener Charakter kann das Rezept.",
  tipp_fertig_billiger = "Fertig kaufen ist billiger.",
  tipp_schwelle = "Nicht unter %s je Stück verkaufen",
  tipp_tage = "Verkauf etwa %d Tage (geschätzt)",
  suche_titel = "Treffer",
  suche_info = "%d Items bekannt",
  suche_treffer = "%d Treffer",
  suche_kurz = "Mindestens zwei Buchstaben eingeben.",
  suche_nichts = "Kein bekanntes Item passt.",
  suche_hinweis = "Gesucht wird in Items aus Listen und Paket, nicht im ganzen Spiel. „+ Liste“: das Item steht im Itemfeld der Übersicht.",
  suche_keine_liste = "in keiner Liste",
  sp_listen = "in Listen",
  sp_bestand = "Bestand",
  sp_eintragen = "eintragen",
  eintragen = "+ Liste",
  tipp_eintragen = "Klick: ins Itemfeld der Übersicht (gewählte Liste). Rechtsklick: im AH suchen oder Marktprofil.",
  tipp_bestand_alle = "Bestand: alle Charaktere laut Stand, dieser live",
  tipp_nur_ich = "Bestand: nur dieser Charakter, live gezählt",
  -- Runde 2 der Exportfelder (listenBudget, listenZiele[].t, charaktere[].b)
  budget = "Budget",
  budget_tipp = "Offene Kaufempfehlungen der Engine je Topf. Versorgung ohne Grenze ist eine bewusste Einstellung. Die Reserve wird nie verplant.",
  sp_topf = "Topf",
  sp_grenze = "Grenze",
  sp_verplant = "verplant",
  sp_frei = "frei",
  sp_frei_tipp = "Grenze minus verplant; rot: über der Grenze.",
  topf_versorgung = "Versorgung",
  topf_handel = "Handel",
  topf_berufe = "Berufe",
  topf_reserve = "Reserve",
  tipp_topf_ohne = "verplant %s, ohne Grenze (Einstellung [budget])",
  tipp_topf = "verplant %s von %s",
  tipp_ueber = "über der Grenze um %s",
  tipp_reserve = "Freie Reserve %s: wird nie verplant.",
  budget_fuss = "Gold %s · verplant %s",
  budget_fehlt = "fehlt %s",
  budget_gold_unbekannt = "Gold unbekannt",
  tipp_bezahlbar = "%d Käufe bezahlbar mit deinem Gold jetzt (nach der eisernen Reserve; Versorgung vor Berufen vor Handel)",
  tipp_zurueck = "%d Käufe zurückgestellt: sie rücken nach, sobald Gold da ist",
  sp_bedarf = "Bedarf",
  sp_bedarf_tipp = "So viel braucht das Ziel insgesamt.",
  sp_frei_lager = "frei",
  sp_frei_lager_tipp = "Davon liegt frei im Lager, ohne was andere Listen zurücklegen.",
  sp_weg = "Weg",
  weg_kaufen = "Kaufen",
  weg_herstellen = "Herstellen",
  weg_farmen = "Farmen",
  weg_beobachten = "Beobachten",
  tipp_bedarf = "Bedarf %d, frei %d: es fehlen %d",
  tipp_nicht_ganz = "Nicht ganz zu haben (Markt über dem Limit oder zu wenig Angebot).",
  zutaten_hinweis_t = "Gerechnet vom Programm wie die Seite Listen › Ziel: Bedarf minus frei ist fehlt; nur das kommt in den Wagen.",
  sp_berufe = "Berufe",
  von_hand = "von Hand",
  tipp_berufe = "Berufe:",
  beruf_stufe = "%s %d/%d",
  beruf_stufe_offen = "%s %d",
  beruf_alchemy = "Alchemie",
  beruf_blacksmithing = "Schmiedekunst",
  beruf_cooking = "Kochkunst",
  beruf_enchanting = "Verzauberkunst",
  beruf_engineering = "Ingenieurskunst",
  beruf_first_aid = "Erste Hilfe",
  beruf_fishing = "Angeln",
  beruf_herbalism = "Kräuterkunde",
  beruf_leatherworking = "Lederverarbeitung",
  beruf_mining = "Bergbau",
  beruf_poisons = "Gifte",
  beruf_skinning = "Kürschnerei",
  beruf_tailoring = "Schneiderei",
  -- S4: Für Beruf leveln einkaufen (Paket berufVorlage, Auftrag an das Programm über RH.Liste.BerufsAuftrag)
  bv_knopf = "Für Beruf leveln einkaufen",
  bv_knopf_tipp = "Vorlage wählen (bis 300, +100, nächster Lehrer-Rang oder ein Gold-Budget), Vorschau ansehen, dann legt das Programm die Liste an.",
  bv_titel = "Für Beruf leveln einkaufen",
  bv_tipp = "Charakter und Beruf wählen, dann die Vorlage: ein Ziel-Skill (das Programm rechnet, was es kostet) oder ein Gold-Budget (wie weit es reicht). „Liste anlegen“ schickt den Auftrag an das Programm; es legt die Liste an, die du am AH abkaufen kannst.",
  bv_wahl = "%s · %s %d",
  bv_wahl_tipp = "Klick: diesen Charakter und Beruf wählen (nur gelernte Berufe unter 300).",
  bv_mehr_paare = "%d weitere zeigt die Seite.",
  bv_z_300 = "bis 300",
  bv_z_plus100 = "+100",
  bv_z_rang = "nächster Rang",
  bv_z_gold = "Gold-Budget",
  bv_z_rang_tipp = "Bis zum nächsten Lehrer-Rang (75, 150, 225, 300).",
  bv_kosten = "Skill %d–%d: Kosten etwa %s (%s … %s)",
  bv_rueck = "Rückverkauf der Produkte (vorsichtig) %s, nicht abgezogen",
  bv_weg = "%d Schritte, etwa %d Herstellungen",
  bv_rezepte = "%d Rezepte lernen/kaufen (%s, in den Kosten)",
  bv_luecken = "%d Skillpunkte ohne Rezept mit Preisen",
  bv_ohne_angebot = "%d Zutaten ohne genug Angebot: Kosten unvollständig",
  bv_lehrer = "Rangkosten beim Lehrer nicht eingerechnet",
  bv_unsicher = "davon %d mit dünnem oder altem Preis",
  bv_raenge = "Ränge (vermutet): %s",
  bv_rang = "%s ab %d (Level %d)",
  bv_rang_0 = "Lehrling",
  bv_rang_75 = "Geselle",
  bv_rang_150 = "Experte",
  bv_rang_225 = "Fachmann",
  bv_stufe = "Achtung: Level %d reicht nicht. Rang %s ab Skill %d braucht vermutlich Level %d.",
  bv_lehrer_k = "ohne Rangkosten",
  bv_rang_k = "%s %d (Lv %d)",
  bv_stufe_k = "Achtung: Level %d reicht nicht (%s ab %d braucht vermutlich Level %d)",
  bv_gold_reicht = "%s reichen etwa bis Skill %d (Schätzung; genau rechnet das Programm beim Anlegen).",
  bv_gold_ganz = "%s reichen bis 300 (erwartet %s).",
  bv_gold_nichts = "%s reichen nicht für einen Skillpunkt.",
  bv_gold_ohne_kurve = "Wie weit das Gold reicht, rechnet das Programm beim Anlegen.",
  bv_gold_mehr = "Mehr als dein verfügbares Gold (%s, Gold minus eiserne Reserve): das Programm rechnet mit %s.",
  bv_gold_fehlt = "Dein verfügbares Gold (%s) reicht dafür nicht.",
  bv_budget_leer = "Gold-Budget eintragen (g s c), z. B. 100g.",
  bv_sp_skill = "Skill",
  bv_sp_rezept = "Rezept",
  bv_sp_anzahl = "Anzahl",
  bv_sp_anzahl_tipp = "Herstellungen erwartet; die Skillfarbe ist nur eine Wahrscheinlichkeit.",
  bv_sp_lernen = "Lernen",
  bv_lernen_1 = "Lehrer/Händler",
  bv_lernen_2 = "Rezept im AH",
  bv_rest = "%d weitere Schritte",
  bv_rest_tipp = "Die Seite Listen › Für Beruf leveln einkaufen zeigt alle Schritte.",
  bv_zauber = "Rezept %d",
  bv_schritt = "Skill %d–%d: %d × %s",
  bv_anlegen = "Liste anlegen",
  bv_zurueck = "Zurück",
  bv_wartet = "Wird vom Programm angelegt. Nach zweimal /reload steht die Liste hier.",
  bv_gelesen = "Das Programm hat den Auftrag gelesen, aber nicht beantwortet.",
  bv_angelegt = "Liste angelegt: %s.",
  bv_angelegt_kommt = "Liste angelegt (bis Skill %d); sie steht nach /reload hier.",
  bv_f_unbekannt = "Nicht angelegt: Charakter oder Beruf kennt das Programm nicht.",
  bv_f_fertig = "Nicht angelegt: der Beruf steht schon bei 300.",
  bv_f_kein_weg = "Nicht angelegt: das Programm findet keinen Weg mit Preisen.",
  bv_f_nichts = "Nicht angelegt: es fehlt nichts, alles liegt frei im Lager.",
  bv_f_budget = "Nicht angelegt: kein verfügbares Gold für das Budget.",
  bv_f_unterbrochen = "Nicht angelegt: das Programm wurde unterbrochen. Bitte noch einmal anlegen.",
  bv_f_fehler = "Nicht angelegt: Fehler im Programm (siehe Protokoll).",
  bv_f_alt = "Ältere Antwort nicht mehr im Export: sieh in „Alle Listen“ nach.",
  bv_leer = "Keine Vorlage vom Programm: kein Beruf unter 300 gelernt, oder das Programm läuft nicht.",
  bv_unterwegs = "%d Auftrag wartet auf das Programm",
  bv_geld_bestaetigen = "Jetzt mit Einheit im Feld: prüfen, dann noch einmal „Liste anlegen“.",
  det_weg = "Weg: %d Schritte",
  det_weg_fertig = "Ziel erreicht",
  det_weg_titel = "Weg ab Skill %d bis %d",
  det_weg_tipp = "Gerechnet vom Programm ab dem heutigen Skill; Gekauftes und Lager zählen als Bestand.",
}

local EN = {
  art_wagen = "Cart",
  art_vorrat = "Supply",
  art_wunsch = "Wish",
  erkl_wagen = "Cart: buy once. Need is each row's amount, once; what you buy is reserved for you; done when everything is bought.",
  erkl_vorrat = "Supply: keep permanently. Need arises when stock falls below minimum; what you buy stays reserved as supply; a supply refills again and again.",
  erkl_wunsch = "Wish: watch. Need arises only while the market is below your target price; what you buy is not reserved; done when the amount is there.",
  konto = "Account",
  zweck_versorgung = "Supplies",
  zweck_raid = "Raid",
  zweck_produktion = "Production",
  zweck_verkauf = "Sale",
  zweck_beruf = "Profession",
  zweck_frei = "free",
  neue_liste = "+ New list",
  neu_titel = "New list",
  neu_name = "Name",
  neu_zweck = "Purpose: %s",
  neu_fuer = "For: %s",
  neu_hinweis = "Choose the kind, check the name, then \"Create\". The list shows here at once and goes to the program on /reload. A due date is set on the page.",
  anlegen = "Create",
  abbrechen = "Cancel",
  angelegt = "List created. Waiting for sync (/reload).",
  keine_listen = "No lists yet. Create one with \"+ New list\".",
  alle_listen = "All lists",
  alle_tipp = "Click a row to edit the list below. * = change waiting for sync (/reload).",
  sp_liste = "List",
  sp_art = "Kind",
  sp_art_tipp = "Wish: watch. Supply: keep permanently. Cart: buy once.",
  sp_fuer = "For",
  sp_zweck = "Purpose",
  sp_zeilen = "Rows",
  sp_offen = "open",
  sp_offen_tipp = "Rows still missing pieces: in a cart not bought yet, in a supply below target, in a wish not there yet.",
  sp_kostet = "costs",
  sp_kostet_tipp = "Missing pieces × market, only up to the limit. \"≥\": rows without market or above the limit are not counted.",
  sp_frist = "Due",
  mindestens = "≥",
  tipp_ohne_preis = "%d rows without market or above the limit: cost at least",
  k_offen = "Open lists",
  k_offen_klein = "Wish %d · Supply %d · Cart %d",
  k_wagen = "Fill carts",
  k_vorrat = "Supply to target",
  k_stueck_offen = "%d pcs open",
  k_stueck_fehlen = "%d pcs missing",
  k_kosten_tipp = "Missing pieces × market, only where the market is not above the limit. \"≥\": rows without market or above the limit are missing from the sum.",
  k_gekauft = "Bought, open carts",
  k_belege = "per purchase receipts",
  k_gekauft_tipp = "Pieces already bought in open carts (per the program plus purchases reported here).",
  det_frist = "until %s",
  det_zweck = "Purpose: %s",
  det_budget = "Budget %s · spent %s · left %s",
  det_fuer = "refills \"%s\"",
  det_wartet = "Change waiting for sync",
  warten = "%d changes waiting for sync (/reload)",
  abschliessen = "Done",
  loeschen = "Delete list",
  sicher = "Sure?",
  frage_abschliessen = "Click again to really close \"%s\" as done.",
  frage_loeschen = "Click again to really delete \"%s\".",
  frage_entfernen = "Click again to really remove %s from the list.",
  abgeschlossen = "Cart done. Waiting for sync (/reload).",
  geloescht = "List deleted. Waiting for sync (/reload).",
  entfernt = "Row removed. Waiting for sync (/reload).",
  gespeichert = "Saved. Waiting for sync (/reload).",
  nichts_geaendert = "Nothing changed.",
  zurueck_kauf = "< Back to the buy list",
  zurueck = "< Back",
  hinzufuegen = "Add",
  einheit_stueck = "pcs",
  einheit_geld = "g s c",
  einheit_text = "text",
  add_hinweis = "New item: click the item field, then shift-click an item (or drag it here, or type its ID and Enter).",
  item_erkannt = "%s: enter the amount in pieces and the limit in g s c, then Enter or \"Add\".",
  item_fehlt = "No item recognised: shift-click the item, drag it here or type the item ID.",
  vorschau_menge = "= %d pieces",
  vorschau_geld = "= %s",
  vorschau_enter = "Enter saves, Esc cancels.",
  geld_bestaetigen = "The unit is now in the field: check it, then Enter saves.",
  ohne_edit = "Editing needs ListenEdit.lua (comes with the next addon version).",
  f_menge = "Amount %s",
  f_min = "Min %s",
  f_ziel = "Target %s",
  f_max = "Max %s",
  f_kauflimit = "Limit %s",
  f_zielpreis = "Target price %s",
  f_notiz = "Note",
  w_kauf = "being bought (below limit)",
  w_wartet = "waiting: market above limit",
  w_fertig = "done",
  w_zurueck = "deferred: not enough gold",
  w_abgleich = "changed, the program calculates on /reload",
  w_beobachtet = "watched: bought only below the target price",
  w_vorrat_voll = "no need: stock not below minimum",
  w_kein_bedarf = "not in the buy list (program calculates on /reload)",
  w_offen = "open: still to buy",
  z_unterwegs = "on the way %d",
  sp_hast = "have",
  sp_gekauft = "bought",
  sp_fehlt = "missing",
  sp_markt = "Market",
  tipp_grund = "Reason: %s",
  tipp_gerechnet = "Amount calculated from the profile",
  tipp_preis = "Market %s each",
  tipp_kosten = "Cost: %d × %s = %s",
  tipp_unterwegs = "%d on the way",
  tipp_post = "In the mail",
  tipp_unbekannt = "Arrival unknown",
  tipp_klick = "Click the name: search the AH (AH open) or market profile.",
  seite = "%d/%d",
  chars = "Characters",
  chars_info = "%d characters",
  chars_leer = "No characters recorded yet. The addon remembers each character when you log in.",
  sp_char_name = "Character",
  sp_realm = "Realm",
  sp_stufe = "Level",
  sp_klasse = "Class",
  sp_rasse = "Race",
  sp_fraktion = "Faction",
  sp_gold = "Gold",
  sp_gesehen = "last seen",
  sp_profil = "Profile",
  profil_anlegen = "Create profile",
  profil_oeffnen = "Open profile",
  tipp_profil = "Click: this character's profile in the Profiles tab.",
  jetzt = "now",
  du = "(you)",
  nur_paket = "from the package only",
  tipp_gilde = "Guild: %s",
  tipp_erfasst = "Recorded",
  teil_ident = "Login",
  teil_gold = "Gold",
  teil_taschen = "Bags",
  teil_bank = "Bank",
  teil_post = "Mail",
  teil_auktionen = "Auctions",
  chars_hinweis = "Level and gold as of the character's last login. Professions are on the page.",
  ziel_titel = "Goals",
  ziel_info = "%d goals, calculated like the page Lists › Goal",
  ziel_leer = "No goal saved yet. Create goals like \"craft 20 flasks\" on the page Lists › Goal.",
  ziel_hinweis = "Cost = reagents to buy plus value of your own reagents. To buy: the goal's cart under Overview. Click selects a goal, right-click opens its cart.",
  sp_ziel_art = "Goal",
  sp_kosten = "Cost",
  sp_fertig = "Buy finished",
  sp_gewinn = "Potential",
  ziel_h = "Craft",
  ziel_v = "Sell",
  kz_zutaten = "Buy reagents",
  kz_eigene = "Own reagents",
  kz_erloes = "Expected revenue",
  kz_herstellungen = "for %d pieces",
  zutaten_titel = "Reagents",
  zutaten_leer = "This goal's cart has no rows.",
  zutaten_hinweis = "The rows of this goal's cart. Need, free and route per reagent are on the page Lists › Goal.",
  sp_zutat = "Reagent",
  sp_limit = "Limit",
  tipp_liste = "Cart: %s",
  tipp_herstellungen = "%d crafts",
  tipp_zukauf = "Buying %s",
  tipp_zutaten = "%d reagents missing",
  tipp_ohne_angebot = "%d reagents without enough offers: cost incomplete",
  tipp_kein_rezept = "No recipe known: buy only.",
  tipp_kann_nicht = "None of your characters knows the recipe.",
  tipp_fertig_billiger = "Buying it finished is cheaper.",
  tipp_schwelle = "Do not sell below %s each",
  tipp_tage = "Selling takes about %d days (estimated)",
  suche_titel = "Matches",
  suche_info = "%d items known",
  suche_treffer = "%d matches",
  suche_kurz = "Type at least two letters.",
  suche_nichts = "No known item matches.",
  suche_hinweis = "Searches items from lists and the package, not the whole game. \"+ List\": the item goes into the Overview's item field.",
  suche_keine_liste = "in no list",
  sp_listen = "in lists",
  sp_bestand = "Stock",
  sp_eintragen = "add",
  eintragen = "+ List",
  tipp_eintragen = "Click: into the Overview's item field (selected list). Right-click: search the AH or market profile.",
  tipp_bestand_alle = "Stock: all characters as of the data, this one live",
  tipp_nur_ich = "Stock: this character only, counted live",
  budget = "Budget",
  budget_tipp = "Open buy recommendations of the engine per pot. Supply without a limit is a deliberate setting. The reserve is never planned.",
  sp_topf = "Pot",
  sp_grenze = "Limit",
  sp_verplant = "planned",
  sp_frei = "free",
  sp_frei_tipp = "Limit minus planned; red: over the limit.",
  topf_versorgung = "Supply",
  topf_handel = "Trading",
  topf_berufe = "Professions",
  topf_reserve = "Reserve",
  tipp_topf_ohne = "planned %s, no limit (setting [budget])",
  tipp_topf = "planned %s of %s",
  tipp_ueber = "over the limit by %s",
  tipp_reserve = "Free reserve %s: never planned.",
  budget_fuss = "Gold %s · planned %s",
  budget_fehlt = "short %s",
  budget_gold_unbekannt = "gold unknown",
  tipp_bezahlbar = "%d purchases affordable with your gold now (after the iron reserve; supply before professions before trading)",
  tipp_zurueck = "%d purchases deferred: they move up once gold is there",
  sp_bedarf = "Need",
  sp_bedarf_tipp = "How much the goal needs in total.",
  sp_frei_lager = "free",
  sp_frei_lager_tipp = "Of that, lying free in storage, without what other lists set aside.",
  sp_weg = "Route",
  weg_kaufen = "Buy",
  weg_herstellen = "Craft",
  weg_farmen = "Farm",
  weg_beobachten = "Watch",
  tipp_bedarf = "Need %d, free %d: %d missing",
  tipp_nicht_ganz = "Not fully available (market above the limit or too few offers).",
  zutaten_hinweis_t = "Computed by the program like the page Lists › Goal: need minus free is missing; only that goes into the cart.",
  sp_berufe = "Professions",
  von_hand = "by hand",
  tipp_berufe = "Professions:",
  beruf_stufe = "%s %d/%d",
  beruf_stufe_offen = "%s %d",
  beruf_alchemy = "Alchemy",
  beruf_blacksmithing = "Blacksmithing",
  beruf_cooking = "Cooking",
  beruf_enchanting = "Enchanting",
  beruf_engineering = "Engineering",
  beruf_first_aid = "First Aid",
  beruf_fishing = "Fishing",
  beruf_herbalism = "Herbalism",
  beruf_leatherworking = "Leatherworking",
  beruf_mining = "Mining",
  beruf_poisons = "Poisons",
  beruf_skinning = "Skinning",
  beruf_tailoring = "Tailoring",
  bv_knopf = "Buy to level a profession",
  bv_knopf_tipp = "Choose a template (to 300, +100, next trainer rank or a gold budget), check the preview, then the program creates the list.",
  bv_titel = "Buy to level a profession",
  bv_tipp = "Choose character and profession, then the template: a target skill (the program calculates the cost) or a gold budget (how far it goes). \"Create list\" sends the request to the program; it creates the list you can buy off at the AH.",
  bv_wahl = "%s · %s %d",
  bv_wahl_tipp = "Click: choose this character and profession (only learned professions below 300).",
  bv_mehr_paare = "%d more on the page.",
  bv_z_300 = "to 300",
  bv_z_plus100 = "+100",
  bv_z_rang = "next rank",
  bv_z_gold = "gold budget",
  bv_z_rang_tipp = "Up to the next trainer rank (75, 150, 225, 300).",
  bv_kosten = "Skill %d–%d: cost about %s (%s … %s)",
  bv_rueck = "Resale of the products (careful) %s, not deducted",
  bv_weg = "%d steps, about %d crafts",
  bv_rezepte = "%d recipes to learn/buy (%s, included)",
  bv_luecken = "%d skill points without a recipe with prices",
  bv_ohne_angebot = "%d reagents without enough offers: cost incomplete",
  bv_lehrer = "Trainer rank costs not included",
  bv_unsicher = "%d of them with a thin or old price",
  bv_raenge = "Ranks (assumed): %s",
  bv_rang = "%s at %d (level %d)",
  bv_rang_0 = "Apprentice",
  bv_rang_75 = "Journeyman",
  bv_rang_150 = "Expert",
  bv_rang_225 = "Artisan",
  bv_stufe = "Warning: level %d is not enough. Rank %s at skill %d probably needs level %d.",
  bv_lehrer_k = "excl. rank costs",
  bv_rang_k = "%s %d (lv %d)",
  bv_stufe_k = "Warning: level %d is too low (%s at %d probably needs level %d)",
  bv_gold_reicht = "%s reach about skill %d (estimate; the program calculates exactly when creating).",
  bv_gold_ganz = "%s reach 300 (expected %s).",
  bv_gold_nichts = "%s are not enough for one skill point.",
  bv_gold_ohne_kurve = "How far the gold goes is calculated by the program when creating.",
  bv_gold_mehr = "More than your available gold (%s, gold minus iron reserve): the program uses %s.",
  bv_gold_fehlt = "Your available gold (%s) is not enough for this.",
  bv_budget_leer = "Enter a gold budget (g s c), e.g. 100g.",
  bv_sp_skill = "Skill",
  bv_sp_rezept = "Recipe",
  bv_sp_anzahl = "Crafts",
  bv_sp_anzahl_tipp = "Expected crafts; the skill colour is only a probability.",
  bv_sp_lernen = "Learn",
  bv_lernen_1 = "trainer/vendor",
  bv_lernen_2 = "recipe at AH",
  bv_rest = "%d more steps",
  bv_rest_tipp = "The page Lists › Buy to level a profession shows all steps.",
  bv_zauber = "Recipe %d",
  bv_schritt = "Skill %d–%d: %d × %s",
  bv_anlegen = "Create list",
  bv_zurueck = "Back",
  bv_wartet = "Being created by the program. After two /reloads the list shows here.",
  bv_gelesen = "The program read the request but did not answer.",
  bv_angelegt = "List created: %s.",
  bv_angelegt_kommt = "List created (to skill %d); it shows here after /reload.",
  bv_f_unbekannt = "Not created: the program does not know the character or profession.",
  bv_f_fertig = "Not created: the profession is already at 300.",
  bv_f_kein_weg = "Not created: the program finds no route with prices.",
  bv_f_nichts = "Not created: nothing is missing, everything lies free in storage.",
  bv_f_budget = "Not created: no available gold for the budget.",
  bv_f_unterbrochen = "Not created: the program was interrupted. Please create it again.",
  bv_f_fehler = "Not created: error in the program (see log).",
  bv_f_alt = "Older answer no longer in the export: check \"All lists\".",
  bv_leer = "No template from the program: no profession below 300, or the program is not running.",
  bv_unterwegs = "%d request waiting for the program",
  bv_geld_bestaetigen = "The unit is now in the field: check it, then \"Create list\" again.",
  det_weg = "Route: %d steps",
  det_weg_fertig = "Target reached",
  det_weg_titel = "Route from skill %d to %d",
  det_weg_tipp = "Calculated by the program from today's skill; what you bought and storage count as stock.",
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
-- Zustand der Ansicht (nur fuer diese Sitzung)
-- ---------------------------------------------------------------------------

local rahmen = nil                 -- der gebaute Rahmen des Bereichs
local gewaehlt = nil               -- Id der Liste rechts (nil: die erste)
local neuModus = false             -- rechts "Neue Liste anlegen" statt einer Liste
local neuArt = "wagen"
local neuNameAuto = nil            -- vorgeschlagener Name, solange nichts Eigenes eingetragen ist
local auswahlItem = nil            -- markierte Zeile (Item-ID, nicht Index: bleibt bei Preisupdates dieselbe)
local springen = false             -- beim naechsten Zeichnen zur Seite der markierten Zeile blaettern
local herkunft = nil               -- Zustand eines Sprungs (RH.Grob.Springe): dann gibt es "Zurueck"
local letzterSprung = nil          -- schon uebernommener Zustand (gleiche Tabelle nicht zweimal)
local meldung = nil                -- { text, farbe } unter dem Kopf der Liste
local scharf = nil                 -- { was, id, um }: erster Klick einer Rueckfrage
local bearbeiten = nil             -- { item, feld, alt }: offene Eingabe in einer Zeile
local neuItem = nil                -- Item im Feld fuer neue Zeilen
local neuZweck = nil               -- Zweck der neuen Liste (ZWECKE; nil: keiner)
local neuFuer = "account"          -- Besitzer der neuen Liste: "account" oder "Name-Realm"
local eintragen = false            -- aus der Itemsuche: neuItem beim naechsten Zeichnen ins Itemfeld schreiben
local zeigeWahl = true             -- Tabelle "Alle Listen" beim naechsten Zeichnen auf die Seite der gewaehlten Liste
local zielWahl = nil               -- gewaehltes Ziel (Liste x.l des Pakets listenZiele)
local blatt = { zeilen = 1 }
local suchtext = ""                -- Text im Suchfeld der Itemsuche
local kandidaten = nil             -- die bekannten Items fuer die Itemsuche, je Paket und Listenstand gemerkt
local gezeichnetNr = nil           -- RobsHandelDB.nr beim letzten Zeichnen
local nachhakenGeplant = false
local berufModus = false           -- rechts "Fuer Beruf leveln einkaufen" (S4) statt einer Liste
local berufWahl = nil              -- gewaehltes Paar "Charakter|Beruf" aus berufVorlage.p (nil: das erste, eigener Charakter zuerst)
local berufZiel = "300"            -- Vorlage: "300", "plus100", "rang" oder "gold"

local function Zeichnen()
  if RH.GrobZeichne then
    RH.GrobZeichne()
  end
end

local function Blaettern(was, schritt)
  blatt[was] = (blatt[was] or 1) + schritt
  Zeichnen()
end

local function Jetzt()
  if GetTime then
    return GetTime()
  end
  return time()
end

local function Melde(text, farbe)
  if text then
    meldung = { text = text, farbe = farbe or GB.WEISS }
  else
    meldung = nil
  end
end

local function Wort(art)
  if ARTEN[art] then
    return T("art_" .. art)
  end
  return tostring(art or "")
end

local function ListenName(l)
  if type(l.name) == "string" and l.name ~= "" then
    return l.name
  end
  return Wort(l.art)
end

local function MeinSchluessel()
  local realm = RH.Realm and RH.Realm() or ""
  return tostring(RH.Name()) .. "-" .. tostring(realm)
end

-- "Name-Realm" als "Name"; "account" als "Konto"; der eigene Charakter golden.
local function BesitzerText(b)
  if b == nil or b == "" or b == "account" then
    return T("konto")
  end
  b = tostring(b)
  local name = string.match(b, "^([^%-]+)%-") or b
  if b == MeinSchluessel() then
    return GB.Farbig(GB.GOLD, name)
  end
  return name
end

-- Kann diese Sitzung schreiben? (ListenEdit.lua geladen)
local function KannSchreiben()
  return type(RH.Liste) == "table" and type(RH.Liste.Setze) == "function"
end

-- Zweck wie die Seite (ZWECK_WORT): bekannte Zwecke uebersetzt, sonst der Text selbst.
local function ZweckText(z)
  if type(z) ~= "string" or z == "" then
    return nil
  end
  for i = 1, #ZWECKE do
    if ZWECKE[i] == z then
      return T("zweck_" .. z)
    end
  end
  return z
end

-- Name einer neuen Liste mit den Woertern der Seite: "Wagen 03.12.", sonst die Art.
local function NeuerName(art)
  if art == "wagen" and date then
    return Wort(art) .. " " .. date("%d.%m.")
  end
  return Wort(art)
end

-- Flaeche des Bereichs (Grob.lua: 760 x 500); ohne Grob.lua (Rauchtests) dieselben Masse.
local function Flaeche()
  if type(RH.Grob) == "table" and type(RH.Grob.Flaeche) == "function" then
    local ok, w, h = pcall(RH.Grob.Flaeche)
    if ok and tonumber(w) and tonumber(h) then
      return tonumber(w), tonumber(h)
    end
  end
  return 760, 500
end

local function Springe(reiter, zustand)
  if type(RH.Grob) == "table" and type(RH.Grob.Springe) == "function" then
    RH.Grob.Springe("listen", reiter, zustand)
    return true
  end
  return false
end

-- ---------------------------------------------------------------------------
-- Zaehlen (was das Addon selbst weiss; Preise nur aus dem Paket)
-- ---------------------------------------------------------------------------

-- Was der eingeloggte Charakter jetzt selbst hat (Taschen und Bank, live), wie Fenster.lua; ohne Zaehlfunktion nil.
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
  taschen = ok and tonumber(GB.Klar(taschen)) or 0
  mitBank = okBank and tonumber(GB.Klar(mitBank)) or 0
  return math.max(mitBank, taschen + (bankAlt or 0))
end

-- Bestand fuer Vorrat und Preisbeobachtung: andere Charaktere und Orte laut Paket, dieser Charakter live, dazu Gekauftes unterwegs.
local function Bestand(item, unterwegs, lb, ich)
  local e = lb[item] or lb[tostring(item)]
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
  return fremd + selbst + (tonumber(unterwegs) or 0)
end

-- Verteilt die hier gemeldeten Kaeufe (noch nicht quittiert) der Reihe nach auf die offenen Wagenzeilen, wie Fenster.lua.
local function Verteiler(gekauft)
  local rest = {}
  for item, n in pairs(gekauft or {}) do
    rest[item] = n
  end
  return function(item, offen)
    local n = math.min(rest[item] or 0, math.max(0, offen or 0))
    rest[item] = (rest[item] or 0) - n
    return n
  end
end

local function Umgebung(sicht)
  local erzeugt = tonumber(GB.Daten("erzeugt")) or 0
  local u = { ich = RH.Name(), verteile = Verteiler(sicht.gekauft), alt = erzeugt <= 0 or time() - erzeugt > GB.ALT_AB, gold = nil }
  local tt = GB.Daten("tooltip")
  u.tt = type(tt) == "table" and tt or {}
  local lb = GB.Daten("listenBestand")
  u.lb = type(lb) == "table" and lb or {}
  if GetMoney then
    local ok, g = pcall(GetMoney)
    if ok then
      u.gold = tonumber(GB.Klar(g))
    end
  end
  return u
end

local function Normalpreis(u, item)
  local e = u.tt[item] or u.tt[tostring(item)]
  if type(e) == "table" and tonumber(e.n) and tonumber(e.n) > 0 then
    return tonumber(e.n)
  end
  return nil
end

-- Eine Zeile einer Liste als Posten: item, da, min, soll, fehlt, grenze, offen, bereit, unter, preis.
local function Posten(z, l, u)
  local item = tonumber(z.item)
  local p = { item = item, zeile = z, art = l.art, preis = Normalpreis(u, item) }
  if l.art == "wagen" then
    p.soll = tonumber(z.menge) or 0
    local gekauft = tonumber(z.gekauft) or 0           -- laut Programm
    p.da = gekauft + u.verteile(item, p.soll - gekauft)
    p.grenze = tonumber(z.kauflimit) or 0
    p.offen = not (p.soll > 0 and p.da >= p.soll)
  elseif l.art == "vorrat" then
    p.min = tonumber(z.min)
    p.soll = tonumber(z.ziel) or p.min or tonumber(z.max) or 0
    p.da = Bestand(item, z.unterwegs, u.lb, u.ich)
    p.grenze = tonumber(z.kauflimit) or 0
    p.offen = not (p.soll > 0 and p.da >= p.soll)
    if p.min then
      p.unter = p.da < p.min
    else
      p.unter = p.offen and p.soll > 0
    end
  else
    p.soll = tonumber(z.menge) or 0
    p.da = Bestand(item, z.unterwegs, u.lb, u.ich)
    p.grenze = tonumber(z.zielpreis) or 0
    p.offen = not (p.soll > 0 and p.da >= p.soll)
  end
  p.fehlt = math.max(0, p.soll - p.da)
  if p.offen and p.preis and not u.alt then
    if l.art == "wunsch" then
      p.bereit = p.grenze > 0 and p.preis <= p.grenze
    else
      local kosten = p.preis * math.max(1, p.fehlt)
      p.bereit = (p.grenze <= 0 or p.preis <= p.grenze) and (u.gold == nil or kosten <= u.gold)
    end
    p.teuer = p.grenze > 0 and p.preis > p.grenze
  end
  -- Kosten wie die Seite: fehlende Stueck x Markt, nur bis zum Limit (ueber dem Limit wird nicht gekauft, ohne Markt unbekannt)
  if p.fehlt > 0 then
    local unterLimit = p.grenze <= 0 or (p.preis ~= nil and p.preis <= p.grenze)
    if l.art == "wunsch" then
      unterLimit = p.grenze > 0 and p.preis ~= nil and p.preis <= p.grenze
    end
    if p.preis and unterLimit then
      p.kosten = p.preis * p.fehlt
    else
      p.ohnePreis = true
    end
  end
  return p
end

-- Alle Listen der Sicht in ihrer Reihenfolge, je mit ihren Posten und Zahlen.
local function Sammle()
  local aus = {}
  if type(RH.ListenSicht) ~= "function" then
    return aus, nil
  end
  local ok, sicht = pcall(RH.ListenSicht)
  if not ok or type(sicht) ~= "table" or type(sicht.folge) ~= "table" then
    return aus, nil
  end
  local u = Umgebung(sicht)
  local nach = {}
  for i = 1, #sicht.folge do
    local l = sicht.listen[sicht.folge[i]]
    if type(l) == "table" then
      local x = { l = l, posten = {}, offen = 0, bereit = 0, unter = 0, kosten = 0, ohne = 0, fehlt = 0, gekauft = 0 }
      table.insert(aus, x)
      nach[l.id] = x
    end
  end
  for i = 1, #(sicht.zeilen or {}) do
    local z = sicht.zeilen[i]
    local x = type(z) == "table" and nach[z.liste]
    if x and tonumber(z.item) then
      local p = Posten(z, x.l, u)
      table.insert(x.posten, p)
      if p.offen then
        x.offen = x.offen + 1
      end
      if p.bereit then
        x.bereit = x.bereit + 1
      end
      if p.unter then
        x.unter = x.unter + 1
      end
      x.kosten = x.kosten + (p.kosten or 0)
      x.fehlt = x.fehlt + p.fehlt
      if p.ohnePreis then
        x.ohne = x.ohne + 1
      end
      if x.l.art == "wagen" then
        x.gekauft = x.gekauft + math.min(p.da, math.max(0, p.soll))
      end
    end
  end
  return aus, sicht
end

-- ---------------------------------------------------------------------------
-- Bauen (einmal, beim ersten Anklicken des Bereichs)
-- ---------------------------------------------------------------------------

local function Ausblenden()
  if GameTooltip then
    GameTooltip:Hide()
  end
end

-- Blaettern unten rechts in der Karte der Liste: < 1/3 >
local function BaueBlaettern(eltern, was)
  local b = {}
  b.vor = GB.BaueKnopf(eltern, 24, 20, function()
    Blaettern(was, 1)
  end)
  b.vor:SetPoint("TOPRIGHT", eltern, "TOPRIGHT", 0, 0)
  b.vor.text:SetText(">")
  b.text = GB.BaueText(eltern, "GameFontHighlightSmall")
  b.text:SetWidth(48)
  b.text:SetJustifyH("CENTER")
  b.text:SetPoint("RIGHT", b.vor, "LEFT", -2, 0)
  b.zurueck = GB.BaueKnopf(eltern, 24, 20, function()
    Blaettern(was, -1)
  end)
  b.zurueck:SetPoint("RIGHT", b.text, "LEFT", -2, 0)
  b.zurueck.text:SetText("<")
  return b
end

-- Seite einstellen und Knoepfe zeigen; gibt den ersten Index minus eins zurueck.
local function Seite(b, was, anzahl, jeSeite)
  local blaetter = math.max(1, math.ceil(anzahl / jeSeite))
  if blatt[was] > blaetter then
    blatt[was] = blaetter
  end
  if blatt[was] < 1 then
    blatt[was] = 1
  end
  if blaetter > 1 then
    b.text:SetText(TF("seite", blatt[was], blaetter))
    b.text:Show()
    b.vor:Show()
    b.zurueck:Show()
    b.vor:SetEnabled(blatt[was] < blaetter)
    b.zurueck:SetEnabled(blatt[was] > 1)
  else
    b.text:Hide()
    b.vor:Hide()
    b.zurueck:Hide()
  end
  return (blatt[was] - 1) * jeSeite
end

-- Eine Karte ueber die ganze Breite mit einer Tabelle darin; gibt Karte und Tabelle zurueck.
local function BaueKartenTabelle(eltern, titel, y, spalten, o)
  local w = eltern.breite
  local zeilenHoch = o.hoehe or 18
  local hoch = GB.KartenHoehe(14 + o.zeilen * zeilenHoch + 18)
  local k = GB.BaueKarte(eltern, titel, "", { breite = w, hoehe = hoch })
  k:SetPoint("TOPLEFT", eltern, "TOPLEFT", 0, y)
  local x, ky, innen = GB.KartenInnen(k)
  o.breite = innen
  o.fussUnten = true
  local t = GB.BaueTabelle(k, spalten, o)
  t:SetPoint("TOPLEFT", k, "TOPLEFT", x, ky)
  return k, t
end

-- Klick in der Tabelle Charaktere: der Profilassistent fuer diesen Charakter (Reiter Profile).
local function ProfilFuer(zeile)
  if type(zeile) ~= "table" or not zeile.schluessel then
    return
  end
  if type(RH.GrobProfile) == "table" and type(RH.GrobProfile.Neu) == "function" then
    RH.GrobProfile.Neu(zeile.schluessel)
  end
  if not Springe("profile", { von = "charaktere" }) then
    Zeichnen()
  end
end

local function BaueCharaktere(p)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.breite, r.hoehe = p.breite, p.hoehe
  r.karte, r.tabelle = BaueKartenTabelle(r, T("chars"), 0, {
    { titel = T("sp_char_name"), art = "text" },
    { titel = T("sp_realm"), art = "text", breite = 72, weg = 1 },
    { titel = T("sp_klasse"), art = "text", breite = 80 },
    { titel = T("sp_rasse"), art = "text", breite = 64, weg = 2 },
    { titel = T("sp_fraktion"), art = "text", breite = 60, weg = 2 },
    { titel = T("sp_stufe"), art = "zahl", breite = 40 },
    { titel = T("sp_gold"), art = "geld", breite = 76 },
    { titel = T("sp_gesehen"), art = "text", breite = 100 },
    { titel = T("sp_berufe"), art = "text", breite = 120 },
    { titel = T("sp_profil"), art = "aktion", breite = 92 },
  }, { zeilen = CHAR_ZEILEN, itemMin = 96, klick = function(zeile)        -- Name mit "du": Rasse und Fraktion gehen dafuer in den Tooltip
    ProfilFuer(zeile)
  end })
  r.zeilen = r.tabelle.zeilen
  return r
end

-- Klick auf ein Ziel: waehlen (Kacheln und Zutaten darunter); Rechtsklick: sein Wagen in der Uebersicht.
local function ZielKlick(zeile, taste)
  if type(zeile) ~= "table" then
    return
  end
  if taste == "RightButton" and zeile.liste then
    Springe("listen_uebersicht", { liste = zeile.liste, von = "ziel" })
    return
  end
  zielWahl = zeile.liste or zeile.item
  Zeichnen()
end

local function BaueZiel(p)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.breite, r.hoehe = p.breite, p.hoehe
  r.karte, r.tabelle = BaueKartenTabelle(r, T("ziel_titel"), 0, {
    { titel = L["sp_item"], art = "item" },
    { titel = T("sp_ziel_art"), art = "text", breite = 80 },
    { titel = T("sp_kosten"), art = "geld", breite = 92 },
    { titel = T("sp_fertig"), art = "geld", breite = 92 },
    { titel = T("sp_gewinn"), art = "geld", breite = 92 },
  }, { zeilen = ZIEL_ZEILEN, hoehe = 24, klick = ZielKlick })
  r.zeilen = r.tabelle.zeilen
  local y = -(r.karte.hoehe + ABSTAND)
  r.reihe1 = GB.BaueKachelReihe(r, 5, r.breite, { bezug = r, punkt = "TOPLEFT", x = 0, y = y })
  r.zutaten, r.zutatTabelle = BaueKartenTabelle(r, T("zutaten_titel"), y - KACHEL_HOCH - ABSTAND, {
    { titel = T("sp_zutat"), art = "item" },
    { titel = T("sp_fehlt"), art = "zahl", breite = 52 },
    { titel = T("sp_markt"), art = "geld", breite = 84 },
    { titel = T("sp_limit"), art = "geld", breite = 100, geldart = "genau" },
    { titel = T("sp_kosten"), art = "geld", breite = 92 },
  }, { zeilen = ZUTAT_ZEILEN, hoehe = 24 })
  -- mit listenZiele[].t (Runde 2): die Spalten der Seite Listen › Ziel; ohne das Feld bleibt die Tabelle darueber (Zeilen des Wagens)
  r.zutatTabelleOhne = r.zutatTabelle
  local x, ky, innen = GB.KartenInnen(r.zutaten)
  r.zutatTabelleT = GB.BaueTabelle(r.zutaten, {
    { titel = T("sp_zutat"), art = "item" },
    { titel = T("sp_bedarf"), art = "zahl", breite = 48, tipp = T("sp_bedarf_tipp") },
    { titel = T("sp_frei_lager"), art = "zahl", breite = 40, tipp = T("sp_frei_lager_tipp") },
    { titel = T("sp_fehlt"), art = "zahl", breite = 48 },
    { titel = T("sp_markt"), art = "geld", breite = 84 },
    { titel = T("sp_limit"), art = "geld", breite = 100, geldart = "genau" },
    { titel = T("sp_kosten"), art = "geld", breite = 92 },
    { titel = T("sp_weg"), art = "text", breite = 76 },
  }, { breite = innen, zeilen = ZUTAT_ZEILEN, hoehe = 24, fussUnten = true })
  r.zutatTabelleT:SetPoint("TOPLEFT", r.zutaten, "TOPLEFT", x, ky)
  r.zutatTabelleT:Hide()
  return r
end

-- Klick auf einen Treffer: das Item ins Feld fuer neue Items der Uebersicht (gespeichert wird erst dort); Rechtsklick: Item-Klick.
local function EintragenKlick(zeile, taste)
  local item = type(zeile) == "table" and tonumber(zeile.item)
  if not item then
    return
  end
  if taste == "RightButton" then
    GB.ItemKlick(item)
    return
  end
  Springe("listen_uebersicht", { eintragen = item, von = "itemsuche" })
end

local function BaueSuche(p)
  local r = CreateFrame("Frame", nil, p)
  r:SetAllPoints(p)
  r:Hide()
  r.breite, r.hoehe = p.breite, p.hoehe
  r.feld = CreateFrame("EditBox", nil, r, "InputBoxTemplate")
  r.feld:SetSize(220, 20)
  r.feld:SetPoint("TOPLEFT", r, "TOPLEFT", 8, 0)
  r.feld:SetAutoFocus(false)
  r.feld:SetMaxLetters(40)
  r.feld:SetScript("OnEscapePressed", function(self)
    self:ClearFocus()
  end)
  r.feld:SetScript("OnEnterPressed", function(self)
    self:ClearFocus()
  end)
  -- Versteckt (Kampf, Reiter-/Bereichswechsel): Fokus abgeben, sonst blockiert das Feld die Bewegungstasten.
  r.feld:HookScript("OnHide", function(self)
    self:ClearFocus()
  end)
  r.feld:SetScript("OnTextChanged", function(self)
    RH.Sicher("GROB Listen Suche", function()
      local t = GB.Klar(self:GetText())
      if type(t) ~= "string" then
        t = ""
      end
      if t ~= suchtext then
        suchtext = t
        if rahmen and rahmen.suche then
          rahmen.suche.tabelle.seite = 1
        end
        Zeichnen()
      end
    end)
  end)
  r.info = GB.BaueText(r, "GameFontHighlightSmall")
  r.info:SetPoint("LEFT", r.feld, "RIGHT", 12, 0)
  r.info:SetWidth(r.breite - 220 - 8 - 12)
  if r.info.SetWordWrap then
    r.info:SetWordWrap(false)
  end
  r.karte, r.tabelle = BaueKartenTabelle(r, T("suche_titel"), -SUCHE_FELD, {
    { titel = L["sp_item"], art = "item" },
    { titel = T("sp_listen"), art = "text", breite = 180, weg = 1 },
    { titel = T("sp_bestand"), art = "zahl", breite = 64 },
    { titel = T("sp_markt"), art = "geld", breite = 84 },
    { titel = T("sp_eintragen"), art = "aktion", breite = 72 },
  }, { zeilen = SUCHE_ZEILEN, hoehe = 24, klick = EintragenKlick })
  r.zeilen = r.tabelle.zeilen
  return r
end

local function BaueKommt(p)
  local k = CreateFrame("Frame", nil, p)
  k:SetAllPoints(p)
  k:Hide()
  k.text = GB.BaueText(k, "GameFontNormal")
  k.text:SetPoint("TOPLEFT", k, "TOPLEFT", 4, -40)
  k.text:SetWidth(p.breite - 8)
  k.hinweis = GB.BaueLeer(k)
  k.hinweis:SetPoint("TOPLEFT", k.text, "BOTTOMLEFT", 0, -8)
  k.hinweis:SetWidth(p.breite - 8)
  return k
end

-- ---------------------------------------------------------------------------
-- Uebersicht: Listen anlegen und bearbeiten (Handlungen; geschrieben wird nur ueber RH.Liste, ListenEdit.lua)
-- ---------------------------------------------------------------------------

local function Scharf(was, id)
  return scharf ~= nil and scharf.was == was and scharf.id == id and Jetzt() - scharf.um <= SCHARF_SEKUNDEN
end

local function Spanne(was, id)
  scharf = { was = was, id = id, um = Jetzt() }
  RH.Spaeter(SCHARF_SEKUNDEN + 0.2, Zeichnen)          -- Knopf wieder ruhig, wenn der zweite Klick ausbleibt
end

local function Ergebnis(ok, info, erfolg)
  if ok then
    if info == "nichts" then
      Melde(T("nichts_geaendert"), GB.GRAU)
    else
      Melde(erfolg or T("gespeichert"), GB.GRUEN)
    end
  else
    Melde(tostring(info or ""), GB.ROT)
  end
  return ok
end

local function WaehleListe(k)
  if k.liste then
    gewaehlt = k.liste
    neuModus = false
    berufModus = false
    blatt.zeilen = 1
    auswahlItem = nil
    bearbeiten = nil
    scharf = nil
    Melde(nil)
    Zeichnen()
  end
end

local function NeueListeZeigen()
  neuModus = true
  berufModus = false
  bearbeiten = nil
  scharf = nil
  Melde(nil)
  Zeichnen()
end

-- Der Name im Feld "Neue Liste": der Vorschlag der Art, solange nichts Eigenes eingetragen ist.
local function NeuNameVorschlag(e)
  local jetzt = e.neu.name:GetText() or ""
  if jetzt == "" or jetzt == neuNameAuto then
    neuNameAuto = KannSchreiben() and NeuerName(neuArt) or ""
    e.neu.name:SetText(neuNameAuto)
  end
end

-- Zweck und Fuer der neuen Liste weiterschalten (wie die Auswahlfelder der Seite).
local function NeuZweck()
  local nr = 0
  for i = 1, #ZWECKE do
    if ZWECKE[i] == neuZweck then
      nr = i
    end
  end
  neuZweck = ZWECKE[nr + 1]                            -- nach dem letzten wieder "keiner"
  Zeichnen()
end

local function NeuFuer()
  if neuFuer == "account" then
    neuFuer = MeinSchluessel()
  else
    neuFuer = "account"
  end
  Zeichnen()
end

local function WaehleNeuArt(k)
  if k.art then
    neuArt = k.art
    if rahmen then
      NeuNameVorschlag(rahmen.editor)
    end
    Zeichnen()
  end
end

local function Anlegen()
  if not KannSchreiben() or not rahmen then
    return
  end
  local e = rahmen.editor
  local mehr = { zweck = neuZweck }
  if neuFuer ~= "account" then
    mehr.besitzer = neuFuer                            -- ohne besitzer gilt die Liste fuer den Account (wie bisher)
  end
  local ok, info = RH.Liste.Neu(neuArt, e.neu.name:GetText() or "", mehr)
  if ok then
    gewaehlt = info
    neuModus = false
    berufModus = false
    zeigeWahl = true
    blatt.zeilen = 1
    e.neu.name:SetText("")
    neuNameAuto = nil
  end
  Ergebnis(ok, info, T("angelegt"))
  Zeichnen()
end

local function NeuAbbrechen()
  neuModus = false
  Melde(nil)
  Zeichnen()
end

local function Gewaehlte()
  if not gewaehlt or type(RH.ListenSicht) ~= "function" then
    return nil
  end
  local ok, sicht = pcall(RH.ListenSicht)
  return ok and type(sicht) == "table" and sicht.listen and sicht.listen[gewaehlt] or nil
end

local function ListenAbschluss()
  local l = Gewaehlte()
  if not l or not KannSchreiben() then
    return
  end
  if Scharf("abschliessen", l.id) then
    scharf = nil
    if Ergebnis(RH.Liste.Abschliessen(l.id)) then
      Melde(T("abgeschlossen"), GB.GRUEN)
      gewaehlt = nil
    end
  else
    Spanne("abschliessen", l.id)
    Melde(TF("frage_abschliessen", ListenName(l)), GB.GELB)
  end
  Zeichnen()
end

local function ListenLoeschen()
  local l = Gewaehlte()
  if not l or not KannSchreiben() then
    return
  end
  if Scharf("loeschen", l.id) then
    scharf = nil
    if Ergebnis(RH.Liste.Loesche(l.id)) then
      Melde(T("geloescht"), GB.GRUEN)
      gewaehlt = nil
    end
  else
    Spanne("loeschen", l.id)
    Melde(TF("frage_loeschen", ListenName(l)), GB.GELB)
  end
  Zeichnen()
end

local function ZeileEntfernen(k)
  local z = k.zeile
  local p = z and z.posten
  if not p or not p.zeile or not KannSchreiben() then
    return
  end
  if Scharf("zeile", p.item) then
    scharf = nil
    if Ergebnis(RH.Liste.Entferne(p.zeile)) then
      Melde(T("entfernt"), GB.GRUEN)
      if auswahlItem == p.item then
        auswahlItem = nil
      end
    end
  else
    Spanne("zeile", p.item)
    Melde(TF("frage_entfernen", (GB.ItemName(p.item))), GB.GELB)
  end
  Zeichnen()
end

local function Zurueck()
  herkunft = nil
  if type(RH.Grob) == "table" and type(RH.Grob.Zurueck) == "function" then
    RH.Grob.Zurueck()
  end
end

-- Ein Sprung aus einem anderen Bereich: { liste = id, item = 13510, von = "kaufen" }. Jede Zustandstabelle wirkt einmal.
local function Uebernimm(zustand)
  if type(zustand) ~= "table" or zustand == letzterSprung then
    return
  end
  letzterSprung = zustand
  if zustand.liste ~= nil then
    gewaehlt = zustand.liste
    neuModus = false
    berufModus = false
    zeigeWahl = true
  end
  if tonumber(zustand.eintragen) then                  -- aus der Itemsuche: ins Itemfeld der gewaehlten Liste
    neuItem = tonumber(zustand.eintragen)
    eintragen = true
    neuModus = false
    berufModus = false
  end
  auswahlItem = tonumber(zustand.item)
  springen = auswahlItem ~= nil
  herkunft = zustand
  bearbeiten = nil
  scharf = nil
  Melde(nil)
end

RH.GrobListenSprung = function(zustand)
  RH.Sicher("GROB Listen Sprung", Uebernimm, zustand)
end

-- Vorschau einer Eingabe: der gelesene Wert mit Einheit, oder der erklaerende Fehler.
local function Vorschau(feld, text)
  if not KannSchreiben() then
    return nil
  end
  local wert, fehler, hinweis = RH.Liste.LiesFeld(feld, text)
  if wert == nil then
    return GB.Farbig(GB.ROT, tostring(fehler))
  end
  if GELD[feld] then
    local s = TF("vorschau_geld", GB.GeldGenau(wert))
    if hinweis then
      s = s .. "  " .. GB.Farbig(GB.GELB, hinweis)
    end
    return s
  elseif feld == "notiz" then
    return T("vorschau_enter")
  end
  return TF("vorschau_menge", wert)
end

-- Eingabe in einer Zeile oeffnen: das gemeinsame Feld legt sich ueber den Knopf des Felds.
local function Bearbeite(k)
  local z = k.zeile
  local p = z and z.posten
  if not p or not k.feld or not rahmen or not KannSchreiben() then
    return
  end
  local zz = p.zeile or {}
  local alt
  if GELD[k.feld] then
    alt = (tonumber(zz[k.feld]) or 0) > 0 and RH.GoldGenau(tonumber(zz[k.feld])) or ""          -- Eingabefeld: Buchstaben, genau
  elseif k.feld == "notiz" then
    alt = type(zz.notiz) == "string" and zz.notiz or ""
  else
    alt = tonumber(zz[k.feld]) and tostring(tonumber(zz[k.feld])) or ""
  end
  bearbeiten = { item = p.item, feld = k.feld, alt = alt }
  auswahlItem = p.item
  local e = rahmen.editor
  e.feld:SetText(alt)
  Melde(T("vorschau_enter"), GB.GRAU)
  Zeichnen()
  e.feld:SetFocus()
end

-- Ein Betrag ohne Einheit ("1600", "12,5") wird nie beim ersten Enter gespeichert (Review 03.12.2026): das Feld bekommt den
-- gelesenen Betrag mit Einheit ("1.600g 00s"), die Meldung sagt, was gelesen wurde. Erst das naechste Enter speichert, dann ohne
-- Hinweis, weil die Einheit dasteht. So landet nie ein Limit 1000-fach daneben, nur weil ein g fehlte.
local function GeldMitEinheit(feld, kupfer, hinweis)
  feld:SetText(RH.GoldGenau(kupfer))
  if feld.SetFocus then
    feld:SetFocus()
  end
  Melde(tostring(hinweis) .. " " .. T("geld_bestaetigen"), GB.GELB)
  Zeichnen()
end

local function BearbeitenEnde()
  bearbeiten = nil
  if rahmen then
    rahmen.editor.feld:ClearFocus()
    rahmen.editor.feld:Hide()
    rahmen.editor.einheit:Hide()
  end
end

local function BearbeitenSpeichern()
  if not bearbeiten or not rahmen or not KannSchreiben() then
    return
  end
  local e = rahmen.editor
  local wert, fehler, hinweis = RH.Liste.LiesFeld(bearbeiten.feld, e.feld:GetText() or "")
  if wert == nil then
    Melde(tostring(fehler), GB.ROT)                    -- der alte Wert bleibt; das Feld zeigt ihn wieder
    e.feld:SetText(bearbeiten.alt or "")
    Zeichnen()
    return
  end
  if hinweis then
    GeldMitEinheit(e.feld, wert, hinweis)              -- Betrag ohne Einheit: nicht speichern, erst nachfragen
    return
  end
  local ok, info = RH.Liste.Setze(gewaehlt, bearbeiten.item, { [bearbeiten.feld] = wert })
  if not ok then
    Melde(tostring(info), GB.ROT)
    e.feld:SetText(bearbeiten.alt or "")
    Zeichnen()
    return
  end
  Ergebnis(ok, info)
  BearbeitenEnde()
  Zeichnen()
end

-- Ein Item ins Feld fuer neue Zeilen (Shift-Klick, Ziehen, Enter): Name zeigen, Preis vorschlagen, weiter zur Menge.
local function NimmItem(id)
  id = tonumber(id)
  if not id or id <= 0 or not rahmen then
    return
  end
  local e = rahmen.editor
  neuItem = id
  local name = GB.ItemName(id)
  e.item:SetText(name)
  local l = Gewaehlte()
  if KannSchreiben() and l and (e.limit:GetText() or "") == "" then
    local v = RH.Liste.Vorschlagspreis(id, l.art)
    if v and v > 0 then
      e.limit:SetText(RH.GoldGenau(v))                -- Eingabefeld: Buchstaben, genau
    end
  end
  Melde(TF("item_erkannt", name), GB.WEISS)
  e.menge:SetFocus()
  Zeichnen()
end

local function ItemFeldEnter()
  if not rahmen or not KannSchreiben() then
    return
  end
  local id = neuItem or RH.Liste.ItemAusText(rahmen.editor.item:GetText() or "")
  if not id then
    Melde(T("item_fehlt"), GB.ROT)
    Zeichnen()
    return
  end
  NimmItem(id)
end

local function ZiehenAufFeld()
  if KannSchreiben() then
    local id = RH.Liste.ItemVomCursor()
    if id then
      NimmItem(id)
    end
  end
end

local function Hinzufuegen()
  if not rahmen or not KannSchreiben() or not gewaehlt then
    return
  end
  local e = rahmen.editor
  local id = neuItem or RH.Liste.ItemAusText(e.item:GetText() or "")
  if not id then
    Melde(T("item_fehlt"), GB.ROT)
    Zeichnen()
    return
  end
  local menge, fehler = RH.Liste.LiesMenge(e.menge:GetText() or "")
  if not menge then
    Melde(tostring(fehler), GB.ROT)
    Zeichnen()
    return
  end
  local felder = { menge = menge }
  local limitText = e.limit:GetText() or ""
  if string.find(limitText, "%S") then
    local k, gfehler, ghinweis = RH.Liste.LiesGeld(limitText)
    if not k then
      Melde(tostring(gfehler), GB.ROT)
      Zeichnen()
      return
    end
    if ghinweis then
      GeldMitEinheit(e.limit, k, ghinweis)             -- Betrag ohne Einheit: nicht speichern, erst nachfragen
      return
    end
    felder.limit = k
  end
  local ok, info = RH.Liste.Setze(gewaehlt, id, felder)
  if Ergebnis(ok, info) then
    neuItem = nil
    e.item:SetText("")
    e.menge:SetText("")
    e.limit:SetText("")
    e.menge:ClearFocus()
    e.limit:ClearFocus()
    auswahlItem = id
    springen = true
  end
  Zeichnen()
end

-- Vorschau, waehrend Menge oder Limit fuer eine neue Zeile getippt werden.
local function NeuVorschau()
  if not rahmen or not KannSchreiben() then
    return
  end
  local e = rahmen.editor
  local teile = {}
  local m = e.menge:GetText() or ""
  if m ~= "" then
    table.insert(teile, Vorschau("menge", m))
  end
  local g = e.limit:GetText() or ""
  if g ~= "" then
    local l = Gewaehlte()
    table.insert(teile, Vorschau(RH.Liste.PreisFeld(l and l.art or "wagen"), g))
  end
  if #teile > 0 then
    Melde(table.concat(teile, "  ·  "), GB.WEISS)
    if e.meldung then
      e.meldung:SetText(table.concat(teile, "  ·  "))
    end
  end
end

-- Tooltip einer Zeile: Item, Preis, Grund aus der Kaufliste, unterwegs, Notiz.
local function ZeilenTipp(z)
  local p = z.posten
  if not p or not p.item or not GameTooltip then
    return
  end
  GameTooltip:SetOwner(z, "ANCHOR_RIGHT")
  if GameTooltip.SetItemByID then
    GameTooltip:SetItemByID(p.item)
  else
    GameTooltip:SetHyperlink("item:" .. p.item)
  end
  local zz = p.zeile or {}
  if p.preis then
    GB.TippZeile(TF("tipp_preis", GB.Geld(p.preis)), GB.WEISS)
  end
  if p.kosten then
    GB.TippZeile(TF("tipp_kosten", p.fehlt, GB.Geld(p.preis), GB.Geld(p.kosten)), GB.WEISS)
  end
  if type(z.wirkungText) == "string" then
    GB.TippZeile(z.wirkungText, GB.WEISS, true)                   -- die Wirkung steht in der Zeile, wird aber bei wenig Platz gekuerzt
  end
  if type(z.grund) == "string" and z.grund ~= "" then
    GB.TippZeile(TF("tipp_grund", z.grund), GB.WEISS, true)
  end
  if (tonumber(zz.unterwegs) or 0) > 0 then
    GB.TippZeile(TF("tipp_unterwegs", tonumber(zz.unterwegs)), GB.WEISS)
  end
  if zz.zustand == "in_post" then
    GB.TippZeile(T("tipp_post"), GB.GELB)
  elseif zz.zustand == "unbekannt" then
    GB.TippZeile(T("tipp_unbekannt"), GB.GELB)
  end
  if zz.gerechnet then
    GB.TippZeile(T("tipp_gerechnet"), GB.GRAU)
  end
  if zz.wartet then
    GB.TippZeile(T("det_wartet"), GB.GELB)
  end
  if type(zz.notiz) == "string" and zz.notiz ~= "" then
    GB.TippZeile(zz.notiz, GB.WEISS, true)
  end
  GB.TippZeile(T("tipp_klick"), GB.GRAU, true)
  GameTooltip:Show()
end

local function NameKlick(k)
  local z = k.zeile
  local p = z and z.posten
  if not p then
    return
  end
  auswahlItem = p.item
  if type(RH.Grob) == "table" and type(RH.Grob.ItemKlick) == "function" then
    RH.Grob.ItemKlick(p.item)
  end
  Zeichnen()
end

-- ---------------------------------------------------------------------------
-- S4: Fuer Beruf leveln einkaufen (Paket berufVorlage, grobexport\berufsvorlage.py). Die Vorschau ist vorberechnet; die Liste legt
-- das Programm an (Auftrag "berufsliste" ueber RH.Liste.BerufsAuftrag), bis dahin steht "wird vom Programm angelegt".
-- ---------------------------------------------------------------------------

local BV_ZIELE = { "300", "plus100", "rang", "gold" }
local BV_ZEILEN = 4                -- Schritte je Seite (darueber zwei Reihen Paare, darunter "Liste anlegen")
local BV_PAARE = 6                 -- hoechstens so viele Paare im Paket (grobexport\berufsvorlage.py MAX_PAARE)
local BV_JE_REIHE = 3
local BV_KNOPF_HOCH = 20

local function BerufDaten()
  local d = GB.Daten("berufVorlage")
  if type(d) == "table" then
    return d
  end
  return nil
end

local function BerufPaare(d)
  local aus = {}
  local p = d and type(d.p) == "table" and d.p or {}
  for i = 1, #p do
    local x = p[i]
    if type(x) == "table" and type(x.c) == "string" and type(x.b) == "string" and type(x.w) == "table" then
      table.insert(aus, x)
    end
  end
  return aus
end

local function PaarSchluessel(x)
  return x.c .. "|" .. x.b
end

-- Das gewaehlte Paar: berufWahl, sonst das erste des eingeloggten Charakters, sonst das erste.
local function BerufPaar(paare)
  for i = 1, #paare do
    if berufWahl and PaarSchluessel(paare[i]) == berufWahl then
      return paare[i], i
    end
  end
  local ich = MeinSchluessel()
  for i = 1, #paare do
    if paare[i].c == ich then
      return paare[i], i
    end
  end
  return paare[1], (paare[1] and 1) or nil
end

-- Die Vorlage ziel des Paars; gleicht sie einer anderen (gleicher Ziel-Skill), deren Zahlen.
local function BerufVorlage(x, ziel)
  if not x then
    return nil
  end
  for _ = 1, 3 do
    local gefunden = nil
    for i = 1, #x.w do
      local w = x.w[i]
      if type(w) == "table" and w.z == ziel then
        gefunden = w
      end
    end
    if not gefunden then
      return nil
    end
    if type(gefunden.gl) ~= "string" then
      return gefunden
    end
    ziel = gefunden.gl
  end
  return nil
end

-- Lehrer-Raenge (Welle 5), VERMUTET nach den Classic-Regeln, ungeprueft: { ab Skill noetig, Charakterstufe }. Dieselbe Tabelle wie
-- handel\auswertung\berufleveln.py RAENGE (tests\test_berufsvorlage_spiel.py prueft die Gleichheit). Die Daten kennen weder
-- Rangkosten noch Stufen.
local BV_RAENGE = { { 0, 5 }, { 75, 10 }, { 150, 20 }, { 225, 35 } }

-- Die Raenge, die der Weg des Paars x bis Skill bis braucht (wie berufleveln.raenge_noetig): ab in [max(r, m), bis).
local function BerufRaenge(x, bis)
  local aus = {}
  local unten = math.max(tonumber(x and x.r) or 0, tonumber(x and x.m) or 0)
  for i = 2, #BV_RAENGE do
    local ab = BV_RAENGE[i][1]
    if unten <= ab and ab < (tonumber(bis) or 0) then
      table.insert(aus, BV_RAENGE[i])
    end
  end
  return aus
end

-- Fuss der Vorlage: Warnung, wenn die Charakterstufe (cl) fuer einen Rang nicht reicht (wie berufleveln.stufe_warnung), sonst
-- die Raenge (wie berufleveln.rang_zeile); nil ohne Rang. kurz (Welle 6): die knappe Form (bv_stufe_k, bv_rang_k), damit der
-- Hinweis auf die Rangkosten immer noch dahinter passt.
local function RangFuss(x, bis, kurz)
  local rr = BerufRaenge(x, bis)
  if #rr == 0 then
    return nil
  end
  local cl = tonumber(x.cl)
  if cl and cl > 0 then
    for i = 1, #rr do
      if rr[i][2] > cl then
        local roh
        if kurz then
          roh = TF("bv_stufe_k", cl, T("bv_rang_" .. rr[i][1]), rr[i][1], rr[i][2])
        else
          roh = TF("bv_stufe", cl, T("bv_rang_" .. rr[i][1]), rr[i][1], rr[i][2])
        end
        return GB.Farbig(GB.GELB, roh), roh, GB.GELB
      end
    end
  end
  local teile = {}
  for i = 1, #rr do
    if kurz then
      table.insert(teile, TF("bv_rang_k", T("bv_rang_" .. rr[i][1]), rr[i][1], rr[i][2]))
    else
      table.insert(teile, TF("bv_rang", T("bv_rang_" .. rr[i][1]), rr[i][1], rr[i][2]))
    end
  end
  local roh = TF("bv_raenge", table.concat(teile, ", "))
  return GB.Farbig(GB.GRAU, roh), roh, GB.GRAU
end

-- Zahl der Zeichen eines Texts (UTF-8, ohne Farbcodes).
local function Zeichen(s)
  s = string.gsub(string.gsub(tostring(s or ""), "|c%x%x%x%x%x%x%x%x", ""), "|r", "")
  local _, n = string.gsub(s, "[^\128-\191]", "")
  return n
end

-- Text auf hoechstens n Zeichen (UTF-8), sonst gekuerzt mit "…".
local function Kuerze(s, n)
  s = tostring(s or "")
  local teile = {}
  for z in string.gmatch(s, "[^\128-\191][\128-\191]*") do
    table.insert(teile, z)
  end
  if #teile <= n then
    return s
  end
  return table.concat(teile, "", 1, n - 1) .. "…"
end

-- Name des Berufs aus der Kennung ("first-aid" -> T("beruf_first_aid")).
local function BerufName(b)
  local k = string.gsub(string.lower(tostring(b or "")), "[^%a]+", "_")
  local name = T("beruf_" .. k)
  if name == "beruf_" .. k then
    name = tostring(b or "")
  end
  return name
end

-- Schritte aus dem Text des Pakets: "ID:von:bis:Anzahl[:Lernen]", ID = Item-ID, "z<Zauber-ID>" oder "r" (zusammengefasster Rest).
local function Schritte(s)
  local aus = {}
  if type(s) ~= "string" then
    return aus
  end
  for teil in string.gmatch(s, "%S+") do
    local id, v, b, a, l = string.match(teil, "^(%w+):(%d+):(%d+):(%d+):?(%d*)$")
    if id then
      local x = { v = tonumber(v), b = tonumber(b), a = tonumber(a), l = tonumber(l) }
      if id == "r" then
        x.rest = true
      elseif string.sub(id, 1, 1) == "z" then
        x.zauber = tonumber(string.sub(id, 2))
      else
        x.item = tonumber(id)
      end
      if x.rest or x.zauber or x.item then
        table.insert(aus, x)
      end
    end
  end
  return aus
end

-- Name eines Rezepts ohne Produkt (Verzauberung): aus dem Spiel, sonst "Rezept 1234".
local function ZauberName(id)
  if C_Spell and C_Spell.GetSpellName then
    local ok, n = pcall(C_Spell.GetSpellName, id)
    if ok and type(n) == "string" and n ~= "" then
      return n
    end
  end
  if GetSpellInfo then
    local ok, n = pcall(GetSpellInfo, id)
    if ok and type(n) == "string" and n ~= "" then
      return n
    end
  end
  return TF("bv_zauber", tonumber(id) or 0)
end

local function SchrittName(x)
  if x.item then
    return (GB.ItemName(x.item))
  elseif x.zauber then
    return ZauberName(x.zauber)
  end
  return TF("bv_rest", 0)
end

-- Eine Zeile Text je Schritt (Tooltip des Wegs im Listenkopf).
local function SchrittText(x)
  local lern = ""
  if x.l == 1 or x.l == 2 then
    lern = " (" .. T("bv_lernen_" .. x.l) .. ")"
  end
  if x.rest then
    return TF("bv_schritt", x.v, x.b, x.a, T("bv_rest_tipp"))
  end
  return TF("bv_schritt", x.v, x.b, x.a, SchrittName(x)) .. lern
end

-- Wie weit ein Gold-Budget reicht, geschaetzt aus der Kostenkurve des Pakets ("Skill:Kupfer ..."): hoechster Skill, dessen erwartete
-- Kosten ins Budget passen (zwischen zwei Punkten gerade verbunden). Gibt skill, ganz (reicht bis zum letzten Punkt) oder nil ohne Kurve.
local function Reicht(ku, budget, von)
  if type(ku) ~= "string" or ku == "" then
    return nil
  end
  local vs, vk = tonumber(von) or 1, 0
  local best, letzter = nil, nil
  for s, k in string.gmatch(ku, "(%d+):(%d+)") do
    s, k = tonumber(s), tonumber(k)
    letzter = s
    if k <= budget then
      best = s
      vs, vk = s, k
    else
      if k > vk then
        best = vs + math.floor((budget - vk) / (k - vk) * (s - vs))
      end
      return best or vs, false
    end
  end
  if not letzter then
    return nil
  end
  return best, true
end

local function BerufZeigen()
  berufModus = true
  neuModus = false
  bearbeiten = nil
  scharf = nil
  Melde(nil)
  Zeichnen()
end

-- Klick auf ein Paar (Charakter · Beruf · Skill): dieses waehlen (alle Paare stehen als Wahlknoepfe nebeneinander).
local function BerufPaarKlick(k)
  if k.schluessel then
    berufWahl = k.schluessel
    Melde(nil)
    Zeichnen()
  end
end

local function BerufZiel(k)
  if k.ziel then
    berufZiel = k.ziel
    Melde(nil)
    Zeichnen()
  end
end

local function BerufAbbrechen()
  berufModus = false
  Melde(nil)
  Zeichnen()
end

-- "Liste anlegen": Auftrag an das Programm. Ein Betrag ohne Einheit wird erst mit Einheit ins Feld geschrieben und nicht geschickt
-- (wie die Listenfelder: nie 1000-fach daneben).
local function BerufAnlegen()
  if not rahmen or not KannSchreiben() or type(RH.Liste.BerufsAuftrag) ~= "function" then
    return
  end
  local x = BerufPaar(BerufPaare(BerufDaten()))
  if not x then
    return
  end
  local budget = nil
  if berufZiel == "gold" then
    local feld = rahmen.editor.bv.budget
    local k, fehler, hinweis = RH.Liste.LiesGeld(feld:GetText() or "")
    if not k or k <= 0 then
      Melde(fehler or T("bv_budget_leer"), GB.ROT)
      Zeichnen()
      return
    end
    if hinweis then
      feld:SetText(RH.GoldGenau(k))
      Melde(T("bv_geld_bestaetigen"), GB.GELB)
      Zeichnen()
      return
    end
    budget = k
  end
  local ok, info = RH.Liste.BerufsAuftrag(x.c, x.b, berufZiel, budget)
  if ok then
    Melde(T("bv_wartet"), GB.GELB)
  else
    Melde(tostring(info or ""), GB.ROT)
  end
  Zeichnen()
end

local function BaueEingabe(eltern, breite, buchstaben)
  local f = CreateFrame("EditBox", nil, eltern, "InputBoxTemplate")
  f:SetSize(breite, 20)
  f:SetAutoFocus(false)
  f:SetMaxLetters(buchstaben)
  f:SetScript("OnEscapePressed", function(self)
    self:ClearFocus()
  end)
  -- Versteckt (Kampf, Reiter-/Bereichswechsel): Fokus abgeben, sonst blockiert das Feld die Bewegungstasten.
  f:HookScript("OnHide", function(self)
    self:ClearFocus()
  end)
  return f
end

-- Eine Zeile der Liste (zwei Textzeilen): oben Icon, Name (Klick: AH-Suche/Marktprofil) und die Spalten hast, fehlt, Markt, Kosten,
-- ganz rechts "x" (entfernen, zwei Klicks); darunter die Feldknoepfe und was die Zeile gerade bewirkt.
local function BaueEditZeile(eltern, breite)
  local z = CreateFrame("Frame", nil, eltern)
  z:SetSize(breite, ED_HOCH)
  z.wahl = z:CreateTexture(nil, "BACKGROUND")
  z.wahl:SetAllPoints(z)
  GB.Faerbe(z.wahl, GB.RGBA(GB.GOLD, 0.12))
  z.wahl:Hide()
  z.icon = z:CreateTexture(nil, "ARTWORK")
  z.icon:SetSize(14, 14)
  z.icon:SetPoint("TOPLEFT", z, "TOPLEFT", 2, -1)
  z.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
  z.name = GB.BaueKnopf(z, breite - NAME_RECHTS - 14, 16, NameKlick)
  z.name:SetPoint("TOPLEFT", z, "TOPLEFT", 14, 0)
  z.name.zeile = z
  z.name:SetScript("OnEnter", function()
    RH.Sicher("GROB Listen Tooltip", ZeilenTipp, z)
  end)
  z.name:SetScript("OnLeave", Ausblenden)
  z.f = {}
  for i = 1, #SP_ED do
    local s = SP_ED[i]
    local t = GB.BaueText(z, "GameFontHighlightSmall")
    t:SetPoint("TOPLEFT", z, "TOPLEFT", breite - s[2], -2)
    t:SetWidth(s[3])
    t:SetJustifyH("RIGHT")
    if t.SetWordWrap then
      t:SetWordWrap(false)
    end
    z.f[s[1]] = t
  end
  z.weg = GB.BaueKnopf(z, 20, 16, ZeileEntfernen)
  z.weg:SetPoint("TOPRIGHT", z, "TOPRIGHT", 0, 0)
  z.weg.zeile = z
  z.knoepfe = {}
  for i = 1, 5 do
    local k = GB.BaueKnopf(z, 60, 16, Bearbeite)
    k.zeile = z
    local rand = k:CreateTexture(nil, "BACKGROUND")
    rand:SetAllPoints(k)
    GB.Faerbe(rand, GB.RGBA(GB.WEISS, 0.05))
    k:Hide()
    z.knoepfe[i] = k
  end
  z.wirkung = GB.BaueText(z, "GameFontHighlightSmall")
  z.wirkung:SetPoint("TOPLEFT", z, "TOPLEFT", 18, -18)
  z.wirkung:SetWidth(breite - 20)
  if z.wirkung.SetWordWrap then
    z.wirkung:SetWordWrap(false)
  end
  z.breite = breite
  z:Hide()
  return z
end

-- "Neue Liste" in der Karte der Liste: Art (drei Knoepfe in einer Reihe, darunter der Satz zur Art), Name, Zweck, Fuer, Anlegen.
local function BaueNeuTeil(e, breite, hoehe)
  local n = CreateFrame("Frame", nil, e.karte)
  n:SetPoint("TOPLEFT", e.rechts, "TOPLEFT", 0, 0)
  n:SetSize(breite, hoehe)
  n:Hide()
  n.arten = {}
  for i = 1, #ARTEN_FOLGE do
    local art = ARTEN_FOLGE[i]
    local k = GB.BaueKnopf(n, 120, 20, WaehleNeuArt)
    k.art = art
    k:SetPoint("TOPLEFT", n, "TOPLEFT", (i - 1) * 128, 0)
    k.text:SetText(Wort(art))
    n.arten[i] = k
  end
  n.erkl = GB.BaueLeer(n)
  n.erkl:SetPoint("TOPLEFT", n, "TOPLEFT", 8, -26)
  n.erkl:SetWidth(breite - 8)
  local y = -60
  local marke = GB.BaueText(n, "GameFontNormalSmall")
  marke:SetPoint("TOPLEFT", n, "TOPLEFT", 0, y - 4)
  marke:SetText(T("neu_name"))
  n.name = BaueEingabe(n, 220, 60)
  n.name:SetPoint("TOPLEFT", n, "TOPLEFT", 50, y)
  n.name:SetScript("OnEnterPressed", function()
    RH.Sicher("GROB Liste anlegen", Anlegen)
  end)
  n.zweck = GB.BaueKnopf(n, 160, 20, NeuZweck)
  n.zweck:SetPoint("TOPLEFT", n, "TOPLEFT", 290, y)
  n.fuer = GB.BaueKnopf(n, 200, 20, NeuFuer)
  n.fuer:SetPoint("TOPLEFT", n, "TOPLEFT", 458, y)
  n.anlegen = GB.BaueKnopf(n, 90, 20, Anlegen)
  n.anlegen:SetPoint("TOPLEFT", n, "TOPLEFT", 0, y - 30)
  n.anlegen.text:SetText(T("anlegen"))
  n.abbrechen = GB.BaueKnopf(n, 90, 20, NeuAbbrechen)
  n.abbrechen:SetPoint("LEFT", n.anlegen, "RIGHT", 8, 0)
  n.abbrechen.text:SetText(T("abbrechen"))
  n.hinweis = GB.BaueLeer(n)
  n.hinweis:SetPoint("TOPLEFT", n, "TOPLEFT", 0, y - 60)
  n.hinweis:SetWidth(breite)
  n.hinweis:SetText(T("neu_hinweis"))
  n.meldung = GB.BaueText(n, "GameFontHighlightSmall")
  n.meldung:SetPoint("TOPLEFT", n.hinweis, "BOTTOMLEFT", 0, -8)
  n.meldung:SetWidth(breite)
  return n
end

-- Knopf mit Grund und Rand (Kopf von "Alle Listen" und Wahlknoepfe der Berufsvorlage): faellt als Knopf auf, nicht als blosser Text.
-- Gewaehlt (GB.WaehleKnopf): goldener Grund darueber wie bei allen Knoepfen.
local function BaueRahmenKnopf(eltern, breite, hoehe, klick)
  local k = GB.BaueKnopf(eltern, breite, hoehe, klick)
  local rand = k:CreateTexture(nil, "BACKGROUND", nil, -8)
  rand:SetAllPoints(k)
  GB.Faerbe(rand, GB.RGBA(GB.GRAU, 0.45))
  local grund = k:CreateTexture(nil, "BACKGROUND", nil, -7)
  grund:SetPoint("TOPLEFT", k, "TOPLEFT", 1, -1)
  grund:SetPoint("BOTTOMRIGHT", k, "BOTTOMRIGHT", -1, 1)
  GB.Faerbe(grund, GB.FarbeRGB(GB.RAND))
  k.text:ClearAllPoints()
  k.text:SetPoint("LEFT", k, "LEFT", 6, 0)
  k.text:SetPoint("RIGHT", k, "RIGHT", -6, 0)
  k.text:SetJustifyH("CENTER")
  return k
end

-- Lage der Teile unter den Paaren: reihen = Zeilen mit Paaren (1 oder 2), alles darunter rueckt nach (nur Lage, kein Neubau).
local function LageBeruf(n, reihen)
  local oben = -reihen * (BV_KNOPF_HOCH + 2)
  local x = 0
  for i = 1, #n.ziele do
    local k = n.ziele[i]
    k:ClearAllPoints()
    k:SetPoint("TOPLEFT", n, "TOPLEFT", x, oben)
    x = x + k.breite + 4
  end
  n.budget:ClearAllPoints()
  n.budget:SetPoint("TOPLEFT", n, "TOPLEFT", x + 6, oben)
  n.budgetEinheit:ClearAllPoints()
  n.budgetEinheit:SetPoint("TOPLEFT", n, "TOPLEFT", x + 6 + 90 + 4, oben - 4)
  for i = 1, #n.zeilen do
    n.zeilen[i]:ClearAllPoints()
    n.zeilen[i]:SetPoint("TOPLEFT", n, "TOPLEFT", 0, oben - 26 - (i - 1) * 16)
  end
  n.tabelle:ClearAllPoints()
  n.tabelle:SetPoint("TOPLEFT", n, "TOPLEFT", 0, oben - 76)
  n.reihen = reihen
end

-- "Fuer Beruf leveln einkaufen" in der Karte der Liste (S4): oben alle Paare Charakter · Beruf · Skill als Wahlknoepfe (hoechstens
-- sechs, drei je Zeile; Welle 4: alle auf einmal statt Durchschalten), darunter die vier Vorlagen und das Feld fuer ein Gold-Budget;
-- darunter drei Zeilen (Kosten und Weg; Rueckverkauf; Zutaten, Luecken, Rezepte, Rangkosten fehlen), die Schritte als Tabelle mit den
-- Lehrer-Raengen (vermutet) oder der Warnung zur Charakterstufe im Fuss, und unten
-- "Liste anlegen", "Zurueck" und der Stand des Auftrags.
local function BaueBerufTeil(e, breite, hoehe)
  local n = CreateFrame("Frame", nil, e.karte)
  n:SetPoint("TOPLEFT", e.rechts, "TOPLEFT", 0, 0)
  n:SetSize(breite, hoehe)
  n:Hide()
  n.paare = {}
  local pw = math.floor((breite - (BV_JE_REIHE - 1) * 4) / BV_JE_REIHE)
  for i = 1, BV_PAARE do
    local k = BaueRahmenKnopf(n, pw, BV_KNOPF_HOCH, BerufPaarKlick)
    local sp, zl = (i - 1) % BV_JE_REIHE, math.floor((i - 1) / BV_JE_REIHE)
    k:SetPoint("TOPLEFT", n, "TOPLEFT", sp * (pw + 4), -zl * (BV_KNOPF_HOCH + 2))
    k:SetScript("OnEnter", function(self)
      if GameTooltip and self.tipp then
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GB.TippText(self.tipp)
        GameTooltip:Show()
      end
    end)
    k:SetScript("OnLeave", Ausblenden)
    k:Hide()
    n.paare[i] = k
  end
  n.paarBreite = pw
  n.ziele = {}
  local breiten = { 64, 48, 100, 92 }                  -- Text mit 6,5 px je Zeichen plus 12 Rand
  for i = 1, #BV_ZIELE do
    local k = BaueRahmenKnopf(n, breiten[i], BV_KNOPF_HOCH, BerufZiel)
    k.ziel = BV_ZIELE[i]
    k.breite = breiten[i]
    k.text:SetText(T("bv_z_" .. BV_ZIELE[i]))
    if BV_ZIELE[i] == "rang" then
      k:SetScript("OnEnter", function(self)
        if GameTooltip then
          GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
          GB.TippText(T("bv_z_rang_tipp"))
          GameTooltip:Show()
        end
      end)
      k:SetScript("OnLeave", Ausblenden)
    end
    n.ziele[i] = k
  end
  n.budget = BaueEingabe(n, 90, 20)
  n.budget:SetScript("OnEnterPressed", function()
    RH.Sicher("GROB Beruf anlegen", BerufAnlegen)
  end)
  n.budget:SetScript("OnTextChanged", function(_, vonHand)
    if vonHand then
      RH.Sicher("GROB Beruf Budget", Zeichnen)
    end
  end)
  n.budgetEinheit = GB.BaueLeer(n)
  n.budgetEinheit:SetWidth(36)
  n.budgetEinheit:SetText(T("einheit_geld"))
  n.zeilen = {}
  n.zeilenBreite = breite
  for i = 1, 3 do
    local t = GB.BaueText(n, "GameFontHighlightSmall")
    t:SetWidth(breite)
    if t.SetWordWrap then
      t:SetWordWrap(false)
    end
    n.zeilen[i] = t
  end
  n.tabelle = GB.BaueTabelle(n, {
    { titel = T("bv_sp_skill"), art = "text", breite = 64 },
    { titel = T("bv_sp_rezept"), art = "item" },
    { titel = T("bv_sp_anzahl"), art = "zahl", breite = 52, tipp = T("bv_sp_anzahl_tipp") },
    { titel = T("bv_sp_lernen"), art = "text", breite = 100, weg = 1 },
  }, { breite = breite, zeilen = BV_ZEILEN, fussUnten = true })
  LageBeruf(n, 1)
  n.anlegen = GB.BaueKnopf(n, 110, 20, BerufAnlegen)
  n.anlegen:SetPoint("TOPLEFT", n, "TOPLEFT", 0, -(hoehe - 20))
  n.anlegen.text:SetText(T("bv_anlegen"))
  n.zurueck = GB.BaueKnopf(n, 70, 20, BerufAbbrechen)
  n.zurueck:SetPoint("TOPLEFT", n, "TOPLEFT", 118, -(hoehe - 20))
  n.zurueck.text:SetText(T("bv_zurueck"))
  n.stand = GB.BaueText(n, "GameFontHighlightSmall")
  n.stand:SetPoint("TOPLEFT", n, "TOPLEFT", 196, -(hoehe - 16))
  n.stand:SetWidth(breite - 196)
  if n.stand.SetWordWrap then
    n.stand:SetWordWrap(false)
  end
  return n
end

local function BaueEditor(p)
  local W, H = p.breite, p.hoehe
  local e = CreateFrame("Frame", nil, p)
  e:SetAllPoints(p)
  e:Hide()
  e.breite, e.hoehe = W, H
  -- Kacheln wie die Seite: Offene Listen, Wagen auffuellen, Vorrat bis Ziel, Gekauft offene Wagen (eine Reihe)
  e.reihe1 = GB.BaueKachelReihe(e, 4, W, { bezug = e, punkt = "TOPLEFT", x = 0, y = 0 })
  -- Karte "Alle Listen": Tabelle wie die Seite, Klick waehlt; "+ Neue Liste" rechts im Kopf
  local alleY = -(KACHEL_HOCH + ABSTAND)
  e.alle = GB.BaueKarte(e, T("alle_listen"), "", { breite = W, hoehe = GB.KartenHoehe(14 + ALLE_ZEILEN * 18 + 18) })
  e.alle:SetPoint("TOPLEFT", e, "TOPLEFT", 0, alleY)
  local ax, ay, ainnen = GB.KartenInnen(e.alle)
  -- zwei Fassungen: ganze Breite (ohne Budget im Paket, wie bisher) und schmal neben der Karte "Budget" (Zweck und Frist dann im Tooltip)
  local function AlleTabelle(breite, schmal)
    local t = GB.BaueTabelle(e.alle, {
      { titel = T("sp_liste"), art = "text" },
      { titel = T("sp_art"), art = "text", breite = (schmal and 50) or 56, tipp = T("sp_art_tipp") },
      { titel = T("sp_fuer"), art = "text", breite = (schmal and 76) or 96 },
      { titel = T("sp_zweck"), art = "text", breite = 76, weg = 1 },
      { titel = T("sp_zeilen"), art = "zahl", breite = (schmal and 40) or 44 },
      { titel = T("sp_offen"), art = "zahl", breite = 40, tipp = T("sp_offen_tipp") },
      { titel = T("sp_kostet"), art = "geld", breite = 104, tipp = T("sp_kostet_tipp") },
      { titel = T("sp_frist"), art = "text", breite = 56, weg = (schmal and 2) or nil },
    }, { breite = breite, zeilen = ALLE_ZEILEN, fussUnten = true, klick = function(zeile)
      WaehleListe(zeile)
    end })
    t:SetPoint("TOPLEFT", e.alle, "TOPLEFT", ax, ay)
    return t
  end
  e.tabelleBreit = AlleTabelle(ainnen, false)
  e.tabelleSchmal = AlleTabelle(ainnen - BUDGET_BREITE - ABSTAND, true)
  e.tabelleSchmal:Hide()
  e.tabelle = e.tabelleBreit
  -- Karte "Budget" rechts neben "Alle Listen" (nur mit listenBudget im Paket): Topf, Grenze, verplant, frei wie die Seite
  e.budget = GB.BaueKarte(e, T("budget"), "", { breite = BUDGET_BREITE, hoehe = e.alle.hoehe })
  e.budget:SetPoint("TOPRIGHT", e, "TOPRIGHT", 0, alleY)
  local bx, by, binnen = GB.KartenInnen(e.budget)
  e.budgetTabelle = GB.BaueTabelle(e.budget, {
    { titel = T("sp_topf"), art = "text" },
    { titel = T("sp_grenze"), art = "geld", breite = BUDGET_GELD },
    { titel = T("sp_verplant"), art = "geld", breite = BUDGET_GELD },
    { titel = T("sp_frei"), art = "geld", breite = BUDGET_GELD, tipp = T("sp_frei_tipp"), weg = 1 },
  }, { breite = binnen, zeilen = 4, fussUnten = true, blaettern = false, klick = function() end })
  e.budgetTabelle:SetPoint("TOPLEFT", e.budget, "TOPLEFT", bx, by)
  e.budget:Hide()
  -- rechts im Kopf: "+ Neue Liste" und direkt links daneben "Fuer Beruf leveln einkaufen" (S4; die Zahl wartender Auftraege steht
  -- dahinter). Beide gleich hoch und gleich gezeichnet (Grund und Rand, Text mittig), damit sie als Knoepfe auffallen.
  e.plus = BaueRahmenKnopf(e.alle.kopf or e.alle, PLUS_BREITE, KOPF_KNOPF_HOCH, NeueListeZeigen)
  e.plus:SetPoint("TOPRIGHT", e.alle.kopf or e.alle, "TOPRIGHT", 0, 1)
  e.plus.text:SetText(T("neue_liste"))
  e.berufKnopf = BaueRahmenKnopf(e.alle.kopf or e.alle, BERUF_KNOPF_BREITE, KOPF_KNOPF_HOCH, BerufZeigen)
  e.berufKnopf:SetPoint("TOPRIGHT", e.alle.kopf or e.alle, "TOPRIGHT", -(PLUS_BREITE + 4), 1)
  e.berufKnopf.text:SetText(T("bv_knopf"))
  e.berufKnopf:SetScript("OnEnter", function(self)
    if GameTooltip then
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GB.TippText(self.tipp or T("bv_knopf_tipp"))
      GameTooltip:Show()
    end
  end)
  e.berufKnopf:SetScript("OnLeave", Ausblenden)
  -- Karte der gewaehlten Liste (oder "Neue Liste") ueber den Rest der Flaeche
  local listeY = alleY - e.alle.hoehe - ABSTAND
  e.karte = GB.BaueKarte(e, "", "", { breite = W, hoehe = H + listeY })
  e.karte:SetPoint("TOPLEFT", e, "TOPLEFT", 0, listeY)
  local kx, ky, IB = GB.KartenInnen(e.karte)
  local IH = H + listeY + ky - GB.KARTE_INNEN_Y
  e.rechts = CreateFrame("Frame", nil, e.karte)
  e.rechts:SetPoint("TOPLEFT", e.karte, "TOPLEFT", kx, ky)
  e.rechts:SetSize(IB, IH)
  local r = e.rechts
  -- Kopf: Zurueck (nach einem Sprung), Besitzer/Frist/Zweck, rechts Erledigt (nur Wagen) und Liste loeschen
  e.zurueck = GB.BaueKnopf(r, 150, 18, Zurueck)
  e.zurueck:SetPoint("TOPLEFT", r, "TOPLEFT", 0, 0)
  e.zurueck:Hide()
  e.loeschen = GB.BaueKnopf(r, 96, 18, ListenLoeschen)
  e.loeschen:SetPoint("TOPRIGHT", r, "TOPRIGHT", 0, 0)
  e.abschluss = GB.BaueKnopf(r, 80, 18, ListenAbschluss)
  e.abschluss:SetPoint("RIGHT", e.loeschen, "LEFT", -4, 0)
  e.info = GB.BaueText(r, "GameFontHighlightSmall")
  e.info:SetWidth(IB - 150 - 190)
  e.innenBreite = IB
  -- S4: Weg einer Berufsliste (Paket berufVorlage.lw) links neben Erledigt; die Schritte stehen im Tooltip
  e.weg = GB.BaueKnopf(r, 124, 18, function() end)
  e.weg:SetPoint("TOPRIGHT", r, "TOPRIGHT", -(96 + 4 + 80 + 4), 0)
  e.weg:SetScript("OnEnter", function(self)
    if GameTooltip and type(self.tipp) == "table" then
      GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
      GB.TippText(self.tipp[1])
      for i = 2, #self.tipp do
        GB.TippZeile(self.tipp[i], GB.WEISS, true)
      end
      GameTooltip:Show()
    end
  end)
  e.weg:SetScript("OnLeave", Ausblenden)
  e.weg:Hide()
  if e.info.SetWordWrap then
    e.info:SetWordWrap(false)
  end
  -- neues Item: Itemfeld (Shift-Klick/Ziehen/ID), Menge in Stueck, Limit in g s c
  e.item = BaueEingabe(r, 200, 80)
  e.item:SetPoint("TOPLEFT", r, "TOPLEFT", 6, -22)
  e.item:SetScript("OnEnterPressed", function()
    RH.Sicher("GROB Listen Item", ItemFeldEnter)
  end)
  e.item:SetScript("OnTextChanged", function(_, vonHand)
    if vonHand then
      neuItem = nil                      -- getippt: das Item wird beim Hinzufuegen aus dem Text gelesen
    end
  end)
  e.item:SetScript("OnReceiveDrag", function()
    RH.Sicher("GROB Listen Ziehen", ZiehenAufFeld)
  end)
  e.item:HookScript("OnMouseDown", function()
    RH.Sicher("GROB Listen Ziehen", ZiehenAufFeld)
  end)
  e.menge = BaueEingabe(r, 44, 6)
  e.menge:SetPoint("LEFT", e.item, "RIGHT", 12, 0)
  e.mengeEinheit = GB.BaueLeer(r)
  e.mengeEinheit:SetPoint("LEFT", e.menge, "RIGHT", 2, 0)
  e.mengeEinheit:SetText(T("einheit_stueck"))
  e.limit = BaueEingabe(r, 100, 20)
  e.limit:SetPoint("LEFT", e.menge, "RIGHT", 40, 0)
  e.limitEinheit = GB.BaueLeer(r)
  e.limitEinheit:SetPoint("LEFT", e.limit, "RIGHT", 2, 0)
  e.limitEinheit:SetText(T("einheit_geld"))
  for _, f in ipairs({ e.menge, e.limit }) do
    f:SetScript("OnEnterPressed", function()
      RH.Sicher("GROB Listen Hinzufuegen", Hinzufuegen)
    end)
    f:SetScript("OnTextChanged", function(_, vonHand)
      if vonHand then
        RH.Sicher("GROB Listen Vorschau", NeuVorschau)
      end
    end)
  end
  e.menge:SetScript("OnTabPressed", function()
    e.limit:SetFocus()
  end)
  e.limit:SetScript("OnTabPressed", function()
    e.menge:SetFocus()
  end)
  e.dazu = GB.BaueKnopf(r, 90, 20, Hinzufuegen)
  e.dazu:SetPoint("LEFT", e.limit, "RIGHT", 44, 0)
  e.dazu.text:SetText(T("hinzufuegen"))
  e.meldung = GB.BaueText(r, "GameFontHighlightSmall")
  e.meldung:SetPoint("TOPLEFT", r, "TOPLEFT", 0, -46)
  e.meldung:SetWidth(IB)
  if e.meldung.SetWordWrap then
    e.meldung:SetWordWrap(false)
  end
  -- Spaltenkoepfe der Zeilen (s2 leise wie die Tabellen)
  e.kopf = CreateFrame("Frame", nil, r)
  e.kopf:SetSize(IB, 14)
  e.kopf:SetPoint("TOPLEFT", r, "TOPLEFT", 0, ED_Y + 14)
  e.kopf.f = {}
  local function Kopf(schluessel, x, breite, wo)
    local t = GB.BaueText(e.kopf, "GameFontHighlightSmall")
    GB.SetzeFarbe(t, GB.GRAU)
    t:SetPoint("TOPLEFT", e.kopf, "TOPLEFT", x, 0)
    t:SetWidth(breite)
    t:SetJustifyH(wo)
    e.kopf.f[schluessel] = t
    return t
  end
  Kopf("item", 18, IB - NAME_RECHTS - 18, "LEFT"):SetText(L["sp_item"])
  for i = 1, #SP_ED do
    Kopf(SP_ED[i][1], IB - SP_ED[i][2], SP_ED[i][3], "RIGHT")
  end
  e.kopf.f.fehlt:SetText(T("sp_fehlt"))
  e.kopf.f.markt:SetText(T("sp_markt"))
  e.kopf.f.kosten:SetText(T("sp_kosten"))
  -- die Zeilen der Liste
  e.zeilen = {}
  for i = 1, ED_ZEILEN do
    local z = BaueEditZeile(r, IB)
    z:SetPoint("TOPLEFT", r, "TOPLEFT", 0, ED_Y - (i - 1) * ED_HOCH)
    e.zeilen[i] = z
  end
  e.leer = GB.BaueLeer(r)
  e.leer:SetPoint("TOPLEFT", r, "TOPLEFT", 2, ED_Y - 4)
  e.leer:SetWidth(IB - 4)
  e.unten = CreateFrame("Frame", nil, r)
  e.unten:SetSize(IB, 20)
  e.unten:SetPoint("TOPLEFT", r, "TOPLEFT", 0, ED_Y - ED_ZEILEN * ED_HOCH - 2)
  e.zeilenBlaettern = BaueBlaettern(e.unten, "zeilen")
  -- die eine Eingabe in einer Zeile (liegt beim Bearbeiten ueber dem Knopf des Felds)
  e.feld = BaueEingabe(r, 90, 200)
  e.feld:Hide()
  e.feld:SetScript("OnEnterPressed", function()
    RH.Sicher("GROB Listen Speichern", BearbeitenSpeichern)
  end)
  e.feld:SetScript("OnEscapePressed", function()
    RH.Sicher("GROB Listen Abbrechen", function()
      BearbeitenEnde()
      Melde(nil)
      Zeichnen()
    end)
  end)
  e.feld:SetScript("OnTextChanged", function(self, vonHand)
    if vonHand and bearbeiten then
      RH.Sicher("GROB Listen Vorschau", function()
        local s = Vorschau(bearbeiten.feld, self:GetText() or "")
        if s then
          e.meldung:SetText(s .. GB.Farbig(GB.GRAU, "  " .. T("vorschau_enter")))
        end
      end)
    end
  end)
  e.einheit = GB.BaueLeer(r)
  e.einheit:Hide()
  e.neu = BaueNeuTeil(e, IB, IH)
  e.bv = BaueBerufTeil(e, IB, IH)
  if RH.Liste and RH.Liste.MeldeFeld then
    RH.Liste.MeldeFeld(e.item, function(id)
      RH.Sicher("GROB Listen Link", NimmItem, id)
    end)
  end
  return e
end

local function BaueListen(eltern)
  local p = CreateFrame("Frame", nil, eltern)
  p:Hide()
  p:SetAllPoints(eltern)
  p.breite, p.hoehe = Flaeche()
  p.editor = BaueEditor(p)
  p.chars = BaueCharaktere(p)
  p.ziel = BaueZiel(p)
  p.suche = BaueSuche(p)
  p.kommt = BaueKommt(p)
  if type(RH.GrobProfile) == "table" and type(RH.GrobProfile.Baue) == "function" then
    local ok, r = pcall(RH.GrobProfile.Baue, p)
    if ok and r then
      p.profil = r
    else
      RH.Fehler("GROB Profile bauen", r)
    end
  end
  rahmen = p
  return p
end

-- ---------------------------------------------------------------------------
-- Zeichnen
-- ---------------------------------------------------------------------------

local function Zeige(p, welche)
  local teile = { "editor", "chars", "ziel", "suche", "kommt", "profil" }
  for i = 1, #teile do
    local t = p[teile[i]]
    if t then
      if teile[i] == welche then
        t:Show()
      else
        t:Hide()
      end
    end
  end
end

-- Ein Geldbetrag "mindestens", wenn Zeilen ohne Markt oder ueber dem Limit fehlen (wie die Seite: "mindestens ...").
local function Mindestens(kupfer, ohne)
  local text = GB.Geld(kupfer)
  if (ohne or 0) > 0 then
    text = T("mindestens") .. " " .. text
  end
  return text
end

-- Kacheln wie die Seite: Offene Listen, Wagen auffuellen, Vorrat bis Ziel, Gekauft offene Wagen.
local function ZeichneKacheln(e, alle)
  local n = { wunsch = 0, vorrat = 0, wagen = 0 }
  local s = { wagen = { k = 0, o = 0, f = 0 }, vorrat = { k = 0, o = 0, f = 0 } }
  local gekauft = 0
  for i = 1, #alle do
    local x = alle[i]
    local art = x.l.art
    n[art] = (n[art] or 0) + 1
    if s[art] then
      s[art].k = s[art].k + x.kosten
      s[art].o = s[art].o + x.ohne
      s[art].f = s[art].f + x.fehlt
    end
    gekauft = gekauft + x.gekauft
  end
  GB.FuelleKachelReihe(e.reihe1, {
    { titel = T("k_offen"), wert = GB.Zahl(#alle), klein = TF("k_offen_klein", n.wunsch, n.vorrat, n.wagen), tipp = T("sp_art_tipp") },
    { titel = T("k_wagen"), wert = Mindestens(s.wagen.k, s.wagen.o), klein = TF("k_stueck_offen", s.wagen.f), tipp = T("k_kosten_tipp") },
    { titel = T("k_vorrat"), wert = Mindestens(s.vorrat.k, s.vorrat.o), klein = TF("k_stueck_fehlen", s.vorrat.f), tipp = T("k_kosten_tipp") },
    { titel = T("k_gekauft"), wert = GB.Zahl(gekauft), klein = T("k_belege"), tipp = T("k_gekauft_tipp") },
  }, { breite = e.breite })
end

-- Karte "Budget" wie die Seite (listenseiten._tabelle_budget) aus dem Paketfeld listenBudget (Runde 2, freiwillig).
-- Gibt false zurueck, wenn das Feld fehlt (die Karte bleibt dann versteckt, "Alle Listen" nimmt die ganze Breite).
local function ZeichneBudget(e)
  local bu = GB.Daten("listenBudget")
  if type(bu) ~= "table" or type(bu.t) ~= "table" then
    GB.FuelleKarte(e.budget, nil)
    return false
  end
  local zeilen = {}
  for _, name in ipairs({ "versorgung", "handel", "berufe" }) do
    local x = type(bu.t[name]) == "table" and bu.t[name] or {}
    local einsatz, grenze = tonumber(x.einsatz) or 0, tonumber(x.grenze)
    local tipp = { GB.Farbig(GB.GOLD, T("topf_" .. name)) }
    local frei = nil
    if grenze then
      local f = grenze - einsatz
      frei = { kupfer = f, farbe = (f < 0 and GB.ROT) or GB.GRUEN }
      table.insert(tipp, TF("tipp_topf", GB.Geld(einsatz), GB.Geld(grenze)))
      if f < 0 or tonumber(x.u) == 1 then
        table.insert(tipp, GB.Farbig(GB.ROT, TF("tipp_ueber", GB.Geld(math.max(0, -f)))))
      end
    else
      table.insert(tipp, TF("tipp_topf_ohne", GB.Geld(einsatz)))
    end
    -- Ab Welle 3 liefert das Programm den echten Rest (f) und was den zurueckgestellten Zeilen fehlt (fe): die gelten vor Grenze - verplant
    local pf, pfe = tonumber(x.f), tonumber(x.fe)
    if pf then
      frei = { kupfer = math.max(0, pf), farbe = (pfe and pfe > 0 and GB.ROT) or GB.GRUEN }
    end
    if pfe and pfe > 0 then
      table.insert(tipp, GB.Farbig(GB.ROT, TF("budget_fehlt", GB.Geld(pfe))))
      if frei then frei.rot = true end
    end
    local topf = T("topf_" .. name)
    if tonumber(x.u) == 1 then
      topf = { text = topf, farbe = GB.ROT }
    end
    local verplant = einsatz
    if frei and (frei.kupfer < 0 or frei.rot) then
      verplant = { kupfer = einsatz, farbe = GB.ROT }    -- ueber der Grenze; "frei" steht (schmale Karte) im Tooltip
    end
    table.insert(zeilen, { tipp = tipp, zellen = { topf, grenze or nil, verplant, frei } })
  end
  local reserve = tonumber(bu.reserve) or 0
  table.insert(zeilen, { tipp = TF("tipp_reserve", GB.Geld(reserve)), zellen = { T("topf_reserve"), reserve, nil, nil } })
  local fuss
  if tonumber(bu.gold) then
    fuss = TF("budget_fuss", GB.Geld(tonumber(bu.gold)), GB.Geld(tonumber(bu.verplant) or 0))
  else
    fuss = GB.Farbig(GB.GRAU, T("budget_gold_unbekannt"))
  end
  local verweis = ""
  if (tonumber(bu.fehlt) or 0) > 0 then
    verweis = GB.Farbig(GB.ROT, TF("budget_fehlt", GB.Geld(tonumber(bu.fehlt))))
  end
  local tipp = { T("budget_tipp") }
  if tonumber(bu.bz) then
    table.insert(tipp, TF("tipp_bezahlbar", tonumber(bu.bz)))
  end
  if (tonumber(bu.zr) or 0) > 0 then
    table.insert(tipp, GB.Farbig(GB.GELB, TF("tipp_zurueck", tonumber(bu.zr))))
  end
  GB.FuelleKarte(e.budget, { titel = T("budget"), verweis = verweis, tipp = table.concat(tipp, "\n") })
  GB.FuelleTabelle(e.budgetTabelle, zeilen, { fuss = fuss })
  return true
end

-- Tabelle "Alle Listen" wie die Seite; die gewaehlte Liste golden.
local function ZeichneAlle(e, alle)
  local zeilen, wahlNr = {}, nil
  for i = 1, #alle do
    local x = alle[i]
    local l = x.l
    local an = not neuModus and not berufModus and l.id == gewaehlt
    if an then
      wahlNr = i
    end
    local name = ListenName(l)
    if l.wartet then
      name = name .. GB.Farbig(GB.GELB, " *")
    end
    local kosten = nil
    if x.kosten > 0 then
      kosten = { kupfer = x.kosten }
      if x.ohne > 0 then
        kosten.vor = T("mindestens")
      end
    end
    local tipp = { T("erkl_" .. tostring(l.art)) }
    if x.ohne > 0 then
      table.insert(tipp, TF("tipp_ohne_preis", x.ohne))
    end
    local frist = nil
    if type(l.frist) == "string" and l.frist ~= "" then
      frist = GB.Datum(l.frist)
    end
    table.insert(zeilen, { liste = l.id, tipp = tipp,
      zellen = { { text = name, farbe = an and GB.GOLD or GB.WEISS }, Wort(l.art), BesitzerText(l.besitzer), ZweckText(l.zweck), #x.posten,
                 x.offen, kosten, frist } })
  end
  local seite = nil
  if zeigeWahl and wahlNr then
    seite = math.floor((wahlNr - 1) / ALLE_ZEILEN) + 1
    zeigeWahl = false
  end
  local mitBudget = ZeichneBudget(e)
  local t = (mitBudget and e.tabelleSchmal) or e.tabelleBreit
  local anders = (mitBudget and e.tabelleBreit) or e.tabelleSchmal
  if e.tabelle ~= t then
    seite = seite or e.tabelle.seite                 -- Wechsel der Fassung: die Seite bleibt
    e.tabelle = t
  end
  anders:Hide()
  t:Show()
  local breite = e.breite
  if mitBudget then
    breite = e.breite - BUDGET_BREITE - ABSTAND
  end
  GB.FuelleKarte(e.alle, { titel = T("alle_listen"), verweis = "", tipp = T("alle_tipp"), breite = breite })
  local wartend = 0
  if type(RH.Liste.BerufsAuftraege) == "function" then
    for _, a in ipairs(RH.Liste.BerufsAuftraege()) do
      if a.stand == "wartet" or a.stand == "gelesen" then
        wartend = wartend + 1
      end
    end
  end
  if wartend > 0 then
    e.berufKnopf.text:SetText(T("bv_knopf") .. " (" .. wartend .. ")")
    e.berufKnopf.tipp = T("bv_knopf_tipp") .. "\n" .. TF("bv_unterwegs", wartend)
  else
    e.berufKnopf.text:SetText(T("bv_knopf"))
    e.berufKnopf.tipp = nil
  end
  GB.WaehleKnopf(e.berufKnopf, berufModus)
  GB.WaehleKnopf(e.plus, neuModus and not berufModus)
  e.plus:Show()
  e.berufKnopf:Show()
  GB.FuelleTabelle(t, zeilen, { seite = seite, leer = T("keine_listen") })
end

-- Die Kaufzeilen dieser Liste aus RH.Kauf.Liste (KaufLage.lua), je Item; ohne Modul leer.
local function KaufZeilen(l)
  local aus = {}
  if type(RH.Kauf) ~= "table" or type(RH.Kauf.Liste) ~= "function" then
    return aus
  end
  local ok, zeilen = pcall(RH.Kauf.Liste, { liste = l.id })
  if ok and type(zeilen) == "table" then
    for i = 1, #zeilen do
      local kz = zeilen[i]
      if type(kz) == "table" and tonumber(kz.item) then
        aus[tonumber(kz.item)] = kz
      end
    end
  end
  return aus
end

local WIRKUNG_FARBE = { kauf = GB.GRUEN, wartet = GB.GELB, fertig = GB.GRUEN, zurueck = GB.GELB, abgleich = GB.GELB, beobachtet = GB.GRAU,
                        kein_bedarf = GB.GRAU, offen = GB.WEISS }

-- Was die Zeile gerade bewirkt (Text, Farbe, Grund). Mit RH.Kauf.Liste aus der Kaufliste, sonst grob aus Normalpreis und Limit.
local function WirkungText(l, p, kz)
  local code, grund = "offen", nil
  if KannSchreiben() and type(RH.Liste.Wirkung) == "function" then
    code, grund = RH.Liste.Wirkung(l, p.zeile, p, kz)
  elseif not p.offen then
    code = "fertig"
  end
  if code == "offen" and p.offen then
    if p.teuer then
      code = "wartet"
    elseif p.bereit then
      code = "kauf"
    elseif l.art == "wunsch" then
      code = "beobachtet"
    end
  end
  local text
  if code == "kein_bedarf" and l.art == "vorrat" and not p.unter then
    text = T("w_vorrat_voll")
  else
    text = T("w_" .. code)
  end
  return GB.Farbig(WIRKUNG_FARBE[code] or GB.WEISS, text), grund
end

-- Zahl eines Felds fuer den Knopf: Stueck als Zahl, Geld im Muenzformat, ohne Wert "-".
local function FeldWert(zz, feld)
  local v = tonumber(zz[feld])
  if GELD[feld] then
    if v and v > 0 then
      return GB.GeldGenau(v)                         -- Limits der Liste: bis aufs Kupfer
    end
    return "-"
  end
  if v then
    return tostring(v)
  end
  return "-"
end

local function KnopfBreite(k)
  local w = nil
  if k.text.GetUnboundedStringWidth then
    w = k.text:GetUnboundedStringWidth()
  elseif k.text.GetStringWidth then
    w = k.text:GetStringWidth()
  end
  return math.max(36, math.floor((tonumber(w) or 40) + 14))
end

local function ZeichneZeile(e, z, p, l, kz)
  local zz = p.zeile or {}
  z.posten = p
  z.icon:SetTexture(GB.ItemIcon(p.item))
  local name, geladen = GB.ItemName(p.item)
  name = GB.Farbig(GB.ItemFarbe(p.item), name)
  if zz.wartet then
    name = name .. GB.Farbig(GB.GELB, " *")
  end
  z.name.text:SetText(name)
  if p.item == auswahlItem then
    z.wahl:Show()
  else
    z.wahl:Hide()
  end
  local schreiben = KannSchreiben() and not zz.vorschau
  if Scharf("zeile", p.item) then
    z.weg.text:SetText(GB.Farbig(GB.ROT, "x?"))
  else
    z.weg.text:SetText("x")
  end
  if schreiben then
    z.weg:Show()
  else
    z.weg:Hide()
  end
  local felder = FELDER[l.art] or FELDER.wagen
  local x = 18
  for i = 1, #z.knoepfe do
    local k = z.knoepfe[i]
    local feld = felder[i]
    if feld then
      k.feld = feld
      local text
      if feld == "notiz" then
        text = T("f_notiz")
        if type(zz.notiz) == "string" and zz.notiz ~= "" then
          text = text .. " *"
        end
      else
        text = TF("f_" .. feld, FeldWert(zz, feld))
      end
      k.text:SetText(text)
      k:SetWidth(KnopfBreite(k))
      k:ClearAllPoints()
      k:SetPoint("TOPLEFT", z, "TOPLEFT", x, -16)
      x = x + KnopfBreite(k) + 4
      k:SetEnabled(schreiben)
      k:Show()
      if bearbeiten and bearbeiten.item == p.item and bearbeiten.feld == feld then
        e.feld:ClearAllPoints()
        e.feld:SetPoint("LEFT", k, "LEFT", 4, 0)
        e.feld:SetWidth(math.max(80, KnopfBreite(k)))
        if e.feld.SetFrameLevel and k.GetFrameLevel then
          e.feld:SetFrameLevel((k:GetFrameLevel() or 1) + 5)
        end
        e.einheit:ClearAllPoints()
        e.einheit:SetPoint("LEFT", e.feld, "RIGHT", 2, 0)
        if GELD[feld] then
          e.einheit:SetText(T("einheit_geld"))
        elseif feld == "notiz" then
          e.einheit:SetText(T("einheit_text"))
        else
          e.einheit:SetText(T("einheit_stueck"))
        end
        e.feld:Show()
        e.einheit:Show()
        z.bearbeitet = true
      end
    else
      k.feld = nil
      k:Hide()
    end
  end
  -- Wirkung unter dem Namen, rechts neben den Feldknoepfen (bei wenig Platz gekuerzt; voll im Tooltip des Namens)
  local wirkung, grund = WirkungText(l, p, kz)
  z.grund = grund
  local teile = { wirkung }
  if (tonumber(zz.unterwegs) or 0) > 0 then
    table.insert(teile, TF("z_unterwegs", tonumber(zz.unterwegs)))
  end
  z.wirkungText = table.concat(teile, "  ·  ")
  z.wirkung:ClearAllPoints()
  z.wirkung:SetPoint("TOPLEFT", z, "TOPLEFT", x + 4, -18)
  z.wirkung:SetWidth(math.max(40, (z.breite or 0) - x - 6))
  z.wirkung:SetText(z.wirkungText)
  -- Spalten wie die Seite: hast (Wagen: gekauft), fehlt, Markt, Kosten (nur bis zum Limit)
  local hast = p.da
  if l.art ~= "wagen" then
    hast = p.da - (tonumber(zz.unterwegs) or 0)
  end
  z.f.hast:SetText(GB.Zahl(hast))
  if p.fehlt > 0 then
    z.f.fehlt:SetText(GB.Farbig(GB.GELB, GB.Zahl(p.fehlt)))
  else
    z.f.fehlt:SetText(GB.Farbig(GB.GRAU, "0"))
  end
  if p.preis then
    z.f.markt:SetText(GB.Geld(p.preis))
  else
    z.f.markt:SetText(GB.Farbig(GB.GRAU, "-"))
  end
  if p.kosten then
    z.f.kosten:SetText(GB.Geld(p.kosten))
  else
    z.f.kosten:SetText(GB.Farbig(GB.GRAU, "-"))
  end
  z:Show()
  return geladen
end

local function ZeichneNeu(e)
  local n = e.neu
  for i = 1, #n.arten do
    GB.WaehleKnopf(n.arten[i], n.arten[i].art == neuArt)
  end
  n.erkl:SetText(T("erkl_" .. neuArt))
  NeuNameVorschlag(e)
  n.zweck.text:SetText(TF("neu_zweck", ZweckText(neuZweck) or "-"))
  if neuFuer == "account" then
    n.fuer.text:SetText(TF("neu_fuer", T("konto")))
  else
    n.fuer.text:SetText(TF("neu_fuer", BesitzerText(neuFuer)))
  end
  if meldung then
    n.meldung:SetText(GB.Farbig(meldung.farbe, meldung.text))
  else
    n.meldung:SetText("")
  end
  if KannSchreiben() then
    n.anlegen:SetEnabled(true)
  else
    n.anlegen:SetEnabled(false)
    n.meldung:SetText(GB.Farbig(GB.GELB, T("ohne_edit")))
  end
  GB.FuelleKarte(e.karte, { titel = T("neu_titel"), verweis = "", tipp = T("neu_hinweis") })
  e.rechts:Hide()
  e.bv:Hide()
  n:Show()
end

-- "Fuer Beruf leveln einkaufen" zeichnen (S4): Vorschau aus dem Paket berufVorlage, Stand des letzten Auftrags.
local function BerufStand(sicht)
  if type(RH.Liste.BerufsAuftraege) ~= "function" then
    return nil
  end
  local a = RH.Liste.BerufsAuftraege()[1]
  if not a then
    return nil
  end
  if a.stand == "wartet" then
    return GB.Farbig(GB.GELB, T("bv_wartet"))
  elseif a.stand == "gelesen" then
    return GB.Farbig(GB.GRAU, T("bv_gelesen"))
  elseif a.stand == "angelegt" then
    local l = sicht and sicht.listen and sicht.listen[a.l]
    if l then
      return GB.Farbig(GB.GRUEN, TF("bv_angelegt", ListenName(l)))
    end
    return GB.Farbig(GB.GRUEN, TF("bv_angelegt_kommt", tonumber(a.bis) or 0))
  end
  if a.f == "alt" then
    return GB.Farbig(GB.GRAU, T("bv_f_alt"))   -- keine Antwort mehr im Export (berufVorlage.ag): kein Fehler, nur nicht mehr zu sehen
  end
  local text = texte["bv_f_" .. tostring(a.f)] or DE["bv_f_" .. tostring(a.f)] or T("bv_f_fehler")
  return GB.Farbig(GB.ROT, text)
end

-- Zeilen der Schritt-Tabelle; bis: nur Schritte, die unter diesem Skill beginnen (Gold-Budget).
local function SchrittZeilen(w, bis)
  local zeilen = {}
  local ss = Schritte(w and w.s)
  for i = 1, #ss do
    local x = ss[i]
    if not bis or x.v < bis then
      local spanne = x.v .. "–" .. x.b
      local lern = nil
      if x.l == 1 or x.l == 2 then
        lern = T("bv_lernen_" .. x.l)
      end
      local rezept
      local tipp = nil
      if x.rest then
        rezept = TF("bv_rest", math.max(1, (tonumber(w.n) or #ss) - (#ss - 1)))
        tipp = T("bv_rest_tipp")
      elseif x.zauber then
        rezept = ZauberName(x.zauber)
      else
        rezept = { item = x.item }
      end
      table.insert(zeilen, { zellen = { spanne, rezept, x.a, lern }, tipp = tipp, item = x.item })
    end
  end
  return zeilen
end

local function ZeichneBeruf(e, sicht)
  local n = e.bv
  e.rechts:Hide()
  e.neu:Hide()
  e.weg:Hide()
  n:Show()
  GB.FuelleKarte(e.karte, { titel = T("bv_titel"), verweis = "", tipp = T("bv_tipp") })
  local d = BerufDaten()
  local paare = BerufPaare(d)
  local x = BerufPaar(paare)
  local gold = berufZiel == "gold"
  for i = 1, #n.ziele do
    GB.WaehleKnopf(n.ziele[i], n.ziele[i].ziel == berufZiel)
  end
  if gold then
    n.budget:Show()
    n.budgetEinheit:Show()
  else
    n.budget:Hide()
    n.budgetEinheit:Hide()
  end
  local z = { "", "", "" }
  local zeilen = {}
  local fuss = nil
  -- alle Paare auf einmal (hoechstens BV_PAARE, drei je Reihe), das gewaehlte golden; der Name so kurz, dass die Zeile passt
  local mehr = (tonumber(d and d.pn) or #paare) - math.min(#paare, BV_PAARE)
  for i = 1, BV_PAARE do
    local k = n.paare[i]
    local p = paare[i]
    if p then
      local beruf, skill = BerufName(p.b), tonumber(p.r) or 0
      local platz = math.floor((n.paarBreite - 16) / 6.5) - Zeichen(TF("bv_wahl", "", beruf, skill))
      k.text:SetText(TF("bv_wahl", Kuerze(string.match(p.c, "^(.*)%-[^%-]*$") or p.c, math.max(4, platz)), beruf, skill))
      k.schluessel = PaarSchluessel(p)
      local tipp = BesitzerText(p.c) .. " · " .. beruf .. " " .. skill .. "\n" .. T("bv_wahl_tipp")
      if mehr > 0 then
        tipp = tipp .. "\n" .. TF("bv_mehr_paare", mehr)
      end
      k.tipp = tipp
      GB.WaehleKnopf(k, p == x)
      k:Show()
    else
      k.schluessel, k.tipp = nil, nil
      k:Hide()
    end
  end
  local reihen = math.max(1, math.ceil(math.min(#paare, BV_PAARE) / BV_JE_REIHE))
  if n.reihen ~= reihen then
    LageBeruf(n, reihen)
  end
  if not x then
    z[1] = GB.Farbig(GB.GRAU, T("bv_leer"))
    fuss = nil
  else
    local w = BerufVorlage(x, gold and "300" or berufZiel)
    local bis = w and tonumber(w.b) or 0              -- bis hier zaehlen die Raenge (beim Gold-Budget: so weit es reicht)
    if not w then
      z[1] = GB.Farbig(GB.GRAU, T("bv_gold_ohne_kurve"))
    elseif gold then
      local budget = RH.Liste.LiesGeld and RH.Liste.LiesGeld(n.budget:GetText() or "")
      local gv = tonumber(d.gv)
      if not budget or budget <= 0 then
        z[1] = GB.Farbig(GB.GRAU, T("bv_budget_leer"))
      elseif gv and gv <= 0 then
        z[1] = GB.Farbig(GB.ROT, TF("bv_gold_fehlt", GB.Geld(math.max(0, gv))))
      else
        if gv and budget > gv then
          z[2] = GB.Farbig(GB.GELB, TF("bv_gold_mehr", GB.Geld(gv), GB.Geld(gv)))
          budget = gv
        end
        local skill, ganz = Reicht(x.ku, budget, x.r)
        if not skill then
          z[1] = T("bv_gold_ohne_kurve")
        elseif ganz then
          z[1] = TF("bv_gold_ganz", GB.Geld(budget), GB.Geld(tonumber(w.k) or 0))
          zeilen = SchrittZeilen(w)
        elseif skill <= (tonumber(x.r) or 0) then
          z[1] = GB.Farbig(GB.GELB, TF("bv_gold_nichts", GB.Geld(budget)))
          bis = 0
        else
          z[1] = TF("bv_gold_reicht", GB.Geld(budget), skill)
          zeilen = SchrittZeilen(w, skill)
          bis = skill
        end
      end
    else
      z[1] = TF("bv_kosten", tonumber(x.r) or 0, tonumber(w.b) or 0, GB.Geld(tonumber(w.k) or 0), GB.Geld(tonumber(w.kg) or 0),
                GB.Geld(tonumber(w.ks) or 0)) .. "  ·  " .. TF("bv_weg", tonumber(w.n) or 0, tonumber(w.h) or 0)
      if (tonumber(w.r) or 0) > 0 then
        z[2] = TF("bv_rueck", GB.Geld(tonumber(w.r)))
        if (tonumber(w.ru) or 0) > 0 then
          z[2] = z[2] .. "  ·  " .. GB.Farbig(GB.GELB, TF("bv_unsicher", tonumber(w.ru)))
        end
      end
      local teile = {}
      if (tonumber(w.oa) or 0) > 0 then
        table.insert(teile, GB.Farbig(GB.GELB, TF("bv_ohne_angebot", w.oa)))
      end
      if (tonumber(w.lu) or 0) > 0 then
        table.insert(teile, GB.Farbig(GB.GELB, TF("bv_luecken", w.lu)))
      end
      if (tonumber(w.re) or 0) > 0 then
        table.insert(teile, TF("bv_rezepte", w.re, GB.Geld(tonumber(w.rk) or 0)))
      end
      z[3] = table.concat(teile, "  ·  ")
      zeilen = SchrittZeilen(w)
    end
    fuss = RangFuss(x, bis)
    if fuss then
      -- Rangkosten fehlen in den Daten: in Zeile 3, sonst 2, sonst hinter die Raenge im Fuss. Passt es dort nicht (drei Raenge
      -- oder die Warnung zur Stufe), stehen Raenge und Hinweis knapp (RangFuss kurz, bv_lehrer_k) - der Hinweis ist immer sichtbar.
      local notiz = GB.Farbig(GB.GRAU, T("bv_lehrer"))
      local platz = math.floor(n.zeilenBreite / 6.5)
      local fussPlatz = math.floor((n.tabelle.breite - 70) / 6.5)
      local gesetzt = false
      for _, i in ipairs({ 3, 2 }) do
        local neu = (z[i] == "" and "" or (z[i] .. "  ·  ")) .. notiz
        if not gesetzt and Zeichen(neu) <= platz then
          z[i] = neu
          gesetzt = true
        end
      end
      if not gesetzt and Zeichen(fuss .. "  ·  " .. notiz) <= fussPlatz then
        fuss = fuss .. "  ·  " .. notiz
      elseif not gesetzt then
        local kurzNotiz = T("bv_lehrer_k")
        local _, roh, farbe = RangFuss(x, bis, true)
        roh = Kuerze(roh, fussPlatz - Zeichen(kurzNotiz) - 5)
        fuss = GB.Farbig(farbe, roh) .. "  ·  " .. GB.Farbig(GB.GRAU, kurzNotiz)
      end
    end
  end
  for i = 1, 3 do
    n.zeilen[i]:SetText(z[i])
  end
  local geladen = GB.FuelleTabelle(n.tabelle, zeilen, { leer = "", fuss = fuss })
  local schreiben = KannSchreiben() and type(RH.Liste.BerufsAuftrag) == "function"
  n.anlegen:SetEnabled(schreiben and x ~= nil)
  if not schreiben then
    n.stand:SetText(GB.Farbig(GB.GELB, T("ohne_edit")))
  elseif meldung then
    n.stand:SetText(GB.Farbig(meldung.farbe, meldung.text))
  else
    n.stand:SetText(BerufStand(sicht) or "")
  end
  return geladen ~= false
end

-- Der Weg einer Berufsliste (Paket berufVorlage.lw) als Knopf im Listenkopf; die Schritte stehen im Tooltip.
local function ZeichneWeg(e, l)
  local d = BerufDaten()
  local w = d and type(d.lw) == "table" and d.lw[l.id]
  if type(w) ~= "table" then
    e.weg:Hide()
    return false
  end
  local tipp = { TF("det_weg_titel", tonumber(w.v) or 0, tonumber(w.b) or 0) }
  if w.f then
    e.weg.text:SetText(T("det_weg_fertig"))
  else
    e.weg.text:SetText(TF("det_weg", tonumber(w.n) or 0))
    local ss = Schritte(w.s)
    for i = 1, #ss do
      local x = ss[i]
      if x.rest then
        table.insert(tipp, TF("bv_schritt", x.v, x.b, x.a, TF("bv_rest", math.max(1, (tonumber(w.n) or #ss) - (#ss - 1)))))
      else
        table.insert(tipp, SchrittText(x))
      end
    end
  end
  table.insert(tipp, GB.Farbig(GB.GRAU, T("det_weg_tipp")))
  table.insert(tipp, GB.Farbig(GB.GRAU, T("bv_lehrer")))
  e.weg.tipp = tipp
  e.weg:Show()
  return true
end

local function ZeichneRechts(e, x, sicht)
  local l = x.l
  e.neu:Hide()
  e.bv:Hide()
  e.rechts:Show()
  GB.FuelleKarte(e.karte, { titel = ListenName(l), verweis = Wort(l.art), tipp = T("erkl_" .. tostring(l.art)) })
  local alleGeladen = true
  -- Kopf: Zurueck (nach einem Sprung), Besitzer/Frist/Zweck, Erledigt/Liste loeschen
  local kannZurueck = herkunft ~= nil and type(RH.Grob) == "table" and type(RH.Grob.Zurueck) == "function"
  e.info:ClearAllPoints()
  if kannZurueck then
    local von = type(herkunft.von) == "string" and herkunft.von or ""
    if von == "" or string.find(von, "kauf") then
      e.zurueck.text:SetText(T("zurueck_kauf"))
    else
      e.zurueck.text:SetText(T("zurueck"))
    end
    e.zurueck:Show()
    e.info:SetPoint("TOPLEFT", e.rechts, "TOPLEFT", 156, -3)
  else
    e.zurueck:Hide()
    e.info:SetPoint("TOPLEFT", e.rechts, "TOPLEFT", 0, -3)
  end
  local schreiben = KannSchreiben()
  e.loeschen.text:SetText(Scharf("loeschen", l.id) and GB.Farbig(GB.ROT, T("sicher")) or T("loeschen"))
  if schreiben then
    e.loeschen:Show()
  else
    e.loeschen:Hide()
  end
  if schreiben and l.art == "wagen" then
    e.abschluss.text:SetText(Scharf("abschliessen", l.id) and GB.Farbig(GB.ROT, T("sicher")) or T("abschliessen"))
    e.abschluss:Show()
  else
    e.abschluss:Hide()
  end
  local teile = { BesitzerText(l.besitzer) }
  if type(l.frist) == "string" and l.frist ~= "" then
    table.insert(teile, TF("det_frist", GB.Datum(l.frist)))
  end
  if ZweckText(l.zweck) then
    table.insert(teile, TF("det_zweck", ZweckText(l.zweck)))
  end
  -- Gold-Budget eines Vorhabens (Berufsliste "fuer x Gold", Seite Listen > Beruf leveln): Felder budget und ausgegeben (Kupfer) im
  -- Listenblock, gerechnet von listen.budget_export; fehlen sie, steht nichts da
  local budget = tonumber(l.budget)
  if budget and budget > 0 then
    local aus = math.max(0, tonumber(l.ausgegeben) or 0)
    local frei = budget - aus
    local freiText = frei < 0 and GB.Farbig(GB.ROT, "-" .. GB.Geld(-frei)) or GB.Farbig(frei == 0 and GB.GELB or GB.GRUEN, GB.Geld(frei))
    table.insert(teile, TF("det_budget", GB.Geld(budget), GB.Geld(aus), freiText))
  end
  if l.fuer ~= nil and sicht and sicht.listen and sicht.listen[l.fuer] then
    table.insert(teile, TF("det_fuer", ListenName(sicht.listen[l.fuer])))
  end
  if l.wartet then
    table.insert(teile, GB.Farbig(GB.GELB, T("det_wartet")))
  end
  e.info:SetText(table.concat(teile, "  ·  "))
  -- Weg einer Berufsliste: der Knopf steht links neben Erledigt, die Zeile wird dafuer schmaler
  local links = (kannZurueck and 156) or 0
  if ZeichneWeg(e, l) then
    e.info:SetWidth(e.innenBreite - links - (96 + 4 + 80 + 4) - 124 - 6)
  else
    e.info:SetWidth(e.innenBreite - 150 - 190)
  end
  -- Feld fuer neue Items
  for _, f in ipairs({ e.item, e.menge, e.limit, e.dazu }) do
    if schreiben then
      f:Show()
    else
      f:Hide()
    end
  end
  if schreiben then
    e.mengeEinheit:Show()
    e.limitEinheit:Show()
  else
    e.mengeEinheit:Hide()
    e.limitEinheit:Hide()
  end
  -- aus der Itemsuche ("+ Liste"): das Item steht im Feld, Limit vorgeschlagen; gespeichert wird erst mit Enter/Hinzufuegen
  if eintragen and neuItem and schreiben then
    eintragen = false
    local name = GB.ItemName(neuItem)
    e.item:SetText(name)
    if (e.limit:GetText() or "") == "" then
      local v = RH.Liste.Vorschlagspreis(neuItem, l.art)
      if v and v > 0 then
        e.limit:SetText(RH.GoldGenau(v))                -- Eingabefeld: Buchstaben, genau
      end
    end
    Melde(TF("item_erkannt", name), GB.WEISS)
  end
  if not schreiben then
    e.meldung:SetText(GB.Farbig(GB.GELB, T("ohne_edit")))
  elseif meldung then
    e.meldung:SetText(GB.Farbig(meldung.farbe, meldung.text))
  else
    local wartet = tonumber(sicht and sicht.wartet) or 0
    if wartet > 0 then
      e.meldung:SetText(GB.Farbig(GB.GRAU, T("add_hinweis")) .. "  " .. GB.Farbig(GB.GELB, TF("warten", wartet)))
    else
      e.meldung:SetText(GB.Farbig(GB.GRAU, T("add_hinweis")))
    end
  end
  -- Spaltenkoepfe: beim Wagen zaehlt "gekauft", sonst "hast"
  if l.art == "wagen" then
    e.kopf.f.hast:SetText(T("sp_gekauft"))
  else
    e.kopf.f.hast:SetText(T("sp_hast"))
  end
  -- Zeilen; nach einem Sprung oder Hinzufuegen die Seite mit der markierten Zeile
  if springen and auswahlItem then
    for i = 1, #x.posten do
      if x.posten[i].item == auswahlItem then
        blatt.zeilen = math.floor((i - 1) / ED_ZEILEN) + 1
      end
    end
  end
  springen = false
  local kauf = KaufZeilen(l)
  local ab = Seite(e.zeilenBlaettern, "zeilen", #x.posten, ED_ZEILEN)
  local bearbeitetSichtbar = false
  for i = 1, ED_ZEILEN do
    local z = e.zeilen[i]
    local p = x.posten[ab + i]
    z.bearbeitet = false
    if p then
      if not ZeichneZeile(e, z, p, l, kauf[p.item]) then
        alleGeladen = false
      end
      bearbeitetSichtbar = bearbeitetSichtbar or z.bearbeitet
    else
      z.posten = nil
      z:Hide()
    end
  end
  if bearbeiten and not bearbeitetSichtbar then
    BearbeitenEnde()
  end
  if #x.posten == 0 then
    e.leer:SetText(T("add_hinweis"))
    e.leer:Show()
    e.kopf:Hide()
  else
    e.leer:Hide()
    e.kopf:Show()
  end
  return alleGeladen
end

local function ZeichneEditor(p)
  local e = p.editor
  local alle, sicht = Sammle()
  ZeichneKacheln(e, alle)
  local x = nil
  if not neuModus and not berufModus and #alle > 0 then
    for i = 1, #alle do
      if alle[i].l.id == gewaehlt then
        x = alle[i]
      end
    end
    if not x then
      -- Liste weg (abgeschlossen, geloescht) oder noch keine gewaehlt: die erste in der Reihenfolge Vorrat, Wagen, Wunsch (wie bisher)
      for _, art in ipairs({ "vorrat", "wagen", "wunsch" }) do
        for j = 1, #alle do
          if not x and alle[j].l.art == art then
            x = alle[j]
          end
        end
      end
      x = x or alle[1]
      gewaehlt = x.l.id
      zeigeWahl = true
    end
  end
  ZeichneAlle(e, alle)
  if berufModus then
    return ZeichneBeruf(e, sicht)
  end
  if not x then
    if not neuModus then
      Melde(T("keine_listen"), GB.GRAU)
    end
    ZeichneNeu(e)
    return true
  end
  return ZeichneRechts(e, x, sicht)
end

-- Die Klasse so, wie die Daten sie nennen: Uebersetzung des Clients, sonst die Kennung selbst.
local function KlasseText(k)
  if type(k) ~= "string" or k == "" then
    return GB.Farbig(GB.GRAU, "-")
  end
  local namen = LOCALIZED_CLASS_NAMES_MALE
  if type(namen) == "table" and type(namen[k]) == "string" then
    return namen[k]
  end
  return k
end

-- Alle bekannten Charaktere: RobsHandelDB.bestand (Bestand.lua), dazu die des Pakets, die dort fehlen.
local function Charaktere()
  local aus, schon = {}, {}
  local ich = RH.Name()
  local db = RobsHandelDB
  local bestand = type(db) == "table" and type(db.bestand) == "table" and db.bestand or {}
  for name, z in pairs(bestand) do
    if type(name) == "string" and type(z) == "table" then
      local ident = type(z.ident) == "table" and z.ident or {}
      local c = { name = name, realm = z.realm, stufe = tonumber(ident.s), klasse = ident.k, gilde = ident.g, rasse = ident.r,
                  fraktion = ident.f, zeiten = {}, zuletzt = 0 }
      if type(z.gold) == "table" then
        c.gold = tonumber(z.gold.k)
      end
      for i = 1, #TEILE do
        local t = type(z[TEILE[i]]) == "table" and tonumber(z[TEILE[i]].zeit) or nil
        if t then
          c.zeiten[TEILE[i]] = t
          c.zuletzt = math.max(c.zuletzt, t)
        end
      end
      c.ich = name == ich
      table.insert(aus, c)
      schon[name] = true
    end
  end
  local paket = GB.Daten("charaktere")
  if type(paket) == "table" then
    local nach = {}
    for i = 1, #aus do
      nach[aus[i].name] = aus[i]
    end
    for i = 1, #paket do
      local x = paket[i]
      if type(x) == "table" and type(x.s) == "string" then
        local name = string.match(x.s, "^([^%-]+)%-") or x.s
        local realm = string.match(x.s, "^[^%-]+%-(.+)$")
        local berufe = (type(x.b) == "table" and #x.b > 0 and x.b) or nil     -- Runde 2: Berufe laut Companion
        if not schon[name] then
          schon[name] = true
          local c = { name = name, realm = realm, klasse = x.k, zeiten = {}, zuletzt = 0, nurPaket = true, ich = name == ich, berufe = berufe }
          table.insert(aus, c)
          nach[name] = c
        elseif nach[name] and nach[name].berufe == nil then
          nach[name].berufe = berufe
        end
      end
    end
  end
  table.sort(aus, function(a, b)
    if a.ich ~= b.ich then
      return a.ich
    end
    if a.zuletzt ~= b.zuletzt then
      return a.zuletzt > b.zuletzt
    end
    return a.name < b.name
  end)
  return aus
end

-- Berufe eines Charakters (Paket charaktere[].b, Runde 2): Zelle mit Symbol und Stufe (Hauptberufe zuerst, hoechstens BERUF_ZELLE),
-- Tooltipzeilen mit Name, Stufe/Hoechststufe und "von Hand". Ohne Berufe: nil, {}.
local NEBENBERUF = { cooking = true, fishing = true, first_aid = true }
local BERUF_ZELLE = 3
local function BerufeText(berufe)
  if type(berufe) ~= "table" then
    return nil, {}
  end
  local liste = {}
  for i = 1, #berufe do
    local b = berufe[i]
    if type(b) == "table" and type(b.n) == "string" and b.n ~= "" then
      local k = string.gsub(string.lower(b.n), "[^%a]+", "_")
      table.insert(liste, { k = k, s = tonumber(b.s) or 0, m = tonumber(b.m), h = tonumber(b.h) == 1, neben = NEBENBERUF[k] or false })
    end
  end
  table.sort(liste, function(a, b)
    if a.neben ~= b.neben then
      return not a.neben
    end
    if a.s ~= b.s then
      return a.s > b.s
    end
    return a.k < b.k
  end)
  local teile, tipp = {}, {}
  for i = 1, #liste do
    local b = liste[i]
    local name = T("beruf_" .. b.k)
    if name == "beruf_" .. b.k then
      name = string.gsub(b.k, "_", " ")
    end
    local zeile
    if b.m then
      zeile = TF("beruf_stufe", name, b.s, b.m)
    else
      zeile = TF("beruf_stufe_offen", name, b.s)
    end
    if b.h then
      zeile = zeile .. GB.Farbig(GB.GELB, " (" .. T("von_hand") .. ")")
    end
    table.insert(tipp, zeile)
    if i <= BERUF_ZELLE then
      local sym = (type(GB.Sym) == "function" and GB.Sym("beruf_" .. b.k, 0)) or ""
      if sym == "" then
        sym = string.sub(b.k, 1, 3) .. " "              -- Beruf ohne Symbol: die ersten Buchstaben der (ASCII-)Kennung
      end
      local stufe = tostring(b.s)
      if b.h then
        stufe = GB.Farbig(GB.GELB, stufe)              -- von Hand gesetzt: gelb, Wort im Tooltip
      end
      table.insert(teile, sym .. stufe)
    end
  end
  if #teile == 0 then
    return nil, tipp
  end
  local text = table.concat(teile, " ")
  if #liste > BERUF_ZELLE then
    text = text .. GB.Farbig(GB.GRAU, " +" .. tostring(#liste - BERUF_ZELLE))
  end
  return text, tipp
end

local function ZeichneCharaktere(r)
  local alle = Charaktere()
  local sicht = nil
  if type(RH.ListenSicht) == "function" then
    local ok, s = pcall(RH.ListenSicht)
    if ok and type(s) == "table" then
      sicht = s
    end
  end
  local zeilen = {}
  for i = 1, #alle do
    local c = alle[i]
    local name = c.name
    if c.ich then
      name = GB.Farbig(GB.GOLD, name) .. " " .. GB.Farbig(GB.GRAU, T("du"))
    elseif c.nurPaket then
      name = GB.Farbig(GB.GRAU, name)
    end
    local gesehen = nil
    if c.ich then
      gesehen = { text = T("jetzt"), farbe = GB.GRUEN }
    elseif c.zuletzt > 0 then
      gesehen = GB.Wann(c.zuletzt)
    end
    local schluessel = c.name .. "-" .. tostring(c.realm or "")
    local profil = nil
    if sicht and KannSchreiben() and type(RH.Liste.Profil) == "function" then
      local ok, l = pcall(RH.Liste.Profil, sicht, schluessel, nil)
      profil = ok and l or nil
    end
    local tipp = { GB.Farbig(GB.GOLD, c.name) }
    if c.realm and c.realm ~= "" then
      table.insert(tipp, c.realm)
    end
    if type(c.gilde) == "string" and c.gilde ~= "" then
      table.insert(tipp, TF("tipp_gilde", c.gilde))
    end
    if c.nurPaket then
      table.insert(tipp, GB.Farbig(GB.GRAU, T("nur_paket")))
    else
      table.insert(tipp, GB.Farbig(GB.GOLD, T("tipp_erfasst")))
      for j = 1, #TEILE do
        local zeit = c.zeiten[TEILE[j]]
        if zeit then
          table.insert(tipp, T("teil_" .. TEILE[j]) .. ": " .. GB.Wann(zeit))
        end
      end
    end
    local berufe, berufTipp = BerufeText(c.berufe)
    if #berufTipp > 0 then
      table.insert(tipp, GB.Farbig(GB.GOLD, T("tipp_berufe")))
      for j = 1, #berufTipp do
        table.insert(tipp, berufTipp[j])
      end
    end
    table.insert(tipp, GB.Farbig(GB.GRAU, T("tipp_profil")))
    table.insert(zeilen, { schluessel = schluessel, tipp = tipp,
      zellen = { name, c.realm, KlasseText(c.klasse), c.rasse, c.fraktion, c.stufe, c.gold, gesehen, berufe,
                 { wort = profil and T("profil_oeffnen") or T("profil_anlegen"), farbe = profil and GB.WEISS or GB.GOLD } } })
  end
  GB.FuelleKarte(r.karte, { titel = T("chars"), verweis = TF("chars_info", #alle), tipp = T("chars_hinweis") })
  return GB.FuelleTabelle(r.tabelle, zeilen, { leer = T("chars_leer") })
end

-- ---------------------------------------------------------------------------
-- Ziel (Welle 4): die gespeicherten Ziele, gerechnet vom Companion (Paket listenZiele)
-- ---------------------------------------------------------------------------

local function ZielZeile(x, sicht)
  local tipp = {}
  local l = sicht and sicht.listen and sicht.listen[x.l]
  if l then
    table.insert(tipp, TF("tipp_liste", ListenName(l)))
  end
  if (tonumber(x.h) or 0) > 0 then
    table.insert(tipp, TF("tipp_herstellungen", tonumber(x.h)))
  end
  if (tonumber(x.zk) or 0) > 0 then
    table.insert(tipp, TF("tipp_zukauf", GB.Geld(tonumber(x.zk))))
  end
  if (tonumber(x.zu) or 0) > 0 then
    table.insert(tipp, TF("tipp_zutaten", tonumber(x.zu)))
  end
  local ohne = tonumber(x.oa) or 0
  if ohne > 0 then
    table.insert(tipp, GB.Farbig(GB.GELB, TF("tipp_ohne_angebot", ohne)))
  end
  if x.kann == nil then
    table.insert(tipp, GB.Farbig(GB.GELB, T("tipp_kein_rezept")))
  elseif tonumber(x.kann) == 0 then
    table.insert(tipp, GB.Farbig(GB.GELB, T("tipp_kann_nicht")))
  end
  local billiger = tonumber(x.fb) == 1
  if billiger then
    table.insert(tipp, GB.Farbig(GB.GRUEN, T("tipp_fertig_billiger")))
  end
  local schwelle = nil
  if (tonumber(x.vs) or 0) > 0 then
    schwelle = TF("tipp_schwelle", GB.GeldGenau(tonumber(x.vs)))   -- Mindest-Verkaufspreis: danach handelt Rob, genau
    table.insert(tipp, schwelle)
  end
  local tage = nil
  if (tonumber(x.vt) or 0) > 0 then
    tage = TF("tipp_tage", tonumber(x.vt))
    table.insert(tipp, tage)
  end
  local k, zk, f = tonumber(x.k), tonumber(x.zk) or 0, tonumber(x.f)
  local kosten = nil
  if k then
    kosten = { kupfer = k }
    if ohne > 0 then
      kosten.vor, kosten.farbe = T("mindestens"), GB.GELB             -- Zutaten ohne genug Angebot: Kosten unvollstaendig
    end
  end
  local fertig = nil
  if f then
    fertig = { kupfer = f, farbe = billiger and GB.GRUEN or nil }
  end
  local gewinn, erloes = nil, nil
  local vg = tonumber(x.vg)
  if x.art == "v" and vg then
    gewinn = { kupfer = vg, farbe = (vg > 0 and GB.GRUEN) or GB.ROT }   -- Vorzeichen: Farbe in der Zelle, "+" in der Kachel
    erloes = vg + (k or 0)
  end
  local art = T("ziel_h")
  if x.art == "v" then
    art = T("ziel_v")
  end
  local s = tonumber(x.s) or 0
  -- Kacheln des gewaehlten Ziels wie die Seite: Zutaten kaufen, Eigene Zutaten, Fertig kaufen, Erloes erwartet, Potenzial (erwartet, kein realisierter Gewinn)
  local kacheln = {
    { titel = T("kz_zutaten"), wert = GB.Geld(zk), klein = TF("tipp_zutaten", tonumber(x.zu) or 0), farbe = (ohne > 0 and "gelb") or nil,
      tipp = (ohne > 0 and TF("tipp_ohne_angebot", ohne)) or nil },
    { titel = T("kz_eigene"), wert = GB.Geld(math.max(0, (k or 0) - zk)), klein = TF("kz_herstellungen", s), tipp = T("ziel_hinweis") },
    { titel = T("sp_fertig"), wert = (f and GB.Geld(f)) or "-", klein = (billiger and T("tipp_fertig_billiger")) or nil,
      farbe = (billiger and "gruen") or nil },
    { titel = T("kz_erloes"), wert = (erloes and GB.Geld(erloes)) or "-", klein = tage },
    { titel = T("sp_gewinn"), wert = (gewinn and (((vg > 0 and "+") or "") .. GB.Geld(vg))) or "-", klein = schwelle,
      farbe = (gewinn and ((vg > 0 and "gruen") or "rot")) or nil },
  }
  return { item = tonumber(x.id), liste = x.l, tipp = tipp, kacheln = kacheln, art = art, s = s,
           zellen = { { item = tonumber(x.id), name = x.name }, tostring(s) .. "x " .. art, kosten, fertig, gewinn } }
end

-- Zutaten eines Ziels aus listenZiele[].t (Runde 2): Bedarf, frei, fehlt, Markt, Limit, Kosten, Weg wie die Seite Listen › Ziel.
local function ZeichneZielTeile(r, wahl)
  r.zutatTabelleOhne:Hide()
  r.zutatTabelle = r.zutatTabelleT
  r.zutatTabelle:Show()
  local zutaten = {}
  for i = 1, #wahl.teile do
    local t = wahl.teile[i]
    local id = type(t) == "table" and tonumber(t.id)
    if id then
      local b, fr, fe = tonumber(t.b) or 0, tonumber(t.fr) or 0, tonumber(t.fe) or 0
      local m, li, k = tonumber(t.m), tonumber(t.li), tonumber(t.k)
      local tipp = { TF("tipp_bedarf", b, fr, fe) }
      local kosten = nil
      if k then
        kosten = { kupfer = k }
        if m and fe > 0 then
          table.insert(tipp, TF("tipp_kosten", fe, GB.Geld(m), GB.Geld(k)))
        end
      elseif fe > 0 then
        table.insert(tipp, GB.Farbig(GB.GELB, T("tipp_nicht_ganz")))
      end
      local weg = (type(t.w) == "string" and t.w ~= "" and t.w) or "kaufen"
      local wegText = T("weg_" .. weg)                  -- unbekannter Weg: T gibt die Kennung "weg_..." zurueck
      if wegText == "weg_" .. weg then
        wegText = weg
      end
      table.insert(zutaten, { item = id, tipp = tipp,
        zellen = { { item = id }, b, fr, fe, m, li, kosten, wegText } })
    end
  end
  GB.FuelleKarte(r.zutaten, { titel = T("zutaten_titel"), verweis = GB.ItemName(wahl.item, wahl.zellen[1].name), tipp = T("zutaten_hinweis_t") })
  return GB.FuelleTabelle(r.zutatTabelle, zutaten, { leer = T("zutaten_leer") })
end

local function ZeichneZiel(r)
  local liste = GB.Daten("listenZiele")
  local listen, sicht = Sammle()
  local ziele = {}
  if type(liste) == "table" then
    for i = 1, #liste do
      local x = liste[i]
      if type(x) == "table" and tonumber(x.id) then
        local z = ZielZeile(x, sicht)
        -- Runde 2: Zutaten wie die Seite (Bedarf, frei, fehlt, ..., Weg) aus luecken.ziel_teile; fehlt t, bleiben die Wagenzeilen
        local t = x.t
        if type(t) == "table" and #t > 0 then
          z.teile = t
        end
        table.insert(ziele, z)
      end
    end
  end
  -- gewaehlt: das angeklickte Ziel, sonst das erste
  local wahl = nil
  for i = 1, #ziele do
    if zielWahl ~= nil and (ziele[i].liste == zielWahl or ziele[i].item == zielWahl) then
      wahl = ziele[i]
    end
  end
  wahl = wahl or ziele[1]
  if wahl then
    wahl.zellen[2] = { text = wahl.zellen[2], farbe = GB.GOLD }
  end
  GB.FuelleKarte(r.karte, { titel = T("ziel_titel"), verweis = (#ziele > 0 and TF("ziel_info", #ziele)) or "", tipp = T("ziel_hinweis") })
  local alle = GB.FuelleTabelle(r.tabelle, ziele, { leer = T("ziel_leer") })
  if not wahl then
    GB.FuelleKachelReihe(r.reihe1, {})
    GB.FuelleKarte(r.zutaten, nil)
    return alle
  end
  GB.FuelleKachelReihe(r.reihe1, wahl.kacheln, { breite = r.breite })
  if wahl.teile then
    return ZeichneZielTeile(r, wahl) and alle
  end
  r.zutatTabelleT:Hide()
  r.zutatTabelle = r.zutatTabelleOhne
  r.zutatTabelle:Show()
  -- Zutaten: die Zeilen des Wagens dieses Ziels (Liste x.l)
  local zutaten = {}
  for i = 1, #listen do
    if listen[i].l.id == wahl.liste then
      for j = 1, #listen[i].posten do
        local p = listen[i].posten[j]
        local tipp = {}
        if p.kosten then
          table.insert(tipp, TF("tipp_kosten", p.fehlt, GB.Geld(p.preis), GB.Geld(p.kosten)))
        end
        table.insert(zutaten, { tipp = tipp, zellen = { { item = p.item }, p.fehlt, p.preis, (p.grenze > 0 and p.grenze) or nil, p.kosten } })
      end
    end
  end
  GB.FuelleKarte(r.zutaten, { titel = T("zutaten_titel"), verweis = GB.ItemName(wahl.item, wahl.zellen[1].name), tipp = T("zutaten_hinweis") })
  local da = GB.FuelleTabelle(r.zutatTabelle, zutaten, { leer = T("zutaten_leer") })
  return alle and da
end

-- ---------------------------------------------------------------------------
-- Itemsuche (Welle 4): Name enthaelt den Suchtext (gross/klein egal), nur unter den Items, die das Addon aus Listen und Paket kennt
-- ---------------------------------------------------------------------------

local function Merke(liste, nach, item, name)
  item = tonumber(item)
  if not item or item <= 0 then
    return
  end
  local e = nach[item]
  if not e then
    e = { item = item }
    nach[item] = e
    table.insert(liste, e)
  end
  if not e.name and type(name) == "string" and name ~= "" then
    e.name = name
  end
end

-- Alle bekannten Items mit Namen aus dem Paket (falls dort einer steht); einmal je Paket und Listenstand.
local function Kandidaten(sicht)
  local db = RobsHandelDB
  local schluessel = tostring(GB.Daten("erzeugt")) .. "|" .. tostring(type(db) == "table" and db.nr or 0)
  if kandidaten and kandidaten.schluessel == schluessel then
    return kandidaten
  end
  local liste, nach = {}, {}
  for i = 1, #((sicht and sicht.zeilen) or {}) do
    local z = sicht.zeilen[i]
    if type(z) == "table" then
      Merke(liste, nach, z.item)
    end
  end
  local mitName = { { GB.Daten("einkauf"), "id" }, { GB.Daten("raid"), "id" }, { GB.Daten("auftraege"), "item" } }
  for i = 1, #mitName do
    local t = mitName[i][1]
    if type(t) == "table" then
      for j = 1, #t do
        if type(t[j]) == "table" then
          Merke(liste, nach, t[j][mitName[i][2]], t[j].name)
        end
      end
    end
  end
  local v = GB.Daten("versorgung")
  local vorrat = {}
  if type(v) == "table" and type(v.items) == "table" then
    for i = 1, #v.items do
      local x = v.items[i]
      if type(x) == "table" and tonumber(x.id) then
        Merke(liste, nach, x.id, x.name)
        vorrat[tonumber(x.id)] = { g = tonumber(x.bestand) or 0, orte = x.orte }
      end
    end
  end
  local lb = GB.Daten("listenBestand")
  local bestand = {}
  if type(lb) == "table" then
    for k, e in pairs(lb) do
      Merke(liste, nach, k)
      if tonumber(k) and type(e) == "table" then
        bestand[tonumber(k)] = e
      end
    end
  end
  for item, e in pairs(vorrat) do
    if not bestand[item] then
      bestand[item] = e
    end
  end
  kandidaten = { schluessel = schluessel, liste = liste, bestand = bestand }
  return kandidaten
end

-- Kleinbuchstaben auch fuer deutsche Umlaute (string.lower kennt nur ASCII): Ä Ö Ü (UTF-8 195 132/150/156) -> ä ö ü (+32).
local function Klein(s)
  return (string.gsub(string.lower(s), "\195([\132\150\156])", function(b)
    return "\195" .. string.char(string.byte(b) + 32)
  end))
end

local function ZeichneSuche(r)
  local listen, sicht = Sammle()
  local k = Kandidaten(sicht)
  local alle = true
  local text = Klein(suchtext or "")
  text = string.gsub(text, "^%s+", "")
  text = string.gsub(text, "%s+$", "")
  local treffer = {}
  if string.len(text) >= 2 then
    for i = 1, #k.liste do
      local e = k.liste[i]
      local name, geladen = GB.ItemName(e.item, e.name)
      if not geladen and not e.name then
        alle = false
      end
      if string.find(Klein(name), text, 1, true) then
        table.insert(treffer, { item = e.item, name = name })
      end
    end
    table.sort(treffer, function(a, b)
      return a.name < b.name
    end)
  end
  -- In welchen Listen steht ein Treffer (nur fuer die gezeigte Seite gebraucht, aber billig)
  local inListen = {}
  for i = 1, #listen do
    local x = listen[i]
    for j = 1, #x.posten do
      local it = x.posten[j].item
      inListen[it] = inListen[it] or {}
      table.insert(inListen[it], ListenName(x.l))
    end
  end
  local u = Umgebung(sicht or {})
  local zeilen = {}
  for i = 1, #treffer do
    local t = treffer[i]
    local tipp = {}
    local namen = inListen[t.item]
    local inText = { text = T("suche_keine_liste"), farbe = GB.GRAU }
    if namen then
      inText = table.concat(namen, ", ")
      table.insert(tipp, table.concat(namen, "\n"))
    end
    local da = Bestand(t.item, 0, k.bestand, u.ich)
    local bestand = da
    if k.bestand[t.item] then
      table.insert(tipp, T("tipp_bestand_alle"))
    else
      table.insert(tipp, T("tipp_nur_ich"))
      bestand = { text = GB.Zahl(da), farbe = GB.GRAU }
    end
    local preis = Normalpreis(u, t.item)
    if preis then
      table.insert(tipp, TF("tipp_preis", GB.Geld(preis)))
    end
    table.insert(tipp, GB.Farbig(GB.GRAU, T("tipp_eintragen")))
    table.insert(zeilen, { item = t.item, tipp = tipp,
      zellen = { { item = t.item, name = t.name }, inText, bestand, preis, { wort = T("eintragen"), farbe = GB.GOLD } } })
  end
  if string.len(text) < 2 then
    r.info:SetText(TF("suche_info", #k.liste))
  else
    r.info:SetText(TF("suche_treffer", #treffer))
  end
  local leer = T("suche_nichts")
  if string.len(text) < 2 then
    leer = T("suche_kurz")
  end
  GB.FuelleKarte(r.karte, { titel = T("suche_titel"), verweis = "", tipp = T("suche_hinweis") })
  local da = GB.FuelleTabelle(r.tabelle, zeilen, { leer = leer })
  return alle and da
end

-- Fuer einen unbekannten Reiter (sollte es nicht geben): ruhig "kommt".
local function ZeichneKommt(p, reiter)
  Zeige(p, "kommt")
  p.kommt.text:SetText(RH.LF("kommt", L["reiter_" .. tostring(reiter)] or tostring(reiter)))
  p.kommt.hinweis:SetText(L["kommt_hinweis"])
  return true
end

-- Der Zustand eines Sprungs (RH.Grob.Springe): als drittes Argument von zeichne oder ueber RH.Grob.Zustand("listen").
local function SprungZustand(zustand)
  if type(zustand) == "table" then
    return zustand
  end
  if type(RH.Grob) == "table" and type(RH.Grob.NimmZustand) == "function" then
    -- Grob.lua haelt den Zustand von Springe/Zurueck einmal bereit (RH.Grob.NimmZustand, wie GrobAH und GrobMarkt).
    local ok, z = pcall(RH.Grob.NimmZustand, "listen")
    if ok and type(z) == "table" then
      return z
    end
  end
  if type(RH.Grob) == "table" and type(RH.Grob.Zustand) == "function" then
    local ok, z = pcall(RH.Grob.Zustand, "listen")
    if ok and type(z) == "table" then
      return z
    end
  end
  return nil
end

-- Gibt false zurueck, wenn noch Itemnamen fehlen (dann zeichnet Grob.lua nach GET_ITEM_INFO_RECEIVED neu).
local function ZeichneListen(p, reiter, zustand)
  if GB.Kampf() then
    return true
  end
  local db = RobsHandelDB
  gezeichnetNr = type(db) == "table" and db.nr or nil
  Uebernimm(SprungZustand(zustand))
  if reiter == "listen_uebersicht" then
    Zeige(p, "editor")
    return ZeichneEditor(p)
  elseif reiter == "profile" then
    if p.profil and type(RH.GrobProfile) == "table" and type(RH.GrobProfile.Zeichne) == "function" then
      Zeige(p, "profil")
      return RH.GrobProfile.Zeichne(p.profil)
    end
    return ZeichneKommt(p, reiter)
  elseif reiter == "charaktere" then
    Zeige(p, "chars")
    return ZeichneCharaktere(p.chars)
  elseif reiter == "ziel" then
    Zeige(p, "ziel")
    return ZeichneZiel(p.ziel)
  elseif reiter == "itemsuche" then
    Zeige(p, "suche")
    return ZeichneSuche(p.suche)
  end
  return ZeichneKommt(p, reiter)
end

-- ---------------------------------------------------------------------------
-- Neu zeichnen, wenn eine Liste geaendert wurde (RobsHandelDB.nr waechst mit jedem Eintrag)
-- ---------------------------------------------------------------------------

local function Nachhaken()
  nachhakenGeplant = false
  if rahmen and rahmen:IsVisible() and not GB.Kampf() then
    Zeichnen()
  end
end

local function ListenGeaendert()
  local db = RobsHandelDB
  local nr = type(db) == "table" and db.nr or nil
  if nachhakenGeplant or nr == gezeichnetNr or not rahmen or not rahmen:IsVisible() then
    return
  end
  nachhakenGeplant = true
  RH.Spaeter(NACHHAKEN, Nachhaken)
end

if RH.GrobBereich then
  RH.GrobBereich("listen", BaueListen, ZeichneListen, { "BAG_UPDATE_DELAYED" })
  if hooksecurefunc and type(RH.Zeichne) == "function" then
    hooksecurefunc(RH, "Zeichne", function()
      RH.Sicher("GROB Listen Aenderung", ListenGeaendert)
    end)
  end
end
