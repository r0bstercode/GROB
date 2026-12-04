# Datenbank des Handelsassistenten (Stand 04.12.2026)

Eine SQLite-Datei: `daten\handel.sqlite`, WAL-Modus. Das Schema steht in `handel\daten\db.py` (`SCHEMA`, dort sind die Spalten einzeln kommentiert). Einige Module legen ihre Tabellen selbst an: `handel\sammler\spieldaten.py` (`spiel_*`), `eigen_buch.py`, `eigen_bestand.py` und `eigen_rezepte.py` (`eigen_*`, `bestand_teil`). Beispielnamen in dieser Anleitung (`Tom Eiche-PvP`) sind erfunden.

Grundregeln:

- **Preise** stehen in Kupfer als ganze Zahl (10.000 Kupfer = 1 Gold) und gelten je Stück.
- **Zeiten** sind Unix-Sekunden. Ausnahme: `gold_verlauf.minute` zählt Minuten, Termine stehen als Text `JJJJ-MM-TT`.
- **`bekannt_seit`** ist der Zeitpunkt, zu dem das Programm eine Zeile zum ersten Mal gesehen hat. Bei den Preistabellen steht er am Stand (`stand.bekannt_seit`), nicht an jeder Zeile.
- **Markt und Quellzeit** einer Preiszeile ergeben sich aus ihrem Stand: `stand.markt` und `stand.download_time`.
- Es wird fast nichts gelöscht. Was aus einer Quelle verschwindet, bekommt `fehlt_seit` oder `entfernt_seit`; gelöschte Listen und Zeilen bleiben als Grabstein (`geloescht`). Ausnahme ist die tägliche Verdichtung (`handel\daten\verdichtung.py`): Stundenpunkte des Marktanbieters (`oeff_preis`, Auflösung `h`) werden nach `[verdichtung] tage` zu Tageswerten, von `oeff_kennzahl` bleibt je Tag die letzte Zeile.

## Quellen und Rohtext

### `datei_version`: jede gesehene Fassung einer Quelldatei

| Spalte | Inhalt |
|---|---|
| `quelle` | `preisdatei`, `tsm`, `syndicator`, `fojji` (FojjiCore.lua), `rezeptdatei` (Recipes.lua), `addon` (SavedVariables von RobsHandel), `fishfry` |
| `pfad`, `sha256`, `groesse`, `mtime` | Pfad, Prüfsumme, Bytes, Änderungszeit der Datei. Schlüssel: Pfad + Prüfsumme |
| `bekannt_seit`, `zuletzt_gesehen` | erstes und letztes Lesen dieser Fassung |
| `ergebnis` | `ok`, `abgewiesen` (unvollständig oder unlesbar) oder `abgewiesen, roh gesichert` |
| `hinweis` | Klartext zum Ergebnis |
| `aufbau` | nur Preisdatei: JSON mit der Zeilenfolge (`roh.id` und Zeilenende). Daraus lässt sich die Datei bytegenau wieder zusammensetzen |
| `app_version`, `last_sync` | nur Preisdatei: Angaben der TSM-App aus der Zeile `APP_INFO` |

### `roh`: Rohtext, zlib-gepackt

| Spalte | Inhalt |
|---|---|
| `art` | `preiszeile` (eine Zeile der Preisdatei, ohne Zeilenende), `liste` (eine Liste aus TradeSkillMaster.lua), `datei` (ganze Datei im Notfall) |
| `tag`, `markt` | z. B. `AUCTIONDB_NON_COMMODITY_DATA` und `PvP-Horde`; bei Listen der Listenname und Realm oder Charakter |
| `download_time` | `downloadTime` der Zeile, bei `APP_INFO` das `lastSync`, bei Listen 0 |
| `sha256`, `laenge` | Prüfsumme und Länge des ungepackten Texts |
| `daten` | der gepackte Text |

Preiszeilen werden immer und vollständig gesichert. Listen der TSM-Buchhaltung werden als Rohtext einmal am Tag gesichert (die erste Fassung des Tages) und immer dann, wenn ihre Auswertung scheitert; dazwischen stehen ihre Zeilen vollständig in `buchung`, `auktion_ende` und `geldbewegung`.

### `stand`: ein Eintrag je Tag, Markt und `downloadTime`

