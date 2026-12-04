"""Datenbank: eine SQLite-Datei im WAL-Modus. Beschreibung jeder Spalte in doku\\Datenbank.md.

Preise stehen in Kupfer als ganze Zahl, Zeiten als Unix-Sekunden.
"""

import json
import sqlite3
import time
from pathlib import Path

from .. import schranke

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
  schluessel TEXT PRIMARY KEY,
  wert TEXT
) WITHOUT ROWID;

-- Ein Eintrag je Programmlauf des Sammlers. herzschlag wird jede Minute erneuert.
CREATE TABLE IF NOT EXISTS lauf (
  id INTEGER PRIMARY KEY,
  start INTEGER NOT NULL,
  herzschlag INTEGER NOT NULL,
  ende INTEGER,
  pid INTEGER,
  version TEXT,
  hinweis TEXT
);

-- Jede gesehene Fassung einer Quelldatei.
CREATE TABLE IF NOT EXISTS datei_version (
  id INTEGER PRIMARY KEY,
  quelle TEXT NOT NULL,
  pfad TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  groesse INTEGER NOT NULL,
  mtime INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  zuletzt_gesehen INTEGER NOT NULL,
  ergebnis TEXT NOT NULL,
  hinweis TEXT,
  aufbau TEXT,
  app_version TEXT,
  last_sync INTEGER,
  UNIQUE (pfad, sha256)
);
CREATE INDEX IF NOT EXISTS datei_version_quelle ON datei_version (quelle, id);

-- Rohtext je Zeile der Preisdatei oder je Liste aus den SavedVariables, zlib-komprimiert.
CREATE TABLE IF NOT EXISTS roh (
  id INTEGER PRIMARY KEY,
  art TEXT NOT NULL,
  tag TEXT NOT NULL,
  markt TEXT NOT NULL,
  download_time INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  laenge INTEGER NOT NULL,
  daten BLOB NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  UNIQUE (art, tag, markt, download_time, sha256)
);

-- Ein Eintrag je Tag, Markt und downloadTime der Preisdatei.
CREATE TABLE IF NOT EXISTS stand (
  id INTEGER PRIMARY KEY,
  tag TEXT NOT NULL,
  markt TEXT NOT NULL,
  download_time INTEGER NOT NULL,
  roh_id INTEGER NOT NULL REFERENCES roh(id),
  takt TEXT NOT NULL,
  zeilen INTEGER,
  unlesbar INTEGER,
  felder TEXT,
  abstand_s INTEGER,
  luecke_s INTEGER,
  pruefung TEXT NOT NULL,
  ausgewertet INTEGER NOT NULL DEFAULT 0,
  abweichend INTEGER NOT NULL DEFAULT 0,
  bekannt_seit INTEGER NOT NULL,
  datei_version_id INTEGER REFERENCES datei_version(id),
  UNIQUE (tag, markt, download_time, roh_id)
);
CREATE INDEX IF NOT EXISTS stand_zeit ON stand (tag, markt, download_time);

-- Kurze Nummer je Item-Schluessel (i:12360 oder i:15265::1:12752).
CREATE TABLE IF NOT EXISTS item_schluessel (
  nr INTEGER PRIMARY KEY,
  schluessel TEXT NOT NULL UNIQUE
);

