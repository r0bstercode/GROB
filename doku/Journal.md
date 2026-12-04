# Aktivitätsjournal

Stand: 30.11.2026, Stufe 1 und Stufe 2 gebaut. Im Spiel ist sie noch nicht gelaufen; was dort unbestätigt ist, steht unten.

## Was Stufe 1 leistet

Rob spielt normal. Das Addon RobsHandel (ab 0.11.0) zeichnet von selbst auf, wann er eine Instanz betritt und verlässt, wann er die Angel auswirft, wann er ein Vorkommen abbaut und was der Client ihm als eigenen Loot und eigenes Münzgold meldet. Nach `/reload` oder Ausloggen liest der Sammler die Aufzeichnung und bildet daraus Runden. Bilanz → Aktivitäten zeigt sie: Dungeon-Runs, Angelrunden und Bergbaurunden mit Dauer, Münzloot, Beute und Schätzwert.

Es gibt keinen Timer, keinen Dialog und keinen Knopf, den Rob während des Spielens drücken müsste.

## Aufteilung

| Teil | Aufgabe |
|---|---|
| `addon\RobsHandel\Journal.lua` | Nur aufzeichnen. Je Ereignis eine kurze Zeile in `RobsHandelDB.journal`. Keine Taschenabfragen, keine Positionen, keine Anfragen ans Spiel, nichts je Frame. |
| `handel\sammler\addon.py` | Liest die Zeilen in `addon_eintrag` (Art `j`). Schlüssel: Nummer, Zeit, Charakter. Ein zweiter Import ändert nichts. |
| `handel\auswertung\journal.py` | Bildet die Runden. Eine reine Funktion der gespeicherten Ereignisse und der Korrekturen: Neu rechnen ergibt dieselben Runden mit denselben Kennungen. |
| `handel\auswertung\aktivitaet.py`, Seite „Aktivitäten“ | Werte, Summen, Anzeige, Filter, Korrekturknöpfe. |

## Aufgezeichnete Ereignisse

| Art | Auslöser im Client | Felder |
|---|---|---|
| `ein` | `PLAYER_ENTERING_WORLD` (Login, Reload, Instanzwechsel) | in Instanz ja/nein, Instanztyp, Name, Instanznummer, Zone, Unterzone, Login, Reload |
| `zone` | `ZONE_CHANGED_NEW_AREA`, nur bei neuer Zone | wie `ein` |
| `aus` | `PLAYER_LOGOUT` | – |
| `afk` | `PLAYER_FLAGS_CHANGED` mit `UnitIsAFK` | an oder aus |
| `wurf` | `UNIT_SPELLCAST_CHANNEL_START` des Spielers mit einem Angelzauber | – |
| `abbau` | `UNIT_SPELLCAST_SUCCEEDED` des Spielers mit dem Bergbauzauber | – |
| `loot` | `CHAT_MSG_LOOT`, nur die eigene Meldung (Textvorlagen `LOOT_ITEM_SELF…` des Clients) | Item aus dem Link samt Variante, Menge, erbeutet oder erhalten, Herkunft Angeln oder Abbau, wenn das Lootfenster so entstand |
| `geld` | `CHAT_MSG_MONEY`, nur „You loot …“ und „Your share of the loot is …“ | Kupfer, allein oder Anteil |
| `reset` | `CHAT_MSG_SYSTEM` mit der Vorlage `INSTANCE_RESET_SUCCESS` | Instanzname |
| `geheim` | eine Loot- oder Münzmeldung war für Addons nicht lesbar | höchstens eine Zeile je Minute |

Was als Beleg gilt: für Loot nur die eigene Lootmeldung, für Münzen nur die eigene Münzmeldung. Ein geöffnetes Lootfenster, ein Würfelgewinn und ein geänderter Goldstand zählen nicht. Gruppenloot wird damit erst beim tatsächlichen Erhalt gebucht, Gruppengold als persönlicher Anteil.

## Regeln der Rundenbildung

Alle Grenzen sind Startwerte in `handel\auswertung\journal.py`.