| Spalte | Inhalt |
|---|---|
| `tag`, `markt`, `download_time` | Kennung des Stands |
| `roh_id` | der Rohtext dazu |
| `takt` | `stunde`, `tag` oder `unbekannt` |
| `zeilen`, `unlesbar` | gelesene und nicht lesbare Itemzeilen |
| `felder` | Feldliste der Quelle als JSON |
| `abstand_s` | Sekunden seit dem vorigen Stand desselben Tags |
| `luecke_s` | leer, wenn keine Lücke; sonst die Dauer der Lücke in Sekunden (Schwellen in `einstellungen.toml`) |
| `pruefung` | `ok`, `ok; Hinweis: …` oder `nicht ausgewertet: <Grund>` |
| `ausgewertet` | 0 = keine Zeilen in den Preistabellen; sonst Version der Auswertung |
| `abweichend` | 1 = gleicher Zeitstempel wie ein früherer Stand, aber anderer Inhalt. Beide Rohtexte bleiben, ausgewertet wird nur der erste |

## Preise

`item_schluessel(nr, schluessel)` gibt jedem Item-Schlüssel (`i:12360`, `i:15265::1:12752`) eine kurze Nummer.

Der Schlüssel der Preistabellen ist Stand + Item (`stand_id`, `item_nr`). Ein Preis 0 in der Quelle bedeutet „kein Wert" und steht hier als leer (NULL).

| Tabelle | Quelle (Tag) | Spalten |
|---|---|---|
| `preis_stunde` | `…NON_COMMODITY_DATA`, das eigene Auktionshaus | `min_buyout` Mindestpreis; `num_auctions` Zahl der Auktionen, nicht Stück; `mv_recent` aktueller Wert von TSM |
| `markt_stunde` | `…NON_COMMODITY_SCAN_STAT` | `market_value` Marktwert über 14 Tage |
| `preis_tag` | fünf Tages-Tags | `historical` (60 Tage, eigenes AH), `region_market_value`, `region_historical`, `region_sale` (regionaler Verkaufspreis), `region_sold_per_day_t` und `region_sale_percent_t` in Tausendsteln. Je Stand ist nur die Spaltengruppe seines Tags gefüllt |

### `item`: dauerhafte Itemtabelle aus dem TSM-Cache

`item_nr`, `name`, `item_level`, `min_level`, `max_stack`, `vendor_sell` (Erlös beim Händler), `inv_slot`, `texture`, `class_id`, `sub_class_id`, `quality`, `is_bop`, `is_crafting_reagent`, `expansion_id`, `crafted_quality`, `vendor_buy` (Einkaufspreis beim Händler, aus TSM `vendorItems`), `cache_version`, `erste_sichtung`, `letzte_sichtung`, `geaendert`. TSM leert seinen Cache bei einem neuen Client-Build; die Zeilen hier bleiben.

## Buchhaltung aus TSM

TSM addiert gleiche Buchungen innerhalb von fünf Minuten in dieselbe Zeile. Der Schlüssel einer Zeile ist deshalb alles außer Menge oder Betrag; `doppel` zählt völlig gleiche Schlüssel in einer Datei durch (bisher immer 0).

| Tabelle | Schlüssel | Menge | Inhalt |
|---|---|---|---|
| `buchung` | `realm`, `art` (`verkauf`/`kauf`), `item`, `stack_size`, `price`, `other_player`, `player`, `time`, `source` | `quantity` | Käufe und Verkäufe. `price` je Stück; bei Auktionsverkäufen ist die Provision schon abgezogen. `source`: `Auction`, `Vendor`, `COD`, `Trade`. `time` ist bei Auktionen nur ungefähr |
| `auktion_ende` | `realm`, `art` (`abgelaufen`/`abgebrochen`), `item`, `stack_size`, `player`, `time` | `quantity` | Auktionen ohne Verkauf |
| `geldbewegung` | `realm`, `art` (`einnahme`/`ausgabe`), `typ`, `other_player`, `player`, `time` | `amount` | Porto, Reparatur, Überweisungen |

Alle drei tragen `bekannt_seit`, `geaendert` (letzte Änderung der Menge), `fehlt_seit` (Zeile steht nicht mehr in der TSM-Datei) und `quelle` (`tsm` oder `eigen`). `buchung_aenderung(tabelle, zeile_id, zeit, alt, neu)` hält jede Mengenänderung fest.

