# GROB bedienen

GROB besteht aus zwei Teilen:

- dem **Programm** auf deinem PC. Es sammelt im Hintergrund Preise und Spieldaten und zeigt sie auf einer Seite an;
- dem **Addon** im Spiel (Ordner `RobsHandel`). Es zeigt dieselben Bereiche im Spiel und hilft am Auktionshaus.

Alles bleibt auf deinem Rechner. GROB läuft nur unter Windows und nur mit WoW Forever.

## 1. Installieren

1. Lade **GROB-Setup.exe** herunter:
   https://github.com/r0bstercode/GROB/releases/latest/download/GROB-Setup.exe
2. Starte die Datei mit einem Doppelklick. Windows warnt vielleicht (siehe „Häufige Fragen").
3. Das Fenster „GROB installieren" erscheint. Du brauchst keine Administratorrechte. GROB kommt in den Ordner
   `%LOCALAPPDATA%\GROB` und gilt nur für deinen Windows-Benutzer.
4. Wenn du willst, setze den Haken „Auch eine Verknüpfung auf dem Desktop". Der Haken „GROB danach starten" ist schon gesetzt.
5. Klicke auf **Installieren**. Danach findest du GROB im Startmenü unter „GROB".

Das Setup richtet keinen Autostart ein. Das kannst du später bei der Einrichtung wählen.

## 2. Erster Start: Einrichtung

Beim ersten Start zeigt GROB die Seite **„GROB einrichten"**. Dafür geht GROB nicht ins Internet.

1. **Spielordner:** GROB sucht WoW Forever selbst. Findet es das Spiel nicht, gib den Ordner „World of Warcraft" an (darin liegt
   `_forever_`), oder nimm „Ordner wählen …".
2. **Addon:** Fehlt das GROB-Addon, ist der Haken „GROB-Addon ins Spiel kopieren" schon gesetzt.
3. **Account:** GROB braucht einen Account, mit dem du schon einmal in WoW Forever eingeloggt warst. Steht dort
   „Noch kein Account gefunden": WoW Forever starten, mit einem Charakter einloggen und dann auf der Seite neu suchen.
4. **Dein Markt:** Wähle Realm, Fraktion und, falls gefragt, die Region. Ohne TSM weiß GROB das nicht von selbst.
5. **Eiserne Reserve:** Gold, das immer übrig bleiben soll (0 = keine).
6. Wenn du willst: **„GROB mit Windows starten (still im Hintergrund)"**. Das ist am Anfang aus.
7. Klicke auf **Loslegen**. Der Knopf geht erst, wenn ein Account gefunden ist.

Danach startet GROB den **Sammler**. Er läuft im Hintergrund weiter, auch wenn du das Fenster schließt.

Wurde das Addon gerade ins Spiel kopiert und läuft WoW schon: **WoW ganz beenden und neu starten.** Ein neues Addon sieht das
Spiel erst nach einem Neustart.

## 3. Das Programm auf dem PC

**Starten:** im Startmenü auf „GROB" klicken. Es öffnet sich das Fenster „GROB". Ist es schon offen, kommt es nach vorn.

**Die Seite** zeigt diese Bereiche (oben in der Leiste):

Übersicht · Handeln · Lager · Versorgung · Listen · Produktion · Markt · Kalender · Aktivitäten · Analysen · System

Die Seite gibt es auch im Browser unter http://127.0.0.1:8765/. Sie ist nur auf deinem eigenen PC erreichbar.

**Sammler läuft nicht?** Dann steht im Fenster „GROB sammelt gerade nicht" mit dem Knopf **Sammler starten**.

**Das Symbol unten rechts** (im Infobereich neben der Uhr) ist da, solange der Sammler läuft. Windows versteckt neue Symbole oft
unter dem kleinen Pfeil „^".

- Klick: öffnet die Übersicht.
- Rechtsklick: ein Menü mit „Übersicht öffnen", „Status öffnen", „Vergleichsmärkte öffnen", „Einrichtung öffnen", „Daten jetzt
  schreiben", „Jetzt nach neuer Fassung suchen" (nur wenn die Nachfrage an ist, siehe Abschnitt 5) und **„GROB beenden"**.

**Beenden:** Rechtsklick auf das Symbol und „GROB beenden". Das Fenster zu schließen beendet den Sammler nicht.