-- Stundenwerte unseres Auktionshauses. Preis 0 der Quelle (kein Wert) steht hier als NULL.
CREATE TABLE IF NOT EXISTS preis_stunde (
  stand_id INTEGER NOT NULL,
  item_nr INTEGER NOT NULL,
  min_buyout INTEGER,
  num_auctions INTEGER,
  mv_recent INTEGER,
  PRIMARY KEY (stand_id, item_nr)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS markt_stunde (
  stand_id INTEGER NOT NULL,
  item_nr INTEGER NOT NULL,
  market_value INTEGER,
  PRIMARY KEY (stand_id, item_nr)
) WITHOUT ROWID;

-- Tageswerte. Je Stand ist nur die Spaltengruppe seines Tags gefuellt.
CREATE TABLE IF NOT EXISTS preis_tag (
  stand_id INTEGER NOT NULL,
  item_nr INTEGER NOT NULL,
  historical INTEGER,
  region_market_value INTEGER,
  region_historical INTEGER,
  region_sale INTEGER,
  region_sold_per_day_t INTEGER,
  region_sale_percent_t INTEGER,
  PRIMARY KEY (stand_id, item_nr)
) WITHOUT ROWID;

-- Dauerhafte Itemtabelle aus dem TSM-Cache. Zeilen werden nie geloescht.
CREATE TABLE IF NOT EXISTS item (
  item_nr INTEGER PRIMARY KEY REFERENCES item_schluessel(nr),
  name TEXT,
  item_level INTEGER,
  min_level INTEGER,
  max_stack INTEGER,
  vendor_sell INTEGER,
  inv_slot INTEGER,
  texture INTEGER,
  class_id INTEGER,
  sub_class_id INTEGER,
  quality INTEGER,
  is_bop INTEGER,
  is_crafting_reagent INTEGER,
  expansion_id INTEGER,
  crafted_quality INTEGER,
  vendor_buy INTEGER,
  cache_version TEXT,
  erste_sichtung INTEGER NOT NULL,
  letzte_sichtung INTEGER NOT NULL,
  geaendert INTEGER
);
CREATE INDEX IF NOT EXISTS item_name ON item (name);

-- Kaeufe und Verkaeufe aus der TSM-Buchhaltung.
CREATE TABLE IF NOT EXISTS buchung (
  id INTEGER PRIMARY KEY,
  realm TEXT NOT NULL,
  art TEXT NOT NULL,
  item TEXT NOT NULL,
  stack_size INTEGER NOT NULL,
  price INTEGER NOT NULL,
  other_player TEXT NOT NULL,
  player TEXT NOT NULL,
  time INTEGER NOT NULL,
  source TEXT NOT NULL,
  doppel INTEGER NOT NULL DEFAULT 0,
  quantity INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  geaendert INTEGER,
  fehlt_seit INTEGER,
  UNIQUE (realm, art, item, stack_size, price, other_player, player, time, source, doppel)
);
CREATE INDEX IF NOT EXISTS buchung_item ON buchung (item, time);

-- Abgelaufene und abgebrochene Auktionen aus TSM.
CREATE TABLE IF NOT EXISTS auktion_ende (
  id INTEGER PRIMARY KEY,
  realm TEXT NOT NULL,
  art TEXT NOT NULL,
  item TEXT NOT NULL,
  stack_size INTEGER NOT NULL,
  player TEXT NOT NULL,
  time INTEGER NOT NULL,
  doppel INTEGER NOT NULL DEFAULT 0,
  quantity INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  geaendert INTEGER,
  fehlt_seit INTEGER,
  UNIQUE (realm, art, item, stack_size, player, time, doppel)
);

-- Einnahmen und Ausgaben ohne Item aus TSM (Porto, Reparatur, Ueberweisung).
CREATE TABLE IF NOT EXISTS geldbewegung (
  id INTEGER PRIMARY KEY,
  realm TEXT NOT NULL,
  art TEXT NOT NULL,
  typ TEXT NOT NULL,
  other_player TEXT NOT NULL,
  player TEXT NOT NULL,
  time INTEGER NOT NULL,
  doppel INTEGER NOT NULL DEFAULT 0,
  amount INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  geaendert INTEGER,
  fehlt_seit INTEGER,
  UNIQUE (realm, art, typ, other_player, player, time, doppel)
);

-- Jede nachtraegliche Aenderung einer Menge oder eines Betrags (TSM fasst Buchungen binnen 5 Minuten zusammen).
CREATE TABLE IF NOT EXISTS buchung_aenderung (
  id INTEGER PRIMARY KEY,
  tabelle TEXT NOT NULL,
  zeile_id INTEGER NOT NULL,
  zeit INTEGER NOT NULL,
  alt INTEGER NOT NULL,
  neu INTEGER NOT NULL
);

-- Goldverlauf aus TSM (goldLog): je Charakter und Minute, auf Forever auf ganze Goldstuecke gerundet.
CREATE TABLE IF NOT EXISTS gold_verlauf (
  charakter TEXT NOT NULL,
  minute INTEGER NOT NULL,
  kupfer INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  PRIMARY KEY (charakter, minute)
) WITHOUT ROWID;

-- Genauer Goldstand je Charakter, wie ihn eine Quelle zuletzt gespeichert hat. Neue Zeile nur bei geaendertem Wert.
CREATE TABLE IF NOT EXISTS gold_stand (
  quelle TEXT NOT NULL,
  charakter TEXT NOT NULL,
  zeit INTEGER NOT NULL,
  kupfer INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  PRIMARY KEY (quelle, charakter, zeit)
) WITHOUT ROWID;

-- Lagerwert je Kalendertag (S7, auswertung\\lagerwert.py): der letzte Stand des Tages; quelle laufend oder nachgefuellt.
CREATE TABLE IF NOT EXISTS lagerwert_tag (
  tag TEXT PRIMARY KEY,
  wert INTEGER NOT NULL,
  frei INTEGER,
  preisstand INTEGER,
  posten INTEGER,
  zeit INTEGER NOT NULL,
  quelle TEXT NOT NULL DEFAULT 'laufend'
) WITHOUT ROWID;

-- Eine Bestandsaufnahme je Quelle und Charakter. Neue Aufnahme nur, wenn sich der Inhalt geaendert hat.
CREATE TABLE IF NOT EXISTS bestand_aufnahme (
  id INTEGER PRIMARY KEY,
  quelle TEXT NOT NULL,
  charakter TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  datei_version_id INTEGER REFERENCES datei_version(id),
  datei_mtime INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  plaetze INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS bestand_aufnahme_char ON bestand_aufnahme (quelle, charakter, id);

CREATE TABLE IF NOT EXISTS bestand (
  aufnahme_id INTEGER NOT NULL REFERENCES bestand_aufnahme(id),
  lfd INTEGER NOT NULL,
  ort TEXT NOT NULL,
  platz TEXT,
  item_id INTEGER,
  item TEXT NOT NULL,
  menge INTEGER NOT NULL,
  gebunden INTEGER,
  qualitaet INTEGER,
  link TEXT,
  ablauf INTEGER,
  auktion_id INTEGER,
  PRIMARY KEY (aufnahme_id, lfd)
) WITHOUT ROWID;

-- Ereigniskalender aus ereignisse.toml. Jede geaenderte Fassung eines Eintrags bleibt erhalten.
CREATE TABLE IF NOT EXISTS ereignis (
  kennung TEXT NOT NULL,
  fassung INTEGER NOT NULL,
  art TEXT,
  titel TEXT,
  beginn TEXT,
  ende TEXT,
  uhrzeit TEXT,
  zeitzone TEXT,
  markt TEXT,
  quelle TEXT,
  abgerufen TEXT,
  sicherheit TEXT,
  betrifft TEXT,
  anmerkung TEXT,
  inhalt TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  entfernt_seit INTEGER,
  PRIMARY KEY (kennung, fassung)
) WITHOUT ROWID;

-- Beobachtungsgruppen fuer Ereignisversuche aus beobachtung.toml.
CREATE TABLE IF NOT EXISTS beobachtung (
  versuch TEXT NOT NULL,
  gruppe TEXT NOT NULL,
  item TEXT NOT NULL,
  name TEXT,
  bekannt_seit INTEGER NOT NULL,
  entfernt_seit INTEGER,
  PRIMARY KEY (versuch, gruppe, item)
) WITHOUT ROWID;

-- Jede Fassung der von Hand gepflegten Dateien (einstellungen.toml, ereignisse.toml, beobachtung.toml).
CREATE TABLE IF NOT EXISTS konfig_version (
  id INTEGER PRIMARY KEY,
  datei TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  text TEXT NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  ergebnis TEXT NOT NULL,
  UNIQUE (datei, sha256)
);

-- Rezepte, die ein Charakter kann (aus FojjiCore.lua). Neue Fassung eines Rezepts ersetzt die alte.
CREATE TABLE IF NOT EXISTS rezept (
  zauber INTEGER PRIMARY KEY,
  beruf TEXT NOT NULL,
  name TEXT,
  produkt TEXT,
  ausbeute INTEGER NOT NULL DEFAULT 1,
  bekannt_seit INTEGER NOT NULL,
  geaendert INTEGER
);
CREATE TABLE IF NOT EXISTS rezept_zutat (
  zauber INTEGER NOT NULL,
  item TEXT NOT NULL,
  menge INTEGER NOT NULL,
  PRIMARY KEY (zauber, item)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS rezept_kann (
  zauber INTEGER NOT NULL,
  charakter TEXT NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  PRIMARY KEY (zauber, charakter)
) WITHOUT ROWID;

-- Orderbuch eines Items: bis zum Addon von Hand im Fenster eingetippt (quelle 'hand').
CREATE TABLE IF NOT EXISTS scan (
  id INTEGER PRIMARY KEY,
  item TEXT NOT NULL,
  zeit INTEGER NOT NULL,              -- wann das Orderbuch im Spiel gelesen wurde
  quelle TEXT NOT NULL,
  bekannt_seit INTEGER,               -- wann das Programm davon erfuhr (Handeingabe: sofort; Addon: beim Abgleich)
  abgeschnitten INTEGER NOT NULL DEFAULT 0,   -- 1: nur die billigsten Stufen sind gespeichert, das Orderbuch geht weiter
  anzahl INTEGER                      -- Stufen, die der Client gemeldet hat
);
CREATE INDEX IF NOT EXISTS scan_item ON scan (item, zeit);
CREATE TABLE IF NOT EXISTS scan_zeile (
  scan_id INTEGER NOT NULL REFERENCES scan(id),
  lfd INTEGER NOT NULL,
  preis INTEGER NOT NULL,
  menge INTEGER NOT NULL,
  eigene INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (scan_id, lfd)
) WITHOUT ROWID;

-- Was Rob im Fenster zu einem Item festgelegt hat: verkaufen, behalten, reserviert. Jede Aenderung ist eine Zeile.
CREATE TABLE IF NOT EXISTS markierung (
  id INTEGER PRIMARY KEY,
  item TEXT NOT NULL,
  zustand TEXT NOT NULL,
  zeit INTEGER NOT NULL,
  menge INTEGER                       -- nur bei 'reserviert': so viele Stueck sind fuer den eigenen Gebrauch; leer = alle
);
CREATE INDEX IF NOT EXISTS markierung_item ON markierung (item, id);

-- Jeder Zeitpunkt, an dem alle Bedingungen fuer einen Alarm erfuellt waren (Plan 9.3). laut=1: Ton und Benachrichtigung
-- wurden ausgeloest; laut=0: der Alarm war in den Einstellungen ausgeschaltet.
CREATE TABLE IF NOT EXISTS alarm (
  id INTEGER PRIMARY KEY,
  zeit INTEGER NOT NULL,
  charakter TEXT NOT NULL,
  wert INTEGER NOT NULL,
  minuten REAL NOT NULL,
  items TEXT NOT NULL,
  preisstand INTEGER,
  laut INTEGER NOT NULL,
  text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS alarm_zeit ON alarm (zeit);

-- Papierkonto (Plan 8.1): der ganze Zustand eines Laufs als JSON. kennung 'live' ist das laufende Konto.
-- Der Zustand entsteht allein aus den gespeicherten Stundenstaenden und laesst sich mit `python -m handel replay` neu rechnen.
CREATE TABLE IF NOT EXISTS papier_lauf (
  kennung TEXT PRIMARY KEY,
  konfig_sha TEXT NOT NULL,
  geaendert INTEGER NOT NULL,
  stand_id INTEGER NOT NULL,
  zustand TEXT NOT NULL
);

-- Rezepte aller Berufe aus FojjiCore_Professions\\Data\\Recipes.lua (Plan 16.2). Was Rob selbst kann, steht in rezept.
CREATE TABLE IF NOT EXISTS rezept_alle (
  zauber INTEGER PRIMARY KEY,
  beruf TEXT NOT NULL,
  name TEXT,
  produkt TEXT,
  ausbeute INTEGER NOT NULL DEFAULT 1,
  fertigkeit INTEGER,                 -- ab hier orange (lernbar); die drei Stufen danach: gelb, gruen, grau (Berufsleveln)
  daten_build TEXT,
  bekannt_seit INTEGER NOT NULL,
  stufe_gelb INTEGER,
  stufe_gruen INTEGER,
  stufe_grau INTEGER,
  herkunft TEXT,                      -- automatisch | lehrer | haendler | beute | quest | fund | unbekannt (Feld m und src)
  rezept_item TEXT,                   -- das Rezept als Gegenstand ("i:<b>"), wenn es eins gibt
  lernkosten INTEGER,                 -- Kupfer beim Lehrer oder Haendler, wenn bekannt
  lern_hinweis TEXT                   -- z. B. Ruf noetig, andere Waehrung
);
CREATE INDEX IF NOT EXISTS rezept_alle_produkt ON rezept_alle (produkt);
-- Fruehere Fassungen von rezept_alle: vor dem Ersetzen durch eine neue Recipes.lua kopiert, kenntlich an Build und Zeitpunkt.
CREATE TABLE IF NOT EXISTS rezept_alle_archiv (
  ersetzt INTEGER NOT NULL,           -- wann die Fassung ersetzt wurde
  daten_build TEXT,
  zauber INTEGER NOT NULL,
  beruf TEXT NOT NULL,
  name TEXT,
  produkt TEXT,
  ausbeute INTEGER NOT NULL,
  fertigkeit INTEGER,
  bekannt_seit INTEGER NOT NULL,
  zutaten TEXT,                       -- JSON {item: menge}
  PRIMARY KEY (ersetzt, zauber)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS rezept_alle_zutat (
  zauber INTEGER NOT NULL,
  item TEXT NOT NULL,
  menge INTEGER NOT NULL,
  PRIMARY KEY (zauber, item)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS rezept_alle_zutat_item ON rezept_alle_zutat (item);

-- Der fruehere Raidkorb (Tabellen raid, raid_zeile) ist seit dem Umbau auf Listen (doku\\Profile-Listen-Plan-2026-11-30.md, P2) ein
-- Einkaufswagen in liste/liste_zeile. Alte Datenbanken behalten ihre Tabellen nach der Uebernahme als raid_alt und raid_zeile_alt.

-- ---------------------------------------------------------------------------
-- Charaktere (P0). Identitaet ist Name und Realm; schluessel schreibt beides wie bestand_aufnahme ("Tom Eiche-PvP").
-- Die Spalten hand_* traegt Rob von Hand ein; ein Import ueberschreibt sie nie, und sie gehen dem Importwert vor.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS charakter (
  schluessel TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  realm TEXT,
  klasse TEXT,                        -- Klassenkennung des Spiels (Syndicator className, sonst FojjiCore profSpecs.class)
  rasse TEXT,
  fraktion TEXT,
  level INTEGER,                      -- bisher keine Quelle; bleibt leer, bis eine Quelle es liefert
  gilde TEXT,
  quelle TEXT,                        -- syndicator | fojji
  bekannt_seit INTEGER NOT NULL,
  geaendert INTEGER,
  hand_klasse TEXT,
  hand_rasse TEXT,
  hand_fraktion TEXT,
  hand_level INTEGER,
  hand_zeit INTEGER
);
CREATE TABLE IF NOT EXISTS charakter_beruf (
  charakter TEXT NOT NULL,            -- charakter.schluessel
  beruf TEXT NOT NULL,                -- englisch wie in FojjiCore (Cooking, Alchemy ...)
  rang INTEGER,
  max INTEGER,
  quelle TEXT NOT NULL,
  zeit INTEGER NOT NULL,
  hand_rang INTEGER,                  -- von Hand; geht dem Import vor
  hand_max INTEGER,
  PRIMARY KEY (charakter, beruf)
) WITHOUT ROWID;

-- Profil (P1): Robs Kopie einer Vorlage aus vorlagen.toml fuer einen Charakter oder den Account. vorlage_stand haelt den
-- uebernommenen Katalog fest: Aendert sich die Vorlage, zeigt das Profil "Vorlage geändert" und rechnet weiter mit dem alten Stand.
CREATE TABLE IF NOT EXISTS profil (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  besitzer TEXT NOT NULL DEFAULT 'account',   -- 'account' oder charakter.schluessel
  vorlage TEXT NOT NULL,              -- kennung der Vorlage
  vorlage_fassung TEXT,               -- SHA-256 des uebernommenen Katalogs
  vorlage_stand TEXT,                 -- JSON: der uebernommene Katalog
  aktivitaet TEXT,                    -- Hauptaktivitaet (Kennung einer Aktivitaet der Vorlage, z. B. raid)
  einheiten_je_woche REAL,            -- Abende, Runs oder Stunden je Woche der Hauptaktivitaet; leer = wie die Vorlage
  reserve_wochen REAL,                -- Mindestbestand in Wochen; leer = wie die Vorlage
  budget_kupfer INTEGER,              -- leer = ohne Obergrenze
  gruppe TEXT,                        -- Profile desselben Besitzers mit derselben Gruppe sind Alternativen (zaehlen nie zugleich)
  aktiv INTEGER NOT NULL DEFAULT 1,
  angelegt INTEGER NOT NULL,
  geaendert INTEGER NOT NULL,
  geloescht INTEGER
);

-- Listen (P2): Wunsch (beobachten), Vorrat (dauerhaft halten), Wagen (einmal kaufen). Geloeschtes bleibt als Grabstein
-- (geloescht = Zeit) und wird nie wiederbelebt. rev steigt bei jeder angenommenen Aenderung (doku\\Austauschformat-Listen.md).
CREATE TABLE IF NOT EXISTS liste (
  id INTEGER PRIMARY KEY,
  art TEXT NOT NULL,                  -- wunsch | vorrat | wagen
  name TEXT NOT NULL,
  besitzer TEXT NOT NULL DEFAULT 'account',
  profil_id INTEGER REFERENCES profil(id),   -- Vorratsliste eines Profils: Mengen rechnet das Profil, Zeilen tragen nur Abweichungen
  zweck TEXT,                         -- raid | versorgung | produktion | verkauf | beruf | frei
  frist TEXT,                         -- JJJJ-MM-TT oder leer
  ablauf INTEGER,                     -- danach gilt die Liste nicht mehr; leer = ohne Ablauf
  quelle TEXT NOT NULL DEFAULT 'hand',   -- hand | profil | raidkorb | merkliste | ingame
  herkunft TEXT,                      -- Kennung der Uebernahme (raid:3, profil:1, merkliste)
  temp_id TEXT,                       -- vorlaeufige Id aus dem Spiel (A|Charakter-Realm|Nummer)
  angelegt INTEGER NOT NULL,
  erledigt INTEGER,
  geloescht INTEGER,
  rev INTEGER NOT NULL DEFAULT 1,
  geaendert INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS liste_zeile (
  id INTEGER PRIMARY KEY,
  liste_id INTEGER NOT NULL REFERENCES liste(id),
  item TEXT NOT NULL,                 -- i:123
  min INTEGER,                        -- Vorrat: Mindest-, Ziel-, Hoechstbestand; leer = vom Profil gerechnet
  ziel INTEGER,
  max INTEGER,
  menge INTEGER,                      -- Wagen und Wunsch: Stueck
  verbraucht INTEGER NOT NULL DEFAULT 0,   -- Wagen: nach dem Einsatz eingetragen (frueher raid_zeile.verbrauch)
  kauflimit INTEGER,                  -- Kupfer je Stueck, hoechstens
  zielpreis INTEGER,                  -- Wunsch: erst darunter empfehlen
  prioritaet INTEGER NOT NULL DEFAULT 0,
  weg TEXT,                           -- kaufen | herstellen | farmen | beobachten
  alternativen TEXT,                  -- JSON-Liste von Itemschluesseln, die diese Zeile ebenso decken
  fuellt INTEGER REFERENCES liste_zeile(id),   -- Wagen: fuellt diese Vorratszeile auf (kein zusaetzlicher Bedarf)
  exklusiv INTEGER NOT NULL DEFAULT 0,          -- 1: nur fuer den Besitzer reserviert, wird zu anderen Bedarfen addiert
  aus_lager INTEGER NOT NULL DEFAULT 0,         -- Wagen (Produktion): eingeplanter eigener Bestand, reserviert wie die Menge
  notiz TEXT,
  herkunft TEXT,                      -- Kennung der Uebernahme (raid:3:i:123, merkliste:kennung, profil:1)
  temp_id TEXT,
  angelegt INTEGER NOT NULL,
  rev INTEGER NOT NULL DEFAULT 1,
  feld_rev TEXT,                      -- JSON {feld: [rev, zeit]}: wann das Programm welches Feld zuletzt aenderte (Zusammenfuehren je Feld)
  geaendert INTEGER NOT NULL,
  geloescht INTEGER
);
CREATE INDEX IF NOT EXISTS liste_zeile_liste ON liste_zeile (liste_id);
CREATE UNIQUE INDEX IF NOT EXISTS liste_zeile_offen ON liste_zeile (liste_id, item) WHERE geloescht IS NULL;

-- Jede Aenderung, die das Addon an Listen gemeldet hat, mit dem Ergebnis. Wird einmal je Eintrag (nr) angewandt.
CREATE TABLE IF NOT EXISTS liste_aenderung (
  id INTEGER PRIMARY KEY,
  nr INTEGER NOT NULL,                -- addon_eintrag.nr
  charakter TEXT NOT NULL,
  zeit INTEGER NOT NULL,
  op TEXT NOT NULL,                   -- neu | setze | loesche | neue_liste | erledigt
  ziel TEXT,                          -- Id im Programm (L12, Z45) nach dem Anwenden
  ergebnis TEXT NOT NULL,             -- angenommen | konflikt | abgelehnt
  text TEXT,
  bekannt_seit INTEGER NOT NULL,
  UNIQUE (nr, charakter, zeit)
);

-- Belegte Kaeufe: TSM-Buchhaltung, Kaeufer-Abrechnungen der Post und das Kaufereignis des Addons, abgeglichen. Ein Kauf steht
-- hier genau einmal, gleich wie viele Quellen ihn melden. Nie aus einer Bestandsaenderung.
CREATE TABLE IF NOT EXISTS kauf_beleg (
  id INTEGER PRIMARY KEY,
  kennung TEXT NOT NULL UNIQUE,       -- die frueheste Quelle des Kaufs (tsm:2229, rechnung:5120, addon:5133)
  charakter TEXT NOT NULL,            -- Name ohne Realm, wie die Quellen ihn schreiben
  item TEXT NOT NULL,
  zeit INTEGER NOT NULL,
  menge INTEGER NOT NULL,
  kupfer INTEGER,
  zustand TEXT NOT NULL,              -- gemeldet | bestaetigt | in_post | unbekannt | im_bestand
  quellen TEXT NOT NULL,              -- JSON {quelle: {menge, ids}}
  geaendert INTEGER NOT NULL,
  unsicher INTEGER NOT NULL DEFAULT 0,   -- 1: die Zuordnung der Meldungen war mehrdeutig (zwei passende Kandidaten)
  nachweis INTEGER                    -- Zeit der Syndicator-Aufnahme, die die Ankunft belegt; leer = nicht belegt
);
CREATE INDEX IF NOT EXISTS kauf_beleg_item ON kauf_beleg (item, zeit);
-- Welche Menge eines Kaufbelegs welcher Listenzeile (Wagen, Wunsch) zugeteilt ist. Einmal geschrieben und nie umverteilt: ein
-- Abschluss des Wagens, ein Neustart oder ein neuer Import aendern nichts. Geloeschte Zeilen geben ihre Menge frei.
CREATE TABLE IF NOT EXISTS kauf_zuteilung (
  beleg_kennung TEXT NOT NULL,        -- kauf_beleg.kennung
  zeile_id INTEGER NOT NULL,          -- liste_zeile.id
  menge INTEGER NOT NULL,
  zeit INTEGER NOT NULL,              -- wann zugeteilt
  PRIMARY KEY (beleg_kennung, zeile_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS kauf_zuteilung_zeile ON kauf_zuteilung (zeile_id);

-- Chargen: eine Herstellung mit der Rechnung vom Zeitpunkt des Anlegens. Verkaeufe kommen spaeter aus der Buchhaltung dazu.
CREATE TABLE IF NOT EXISTS empfehlung (
  id INTEGER PRIMARY KEY,
  kennung TEXT NOT NULL UNIQUE,       -- Art|Item|Tag, beim Einstellen mit Charakter
  art TEXT NOT NULL,                  -- einstellen | haendler | verarbeiten | halten
  item TEXT NOT NULL,
  name TEXT,
  charakter TEXT,
  tag TEXT NOT NULL,                  -- JJJJ-MM-TT
  erstmals INTEGER NOT NULL,          -- wann die Empfehlung an diesem Tag zum ersten Mal da war
  zuletzt INTEGER NOT NULL,
  gesehen INTEGER NOT NULL DEFAULT 1,
  datenstand INTEGER,                 -- Zeit des Preisstands, auf dem sie beruht
  regel TEXT,                         -- Fassung der Einstellungen (Anfang des SHA-256)
  menge INTEGER,
  preis INTEGER,
  erwartet INTEGER,                   -- erwartetes Mehr gegenueber der Alternative, Kupfer
  netto INTEGER,                      -- erwartetes Netto, Kupfer
  alternative TEXT,
  alternative_kupfer INTEGER,
  grund TEXT,
  -- Felder der gemeinsamen Empfehlungen (Cockpit C4, doku\\Empfehlungsformat.md); leer bei Zeilen von vor dem Umbau
  zweck TEXT,                         -- versorgung | handel | lager
  topf TEXT,                          -- versorgung | handel bei Zeilen, die Gold ausgeben
  quelle TEXT,                        -- besuch | lager | pruefliste | versorgung | investition | schmiede
  grenze INTEGER,                     -- Kupfer je Stueck: Kaufen hoechstens, Einstellen mindestens
  einsatz INTEGER,                    -- Kupfer insgesamt, hoechstens
  zielbestand INTEGER,
  bestand INTEGER,                    -- Bestand aller Charaktere, als die Empfehlung entstand
  gueltig_bis INTEGER,
  beleg TEXT,                         -- gemessen | geschaetzt | Vermutung
  warum TEXT,                         -- JSON: Liste kurzer Zeilen
  -- Festgehaltener Ausgang (Zeilen der Engine): einmal geschrieben, wenn er endgueltig ist, danach nie geaendert; leer = noch offen
  ausgang TEXT,                       -- erledigt | verfallen | abgelehnt | teilweise | offen (die letzten beiden erst nach dem Ende der Gueltigkeit)
  ausgang_zeit INTEGER,               -- wann der Ausgang festgehalten wurde
  ausgang_bestand INTEGER             -- Bestand aller Charaktere, mit dem entschieden wurde (letzte Aufnahme bis zum Ende der Gueltigkeit)
);
CREATE INDEX IF NOT EXISTS empfehlung_zeit ON empfehlung (erstmals);

-- "Trotzdem jetzt einstellen" je Item statt halten bis Raidstart (S16, handel\\auswertung\\engine\\fall.py, Knopf auf der Seite
-- Handeln). Gilt bis zum Ende des Termins. Dieselbe Tabelle legt fall.setze_raid_ausnahme an (fall._RAID_TABELLE): Spalten gleich halten.
CREATE TABLE IF NOT EXISTS raid_ausnahme (
  item TEXT PRIMARY KEY,              -- Item-Schluessel (i:...)
  termin TEXT,                        -- Kennung des Raidtermins aus dem Kalender
  bis INTEGER NOT NULL,               -- Ende des Termins (Ende des letzten Tags); danach gilt wieder halten
  seit INTEGER NOT NULL               -- wann Rob es gewaehlt hat
);

CREATE TABLE IF NOT EXISTS charge (
  id INTEGER PRIMARY KEY,
  zauber INTEGER NOT NULL,
  produkt TEXT NOT NULL,
  rezept TEXT,
  zeit INTEGER NOT NULL,
  anzahl INTEGER NOT NULL,            -- Herstellungen
  stueck INTEGER NOT NULL,            -- hergestellte Stueck (anzahl mal Ausbeute)
  vorbestand INTEGER NOT NULL DEFAULT 0,   -- Stueck des Produkts, die beim Anlegen schon im Lager oder AH lagen
  entscheidung TEXT NOT NULL,         -- JSON: die Rechnung beim Anlegen (Modellerloes, Alternative, Zukauf, Vorteil, Preisstand)
  storniert INTEGER NOT NULL DEFAULT 0,
  angelegt INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS charge_zutat (
  charge_id INTEGER NOT NULL REFERENCES charge(id),
  lfd INTEGER NOT NULL,
  item TEXT NOT NULL,
  menge INTEGER NOT NULL,
  herkunft TEXT NOT NULL,             -- gekauft (Einstand bekannt), unklar (eigener Bestand ohne bekannten Einkauf), zukauf (fehlte)
  einstand INTEGER,                   -- Kupfer fuer die ganze Menge; leer, wenn unbekannt
  alternativ INTEGER NOT NULL DEFAULT 0,   -- was die Menge beim Anlegen direkt verkauft gebracht haette
  geschaetzt INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (charge_id, lfd)
) WITHOUT ROWID;

-- Eintraege aus den SavedVariables des eigenen Addons (RobsHandel.lua): Scans, Gebuehren, Abrechnungen, Besuche, Selbsttest.
CREATE TABLE IF NOT EXISTS addon_eintrag (
  id INTEGER PRIMARY KEY,
  nr INTEGER NOT NULL,
  art TEXT NOT NULL,
  zeit INTEGER NOT NULL,
  charakter TEXT NOT NULL,
  inhalt TEXT NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  generation TEXT NOT NULL DEFAULT '',   -- Generation der SavedVariables (RobsHandelDB.generation); leer = vor 0.23.1
  UNIQUE (nr, zeit, charakter, art)
);
CREATE INDEX IF NOT EXISTS addon_eintrag_art ON addon_eintrag (art, zeit);

-- Belegte Groesse der Datenbank nach jedem neuen Stundenstand (fuer die Hochrechnung des Speicherbedarfs).
CREATE TABLE IF NOT EXISTS groesse (
  zeit INTEGER PRIMARY KEY,
  db_bytes INTEGER NOT NULL,
  stundenstaende INTEGER NOT NULL
) WITHOUT ROWID;

-- ---------------------------------------------------------------------------
-- Oeffentliche Marktquellen (Schalter 2). Alles hier stammt von einem Anbieter und nicht aus Robs Dateien.
-- Zeiten: quellzeit/zeit = Zeit des Marktstands beim Anbieter (Unix, UTC); bekannt_seit = wann das Programm davon erfuhr.
-- Preise in Kupfer je Stueck. NULL heisst: der Anbieter hat keinen Wert geliefert. Fehlt ein Item in einem vollstaendigen
-- Stand, war es nicht angeboten; in einem unvollstaendigen Stand (vollstaendig=0) ist das unbekannt.
-- ---------------------------------------------------------------------------

-- Jeder Versuch einer ausgehenden Verbindung (Netzschranke).
CREATE TABLE IF NOT EXISTS netz_abruf (
  id INTEGER PRIMARY KEY,
  zeit INTEGER NOT NULL,
  anbieter TEXT NOT NULL,
  ziel TEXT NOT NULL,
  status INTEGER,                     -- HTTP-Status; leer = keine Antwort
  bytes INTEGER,
  dauer_ms INTEGER,
  fehler TEXT
);
CREATE INDEX IF NOT EXISTS netz_abruf_zeit ON netz_abruf (zeit);

-- Ein Auktionshaus bei einem Anbieter. geprueft: Zeit der letzten bestandenen Ankerpruefung gegen den TSM-Stand.
CREATE TABLE IF NOT EXISTS oeff_markt (
  id INTEGER PRIMARY KEY,
  anbieter TEXT NOT NULL,
  schluessel TEXT NOT NULL,           -- Schluessel des Anbieters in seinen Adressen (Forever AH: house_key)
  kennung TEXT NOT NULL,              -- Region-Ruleset-Haus, zum Beispiel eu-2-113
  name TEXT,
  geprueft INTEGER,
  pruefung TEXT,                      -- JSON: Ergebnis der Ankerpruefung
  bekannt_seit INTEGER NOT NULL,
  UNIQUE (anbieter, schluessel)
);

-- Ein Marktstand der Uebersicht (alle angebotenen Items). Je Markt und Quellzeit genau eine Zeile.
CREATE TABLE IF NOT EXISTS oeff_stand (
  id INTEGER PRIMARY KEY,
  markt_id INTEGER NOT NULL REFERENCES oeff_markt(id),
  quellzeit INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  items INTEGER NOT NULL,             -- gespeicherte Items
  erwartet INTEGER,                   -- so viele hat der Anbieter angekuendigt
  vollstaendig INTEGER NOT NULL,
  methode TEXT NOT NULL,              -- Methodenfassung des Imports
  gleich_tsm INTEGER,                 -- Sekunden Abstand zum naechsten TSM-Stundenstand (derselbe Blizzard-Snapshot, wenn klein)
  anbieter_methode TEXT,              -- Methode der Kennzahlen laut Anbieter: seine Fassung, wenn er eine nennt, sonst sein Feldsatz
  UNIQUE (markt_id, quellzeit)
);

-- Preisreihe je Item. aufloesung 'h' = ein Marktstand (Stunde), 'd' = Tageswert des Anbieters.
-- herkunft: 'uebersicht' (zur Quellzeit selbst geholt) oder 'historie' (nachtraeglich geladen; bekannt_seit ist spaeter).
CREATE TABLE IF NOT EXISTS oeff_preis (
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  aufloesung TEXT NOT NULL,
  zeit INTEGER NOT NULL,
  min_unit INTEGER,                   -- billigstes Angebot je Stueck
  p10_unit INTEGER,                   -- 10. Perzentil der Angebotspreise
  median_unit INTEGER,
  mean_unit INTEGER,
  menge INTEGER,                      -- gelistete Stueck
  auktionen INTEGER,                  -- gelistete Auktionen
  herkunft TEXT NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  PRIMARY KEY (markt_id, item_id, aufloesung, zeit)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS oeff_preis_zeit ON oeff_preis (markt_id, aufloesung, zeit);

-- Abgeleitete Kennzahlen des Anbieters (Modell, keine Beobachtung). Neue Zeile nur bei geaendertem Wert.
CREATE TABLE IF NOT EXISTS oeff_kennzahl (
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  zeit INTEGER NOT NULL,              -- Quellzeit des Stands, mit dem der Wert kam
  market_value INTEGER,               -- 14-Tage-Mittel der taeglichen 10. Perzentile, juengere Tage staerker
  historical_value INTEGER,           -- dasselbe ueber 60 Tage
  trend_pct REAL,
  days_seen INTEGER,
  sold_per_day REAL,                  -- geschaetzt: verschwundene Auktionen mit mindestens 2 h Restzeit (gekauft ODER abgebrochen)
  bekannt_seit INTEGER NOT NULL,
  methode_anbieter TEXT,              -- Methodenfassung, wenn der Anbieter eine nennt (Forever AH nennt am 30.11.2026 keine); sonst leer
  PRIMARY KEY (markt_id, item_id, zeit)
) WITHOUT ROWID;

-- Stammdaten der Items, wie der Anbieter sie nennt.
CREATE TABLE IF NOT EXISTS oeff_item (
  item_id INTEGER PRIMARY KEY,
  name TEXT,
  quality TEXT,
  klasse TEXT,
  unterklasse TEXT,
  class_id INTEGER,
  subclass_id INTEGER,
  item_level INTEGER,
  sell_price INTEGER,                 -- Erloes beim Haendler
  purchase_price INTEGER,             -- Einkaufspreis beim Haendler laut Spieldaten; sagt nicht, ob ein Haendler es fuehrt
  bekannt_seit INTEGER NOT NULL,
  geaendert INTEGER
);

-- Orderbuch eines Items zu einer Quellzeit: Preisstufen mit Stueckzahl. Unwiederbringlich, wenn es nicht zur Zeit geholt wird.
CREATE TABLE IF NOT EXISTS oeff_buch (
  id INTEGER PRIMARY KEY,
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  quellzeit INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  auktionen INTEGER,                  -- laut Anbieter insgesamt
  menge INTEGER,                      -- laut Anbieter insgesamt
  menge_gespeichert INTEGER NOT NULL,
  abgeschnitten INTEGER NOT NULL,     -- 1: der Anbieter hat nicht alle Auktionen geliefert; der Rest ist teurer und unbekannt
  UNIQUE (markt_id, item_id, quellzeit)
);
CREATE TABLE IF NOT EXISTS oeff_buch_zeile (
  buch_id INTEGER NOT NULL REFERENCES oeff_buch(id),
  preis INTEGER NOT NULL,             -- Sofortkauf je Stueck
  menge INTEGER NOT NULL,
  auktionen INTEGER NOT NULL,
  kurz INTEGER NOT NULL DEFAULT 0,    -- davon Stueck mit Restzeit SHORT
  PRIMARY KEY (buch_id, preis)
) WITHOUT ROWID;

-- Fortsetzbare Warteschlange der Items, deren Historie und Orderbuch einzeln geholt werden.
CREATE TABLE IF NOT EXISTS oeff_warteschlange (
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  prio INTEGER NOT NULL,              -- 1 Startuniversum und Rezeptzutaten, 2 eigener Umsatz und Raidbedarf, 3 Beobachtungsliste, 4 Marktsignal
  grund TEXT NOT NULL,
  aufgenommen INTEGER NOT NULL,
  hist_geladen INTEGER,               -- wann die Stundenhistorie zuletzt vollstaendig geladen wurde
  stunden_von INTEGER,                -- aeltester und juengster Stundenpunkt beim Anbieter
  stunden_bis INTEGER,
  tage_geladen INTEGER,
  buch_zeit INTEGER,                  -- Quellzeit des juengsten Orderbuchs
  versuche INTEGER NOT NULL DEFAULT 0,
  fehler TEXT,                        -- letzter Fehler; leer nach Erfolg
  PRIMARY KEY (markt_id, item_id)
) WITHOUT ROWID;

-- Marktweite Chancen, wie das Programm sie zu einem Marktstand sah (die zehn groessten je Stand). Nie nachtraeglich geaendert ausser
-- zuletzt/gesehen: So laesst sich spaeter pruefen, was aus dem Hinweis wurde. Eine Zeile je Item und Tag des ersten Auftretens.
CREATE TABLE IF NOT EXISTS oeff_chance (
  id INTEGER PRIMARY KEY,
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  tag TEXT NOT NULL,                  -- JJJJ-MM-TT (Ortszeit) des ersten Auftretens
  art TEXT NOT NULL,                  -- haendler, duenn, breit
  name TEXT,
  quellzeit INTEGER NOT NULL,         -- Marktstand, auf dem der Hinweis beruht
  bekannt_seit INTEGER NOT NULL,      -- wann das Programm ihn hatte
  zuletzt INTEGER NOT NULL,           -- juengster Marktstand, zu dem er noch galt
  gesehen INTEGER NOT NULL DEFAULT 1,
  menge INTEGER NOT NULL,
  kaufgrenze INTEGER NOT NULL,
  einsatz INTEGER NOT NULL,
  gold INTEGER NOT NULL,              -- erwarteter Ueberschuss
  ziel INTEGER,                       -- Verkaufsziel je Stueck (bei 'haendler' der Haendlerwert)
  min_unit INTEGER,
  orderbuch INTEGER NOT NULL,         -- 1: Menge und Einsatz aus dem Orderbuch, 0: geschaetzt
  methode TEXT NOT NULL,
  UNIQUE (markt_id, item_id, tag)
);

-- Rechnungen des Investitionsdurchlaufs, wie das Programm sie zu einem Marktstand sah. Nie nachtraeglich geaendert: So laesst sich
-- spaeter pruefen, ob 'geht auf' wirklich aufging. Eine Zeile je Rezept und Marktstand.
CREATE TABLE IF NOT EXISTS inv_rechnung (
  id INTEGER PRIMARY KEY,
  markt_id INTEGER NOT NULL,
  quellzeit INTEGER NOT NULL,         -- Marktstand, auf dem die Rechnung beruht
  tag TEXT NOT NULL,                  -- JJJJ-MM-TT (Ortszeit) des Marktstands
  zauber INTEGER NOT NULL,
  rezept TEXT,
  produkt_id INTEGER NOT NULL,
  n INTEGER NOT NULL,                 -- Herstellungen
  stueck INTEGER NOT NULL,
  kosten INTEGER NOT NULL,            -- Einkauf aller Zutaten
  einstand INTEGER,                   -- je Stueck
  mindestpreis INTEGER,               -- Verkaufspreis je Stueck, ab dem der Einkauf nach Provision aufgeht
  preis_markt INTEGER,                -- billigstes Angebot minus 1 Kupfer
  ueberschuss INTEGER,                -- mit dem Angebotspreis
  ueberschuss_eigen INTEGER,          -- mit dem eigenen Median, wenn es ihn gab
  urteil TEXT NOT NULL,
  status TEXT NOT NULL,               -- gewaehlt, wartet, nicht_gewaehlt
  geschaetzt INTEGER NOT NULL,        -- 1: Mengen waren nicht aus einem frischen Orderbuch belegt
  budget INTEGER NOT NULL,
  methode TEXT NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  UNIQUE (markt_id, quellzeit, zauber)
);
CREATE INDEX IF NOT EXISTS inv_rechnung_tag ON inv_rechnung (markt_id, zauber, tag);

-- Entscheidungen der Wirtschaftsengine (handel\\auswertung\\engine, doku\\Wirtschaftsengine-Plan-2026-12-01.md). Eine Zeile je Einheit
-- und Fassung; nie nachtraeglich geaendert ausser den Ausgangsspalten, die einmal geschrieben werden, wenn der Horizont vorbei ist.
-- Die Empfehlung der Quelle engine (Tabelle empfehlung, Cockpit) verweist mit kennung auf ihre Zeile hier.
-- eingaben, alternativen, gewaehlt, annahmen: seit 1.12.2026 zlib-komprimiertes JSON (BLOB, wie roh), aeltere Zeilen JSON-Text;
-- lesen nur ueber engine.halte.lies (bzw. halte._text), das beides versteht. Die Ausgangsspalten bleiben Text.
CREATE TABLE IF NOT EXISTS entscheidung (
  id INTEGER PRIMARY KEY,
  kennung TEXT NOT NULL UNIQUE,       -- E|Einheit|Zeit
  einheit TEXT NOT NULL,              -- r:18240 (Warenkette ueber ein Rezept) oder i:12811 (ein Item)
  name TEXT,
  zeit INTEGER NOT NULL,              -- wann gerechnet
  bis INTEGER,                        -- Wissensstand eines Rueckblicks; leer = live
  horizont_bis INTEGER NOT NULL,
  fingerabdruck TEXT NOT NULL,        -- SHA-256 der Eingaben: gleich = nichts neu zu rechnen
  eingaben TEXT NOT NULL,             -- JSON: Preise (mit Stand-Zeiten), Bestand, Bedarf, Gold, Topf, Rezept
  alternativen TEXT NOT NULL,         -- JSON: jede Alternative mit Wert, Streuung, Aufteilung oder Ausschlussgrund
  gewaehlt TEXT NOT NULL,             -- JSON: Aufteilung (mix), Wirkung, Urteil, Schwelle, Schluesselitem, Hysterese
  aktion TEXT NOT NULL,               -- verkaufen | haendler | halten | verarbeiten_verkaufen | kaufen_jetzt | gleichwertig | nichts | unklar
  item TEXT,                          -- Schluesselitem des Grenzpreises
  menge INTEGER,
  grenzpreis INTEGER,                 -- Kupfer je Stueck: hier zieht die Gegenalternative gleich
  umschlag_preis INTEGER,             -- Kupfer je Stueck: ab hier wechselt die Entscheidung (Grenzpreis plus Hysterese)
  rueckfall TEXT,
  vorteil INTEGER,                    -- Kupfer gegen die Gegenalternative bis zum Horizont
  sigma INTEGER,
  qualitaet TEXT NOT NULL,            -- keine | duenn | ok (schlechtestes Item der Einheit)
  annahmen TEXT NOT NULL,             -- JSON-Liste
  grund TEXT,
  methode TEXT NOT NULL,
  ersetzt_id INTEGER REFERENCES entscheidung(id),
  beibehalten INTEGER NOT NULL DEFAULT 0,   -- 1: die Hysterese hielt die vorige Wirkung
  naechste_pruefung INTEGER,
  -- Ausgang in drei getrennten Arten (JSON), nie zu einem Gewinn vermischt; leer = Horizont noch nicht vorbei
  ausgang_belegt TEXT,                -- echte Buchungen und Kaufbelege der Items bis zum Horizont
  ausgang_simuliert TEXT,             -- gewaehlter und zweitbester Plan mit dem tatsaechlichen Preis am Horizont, Annahmen genannt
  ausgang_preis TEXT,                 -- nur die Bewegung der Angebotspreise bis zum Horizont
  ausgang_zeit INTEGER
);
CREATE INDEX IF NOT EXISTS entscheidung_einheit ON entscheidung (einheit, id);

-- Einkaufszettel der Versorgung (Stufe V4), wie das Programm ihn an einem Tag sah. Eine Zeile je Item und Tag; die erste des Tages
-- gilt und wird nie geaendert. So laesst sich spaeter neben die Kaeufe der TSM-Buchhaltung stellen, was empfohlen war.
CREATE TABLE IF NOT EXISTS vorrat_empfehlung (
  id INTEGER PRIMARY KEY,
  tag TEXT NOT NULL,                  -- JJJJ-MM-TT (Ortszeit)
  item TEXT NOT NULL,                 -- Item-Schluessel i:123
  name TEXT,
  regel TEXT NOT NULL,                -- mindest, billig, günstig, horten
  menge INTEGER NOT NULL,
  grenze INTEGER,                     -- hoechster Stueckpreis, bis zu dem die Regel galt
  kosten INTEGER,                     -- erwartete Kosten der Menge ueber die Preisstufen
  preis INTEGER,                      -- billigstes Angebot je Stueck
  mitte INTEGER,                      -- Median der Tagesmediane der Vergleichstage
  zustand_preis TEXT,                 -- günstig, normal, teuer, zu wenig Daten
  bekannt_seit INTEGER NOT NULL,
  UNIQUE (tag, item)
);

-- Jeder Importlauf mit seinen Zahlen (fuer das Importprotokoll).
CREATE TABLE IF NOT EXISTS oeff_lauf (
  id INTEGER PRIMARY KEY,
  beginn INTEGER NOT NULL,
  ende INTEGER,
  ausloeser TEXT NOT NULL,            -- hand, sammler
  ergebnis TEXT                       -- JSON
);

-- ---------------------------------------------------------------------------
-- Vergleichsmaerkte (handel\\sammler\\vergleich.py): andere Auktionshaeuser beim selben Anbieter, nur zum Vergleich.
-- Eigene Tabellen und nicht oeff_*: Keine Abfrage des eigenen Markts kennt sie, ein fremder Preis kann dort also nie landen.
-- Zeiten und Preise wie bei oeff_* (Unix, UTC; Kupfer je Stueck; NULL = kein Wert geliefert). Nichts davon wird geloescht.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS vgl_markt (
  id INTEGER PRIMARY KEY,
  anbieter TEXT NOT NULL,
  schluessel TEXT NOT NULL,           -- house_key des Anbieters
  kennung TEXT NOT NULL,              -- Region-Ruleset-Haus, zum Beispiel eu-2-110
  region TEXT NOT NULL,
  ruleset INTEGER NOT NULL,
  haus INTEGER NOT NULL,
  name TEXT,                          -- Name des Hauses beim Anbieter (Alliance Auction House)
  fraktion TEXT,                      -- Allianz, Horde oder neutral, aus dem Namen
  kurz TEXT,                          -- Kurzname aus [vergleich] maerkte
  bekannt_seit INTEGER NOT NULL,
  UNIQUE (anbieter, schluessel)
);
-- Ein Korbabruf je Markt und Quellzeit.
CREATE TABLE IF NOT EXISTS vgl_stand (
  markt_id INTEGER NOT NULL,
  quellzeit INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  items INTEGER NOT NULL,             -- geliefert (nicht angebotene Items fehlen)
  angefragt INTEGER NOT NULL,
  methode TEXT NOT NULL,              -- Methodenfassung des Imports
  anbieter_methode TEXT,              -- wie oeff_stand.anbieter_methode
  PRIMARY KEY (markt_id, quellzeit)
) WITHOUT ROWID;
-- Stundenpunkte. herkunft: 'korb' (zur Quellzeit geholt) oder 'historie' (nachgeladen; bekannt_seit spaeter).
CREATE TABLE IF NOT EXISTS vgl_preis (
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  zeit INTEGER NOT NULL,
  min_unit INTEGER,
  p10_unit INTEGER,
  median_unit INTEGER,
  mean_unit INTEGER,
  menge INTEGER,
  auktionen INTEGER,
  herkunft TEXT NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  PRIMARY KEY (markt_id, item_id, zeit)
) WITHOUT ROWID;
-- Tageswerte des Anbieters. Der Wert des laufenden Tages wird beim naechsten Abruf ersetzt.
CREATE TABLE IF NOT EXISTS vgl_tag (
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  zeit INTEGER NOT NULL,
  min_unit INTEGER,
  p10_unit INTEGER,
  median_unit INTEGER,
  mean_unit INTEGER,
  menge INTEGER,
  auktionen INTEGER,
  bekannt_seit INTEGER NOT NULL,
  PRIMARY KEY (markt_id, item_id, zeit)
) WITHOUT ROWID;
-- Kennzahlen des Anbieters (Modell), neue Zeile nur bei geaendertem Wert.
CREATE TABLE IF NOT EXISTS vgl_kennzahl (
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  zeit INTEGER NOT NULL,
  market_value INTEGER,
  historical_value INTEGER,
  trend_pct REAL,
  days_seen INTEGER,
  sold_per_day REAL,
  methode_anbieter TEXT,
  bekannt_seit INTEGER NOT NULL,
  PRIMARY KEY (markt_id, item_id, zeit)
) WITHOUT ROWID;
-- Orderbuecher wie oeff_buch, dauerhaft behalten.
CREATE TABLE IF NOT EXISTS vgl_buch (
  id INTEGER PRIMARY KEY,
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  quellzeit INTEGER NOT NULL,
  bekannt_seit INTEGER NOT NULL,
  auktionen INTEGER,
  menge INTEGER,
  menge_gespeichert INTEGER NOT NULL,
  abgeschnitten INTEGER NOT NULL,
  UNIQUE (markt_id, item_id, quellzeit)
);
CREATE TABLE IF NOT EXISTS vgl_buch_zeile (
  buch_id INTEGER NOT NULL REFERENCES vgl_buch(id),
  preis INTEGER NOT NULL,
  menge INTEGER NOT NULL,
  auktionen INTEGER NOT NULL,
  kurz INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (buch_id, preis)
) WITHOUT ROWID;
-- Fortschritt des Nachladens je Markt und Item.
CREATE TABLE IF NOT EXISTS vgl_schlange (
  markt_id INTEGER NOT NULL,
  item_id INTEGER NOT NULL,
  hist_geladen INTEGER,
  stunden_bis INTEGER,
  tage_geladen INTEGER,
  versuche INTEGER NOT NULL DEFAULT 0,
  fehler TEXT,
  fehler_zeit INTEGER,                -- letzter gezaehlter Fehler (Item-Fehler, nicht Netz/Server); nach 24 h ein neuer Versuch
  erfolg INTEGER,                     -- letzter erfolgreicher Abruf des Verlaufs
  PRIMARY KEY (markt_id, item_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS vgl_lauf (
  id INTEGER PRIMARY KEY,
  beginn INTEGER NOT NULL,
  ende INTEGER,
  ergebnis TEXT                       -- JSON
);

-- Jeder gesehene Client-Build mit dem Zeitpunkt, zu dem das Programm ihn zuerst sah (quelle: build_info = .build.info, tsm = Item-Cache von TSM).
CREATE TABLE IF NOT EXISTS client_build (
  quelle TEXT NOT NULL,
  build TEXT NOT NULL,
  erstmals INTEGER NOT NULL,
  PRIMARY KEY (quelle, build)
) WITHOUT ROWID;

-- ---------------------------------------------------------------------------
-- Aktivitaeten: eine Runde Angeln, Bergbau oder Dungeon mit ihrer Beute. Jede Zeile traegt ihre Quelle und deren stabile Kennung:
-- Ein zweiter Import derselben Datei aendert nichts. Beschreiben zwei Quellen dieselbe Runde (gleicher Charakter, ueberlappende
-- Zeit), zeigt gehoert_zu der einen auf die andere; sie zaehlt dann einmal.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS runde (
  id INTEGER PRIMARY KEY,
  quelle TEXT NOT NULL,               -- fishfry; spaeter robshandel (Journal)
  quell_id TEXT NOT NULL,             -- Kennung in der Quelle (FishFry: Charakterschluessel und Sitzungsnummer)
  art TEXT NOT NULL,                  -- angeln, bergbau, dungeon
  charakter TEXT NOT NULL,
  zone TEXT,
  unterzone TEXT,
  beginn INTEGER NOT NULL,
  ende INTEGER,                       -- leer = die Runde laeuft noch
  letzte_aktivitaet INTEGER,
  aktiv_s INTEGER,                    -- aktive Zeit laut Quelle, ohne Pausen
  auswuerfe INTEGER,
  faenge INTEGER,                     -- Auswuerfe mit Fang
  stueck INTEGER,
  beendet_durch TEXT,
  start_durch TEXT,                   -- manual = in der Quelle von Hand gestartet
  gehoert_zu INTEGER REFERENCES runde(id),
  bekannt_seit INTEGER NOT NULL,
  geaendert INTEGER,
  UNIQUE (quelle, quell_id)
);
CREATE INDEX IF NOT EXISTS runde_zeit ON runde (beginn);
CREATE TABLE IF NOT EXISTS runde_item (
  runde_id INTEGER NOT NULL REFERENCES runde(id),
  item TEXT NOT NULL,                 -- i:123 oder mit Variante i:123::1:12751
  herkunft TEXT NOT NULL,             -- angeln; spaeter bergbau, muenzen, gruppenloot
  menge INTEGER NOT NULL,
  beobachtungen INTEGER,
  erste INTEGER,
  letzte INTEGER,
  PRIMARY KEY (runde_id, item, herkunft)
) WITHOUT ROWID;
-- Nachtraegliche Korrekturen an den Grenzen der Journal-Runden. Sie gehen in jedes Neurechnen ein.
CREATE TABLE IF NOT EXISTS runde_korrektur (
  id INTEGER PRIMARY KEY,
  art TEXT NOT NULL,                  -- teilen: bei diesem Ereignis beginnt eine neue Runde; verbinden: es setzt die vorige fort
  charakter TEXT NOT NULL,
  nr INTEGER NOT NULL,                -- Nummer des Journal-Ereignisses (addon_eintrag.nr)
  zeit INTEGER NOT NULL,
  zurueckgenommen INTEGER
);
-- Zaehler einer Quelle ueber alle Faenge, auch ausserhalb von Runden (FishFry: journal.fishingHistory).
CREATE TABLE IF NOT EXISTS fang_gesamt (
  quelle TEXT NOT NULL,
  item TEXT NOT NULL,
  gefangen INTEGER NOT NULL,
  geoeffnet INTEGER NOT NULL DEFAULT 0,
  erster INTEGER,
  letzter INTEGER,
  zone TEXT,
  unterzone TEXT,
  bekannt_seit INTEGER NOT NULL,
  geaendert INTEGER,
  PRIMARY KEY (quelle, item)
) WITHOUT ROWID;

-- Pruefungen der Datenqualitaet und besondere Vorkommnisse.
CREATE TABLE IF NOT EXISTS zustand (
  id INTEGER PRIMARY KEY,
  zeit INTEGER NOT NULL,
  quelle TEXT NOT NULL,
  stufe TEXT NOT NULL,
  text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS zustand_zeit ON zustand (zeit);
"""


def jetzt():
    return int(time.time())


def verbinde(pfad, nur_lesen=False):
    """Oeffnet die Datenbank. Schreibend nur im Projektordner (Schreibschranke)."""
    pfad = Path(pfad)
    if nur_lesen:
        con = sqlite3.connect(pfad.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
    else:
        schranke.erlaubt(pfad)
        schranke.ordner(pfad.parent)
        con = sqlite3.connect(str(pfad), timeout=30)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        # Die -wal-Datei schrumpft sonst nie: nach einem Lauf mit vielen Schreibvorgaengen (oder wenn ein Leser den Checkpoint
        # aufhielt) blieb sie bei 20 MB stehen. 8 MiB = doppelter Normalumfang (Auto-Checkpoint bei 1000 Seiten zu 4 KiB, gut 4 MiB):
        # im Alltag wird nichts abgeschnitten und neu angelegt, nach Spitzen faellt sie beim naechsten Checkpoint auf 8 MiB zurueck.
        con.execute("PRAGMA journal_size_limit=8388608")
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _ergaenze_spalten(con):
    """Spalten, die spaeter dazukamen, in einer bestehenden Datenbank nachtragen."""
    def spalten(tabelle):
        return {z[1] for z in con.execute("PRAGMA table_info(%s)" % tabelle)}
    scan = spalten("scan")
    if "bekannt_seit" not in scan:
        con.execute("ALTER TABLE scan ADD COLUMN bekannt_seit INTEGER")
        con.execute("ALTER TABLE scan ADD COLUMN abgeschnitten INTEGER NOT NULL DEFAULT 0")
        con.execute("ALTER TABLE scan ADD COLUMN anzahl INTEGER")
        # Handeingaben kannte das Programm sofort. Scans des Addons erst beim Abgleich: aus addon_eintrag nachtragen.
        con.execute("UPDATE scan SET bekannt_seit=zeit WHERE quelle<>'addon'")
        for z in con.execute("SELECT zeit, bekannt_seit, inhalt FROM addon_eintrag WHERE art='scan'").fetchall():
            try:
                d = json.loads(z["inhalt"])
            except ValueError:
                continue
            voll = len(d.get("zeilen") or []) >= (d.get("anzahl") or 0)
            con.execute("UPDATE scan SET bekannt_seit=?, anzahl=?, abgeschnitten=? WHERE quelle='addon' AND item=? AND zeit=? AND bekannt_seit IS NULL",
                        (z["bekannt_seit"], d.get("anzahl"), 0 if voll else 1, "i:%s" % d.get("item"), z["zeit"]))
        con.execute("UPDATE scan SET bekannt_seit=zeit WHERE bekannt_seit IS NULL")
    runde = spalten("runde")
    for name, typ in (("muenzen", "INTEGER NOT NULL DEFAULT 0"),     # persoenliches Muenzgold der Runde in Kupfer (eigene Muenzmeldungen)
                      ("nebenfunde", "INTEGER NOT NULL DEFAULT 0"),  # Ereignisse der anderen Taetigkeit in dieser Runde (ein Abbau beim Angeln)
                      ("offline_s", "INTEGER NOT NULL DEFAULT 0"),   # abgezogene Offline-Zeit
                      ("afk_s", "INTEGER NOT NULL DEFAULT 0"),       # abgezogene AFK-Zeit
                      ("unsicher", "INTEGER NOT NULL DEFAULT 0"),    # 1: die Grenze der Runde ist nicht sicher (laengere Abwesenheit)
                      ("erste_nr", "INTEGER"),                       # Journal-Ereignis, mit dem die Runde beginnt (fuer 'verbinden')
                      ("teilbar_nr", "INTEGER")):                    # Journal-Ereignis nach der laengsten Pause (fuer 'teilen')
        if runde and name not in runde:
            con.execute("ALTER TABLE runde ADD COLUMN %s %s" % (name, typ))
    if "menge" not in spalten("markierung"):
        con.execute("ALTER TABLE markierung ADD COLUMN menge INTEGER")
    # Gemeinsame Empfehlungen in der Historie (Cockpit C4); alte Zeilen behalten leere Felder.
    empfehlung = spalten("empfehlung")
    for name, typ in EMPFEHLUNG_NEU + EMPFEHLUNG_AUSGANG:
        if empfehlung and name not in empfehlung:
            con.execute("ALTER TABLE empfehlung ADD COLUMN %s %s" % (name, typ))
    # Methode der Kennzahlen des Anbieters (H9); alte Zeilen bleiben leer, sie ist fuer sie nicht bekannt.
    if "methode_anbieter" not in spalten("oeff_kennzahl"):
        con.execute("ALTER TABLE oeff_kennzahl ADD COLUMN methode_anbieter TEXT")
    if "anbieter_methode" not in spalten("oeff_stand"):
        con.execute("ALTER TABLE oeff_stand ADD COLUMN anbieter_methode TEXT")
    for tabelle, name, typ in UMBAU_SPALTEN:
        da = spalten(tabelle)
        if da and name not in da:
            con.execute("ALTER TABLE %s ADD COLUMN %s %s" % (tabelle, name, typ))


# Spalten aus dem Gesamtreview vom 1.12.2026 (B3, B4, B6b, B9, gemeinsame Zutaten). Vor dem Nachtragen sichert der Sammler die
# Datenbank (offene_umbauten, dienst.py); Nachtragen ist mehrfach ohne Folgen.
UMBAU_SPALTEN = (("addon_eintrag", "generation", "TEXT NOT NULL DEFAULT ''"),
                 # Eigene Buchhaltung (Autonomie, 1.12.2026): woher eine Zeile stammt; alles Bisherige ist von TSM.
                 ("buchung", "quelle", "TEXT NOT NULL DEFAULT 'tsm'"),
                 ("auktion_ende", "quelle", "TEXT NOT NULL DEFAULT 'tsm'"),
                 ("geldbewegung", "quelle", "TEXT NOT NULL DEFAULT 'tsm'"),
                 ("kauf_beleg", "unsicher", "INTEGER NOT NULL DEFAULT 0"),
                 ("kauf_beleg", "nachweis", "INTEGER"),
                 ("liste_zeile", "aus_lager", "INTEGER NOT NULL DEFAULT 0"),
                 ("vgl_schlange", "fehler_zeit", "INTEGER"),
                 ("vgl_schlange", "erfolg", "INTEGER"),
                 # Berufsleveln (Stufe Z): alle vier Skillstufen und die Herkunft eines Rezepts. Nach dem Nachtragen liest
                 # rezeptdatei.verarbeite die Recipes.lua einmal neu ein (herkunft ist dann noch leer).
                 ("rezept_alle", "stufe_gelb", "INTEGER"),
                 ("rezept_alle", "stufe_gruen", "INTEGER"),
                 ("rezept_alle", "stufe_grau", "INTEGER"),
                 ("rezept_alle", "herkunft", "TEXT"),
                 ("rezept_alle", "rezept_item", "TEXT"),
                 ("rezept_alle", "lernkosten", "INTEGER"),
                 ("rezept_alle", "lern_hinweis", "TEXT"))


def offene_umbauten(con):
    """Was richte_ein an einer bestehenden Datenbank nachtragen wuerde (Spalten aus UMBAU_SPALTEN, Tabelle kauf_zuteilung):
    [Text]. Leer bei einer neuen oder schon umgebauten Datenbank. Nur lesend."""
    aus = []
    for tabelle, name, _ in UMBAU_SPALTEN:
        da = {z[1] for z in con.execute("PRAGMA table_info(%s)" % tabelle)}
        if da and name not in da:
            aus.append("%s.%s" % (tabelle, name))
    if (con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kauf_beleg'").fetchone()
            and not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kauf_zuteilung'").fetchone()):
        aus.append("kauf_zuteilung")
    return aus


EMPFEHLUNG_NEU = (("zweck", "TEXT"), ("topf", "TEXT"), ("quelle", "TEXT"), ("grenze", "INTEGER"), ("einsatz", "INTEGER"), ("zielbestand", "INTEGER"),
                  ("bestand", "INTEGER"), ("gueltig_bis", "INTEGER"), ("beleg", "TEXT"), ("warum", "TEXT"))
EMPFEHLUNG_AUSGANG = (("ausgang", "TEXT"), ("ausgang_zeit", "INTEGER"), ("ausgang_bestand", "INTEGER"))


def richte_ein(con):
    """Legt fehlende Tabellen an und prueft die Schemaversion."""
    with con:
        con.executescript(SCHEMA)
        _ergaenze_spalten(con)
        # Tabellen der eigenen Erfassung und der Spieldaten: die DDL steht in den Modulen (spaeter Import wegen des Kreises).
        from ..sammler import eigen_bestand, eigen_buch, eigen_rezepte, spieldaten
        for modul in (eigen_bestand, eigen_rezepte, eigen_buch, spieldaten):
            modul.richte_ein(con)
        zeile = con.execute("SELECT wert FROM meta WHERE schluessel='schema_version'").fetchone()
        if zeile is None:
            con.execute("INSERT INTO meta (schluessel, wert) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
            con.execute("INSERT OR IGNORE INTO meta (schluessel, wert) VALUES ('angelegt', ?)", (str(jetzt()),))
        elif int(zeile["wert"]) > SCHEMA_VERSION:
            raise RuntimeError("Die Datenbank hat Schemaversion %s, das Programm kennt nur %d" % (zeile["wert"], SCHEMA_VERSION))
    return con


def oeffne(pfad):
    return richte_ein(verbinde(pfad))


def melde(con, quelle, stufe, text, zeit=None):
    """Traegt eine Pruefung oder ein Vorkommnis in die Tabelle zustand ein. stufe: ok, hinweis, warnung, fehler."""
    con.execute("INSERT INTO zustand (zeit, quelle, stufe, text) VALUES (?,?,?,?)", (zeit or jetzt(), quelle, stufe, text))


def merke_build(con, quelle, build, zeit=None):
    """Haelt einen Client-Build fest, wenn er neu ist. Gibt True zurueck, wenn er neu war; ein neuer Build nach einem schon
    bekannten steht zusaetzlich als Hinweis in zustand."""
    if not build:
        return False
    zeit = zeit or jetzt()
    with con:
        vorher = con.execute("SELECT build FROM client_build WHERE quelle=? ORDER BY erstmals DESC LIMIT 1", (quelle,)).fetchone()
        if con.execute("INSERT OR IGNORE INTO client_build (quelle, build, erstmals) VALUES (?,?,?)", (quelle, str(build), zeit)).rowcount == 0:
            return False
        if vorher is not None:
            melde(con, "client", "hinweis", "Neuer Client-Build laut %s: %s (vorher %s)" % (quelle, build, vorher[0]), zeit)
    return True


def meta_lies(con, schluessel, standard=None):
    z = con.execute("SELECT wert FROM meta WHERE schluessel=?", (schluessel,)).fetchone()
    return z["wert"] if z else standard


def meta_setze(con, schluessel, wert):
    con.execute("INSERT INTO meta (schluessel, wert) VALUES (?,?) ON CONFLICT(schluessel) DO UPDATE SET wert=excluded.wert",
                (schluessel, str(wert)))