Ohne TSM bucht das Addon selbst (`handel\sammler\eigen_buch.py`): `eigen_buchung`, `eigen_auktion_ende` und `eigen_geld` haben dieselben Spalten wie die drei Tabellen oben und dazu `herkunft` (der Eintrag des Addons). In die gemeinsamen Tabellen kommen eigene Zeilen (`quelle` `eigen`, `doppel` < 0) nur für Zeiten nach der letzten TSM-Buchung des Charakters.

## Gold und Bestand

| Tabelle | Inhalt |
|---|---|
| `gold_verlauf(charakter, minute, kupfer)` | TSM `goldLog`; auf Forever auf ganze Goldstücke gerundet |
| `gold_stand(quelle, charakter, zeit, kupfer)` | genauer Goldstand laut `tsm` oder `syndicator`; neue Zeile nur bei geändertem Wert |
| `bestand_aufnahme` | eine Aufnahme je Quelle und Charakter (`Name-Realm`), nur wenn sich der Inhalt geändert hat: `quelle`, `charakter`, `sha256`, `datei_mtime`, `bekannt_seit`, `plaetze` |
| `bestand` | Zeilen einer Aufnahme: `ort` (`tasche`, `bank`, `post`, `auktion`), `platz`, `item_id`, `item`, `menge`, `gebunden`, `qualitaet`, `link`, `ablauf`, `auktion_id`. Bei TSM gibt es nur Ort, Item und Menge |
| `bestand_teil` | welcher Teil (`ort`) eines Charakters wann zuletzt vom Addon gelesen wurde (`quelle` `eigen`): `charakter`, `ort`, `zeit`, `plaetze`. Unterscheidet „nie gesehen“ (keine Zeile) von „leer“ |
| `lagerwert_tag(tag, wert, frei, preisstand, posten, zeit, quelle)` | Lagerwert je Kalendertag (seit 03.12.2026, S7): `tag` JJJJ-MM-TT, `wert` und `frei` in Kupfer (Rechnung `auswertung\lagerwert.py`, dieselbe wie die Kachel der Lagerseite), `preisstand` Zeit des Marktstands, `posten` handelbare Posten, `zeit` wann geschrieben. Der Dienst schreibt bei jeder neuen Datenlage den heutigen Stand (der letzte des Tages bleibt). `quelle` `laufend` oder `nachgefuellt`: beim ersten Start nach dem Einbau rückwirkend aus den gespeicherten Bestandsaufnahmen und Preisen mit dem Wissensstand am Tagesende; `frei` ist dort leer, weil Reservierungen nur für heute bekannt sind |

Der aktuelle Bestand ist die neueste Aufnahme je Charakter. „Handelbar" heißt: nicht gebunden; laufende Auktionen zählen dabei nicht mit.

## Von Hand gepflegte Dateien

| Tabelle | Inhalt |
|---|---|
| `konfig_version` | jede Fassung von `einstellungen.toml`, `ereignisse.toml`, `beobachtung.toml` mit Text, Prüfsumme, Zeit und Ergebnis |
| `ereignis` | Termine; Schlüssel `kennung` + `fassung`. Felder wie in `ereignisse.toml`, dazu `bekannt_seit` und `entfernt_seit`. Frühere Fassungen bleiben |
| `beobachtung` | `versuch`, `gruppe`, `item`, `name`, `bekannt_seit`, `entfernt_seit` |

## Rezepte, AH-Prüfung, Festlegungen (seit M2)