| Regel | Wert |
|---|---|
| Angelrunde endet nach so langer Zeit ohne Auswurf oder Fang, rückwirkend an der letzten Aktivität | 10 Minuten |
| Bergbaurunde endet nach so langer Zeit ohne Abbau; die Zeit zwischen Vorkommen gehört dazu, die Anreise vor dem ersten nicht | 15 Minuten |
| Rückkehr in denselben Dungeon-Run nach Friedhof, Reload oder Neustart | bis 30 Minuten |
| Abwesenheit, ab der ein fortgesetzter Run als „Grenze unsicher“ markiert wird | 10 Minuten |
| Ereignisse der anderen Tätigkeit in Folge, ab denen aus einem Nebenfund ein neuer Abschnitt wird | 3 |

- Ein einzelnes Vorkommen während einer Angelrunde bleibt ein Nebenfund dieser Runde; sein Erz steht getrennt nach Herkunft.
- Ein gemeldeter Instanz-Reset oder eine andere Instanz beginnt immer einen neuen Run.
- Offline-Zeit (zwischen Abmelden und Wiederkommen) und AFK-Zeit zählen nicht als aktive Zeit und nicht als Pause.
- In der Instanz gehört alles zum Run. Loot und Münzen im Freien ohne Angeln oder Abbau gehören zu keiner Runde und werden nur gezählt.
- Dieselbe Angelrunde aus FishFry und aus dem Journal zählt einmal: Die FishFry-Runde hängt sich an die Journal-Runde, mit der sie sich überschneidet.
- Korrektur: Auf der Seite lässt sich eine Runde an ihrer längsten Pause teilen oder mit der vorigen verbinden. Derselbe Klick ein zweites Mal nimmt die Korrektur zurück. Korrekturen stehen in `runde_korrektur` und gehen in jedes Neurechnen ein.

## Ablage im Addon

Die Journal-Zeilen liegen in einer eigenen Liste `RobsHandelDB.journal`, getrennt von den Scans und Abrechnungen in `eintraege`. Der bisherige Puffer verwarf oberhalb von 3.000 Einträgen jeweils den ältesten; ein langer Abend mit vielen Auswürfen hätte so Scans verdrängt. Die neue Liste fasst 8.000 Zeilen. Wird sie voll, fällt der älteste Block von 500 Zeilen weg, und das Addon zählt mit, wie viele und bis zu welcher Nummer. Der Sammler meldet eine solche Lücke einmal mit ihrem Umfang. Was das Tool quittiert hat, löscht das Addon beim nächsten Laden; so wächst die Datei nicht.

## Spielregeln

Das Addon hört auf Ereignisse, die der Client von sich aus meldet, liest die dabei übergebenen Werte und schreibt in seine eigenen SavedVariables. Es löst keine Spielaktion aus, simuliert keine Eingabe, liest keinen Speicher und kein Netzwerk. Werte, die der Client als geheim kennzeichnet (`issecretvalue`), fasst es nicht an und zählt sie nur. Das entspricht dem, was FishFry und GatherLite im selben Client tun. Eine offizielle Freigabe durch Blizzard gibt es dafür nicht und wird hier nicht unterstellt.

## Noch nicht im Spiel bestätigt

1. Ob `UNIT_SPELLCAST_CHANNEL_START` beim Angeln und `UNIT_SPELLCAST_SUCCEEDED` beim Abbau die Zaubernummer lesbar liefern. FishFry und GatherLite verlassen sich darauf.
2. Ob höhere Ränge von Bergbau denselben Zaubernamen tragen wie Rang 1 (Nummer 2575); daran erkennt das Addon den Abbau.
3. Ob `IsFishingLoot` in diesem Client existiert. Fehlt es, gilt ein Lootfenster binnen 32 Sekunden nach einem Auswurf als Angelfang; das kann einen Gegner, der direkt danach geplündert wird, falsch zuordnen.
4. Ob Loot- und Münzmeldungen in Instanzen lesbar sind oder als geheim ankommen. Im zweiten Fall zeigt die Seite die Zahl der unlesbaren Meldungen, und Dungeon-Loot fehlt.
5. Ob die Textvorlagen `LOOT_ITEM_SELF`, `LOOT_ITEM_SELF_MULTIPLE`, `YOU_LOOT_MONEY`, `LOOT_MONEY_SPLIT` und `INSTANCE_RESET_SUCCESS` in diesem Client so heißen.
6. Leistung: Gruppenloot, eine Angelrunde und das Öffnen des AH mit und ohne Journal. Gemessen ist nichts.