**Die Seite Einrichtung** erreichst du oben rechts in der Übersicht über den Link **Einrichtung** oder mit Rechtsklick auf das
Symbol und „Einrichtung öffnen". Sie zeigt, was GROB auf deinem PC findet, und hat drei Knöpfe:

- **„Addon installieren / aktualisieren"** bringt das Addon ins Spiel (Abschnitt 6).
- **„Jetzt nach neuer Fassung suchen"** fragt sofort bei GitHub nach (Abschnitt 5).
- **„Wofür nutzt du GROB?"** mit **Speichern**: „Ordnung" oder „Ordnung und Handels-Empfehlungen", wie in der Begrüßung im Spiel.
  Es gilt die jüngere Wahl, ob im Spiel oder auf der Seite. Noch hat die Wahl keine Wirkung: GROB zeigt vorerst alle Bereiche.

Alle anderen Werte stehen in `einstellungen.toml`; die Seite ändert sie nicht.

## 4. Das Fenster im Spiel

- **`/grob`** öffnet und schließt das GROB-Fenster.
- Das **Münzsymbol an der Minikarte** öffnet GROB beim Einkauf („Am AH › Kaufen"). Rechtsklick öffnet ein Menü.
- `/grob hallo` zeigt die Begrüßung noch einmal.
- `/grob post` stellt ein, ob GROB sich am Briefkasten von selbst öffnet.
- `/rh hilfe` nennt alle weiteren Befehle.

Die Bereiche im Spiel heißen wie auf der Seite. Im englischen Spiel stehen dort die englischen Namen (zum Beispiel Trade, Storage, Timeline). „Am AH" und „Gilde" gibt es nur im Spiel:

| Bereich | Reiter |
|---|---|
| Am AH (nur am Auktionshaus) | Kaufen, Verkaufen, Meine Auktionen |
| Übersicht | – |
| Handeln | Alle, Kaufen, Verkaufen, Herstellen, Prüfen, Chancen |
| Lager | Bestand, Reserviert, Liegt lange, Gebundenes Kapital |
| Versorgung | Vorrat, Einkauf, Verbrauch, Buffs, Raidzettel |
| Listen | Übersicht, Ziel, Profile, Itemsuche, Charaktere |
| Produktion | Rezepte, Chargen, Kaufen oder herstellen, Rezept oder Beruf |
| Markt | Suche |
| Kalender | Woche, Termine, Ziele |
| Aktivitäten | Runden, Farm-Radar |
| Analysen | Bilanz, Tag, Zeitstrahl |
| Gilde | Neues, Mitglieder, Runden, Preise, Rezepte, Bestand, Freigabe |
| System (unten) | Status, Datenstand |

Das Addon kennt die Daten des Programms aus der Datei `Daten.lua`. Das Spiel liest sie beim Einloggen und bei `/reload`.
Neue Daten aus dem Programm siehst du im Spiel also erst nach `/reload` oder neuem Einloggen.

## 5. Neue Fassungen

GROB fragt höchstens einmal am Tag bei GitHub nach, ob es eine neue Fassung gibt. Es liest nur die Nummer und lädt nichts von
selbst. Gibt es eine neue Fassung, steht oben in der Übersicht „Neue Fassung … ist da" mit einem Link **Herunterladen**.

Nicht warten: Auf der Seite **Einrichtung** unter „Neue Fassungen" steht der Knopf **„Jetzt nach neuer Fassung suchen"** (dasselbe
im Rechtsklick-Menü des Symbols). Darunter steht das Ergebnis: „Du hast die neueste Fassung …", „Neue Fassung … – Herunterladen"
oder „GitHub nicht erreichbar". Der Knopf fragt höchstens einmal je Minute; drückst du öfter, steht dort „Gerade erst
nachgesehen". Ist die Nachfrage abgeschaltet, gibt es den Knopf nicht.

So aktualisierst du:

1. GROB-Setup.exe herunterladen und starten.
2. Oben im Fenster steht jetzt „Aktualisieren von … auf …". Klicke auf **Aktualisieren**. Ein laufendes GROB beendet das Setup selbst.
3. Deine Einstellungen und Daten bleiben erhalten.

Die Nachfrage lässt sich abschalten: in `einstellungen.toml` unter `[schalter]` die Zeile `update_pruefung = false`.

## 6. Addon aktualisieren

Das Addon kommt mit dem Programm. Bei der Einrichtung kopiert GROB es ins Spiel nach
`World of Warcraft\_forever_\Interface\AddOns\RobsHandel`. Daneben liegt der Ordner `RobsHandelDaten` mit `Daten.lua`.

Hat GROB das Addon selbst ins Spiel kopiert, bringt das Setup es beim Aktualisieren gleich mit auf den neuen Stand. Am besten ist
WoW dabei ganz geschlossen. Am Ende sagt das Setup, ob im Spiel `/reload` reicht oder ob WoW neu starten muss.

Ist das Addon im Spiel trotzdem älter, steht oben in der Übersicht „Addon im Spielordner ist …, neu ist … –
installieren". Ein Klick darauf führt zur Seite **Einrichtung**, Abschnitt „GROB-Addon im Spiel". Dort steht, welche Fassung im
Spiel ist, welche das Programm mitbringt und was kopiert würde (fehlt das Addon im Spiel, steht dort „nicht installiert"; der
Knopf hilft dann genauso). Dann auf **„Addon installieren / aktualisieren"** drücken.
GROB sagt danach, was zu tun ist:

- „Kopiert. Im Spiel /reload eingeben": Es haben sich nur Dateien geändert.
- „Kopiert. Es sind neue Dateien dazugekommen: WoW ganz neu starten": `/reload` reicht dafür nicht.
- „Nichts kopiert: WoW läuft, und es kommen neue Dateien dazu": **Erst WoW ganz beenden**, dann noch einmal drücken. Das Spiel
  sieht neue Dateien erst nach einem Neustart; darum kopiert GROB sie nicht, solange es läuft.
- „Nichts zu tun": Das Addon im Spiel ist schon auf dem Stand.

GROB kopiert nur seine eigenen Dateien. Liegt in den Addon-Ordnern etwas Fremdes, ändert es nichts und nennt die Datei.

## 7. Wo deine Daten liegen

Alles liegt im Programmordner `%LOCALAPPDATA%\GROB`:

| Was | Wo |
|---|---|
| Einstellungen | `einstellungen.toml` |
| Datenbank (Preise, Verlauf, Listen) | `daten\handel.sqlite` |
| Sicherungen (täglich, die letzten drei) | `daten\sicherung\` |
| Protokoll | `daten\protokoll.log` |
| Berichte | `berichte\` |

Im Spielordner schreibt GROB nur in die beiden Ordner `Interface\AddOns\RobsHandel` (das Addon) und `Interface\AddOns\RobsHandelDaten` (die Datei `Daten.lua`).

Beim **Entfernen** (Apps & Features oder `GROB-Deinstallation.exe` im Programmordner) fragt GROB, ob deine Daten bleiben sollen.
„Ja" ist empfohlen: Eine neue Installation macht dann dort weiter.

## 8. Häufige Fragen

**Windows sagt „Der Computer wurde durch Windows geschützt".**
GROB-Setup.exe ist nicht signiert, deshalb warnt Windows. Klicke auf „Weitere Informationen" und dann auf „Trotzdem ausführen".
Lade GROB nur über den Link oben herunter.

**Das Addon erscheint nicht in der Addon-Liste im Spiel.**
WoW sieht ein neues Addon erst nach einem Neustart. WoW ganz beenden (nicht nur ausloggen) und neu starten.

**Das Spiel zeigt alte Zahlen.**
Das Addon liest `Daten.lua` nur beim Einloggen und bei `/reload`. Läuft der Sammler? (Symbol unten rechts.) Dann im Spiel `/reload`.

**Brauche ich TSM?**
Nein. Ist TSM da, liest GROB Realm und Markt von dort. Ohne TSM wählst du sie bei der Einrichtung selbst.

**Braucht GROB Internet?**
Nein. Ab Werk fragt es nur einmal am Tag bei GitHub nach einer neuen Fassung (abschaltbar, siehe Abschnitt 5). Andere Verbindungen
sind gesperrt.

**Wie starte ich GROB mit Windows?**
Bei der Einrichtung den Haken „GROB mit Windows starten" setzen. Abschalten: im Task-Manager unter „Autostart".