| Tabelle | Inhalt |
|---|---|
| `rezept` | Rezepte, die ein Charakter kann, aus `FojjiCore.lua`: `zauber` (Zauber-ID), `beruf`, `name`, `produkt` (Item-Schlüssel), `ausbeute` |
| `rezept_zutat` | `zauber`, `item`, `menge` je Herstellung |
| `rezept_kann` | welcher Charakter (Kennung aus FojjiCore) das Rezept kann |
| `rezept_alle`, `rezept_alle_zutat` | Rezepte aller Berufe aus `FojjiCore_Professions\Data\Recipes.lua`: `zauber`, `beruf`, `name`, `produkt`, `ausbeute`, `fertigkeit` (ab der das Rezept lernbar ist, orange), `stufe_gelb`, `stufe_gruen`, `stufe_grau`, `herkunft` (`automatisch`, `lehrer`, `haendler`, `beute`, `quest`, `fund`, `unbekannt`), `rezept_item` (das Rezept als Gegenstand), `lernkosten` (Kupfer beim Lehrer oder Händler), `lern_hinweis` (z. B. Ruf nötig, andere Währung), `daten_build`, `bekannt_seit`; Zutaten mit `item` und `menge`. Jede neue Fassung der Datei ersetzt den Stand. Eine Abklingzeit oder nötige Spezialisierung steht nicht darin (Berufsleveln vermutet beides, `handel\auswertung\berufleveln.py`) |
| `rezept_alle_archiv` | frühere Fassungen von `rezept_alle`, vor dem Ersetzen kopiert: `ersetzt` (Zeitpunkt), `daten_build`, die Spalten des Rezepts und `zutaten` als JSON |
| `spiel_item`, `spiel_rezept`, `spiel_rezept_zutat`, `spiel_spezialisierung` | Items und Rezepte aus den Spieldaten des installierten Clients (`handel\sammler\spieldaten.py`, nur gelesen), je Zeile mit `build`. `spiel_rezept` hat die Skillstufen, `rezept_item` und `erwerb` (AcquireMethod), aber keine Herkunft; dazu `verlangt_zauber` (seit Welle 7): der Zauber, den das Rezept als Gegenstand verlangt (`ItemSparse.RequiredAbility`, z. B. Armorsmith), `0` = verlangt nichts, leer = kein Gegenstand (Rezepte nur vom Lehrer: die Spieldaten sagen dazu nichts). `spiel_spezialisierung` (`zauber`, `beruf`, `name` in der Sprache des Clients): die so verlangten Zauber, die selbst eine Fähigkeit desselben Berufs sind. Daraus werden nur Lücken in `item` und `rezept_alle` gefüllt; Merker `meta.spieldaten_stand` (endet auf `|f<FASSUNG>`; steigt `FASSUNG`, liest der nächste Lauf neu). Ältere Datenbanken bekommen die Spalte `verlangt_zauber` beim Einrichten (`spieldaten.migriere`, beim Öffnen der Datenbank und vor jedem Lesen der Spieldaten); gefüllt wird sie beim nächsten Lesen, also nach dem nächsten Start des Sammlers |
| `eigen_beruf`, `eigen_rezept`, `eigen_spezialisierung` | eigene Erfassung der Berufe aus dem Addon (`Berufe.lua`, `handel\sammler\eigen_rezepte.py`): je Charakter und Beruf `besitzer` (wie in `rezept_kann`), `linie`, `rang`, `max`, Zahl der Rezepte und Zeiten; je Rezept `zutaten` (JSON), `offen`, `ersatz`, `kann_neu`. Ist FojjiCore aktiv, ergänzt sie nur Fehlendes. `eigen_spezialisierung` (seit Welle 7): je Charakter `zauber` (JSON-Liste der Spezialisierungen, die das Addon mit `IsPlayerSpell` fand; `[]` = geprüft, keine), `zeit` (im Spiel geprüft), `uebernommen`. Ein älteres Addon ohne das Feld ändert nichts; die Namen stehen in `spiel_spezialisierung` |
| `empfehlung` | Entscheidungshistorie: je Empfehlung und Kalendertag eine Zeile. `kennung` (Art, Item, Tag, beim Einstellen der Charakter), `art` (einstellen, haendler, verarbeiten, halten), `erstmals`, `zuletzt`, `gesehen`, `datenstand` (Zeit des Preisstands), `regel` (Fassung der Einstellungen), `menge`, `preis`, `erwartet`, `netto`, `alternative`, `alternative_kupfer`, `grund`. Der Ausgang steht nicht in der Tabelle; er wird beim Lesen aus `addon_eintrag`, `buchung` und `charge` zugeordnet |
| `charge`, `charge_zutat` | Eine Herstellung, im Fenster unter „Chargen" angelegt: `zauber`, `produkt`, `rezept`, `zeit`, `anzahl` Herstellungen, `stueck`, `vorbestand` (Stück des Produkts, die schon da lagen), `entscheidung` (JSON mit der Rechnung beim Anlegen), `storniert`. Zutaten mit `item`, `menge`, `herkunft` (`gekauft`, `unklar`, `zukauf`), `einstand` (leer, wenn unbekannt), `alternativ` (was die Menge direkt verkauft gebracht hätte). Verkäufe stehen nicht hier; sie kommen beim Anzeigen aus `buchung` |
| `scan`, `scan_zeile` | Orderbuch eines Items aus einer AH-Prüfung: `quelle` `hand` (auf der Itemseite eingetippt) oder `addon`. `zeit` ist der Zeitpunkt der Prüfung im Spiel, `bekannt_seit` der Zeitpunkt, zu dem das Programm davon erfuhr. `abgeschnitten` = 1: nur die billigsten Stufen sind gespeichert; `anzahl`: Stufen laut Client. Je Zeile `preis` je Stück in Kupfer, `menge`, `eigene` (0 fremd, 1 eigen, 2 unklar). Für Preisvorschläge gilt eine Prüfung eine Stunde, für die Bestätigung eines Kaufkandidaten zehn Minuten |
| `markierung` | eigene Festlegung je Item: `verkaufen`, `behalten`, `reserviert`. Bei `reserviert` wahlweise `menge`: so viele Stück bleiben für den eigenen Gebrauch, der Rest ist frei. Jede Änderung ist eine Zeile; es gilt die letzte |