## Nicht in Stufe 1

- Die Zeile im Spiel („Angeln · 24 Min. · 17 Fänge · 1 Bergbaufund“). Die Seite bildet dieselbe Zeile je Runde.
- Stufe 2: Händlerverkauf und AH-Nettoerlös je Runde sind seit dem 30.11.2026 gebaut (Abschnitt „Stufe 2“ unten). Offen bleiben Eigenpost an andere Charaktere, Kisten und Verarbeitung, Kosten und die Verlustübersicht.
- Stufe 3: Zeitvergleich für 15, 30 und 60 Minuten, Lernansicht, Anschluss an die Werkbank.
- Schwarm oder offenes Wasser beim Angeln und die Art des Vorkommens beim Bergbau: Dafür gibt es noch kein geprüftes Signal.

## Historie

Stand: 30.11.2026, gebaut. Bilanz → Aktivitäten zeigt unter den Runden den Block „Historie“: was Angeln, Bergbau und Dungeons je aktiver Stunde bringen, je Tag, über 7 und 30 Tage und insgesamt, je Zone und im Vergleich. Gerechnet wird in `handel\auswertung\rundenhistorie.py`, dargestellt in `handel\fenster\rundenseiten.py`.

Was die Zahlen bedeuten:

| Zahl | Bedeutung |
|---|---|
| realisiert | Münzgold plus die Händler- und AH-Erlöse, die der Runde nach Stufe 2 zugeordnet sind. Wächst nachträglich, solange ihre Beute verkauft wird. |
| geschätzt | Münzgold plus Schätzwert der Beute zum heutigen Preis. Kein ausgezahltes Gold: Es unterstellt, dass alles zum heutigen Preis verkauft wird. |
| aktive Zeit | Die Dauer der Runden, jede Sekunde einmal gezählt. Überlappende Runden zählen nicht doppelt. |
| je Stunde | Gold der gewerteten Runden geteilt durch deren aktive Zeit. |
| gewertet | Runden ab 5 Minuten aktiver Zeit. Kürzere stehen in den Summen, aber nicht in „je Stunde“. |
| Median der Runden | Der mittlere Wert des geschätzten Golds je Stunde über die einzelnen Runden. Erscheint ab 3 gewerteten Runden, darunter steht „zu wenig Runden“. |
| beste Zone | Die Zone mit dem höchsten geschätzten Gold je Stunde unter denen mit mindestens 2 gewerteten Runden, und nur wenn es eine zweite Zone zum Vergleich gibt. |

- Eine Tätigkeit wird erst dann als die ertragreichste genannt, wenn sie und mindestens eine zweite je 3 gewertete Runden haben. Vorher stehen die Zahlen nebeneinander, ohne Urteil.
- Dieselbe Runde aus FishFry und aus dem Journal zählt einmal. Laufende Runden fehlen in der Historie.
- Der Schätzwert bewegt sich mit dem Markt: Dieselbe Runde ist morgen anders bewertet. Ein Vergleich über Wochen vergleicht also auch Preise und nicht nur Fleiß.

Im Spiel: `Daten.lua` trägt die letzten fünf abgeschlossenen Runden (`runden`) und den Schnitt je Tätigkeit über sieben Tage (`rundenSchnitt`). RobsHandel ab 0.15.0 zeigt davon drei im Tooltip des Leistenknopfs unter „Letzte Runden (vom Tool gerechnet)“; `/rh runden` und der Knopf „Letzte Runden“ im Menü schreiben alle fünf in den Chat. Das sind die Zahlen des Tools vom letzten `/reload`, nicht die laufende Runde.

## Stufe 2: Erlöse je Runde