## Charaktere, Profile, Listen und Käufe

| Tabelle | Inhalt |
|---|---|
| `charakter` | ein Charakter je `schluessel` (`Name-Realm`, z. B. `Tom Eiche-PvP`): `name`, `realm`, `klasse`, `rasse`, `fraktion`, `level`, `gilde`, `quelle`, Zeiten. Die Spalten `hand_*` trägt man auf der Seite von Hand ein; sie gehen dem Import vor, ein Import überschreibt sie nie |
| `charakter_beruf` | Beruf eines Charakters: `rang`, `max` (Höchststufe des Lehrer-Rangs), `quelle`, `zeit`, dazu `hand_rang` und `hand_max` von Hand |
| `profil` | eine Kopie einer Vorlage aus `vorlagen.toml` für einen Charakter oder den Account: `name`, `besitzer`, `vorlage`, `vorlage_fassung` und `vorlage_stand` (der übernommene Katalog; ändert sich die Vorlage, rechnet das Profil bis zum Übernehmen mit dem alten Stand), `aktivitaet`, `einheiten_je_woche`, `reserve_wochen`, `budget_kupfer`, `gruppe`, `aktiv` |
| `liste` | eine Liste: `art` (`wunsch` beobachten, `vorrat` dauerhaft halten, `wagen` einmal kaufen), `name`, `besitzer`, `profil_id`, `zweck` (z. B. `versorgung`, `beruf`, `produktion`), `frist`, `herkunft`, `rev` (steigt bei jeder angenommenen Änderung), `erledigt`, `geloescht`. Was eine Berufsliste vorhat (Beruf, Charakter, von, bis), steht in `meta` unter `vorhaben:L<id>` |
| `liste_zeile` | eine Zeile je Liste und Item: `min`, `ziel`, `max`, `menge`, `verbraucht`, `aus_lager` (aus dem eigenen Bestand zurückgelegt), `kauflimit`, `zielpreis`, `prioritaet`, `weg`, `alternativen`, `notiz`, `rev`, `feld_rev`, `geloescht` |
| `liste_aenderung` | jede Änderung an Listen, die das Addon gemeldet hat (`nr`, `charakter`, `op`, `ziel`), mit `ergebnis` und `text`; jede `nr` wird einmal angewandt |
| `kauf_beleg` | ein belegter Kauf, genau einmal, gleich wie viele Quellen ihn melden (TSM-Buchhaltung, Post, Kaufereignis des Addons): `kennung`, `charakter`, `item`, `zeit`, `menge`, `kupfer`, `zustand`, `quellen`, `unsicher`, `nachweis`. Nie aus einer Bestandsänderung |
| `kauf_zuteilung` | welche Menge eines Kaufbelegs welcher Listenzeile zugeteilt ist (`beleg_kennung`, `zeile_id`, `menge`, `zeit`); einmal geschrieben, nie umverteilt |
| `raid_alt`, `raid_zeile_alt` | nur in älteren Datenbanken: der frühere Raidkorb (`raid`, `raid_zeile`) nach der Übernahme in Listen, umbenannt und zum Nachsehen behalten |

## Entscheidungen und Rechnungen

| Tabelle | Inhalt |
|---|---|
| `entscheidung` | eine Entscheidung der Engine mit allem, was sie dabei sah: `kennung`, `einheit`, `zeit`, `bis`, `fingerabdruck`, `eingaben`, `alternativen`, `gewaehlt`, `annahmen` (seit 01.12.2026 zlib-gepacktes JSON), `aktion`, `item`, `menge`, `grenzpreis`, `vorteil`, `sigma`, `grund`, `methode`. Nie nachträglich geändert außer den Ausgangsspalten (`ausgang_*`), die einmal geschrieben werden, wenn der Horizont vorbei ist |
| `inv_rechnung` | eine Rechnung des Investitionsdurchlaufs je Rezept und Marktstand: `zauber`, `rezept`, `produkt_id`, `n`, `stueck`, `kosten`, `einstand`, `mindestpreis`, `preis_markt`, `ueberschuss`, `urteil`, `status`, `geschaetzt`, `budget`. Nie geändert; so lässt sich später prüfen, ob „geht auf“ aufging |
| `vorrat_empfehlung` | der Einkaufszettel der Versorgung, wie er an einem Tag aussah: je Item und Tag eine Zeile (`regel`, `menge`, `grenze`, `kosten`, `preis`, `mitte`, `zustand_preis`); die erste des Tages gilt |
| `raid_ausnahme` | „Trotzdem jetzt einstellen“ je Item statt halten bis zum Raidstart: `item`, `termin`, `bis` (Ende des Termins), `seit` |

## Betrieb

| Tabelle | Inhalt |
|---|---|
| `lauf` | ein Eintrag je Programmlauf: `start`, `herzschlag` (jede Minute), `ende`, `pid`, `version`, `hinweis`. Feiner schreibt der Dienst je Takt `daten\herzschlag.json` (keine Tabelle): `zeit`, `takt` (Nummer), `start`, `pid`, `version`, `quellen` (je Quelle Zeit und Ergebnis der letzten Verarbeitung); daraus und aus `herzschlag` liest `handel\sammlerstatus.py` „Sammler läuft / läuft nicht“ |
| `zustand` | Prüfungen und Vorkommnisse: `zeit`, `quelle`, `stufe` (`ok`, `hinweis`, `warnung`, `fehler`), `text` |
| `groesse` | belegte Größe der Datenbank nach jedem neuen Stundenstand, für die Hochrechnung |
| `papier_lauf` | Probekonto: der ganze Zustand eines Laufs als JSON (`zustand`), dazu `kennung` (`live`), `konfig_sha`, `geaendert`, `stand_id`. Im Zustand: drei Konten (`halb`, `normal`, `doppelt`) mit Bargeld und Positionen, die Gelegenheiten (`faelle`, Schlüssel Signalart, Item, Kalendertag) und die Zahl der Stundenstände und Lücken. Der Zustand entsteht allein aus den Stundenständen und lässt sich mit `python -m handel replay` neu rechnen |
| `addon_eintrag` | Einträge aus den SavedVariables des Addons RobsHandel: `nr` (fortlaufend im Addon), `art` (`scan`, `scanlauf`, `gebuehr`, `rechnung`, `auktionen`, `besuch`, `einstellung`, `kauf`, `abbruch`, `selbsttest`, `regeltest`), `zeit`, `charakter`, `inhalt` (JSON), `bekannt_seit`. Ein vollständiger Scan steht zusätzlich in `scan` und `scan_zeile` mit `quelle` = `addon` |
| `alarm` | jeder Zeitpunkt, an dem alle Bedingungen für einen Alarm erfüllt waren: `zeit`, `charakter`, `wert` (erwarteter Mehrerlös in Kupfer), `minuten`, `items` (JSON-Liste der Item-Schlüssel), `preisstand`, `laut` (1 = Ton und Benachrichtigung, 0 = Alarm war ausgeschaltet), `text` |
| `client_build` | jeder gesehene Client-Build mit dem Zeitpunkt, zu dem das Programm ihn zuerst sah (`quelle` `build_info` oder `tsm`) |
| `meta` | Schlüssel und Wert (Text, oft JSON): `schema_version`, `angelegt`; Prüfsummen und Tags der zuletzt eingelesenen Quellen (`tsm_liste_sha:…`, `tsm_roh_tag:…`, `tsm_goldlog_sha:…`, `tsm_auctionprices_sha:…`, `tsm_itemcache_sha`, `tsm_vendor_sha`, `tsm_app_version`, `syndicator_version`, `spieldaten_stand`); Addon-Austausch (`addon_generation`, `addon_quittung`, `journal_verworfen`); Betrieb (`letzte_sicherung`, `verdichtung_tag`, `update_pruefung`: letzter Versuch der Update-Prüfung als JSON mit `zeit`, `neueste`, `fehler`); einmalige Umbauten (`listen_migration`, `belege_migration`); Vorhaben von Berufslisten (`vorhaben:L<id>`) und Aufträge aus dem Spiel (`berufsauftrag:<kennung>`); Wahl auf Seiten (`zweck_wahl`, `radar_wahl`, `aktivitaeten_kurzrunden_zeigen`); Journal und Angeln (`runde_zonen`, `runde_zone_korrektur`, `journal_ohne_runde`, `fishfry_*`); `beobachtung_versuche`, `oeff_db_bytes_vorher` |