Stand: 30.11.2026, gebaut. Gerechnet wird in `handel\auswertung\rundenerloes.py`, eine reine Funktion der Runden, der TSM-Buchungen (`buchung`, `auktion_ende`) und der Syndicator-Aufnahmen. Es braucht keine neue Aufzeichnung im Addon und keine neue Tabelle: Neu rechnen ergibt dasselbe.

Die Regel:

1. Je Charakter und Item (Varianten zählen zur Grundform) stehen alle Stücke in einer Schlange, das älteste vorn. Der Loot einer Runde kommt beim ersten Fund hinten an.
2. Ein Verkauf beim Händler oder am AH nimmt Stücke von vorn. Was dabei aus einer Runde stammt, gehört ihr, höchstens so viel, wie sie erbeutet hat. Eine Zeitgrenze gibt es nicht.
3. Was der Charakter schon besaß, steht vor dem Loot und geht zuerst weg, ohne Zuordnung. Den Besitz zeigen die Syndicator-Aufnahmen (Taschen, Bank, Post, laufende Auktionen). Zeigt eine Aufnahme mehr Stücke als die Schlange, kommt der Rest als fremder Bestand hinten an; zeigt sie weniger, sind die vordersten Stücke „weg“ (verbraucht, verschickt, zerstört). AH-Käufe stehen sofort als fremder Bestand hinten an. Aufnahmen während einer Runde zählen nicht.
4. Verkäufe eines anderen Charakters und Verkäufe vor dem ersten Fund gehören nie zur Runde.
5. AH-Erlöse sind netto, wie TSM sie bucht (nach 5 % Provision). Abgelaufene oder abgebrochene Auktionen von Stücken der Runde stehen als geschätzte verlorene Gebühr daneben (24 Stunden angenommen, die Laufzeit kennt die Buchhaltung nicht), nicht in „realisiert“.
6. „geschätzt“ heißt die Zuordnung eines Funds, wenn keine Aufnahme vor der Runde den Vorbesitz zeigt, beim Verkauf noch andere Stücke desselben Items da waren oder eine Aufnahme Stücke als weg gezählt hat. Gebundener Loot, der ohne weiteren Bestand beim Händler landet, ist belegt.

Je Runde: `realisiert_muenzen`, `realisiert_haendler`, `realisiert_ah`, `realisiert` (Summe), `verkauft_stueck`, `offen_stueck`, `offen_wert`, `weg_stueck`, `gebuehren_geschaetzt`, `weg_plunder_wert`; je Fund dieselbe Aufteilung. `muenzen` bleibt das Münzgold.

- „Noch offen“ ist unverkaufte Beute zum Schätzwert: Potenzial, kein Gewinn. Gebundene Beute (laut neuester Syndicator-Aufnahme) zählt dort und im Schätzwert nur zum Händlerpreis, ohne Händlerpreis mit 0.
- Grauen Plunder bucht TSM beim Händler nicht. Verschwindet er ohne Buchung, steht er als „weg“ und sein Händlerwert als „Plunder ohne Buchung“ (vermutlich verkauft) in der Aufklappzeile, nicht in „realisiert“.
- Wer nutzt welche Zahl: Die Seite Aktivitäten (Spalte und Kachel „realisiert“, „realisiert je Std.“) und die Historie zeigen das volle realisierte Gold. „Eine Stunde deiner Zeit“ (Beschaffung, Farm-Radar, Startseite) bleibt Münzgold plus Schätzwert der ganzen Beute: Ein realisierter Wert würde jede frische Runde kleinrechnen, bis ihre Beute verkauft ist. Der Tagesabschluss und das Addon (`runden`) zeigen weiter Münzgold und Schätzwert.

Offen: Ob TSM in diesem Client Händlerverkäufe von Plunder wirklich nie bucht, ist nur aus der Stratholme-Runde vom 30.11.2026 geschlossen (sieben graue Items ohne Buchung, die blauen derselben Minute gebucht). Questbelohnungen in Gold zeichnet das Journal nicht auf; sie fehlen in jeder Runde.