## Nützliche Befehle

Im Projektordner:

- `python -m handel status` zeigt, ob der Sammler läuft und was zuletzt ankam.
- `python -m handel pruefe` entpackt jeden Rohtext, prüft ihn gegen seine Prüfsumme und setzt jede gesehene Fassung der Preisdatei bytegenau wieder zusammen.
- `python -m handel auswerten --offene` wertet Stände, die an der Formatprüfung gescheitert sind, erneut aus dem Rohtext aus (nur bei gestopptem Sammler).
- `python -m handel stand` schreibt `berichte\Stand.md` und `berichte\stand.json` (macht auch `Stand.cmd`).
- `python -m handel replay` rechnet das Probekonto neu und vergleicht es mit dem laufenden.
- `python -m handel woche` schreibt den Wochenbericht der laufenden Woche, `woche 2026 48` den einer bestimmten.
- `python -m handel addon plan` zeigt, was der Kopierschritt für das Addon täte; `addon installieren` führt ihn aus; `addon daten` schreibt `Daten.lua` sofort.
- `python -m handel alarmtest` löst einmal Ton und Benachrichtigung aus.
- `python -m unittest discover -s tests -t .` lässt die Tests laufen.

## Bilder

`daten\icons\<Nummer>.png` enthält die Item-Bilder, einmal gelesen aus den lokalen Spieldaten (`handel\icons.py`). `daten\icons\fehlt.json` nennt die Nummern, die lokal nicht zu finden waren. Der Ordner lässt sich jederzeit löschen; der Sammler legt ihn beim nächsten Start neu an. Die Nummer eines Bildes steht in der Tabelle `item`, Spalte `texture`.

## Öffentliche Marktquelle (Schalter 2)

Alles in den Tabellen `oeff_*` und `vgl_*` stammt von Forever AH (forever-ah.com, Daten aus Blizzards Battle.net API) und nicht aus den eigenen Dateien. `netz_abruf` hält jeden Versuch einer ausgehenden Verbindung fest, auch den der Update-Prüfung. Die Spalten sind im Schema in `handel\daten\db.py` einzeln kommentiert.

| Tabelle | Inhalt | Schlüssel gegen Duplikate |
|---|---|---|
| `netz_abruf` | jeder Versuch einer ausgehenden Verbindung: Zeit, Ziel, Status, Größe, Dauer, Fehler | – |
| `oeff_markt` | das eigene Auktionshaus beim Anbieter (`eu-2-113`, beim Anbieter `house_key 21`) und das Ergebnis der Ankerprüfung gegen TSM | Anbieter, Schlüssel |
| `oeff_stand` | ein Marktstand der Übersicht: Quellzeit, erste lokale Kenntnis, Zahl der Items, vollständig oder nicht, Methodenfassung, Abstand zum nächsten TSM-Stand | Markt, Quellzeit |
| `oeff_preis` | Preisreihe je Item: Mindestpreis, 10. Perzentil, Median, Mittel, gelistete Stück, Auktionen. `aufloesung` `h` = ein Marktstand, `d` = Tageswert. `herkunft` `uebersicht` (zur Quellzeit geholt) oder `historie` (nachgeladen) | Markt, Item, Auflösung, Zeit |
| `oeff_kennzahl` | Modellwerte des Anbieters: Marktwert (14 Tage), Wert über 60 Tage, Trend, geschätzte Verkäufe je Tag. Neue Zeile nur bei geändertem Wert | Markt, Item, Zeit |
| `oeff_item` | Stammdaten, wie der Anbieter sie nennt | Item |
| `oeff_buch`, `oeff_buch_zeile` | Orderbuch eines Items zu einer Quellzeit: Preisstufen mit Stückzahl; `abgeschnitten`, wenn der Anbieter nicht alle Auktionen geliefert hat. Bleibt `[quellen] orderbuch_tage` lang | Markt, Item, Quellzeit |
| `oeff_warteschlange` | Items, deren Historie und Orderbuch einzeln geholt werden: Rang, Grund, Fortschritt, letzter Fehler | Markt, Item |
| `oeff_lauf` | jeder Importlauf mit seinen Zahlen | – |

Regeln:

- **Zeit.** `zeit` und `quellzeit` sind die Zeit des Marktstands beim Anbieter, `bekannt_seit` die Zeit, zu der das Programm davon erfuhr. Nachgeladene Historie taugt für Vergleiche; als Wissen von damals gilt nur, was `bekannt_seit` zu dem Zeitpunkt schon trug.
- **Zustände.** `NULL` heißt: der Anbieter hat keinen Wert geliefert. Fehlt ein Item in einem vollständigen Stand, war es nicht angeboten. In einem Stand mit `vollstaendig=0` ist das unbekannt. Einen Preis 0 gibt es nicht.
- **Derselbe Stand zählt einmal.** Anbieter und TSM lesen denselben stündlichen Stand von Blizzard. `oeff_stand.gleich_tsm` nennt den Abstand in Sekunden; liegt er unter 600, ist es dieselbe Beobachtung.
- **Varianten.** Der Anbieter führt Zufallsverzauberungen unter einer Item-Nummer. Die Tabellen kennen deshalb nur die Item-Nummer; Waffen und Rüstung ab „ungewöhnlich" sind von Chancen ausgeschlossen.
- **Das Papierkonto** liest diese Tabellen nicht. Ein Import ändert es nicht.

### Vergleichsmärkte (`vgl_*`)

Andere Auktionshäuser beim selben Anbieter, nur zum Vergleich (`handel\sammler\vergleich.py`). Eigene Tabellen und nicht `oeff_*`: Keine Abfrage des eigenen Markts kennt sie, ein fremder Preis kann dort nie landen. Zeiten und Preise wie bei `oeff_*`; nichts davon wird gelöscht.

| Tabelle | Inhalt |
|---|---|
| `vgl_markt` | ein Vergleichsmarkt: `anbieter`, `schluessel`, `region`, `ruleset`, `haus`, `name`, `fraktion`, `kurz` |
| `vgl_stand` | ein Korbabruf je Markt und Quellzeit: Zahl der Items, angefragte Items, Methode |
| `vgl_preis` | Stundenpunkte je Item (`min_unit`, `p10_unit`, `median_unit`, `mean_unit`, `menge`, `auktionen`); `herkunft` `korb` oder `historie` |
| `vgl_tag` | Tageswerte des Anbieters; der Wert des laufenden Tages wird beim nächsten Abruf ersetzt |
| `vgl_kennzahl` | Modellwerte des Anbieters (Marktwert, Wert über 60 Tage, Trend, Verkäufe je Tag), neue Zeile nur bei geändertem Wert |
| `vgl_buch`, `vgl_buch_zeile` | Orderbücher wie `oeff_buch`, dauerhaft behalten |
| `vgl_schlange` | Fortschritt des Nachladens je Markt und Item, mit Fehlern und letztem Erfolg |
| `vgl_lauf` | jeder Lauf mit Beginn, Ende und Ergebnis (JSON) |

## Aktivitäten und festgehaltene Hinweise

| Tabelle | Inhalt | Schlüssel gegen Duplikate |
|---|---|---|
| `runde` | eine Runde Angeln (später Bergbau, Dungeon): Charakter, Zone, Beginn, Ende, aktive Sekunden, Auswürfe, Fänge. `quelle` und `quell_id` nennen die Herkunft; `gehoert_zu` verbindet dieselbe Runde aus zwei Quellen, sie zählt dann einmal | Quelle, Kennung in der Quelle |
| `runde_item` | Beute einer Runde je Item und Herkunft, mit erster und letzter Sichtung. Varianten tragen den Schlüssel `i:123::1:12751` | Runde, Item, Herkunft |
| `fang_gesamt` | FishFrys Zähler über alle Fänge je Item, auch außerhalb von Sitzungen | Quelle, Item |
| `runde_korrektur` | nachträgliche Korrekturen an den Grenzen der Journal-Runden (`art`, `charakter`, `nr`, `zeit`, `zurueckgenommen`); sie gehen in jedes Neurechnen ein | – |
| `oeff_chance` | die zehn größten marktweiten Hinweise je Marktstand, wie das Programm sie damals sah: Menge, Kaufgrenze, Einsatz, Verkaufsziel, Quellzeit und erste lokale Kenntnis. Später ändern sich nur `zuletzt` und `gesehen` | Markt, Item, Tag |
