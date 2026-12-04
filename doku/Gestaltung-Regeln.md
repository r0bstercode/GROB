# Gestaltungsregeln: Seite und Spiel gleich (S2c)

Stand: 03.12.2026. Plan: `Gedanken-Oberflaeche-Berufslisten-2026-12-03.md`, Abschnitt 4.2. Test: `tests\test_gestaltung_regeln.py`.
Vorlage ist die **Seite** (Robs Lieblingslook): `STIL` in `handel\fenster\seiten.py`, Bausteine in `handel\fenster\bausteine.py`.
Das Spiel (`addon\RobsHandel\GrobBausteine.lua`, `Grob*.lua`) folgt ihr. „Gleich" heißt: dieselben Blöcke in derselben Reihenfolge,
dieselben Wörter, dieselben Farben und dieselbe Itemzeile. Pixelgleich muss es nicht sein. Im Spiel ist nichts davon angesehen, alles ist aus dem Code gelesen.

Kurz:
1. Farben kommen nur aus der Tabelle in Abschnitt 1, also in Lua aus `GB.<NAME>` und nie als Zahl im Code.
2. Jede Ansicht baut ihre Teile nur aus Paar-Bausteinen (Abschnitt 3).
3. Jedes Item steht in der Itemzeile aus Abschnitt 4.
4. Jeder Betrag folgt der Geldregel aus Abschnitt 5.
5. Eine bekannte Abweichung steht im Test als Ausnahme mit Grund. Wird sie behoben, wird auch die Ausnahme gelöscht.
6. Mehrere Möglichkeiten wählt man aus einer Aufklappliste (`GB.BaueAuswahl`), nie durch Durchschalten; Knöpfe haben Rahmen und Grund (Abschnitt 3).

## 1. Farben

Jede Farbe hat einen Hex-Wert für beide Seiten. Die Spalte „CSS" nennt die Variable in `:root` oder die Klasse in `STIL`, die Spalte „Lua" die Konstante in `GrobBausteine.lua`.
Im Spiel schreibt man `GB.Farbig(GB.GRUEN, text)`. Für Flächen gilt `GB.Faerbe(t, GB.FarbeRGB(GB.KARTE))`.

| Name | Bedeutung | Hex | CSS | Lua | Stand |
|---|---|---|---|---|---|
| gruen | in Ordnung, gedeckt, mehr, Gewinn | 5cc46b | `--gruen` | `GB.GRUEN` | gleich |
| gelb | Achtung, unter Ziel, veraltet | e3b341 | `--gelb` | `GB.GELB` | gleich |
| rot | fehlt, unter Mindest, weniger, Verlust | ee6a5f | `--rot` | `GB.ROT` | gleich |
| leise | Nebentext, Spaltenköpfe, „keine Daten" | 9aa3ad | `--leise` | `GB.GRAU` | gleich |
| blau | Links, „reserviert", Lagerwert-Linie | 7ab2ff | `--blau` | `GB.BLAU` | gleich (seit S2c als Konstante) |
| text | Grundschrift, Werte | e6e8eb | `--text` | `GB.WEISS` | **angeglichen in S2c** (war ffffff) |
| gold | der eine Akzent: gewählter Bereich und Reiter, heute | c9a65a | `--gold` | `GB.GOLD` | gleich (D-G1 umgesetzt). Im Spiel setzen GB.SetzeFarbe/GB.SetzeSchrift die Farbe selbst; GameFontNormal* bekommt GB.GOLD. |
| hintergrund | Grund des Fensters | 14161a | `--bg` | `GB.HINTERGRUND` | gleich (Konstante); `GB.BaueGrund` malt noch 0f1217 |
| karte | Grund von Karte, Kachel, Tabelle | 1c1f25 | `--karte` | `GB.KARTE` | gleich |
| rand | Rahmen, Trennlinien, Hilfslinien | 2c313a | `--rand` | `GB.RAND` | gleich |
| tief | Eingabefelder, Aufklappzeilen, Kurzinfo | 101216 | `--tief` | `GB.TIEF` | gleich |
| q0 | Qualität schlecht (grau) | 9d9d9d | `.q0` | `GB.QUALITAET[0]` | gleich |
| q1 | Qualität gewöhnlich (weiß) | f2f2f2 | `.q1` | `GB.QUALITAET[1]` | **angeglichen in S2c** (war ffffff) |
| q2 | Qualität selten (grün) | 1eff00 | `.q2` | `GB.QUALITAET[2]` | **angeglichen** (D-G2, Farbe des Clients; Seite war 3ee64a) |
| q3 | Qualität rar (blau) | 0070dd | `.q3` | `GB.QUALITAET[3]` | **angeglichen** (D-G2; Seite war 4a9eff), Kontrast knapp, siehe unten |
| q4 | Qualität episch (lila) | a335ee | `.q4` | `GB.QUALITAET[4]` | **angeglichen** (D-G2; Seite war c06bff) |
| q5 | Qualität legendär (orange) | ff8000 | `.q5` | `GB.QUALITAET[5]` | **angeglichen** (D-G2; Seite war ff9a2e) |

Weitere Farbregeln:
- **Farbe trägt Bedeutung, sie ist nie Schmuck.** Neben einer Farbe steht immer ein Wort; ein Zeichen allein reicht nicht.
- **Die Textfarbe wird im Spiel immer selbst gesetzt.** Die Schriftobjekte des Clients bringen eigene Farben mit: `GameFontNormal` ist gold, `GameFontHighlight` weiß, `GameFontDisable` grau. Wer nichts setzt, bekommt also Client-Farben statt der Tabelle. Das betrifft heute z. B. die Abschnittstitel (`GB.BaueAbschnitt` mit `GameFontNormal`, daher gold) und gewählte Knöpfe (`GameFontNormalSmall`).
- **D-G1 (Rob): Welches Gold gilt?** Es gibt zwei Wege:
  - (a) `GB.GOLD` wird c9a65a. Die Abschnittstitel und Wörter im Spiel werden dann gedeckter, so wie auf der Seite.
  - (b) Die Seite bleibt bei c9a65a, das Spiel bei ffd100. Begründung: Der Client zeigt sein Gold sonst überall daneben.
  
  Empfehlung: **(a)**, weil „identisch" das Ziel ist. Das Spielgold des Clients bleibt nur dort, wo der Client selbst zeichnet.
- **D-G2 (Rob): Welche Qualitätsfarben gelten?** Die Seite nutzte bis 03.12.2026 hellere Töne, damit sie auf dem dunklen Grund gut lesbar sind. Das Spiel nutzt die Farben des Clients, und dieselben Farben stehen im Tooltip und in Itemlinks direkt daneben.
  
  Empfehlung: **beide nehmen die Clientfarben**. Dafür ändert sich die CSS-Datei `seiten.py` und nicht das Spiel. Ein Item soll im Tooltip, im Chat und im GROB-Fenster dieselbe Farbe haben. Nur q3 (0070dd) ist auf dem dunklen Grund knapp lesbar; prüfen.
- **Entschieden (Rob, 03.12.2026): bei D-G1, D-G2 und D-G3 gilt jeweils die Empfehlung.** D-G1: `GB.GOLD` wird c9a65a. D-G2: Seite und Spiel nehmen die Clientfarben (umgesetzt in `STIL` am 03.12.2026, q3 geprüft: siehe unten). D-G3: die Geldregel aus Abschnitt 5 gilt für beide.
- Der Bildrand auf der Seite (`.r0`–`.r5`) nimmt die Qualitätsfarbe (seit D-G2 also auch hier die Clientfarben), für q1 aber 8c8c8c. Im Spiel hat das Bild bisher keinen Rand.
- **q3 auf dunklem Grund (geprüft 03.12.2026):** Kontrast nach WCAG 0070dd gegen `--bg` 14161a **3,8 : 1**, gegen `--karte` 1c1f25
  (Tabellenzeilen) **3,4 : 1**. Das erfüllt die Grenze für große Schrift und Bildränder (3 : 1), nicht die für Fließtext in 14 px
  (4,5 : 1). Der Name ist lesbar, aber dunkler als alles andere in der Zeile. q4 (a335ee) liegt ebenso knapp (3,7 bzw. 3,4 : 1); q2
  (13,3) und q5 (7,2) sind unkritisch. Die vorherigen Töne der Seite lagen bei 6,6 (q3) und 6,0 (q4) gegen `--bg`. Wenn es stört:
  nur auf der Seite einen helleren Ton zulassen und das hier als Ausnahme mit Grund eintragen (Robs Entscheidung).

## 2. Schriftstufen und Abstände

Die Seite hat fünf Stufen (`--s1`–`--s5`). Im Spiel gibt es nur die Schriftobjekte des Clients (Schrift Friz Quadrata), deren Größen fest sind. Die Größen in der Tabelle sind die Standardwerte des Clients und wurden nicht im Spiel gemessen.

| Stufe | Seite | Wofür | Spiel (Schriftobjekt) | Größe im Spiel |
|---|---|---|---|---|
| s5 | 22 px | Seitentitel, Wert einer Kennzahl | `GameFontHighlightLarge` (weiß) | 16 |
| s4 | 16 px | Abschnittsüberschrift (h2), Titel einer Karte | `GameFontHighlight` mit Farbe `text` | 12 |
| s3 | 14 px | Grundschrift, Tabellenzeilen | `GameFontHighlightSmall` | 10 |
| s2 | 13 px | Spaltenköpfe, Kopfzeile, Nebenzeilen, Kurzinfo | `GameFontHighlightSmall` mit Farbe `leise`, oder `GameFontDisableSmall` | 10 |
| s1 | 12 px | Kleinstes (Tage unter dem Graphen, Platzhalterbild) | `GameFontDisableSmall` | 10 |

Folgen daraus:
- Im Spiel sind s3, s2 und s1 gleich groß. Unterschieden werden sie nur durch die Farbe (`text` oder `leise`), wie auf der Seite die Spaltenköpfe.
- Heute weicht das Spiel an zwei Stellen ab:
  - Der Wert einer Kennzahl (`GB.BaueKennzahl`) steht in `GameFontHighlight` (12), soll aber s5 sein: `GameFontHighlightLarge`.
  - Abschnittstitel stehen in `GameFontNormal`, also in Gold. Laut Regel sind sie s4 in der Farbe `text`, die goldene Unterlinie gibt es nur am gewählten Reiter.
- `GameFontNormalLarge` (Titel „GROB") bleibt nur für den Fensterkopf.
- **Schriftleiter einer Karte** (seit der aufgeräumten Übersicht): Titel s4 (`GameFontHighlight`, `text`), Inhalt s3 (`GameFontHighlightSmall`, `text`), Kleines s2/s1 (`GameFontHighlightSmall`, `leise`: Verweis „Bereich ›", Spaltenköpfe, Datum, „+n", Fußzeile). Andere Größen gibt es in einer Karte nicht; Kennzahlen im Kopf bleiben, wie sie sind.

**Abstände.** Im Spiel gilt etwa das 0,75-Fache der Seite. Das Fenster ist außerhalb des AH 936 × 600 groß (Seitenfläche 760 × 500, `RH.Grob.Flaeche()`), am AH 360 × 480 (Fläche 316 × 380, schmal 256 × 380):

| Maß | Seite | Spiel |
|---|---|---|
| Tabellenzeile `--zeile` | 32 px | 24 (Itemzeile), 18 (Textzeile ohne Bild) |
| Bild in der Tabelle | 22 px (`.icon.klein`), Rand 1 px | Zeilenhöhe − 4 = 20 |
| Zellenabstand waagrecht | 10 px | 6–8 |
| Abstand zwischen Kacheln | 10 px | 8 (`KACHEL_ABSTAND`) |
| Höhe einer Kachel | ≈ 60 px (Padding 9/14) | 42 (`KACHEL_HOCH`) |
| zwischen Blöcken | 20 px (`.block+.block`) | 8 zwischen Karten (`GB.KARTE_ABSTAND`) |
| Innenabstand einer Karte | 14 px (`.karte`) | 8 waagrecht, 6 senkrecht (`GB.KARTE_INNEN`, `GB.KARTE_INNEN_Y`); Titelzeile 16 (`GB.KARTE_KOPF`) |
| Ecken `--rund` | 6 px | eckig (siehe Abschnitt 7) |

## 3. Baustein-Paare

Jeder Baustein der Seite hat im Spiel einen Partner mit derselben Aufgabe. Die Namen unterscheiden sich wegen Python und Lua; die Liste hält das Paar fest.
Der Test prüft die Funktionsnamen (`BAUSTEINE` in `tests\test_gestaltung_regeln.py`).
Zustand: **gibt es** heißt, beide Seiten sind da und gleich gemeint. **weicht ab** heißt, beide sind da, aber anders gebaut (wie, steht in der Tabelle). **fehlt** heißt, eine Seite hat ihn nicht.

| Baustein | Seite | Spiel | Zustand | Abweichung / was S2d tut |
|---|---|---|---|---|
| Itemzeile | `bausteine.item` (+ Spalten von `tabelle`) | `GB.BaueItemZeile` / `GB.FuelleItemZeile` | weicht ab | In Tabellen (Spaltenart `item` von `GB.BaueTabelle`) wie auf der Seite, die Menge hat eine eigene Spalte. Die alte Einzelzeile (Menge vorn als „4x Name", rechts Wort und Geld in einem Text) nutzt nur noch der Bereich Am AH. Siehe Abschnitt 4. |
| Item-Bild | `seiten.icon` | `GB.SetzeIcon` | weicht ab | Das Spiel zeigt keinen Rand in Qualitätsfarbe; der Platzhalter ist auf der Seite die Anfangsbuchstaben, im Spiel ein Fragezeichen. |
| Kennzahl | `seiten.kacheln` | `GB.BaueKennzahl` / `GB.FuelleKennzahl` | weicht ab | Der Wert steht in 12 statt s5. Eine ganze Reihe baut `GB.BaueKachelReihe` (nächste Zeile). |
| Kachelreihe | `seiten.kacheln` | `GB.BaueKachelReihe` / `GB.FuelleKachelReihe` | gibt es | S2d. n Kacheln teilen sich die Breite (8 px Abstand); im Spiel keine schmaler als 96 px (in 760 px höchstens sieben). Die Übersicht hat eine Reihe mit fünf Kacheln (Gold, Lagerwert, Posten gedeckt, Raid, Termin; Platz für sieben, z. B. ein Drop-Highlight der Gilde); was nicht passt, kürzt der Client, voll im Tooltip. Symbol am Titel über den Symbolsatz (`GB.Sym`). |
| Statuszeile | `karten._block_kopf` | `GB.BaueStatusZeile` / `GB.FuelleStatusZeile` | gibt es | |
| Leer | `bausteine.leer` | `GB.BaueLeer` | gibt es | Die Seite setzt einen Kasten in `karte`, das Spiel nur grauen Text. |
| Kurzinfo | `bausteine.info` | `GB.BaueTippText` (Tooltip) | weicht ab | Das Spiel zeigt kein „i"-Zeichen; der Text liegt im Tooltip der Zeile. |
| Kuerzen | `bausteine.kuerze` | `GB.BaueTippText` | gibt es | Gekürzt wird mit „…", der volle Text steht im Tooltip. |
| Reiter | `bausteine.reiter` | `GB.BaueKnopf` / `GB.WaehleKnopf` (Grob.lua) | weicht ab | Gewählt heißt auf der Seite: goldener Strich unten. Im Spiel: gelbe Fläche und Text in Gold. |
| Bestandsbalken | `bausteine.balken` | `GB.BaueBestandBalken` / `GB.FuelleBestandBalken` | weicht ab | Nur das Spiel zeigt „unterwegs" und den Text „6 da · 2 unterwegs …"; der Zielstrich ist im Spiel gold. |
| Zustand | `seiten.zustand` | `GB.Status` | weicht ab | Die Wörter sind verschieden: Seite „Bereit/Preis prüfen/Unter Preisgrenze/Reserviert", Spiel „unter Limit/über Limit/zurückgestellt/alt". Die Seite zeichnet einen Rahmen um das Wort, das Spiel ein Symbol. |
| Geld | `seiten.geld` | `GB.Geld`/`GB.GeldGenau`/`GB.Kurz` | gleich | Arten regel, genau, kurz; siehe Abschnitt 5. |
| Datenstand | `bausteine.datenstand` | `GB.StandText` / `GB.Wann` | gibt es | |
| Dauer | `seiten.dauer` | `GB.Dauer` | weicht ab | „12 min" gegen „12 Min.". Regel: beide schreiben „12 min" und „1 h 05 min". |
| Alter | `seiten.vor` | `GB.Alter` | weicht ab | „vor 3 h 05 min" gegen „vor 3 Std.". |
| Preisverlauf gross | `seiten.diagramm` | `GB.BaueVerlauf` / `GB.ZeichneVerlauf` | weicht ab | Die Seite zeigt Linien (Mindestpreis blau, Normalband grün) und eigene Käufe und Verkäufe als Punkte. Das Spiel zeigt einen Balken je Tag und eine Limitlinie. |
| Liniengraph | `karten._block_gold` | `GB.BaueLinienGraph` / `GB.ZeichneLinienGraph` | gibt es | Graph „Gold, 7 Tage" auf beiden Seiten. |
| Verweis | `bausteine.verweis` | `GB.BaueAktion` | weicht ab | Auf der Seite ein Link „Alle 82 Aktionen →", im Spiel ein Knopf mit festem Aktionswort. |
| Tabelle | `bausteine.tabelle` (`spalte`, `zeile`) | `GB.BaueTabelle` / `GB.FuelleTabelle` | weicht ab | S2d. Dieselben Spaltenarten (text, zahl, geld, item, zustand, aktion) und Ausrichtungen, Kopfzeile in s2 `leise`, leise Zeilen am Ende. Anders: Blättern statt Rollen, Tooltip statt Aufklappzeile, nicht sortierbar; Spalten mit `weg` fallen bei Platzmangel in den Tooltip. Seit Addon 0.32.0 zeichnen alle Bereiche des GROB-Fensters ihre Listen damit (Anleitung `doku\Spielfenster-Bausteine.md`); nur Am AH hat noch eigene Zeilen. |
| Aufklappen | `bausteine.detail` | – | fehlt | Im Spiel liegt der Inhalt im Tooltip. Das bleibt so (Abschnitt 7). |
| Filterleiste | `bausteine.filterleiste` | `GB.BaueFilterLeiste` / `GB.FuelleFilterLeiste` | gibt es | S2d. Je Gruppe ein leises Wort und kleine Umschaltknöpfe, der gewählte in Gold. Seit Addon 0.32.0 nutzen sie Handeln, Lager, Versorgung, Produktion, Markt, Kalender, Aktivitäten und Analysen (dort auch der Umschalter Programm/Addon). |
| Belegwort | `bausteine.beleg` | `GB.Beleg` / `GB.BelegWort` | gibt es | S2d. Dieselben Wörter (gemessen, nachgelesen, geschätzt, vermutet, veraltet, keine Daten), leise; veraltet und keine Daten gelb. In der Tabelle als Spaltenart zustand mit `{ beleg = … }`. |
| Zahl | `seiten.zahl` | `GB.Zahl` | gleich | S2d. Tausenderpunkt und Dezimalkomma in beiden Sprachen, wie `RH.Geld` („1.234g"); geprüft gegen `seiten.zahl`. |
| Beruf | `bausteine.beruf` | – | fehlt | Berufsbild und Name. |
| Preisgraph klein | `bausteine.sparkline` | `GB.BaueSparkline` / `GB.FuelleSparkline` | weicht ab | Gleiche Daten, Farben (Lage) und Kurzinfo. Seite 64 × 18 px, im Spiel 48 × 14 px. Im Spiel erscheint der Graph nur, wenn der ganze Name daneben Platz hat (sonst steht sein Text im Tooltip); auf der Seite steht er immer hinter dem Namen. Siehe Abschnitt 4. |
| Auswahl | – (`<select>` im HTML) | `GB.BaueAuswahl` / `GB.ZeigeAuswahl` | fehlt | Aufklappliste: ein Klick auf den Knopf zeigt alle Möglichkeiten auf einmal über dem Inhalt, bei vielen in bis zu drei Spalten; der gewählte Eintrag in Gold. Auf der Seite ist das ein `<select>` ohne eigene Funktion. Anleitung: Abschnitt „Auswahl (Aufklappliste)" in `doku\Spielfenster-Bausteine.md`. |
| Abschnitt | – (h2 im HTML) | `GB.BaueAbschnitt` | fehlt | Auf der Seite ist der Abschnitt ein `<h2>` ohne Funktion. Wenn S2d die Seite aufräumt, kann dort ein Baustein `abschnitt` entstehen. |
| Karte | – (`.karte`/`.block` nur als CSS) | `GB.BaueKarte` / `GB.FuelleKarte` | fehlt | Nur im Spiel eine Funktion: Grund `karte`, Rand `rand`, Innenabstand; Titelzeile mit Titel links (s4) und Verweis rechts (s2 leise, Klick springt in den Bereich); Blättern unten rechts in der Karte. Raster und Höhen: `GB.KartenHoehe`, `GB.KartenInnen` (Anleitung `doku\Spielfenster-Bausteine.md`). |
| Drei Betraege | – | `GB.BaueDreiBetraege` | fehlt | Nur im Spiel: Einsatz, erwarteter Erlös, „erwartetes Potenzial" (Wert „+12g Potenzial", grün; im Minus rot). Die Wörter sind die der Seite („Potenzial, kein Gewinn"). |

**Wählen und Knöpfe:**
- Gibt es mehrere Möglichkeiten (Charakter, Klasse, Vorlage, Zeitraum …), öffnet der Knopf eine **Aufklappliste** (`GB.BaueAuswahl`),
  auch bei zwei oder drei Möglichkeiten. Ein Knopf, der bei jedem Klick zur nächsten Möglichkeit **durchschaltet**, ist nicht erlaubt:
  Man sieht nicht, was es gibt, und muss raten, wie oft man klicken muss. Auf der Seite ist das Gegenstück ein `<select>`.
- Ein Knopf sieht aus wie ein Knopf: mit **Rahmen** und **Grund**, damit er nicht wie bloßer Text wirkt. Vorbild ist
  `BaueRahmenKnopf` in `GrobListen.lua` (1 px Rand in `leise`, halb durchsichtig; Grund `rand`; Text mittig; gewählt wie jeder
  Knopf mit goldenem Grund). Ausgenommen sind Reiter und Menüeinträge (`GB.BaueKnopf`) und der Verweis „Bereich ›" in der
  Titelzeile einer Karte.

Ohne Paar und mit Absicht nur auf einer Seite: Skript, Sortieren und Filterfeld (Seite) sowie Kampfregel, `GB.Klar` und Item-Klick zum AH (Spiel).

## 4. Die Itemzeile (verbindlich)

Ein Item steht auf beiden Seiten gleich aufgebaut, in dieser Reihenfolge von links nach rechts:

1. **Bild.** Zeilenhöhe − 4 Pixel, auf der Seite 22, im Spiel 20. Es hat 1 px Rand in der Qualitätsfarbe; für q1 ist der Rand grau. Kennt der Client das Item noch nicht, steht ein Platzhalter an derselben Stelle, damit nichts springt.
2. **Name** in Qualitätsfarbe, linksbündig, einzeilig. Ist er zu lang, endet er mit „…", und der volle Name steht im Tooltip bzw. in der Kurzinfo. Ein Klick führt zum Item: auf der Seite zu `/item`, im Spiel zum Marktprofil, bei offenem AH zur AH-Suche.
3. **Preisgraph klein.** Direkt rechts vom Namen in derselben Zelle: Normalpreis je Tag der letzten 14 Tage, der letzte Punkt hervorgehoben, die Farbe zeigt die Lage (grün günstig, blau normal, rot teuer, grau zu wenig Daten), die Kurzinfo „14 Tage: von … bis …, heute …". Unter zwei Tageswerten bleibt ein leerer Platz gleicher Größe.
   - Seite: `bausteine.sparkline`, 64 × 18 px, 8 px Abstand zum Namen. `bausteine.item` setzt eine Marke hinter den Namen, der Server füllt nach dem Bau der Seite alle Marken in Tabellen mit einem einzigen Aufruf von `preisverlauf.tageswerte` (`bausteine.fuelle_sparks`); außerhalb von Tabellen (Überschriften) gibt es keinen Graphen.
   - Spiel: `GB.BaueSparkline` / `GB.FuelleSparkline`, 48 × 14 px am rechten Ende des Namensfelds. Er erscheint nur, wenn der ganze Name daneben Platz hat; sonst steht sein Text im Tooltip der Zeile.
4. **Menge** in einer eigenen Spalte, rechtsbündig, mit Tausenderpunkt. Es gibt **kein** „4x" vor dem Namen mehr.
5. **Beträge** in eigenen Spalten, rechtsbündig, nach der Geldregel (Abschnitt 5). Die Spaltenköpfe heißen auf beiden Seiten gleich („Grenze", „Einsatz", „Potenzial" …).
6. **Zustand bzw. Wort** ganz rechts: Belegwort oder Zustandsmarke, immer als Wort und in Farbe.

Welche Spalten eine Ansicht hat und in welcher Reihenfolge, steht in ihrer Blockliste (Abschnitt 8). Die Aktion („Kaufen") steht wie auf der Seite **vor** dem Item.

**Wenn der Platz nicht reicht** (zuerst Fallendes zuerst):
1. der kleine Preisgraph,
2. Nebenspalten, die die Ansicht als „kann weg" markiert, von rechts nach links; ihr Inhalt wandert in den Tooltip,
3. das Wort ganz rechts wird zur Kurzform, die Farbe bleibt,
4. der Name wird mit „…" gekürzt.

**Nie fällt weg:** Bild, Name (mindestens 12 Zeichen), Menge und der Hauptbetrag der Ansicht.

Stand Addon 0.32.0: Alle Bereiche des GROB-Fensters (auch Lager mit allen vier Reitern) zeigen Items als Spaltenart `item` in `GB.BaueTabelle`, mit eigener Mengenspalte wie oben. Die alte Einzelzeile (`GB.FuelleItemZeile`: Menge als Präfix „4x", rechts Wort und Geld in einem Text) nutzt nur noch der Bereich Am AH (`GrobAH.lua`), dort ohne Menge.

## 5. Geld

**Gilt (D-G3, umgesetzt 03.12.2026):** eine Regel für Seite und Spiel. Seite `handel/geld.py` (`seiten.geld(kupfer, art)`, im Skript `geldText`), Spiel `RH.Geld(kupfer, art, bilder)` in Kern.lua. Die Grenzfälle stehen einmal in `tests/geld_faelle.py` und laufen gegen beide.

| Kupfer | regel (`GB.Geld`) | genau (`GB.GeldGenau`) | kurz (`GB.Kurz`, `GB.Achse`) |
|---|---|---|---|
| 8934812 | „893g 48s" | „893g 48s 12c" | „893g" |
| 120500 | „12g 05s" | „12g 05s" | „12g 05s" |
| 999950 | „100g 00s" | „99g 99s 50c" | „100g" |
| 1761 | „17s 61c" | „17s 61c" | „17s 61c" |
| 100 | „1s" | „1s" | „1s" |
| 46 | „46c" | „46c" | „46c" |

- **regel** (der Normalfall): ab 1 g Gold und Silber ohne Kupfer, auf Silber gerundet: „893g 48s". Unter 1 g Silber und Kupfer: „17s 61c"; ist das Kupfer 0, steht nur „17s". Unter 1 s: „46c".
- **genau** (mit Kupfer): Genau (mit Kupfer) steht jeder Betrag, nach dem Rob am AH handelt: Limit, Preisstufe, Einstellpreis, Gebühr, Kosten eines Kaufs, Listen-Limit. Dazu „nicht unter", der Mindestpreis und jedes Eingabefeld für Geld.
- **kurz**: an Achsen, in der Graphlegende und in der kleinen Zeile einer Kennzahl. Kurz gelten auch die Summen im Kopf des AH-Fensters und, als kleine Zeile, die Leiste unten in der Übersicht sowie die Fußzeile unter „Heute handeln" („Gold dafür"; die vollen Beträge nach der Regel stehen im Tooltip). Ab 100 g ganzes Gold zählt nach Rundung auf Silber: 99g 99s 50c wird 100g. Darunter gilt die Regel. Geldspalten einer Tabelle (etwa „kostet" in der Versorgung) sind nie kurz.
- Nach einer größeren Münze ist die kleinere immer zweistellig („12g 05s", auch „12g 00s"). Ab 1.000 g steht ein Tausenderpunkt: „1.234g 05s".
- **Zeichen:** Im Chat und in Eingabefeldern stehen Buchstaben, sonst Münzbilder. Im Text stehen die Buchstaben g/s/c ohne Leerzeichen; die Seite setzt die Bilder per Skript (ohne Skript bleiben die Buchstaben lesbar), das Spiel über `|TInterface\MoneyFrame\UI-GoldIcon:0:0:2:0|t` (ebenso Silber und Kupfer).
- **Vorzeichen:** „-" (ASCII) und „+", nie „−", weil die Spielschrift es nicht kennt. Nie „-0c". Kein Betrag: „–" auf der Seite, „-" im Spiel.
- **Eingabe:** Geldfelder lesen auf beiden Seiten gleich (`handel/geld.py lies`, Skript `geldAus`, Spiel `Liste.LiesGeld`): „12g 50s", „50s", „75c", „1.234g", eine Zahl ohne Einheit ist Gold („12,5" = 12g 50s). Unsinn gibt einen Satz mit Feld und Einheiten, nie einen still falschen Wert.
- **Ausnahme:** Texte, die die Auswertung fertig formuliert (Gründe, Hinweise) und der Export nach Daten.lua, stehen noch in der alten Form („12,34 g"); das Skript der Seite zeigt auch dort Münzbilder.

## 6. Wörter

- Es gibt ein Wort je Sache. Gilt auf der Seite „Grenze", heißt es im Spiel nicht „je Stück", und „Potenzial" heißt nicht „Gewinn".
- Im Spiel laufen die Wörter über die Sprachtabelle (de + en). Das deutsche Wort ist das der Seite.
- Zeichen, die die Spielschrift nicht kennt, gibt es auch auf der Seite nicht. Für „≤" und „≥" steht „bis" und „ab", für „≈" steht „~", für „−" steht „-".
- Sammlung der heutigen Wortabweichungen: Abschnitt 8, Spalte „Abweichungen".

## 7. Grenzen im Spiel und was daraus folgt

| Grenze | Folge |
|---|---|
| Nur Schriften des Clients (Friz Quadrata, Arial Narrow), feste Größen | Die Stufen aus Abschnitt 2 gelten. Die Seite behält „Segoe UI"; gleiche Schrift ist kein Ziel. |
| Sonderzeichen fehlen (−, ≈, ≤, ≥, ▸, ✓ teilweise) | Es gelten die Wörter aus Abschnitt 6. Symbole kommen im Spiel als Textur (`|T…|t`), wie in `GB.Status`. |
| Runde Ecken und Schatten nur als Textur | Das Spiel bleibt eckig mit 1 px Rand aus zwei Flächen (wie `GB.BaueKennzahl`). Das ist eine erlaubte Abweichung. |
| Fenster 936 × 600 (Seitenfläche 760 × 500), am AH 360 × 480 | Es gibt höchstens zwei Spalten wie die Übersicht (links 444, rechts 308, dazwischen 8). Bereiche mit dem alten festen Raster (544 × 380) zeichnen vorerst oben links in der Fläche. Ein größeres Fenster zeigt mehr Zeilen, aber keine anderen Blöcke. |
| Kein Rollen, kein Klick-Sortieren (bisher) | Geblättert wird mit „‹ zurück · weiter ›". Die Reihenfolge der Zeilen ist die Vorgabe der Seite. |
| Kein Aufklappen, keine Kurzinfo mit „i" | Erklärung und Rechnung kommen in den Tooltip der Zeile. Die Seite behält ihr Aufklappen; was dort steht, steht im Spiel im Tooltip. |
| Keine Formulare (Eingaben nur über Knöpfe) | Was auf der Seite ein Formular ist („Neue Liste", „Festlegung"), ist im Spiel ein Knopf mit Dialog oder fehlt mit Grund. |
| Daten nur aus `Daten.lua` (Stand vom letzten `/reload`) | Ein Block, dessen Daten nicht im Paket sind, fehlt im Spiel. Die Blockliste nennt den Grund, und der Export bekommt einen Auftrag. |
| Kampfregel | Im Kampf wird nichts gebaut oder gezeichnet. Ein Graph holt das Zeichnen bei `OnShow` nach. |
| Schriftobjekte färben selbst | Jede Textfarbe wird gesetzt (Abschnitt 1). |

## 8. Ansicht für Ansicht (Arbeitsliste für S2d)

Grundlage sind die Bereiche aus `Paritaet.md` mit dem Ziel „voll" oder „kompakt". Gelesen ist alles aus dem Code; im Spiel ist nichts angesehen.
Aufwand: **k** (klein, Spalten und Wörter tauschen), **m** (mittel, neue Blöcke mit Daten aus dem Paket), **g** (groß, neue Daten im Export oder eine Entscheidung nötig).

**Für alle Ansichten gilt:**
- Seit Addon 0.32.0 sind alle Bereiche des GROB-Fensters auf die Bausteine umgebaut: Karten, Tabellen (`GB.BaueTabelle`), eine Kachelreihe und Filterleisten (`doku\Spielfenster-Bausteine.md`). Aufklappzeilen gibt es weiter nicht: Gründe und Rechnungen stehen im Tooltip der Zeile. Nur Am AH hat noch eigene Zeilen.
- Viele Blöcke kommen aus freiwilligen Paketfeldern (`doku\Spielfenster-Exportfelder-2026-12-03.md`); fehlt ein Feld, zeigt die Ansicht ruhig weniger oder „kommt".
- Bereiche und Reiter heißen schon heute gleich und stehen in derselben Reihenfolge (Test c).
- Abgeglichen am 03.12.2026 mit dem Code (Kopfkommentare und Spaltenlisten der `Grob*.lua`); im Spiel ist nichts angesehen.

| Ansicht | Blöcke der Seite (Reihenfolge) | Blöcke im Spiel heute | Abweichungen | Aufwand |
|---|---|---|---|---|
| **Übersicht** | Statuszeile · Banner „Daten alt" · Kacheln Gold alle, Lagerwert, Posten gedeckt, Raid, Termin · links: Heute handeln (Tabelle), Diese Woche · rechts: Versorgung, Markt-Radar, Gold 7 Tage · Leiste unten | S2d umgebaut, dann aufgeräumt (Karten in 760 × 528): Statuszeile (mit „Daten alt") · 5 Kacheln in einer Reihe (Platz für sieben) · Dübel Counter in der Titelleiste (alle Bereiche) · links: Heute handeln (Tabelle, alle 8 Zeilen), Diese Woche · rechts: Versorgung (Profile mit vollem Namen und Balken, knappste drei), Markt-Radar, Gold 7 Tage · Leiste als eigene Fußzeile: Fürs AH im Lager, Für den Händler, Deine Stunde; dahinter nur im Spiel „Jetzt entscheiden" und „Mehr ›" (Listen, laufende und letzte Runde, Datenstand im Tooltip) | Gleiche Blöcke, Reihenfolge und Wörter. Anders, weil der Platz fehlt: Zustand als Symbol („geschätzt" ohne Zeichen; das Wort im Tooltip), Grenze leer statt „-", wenn es keine gibt; Zweck und „betrifft dich als" bekommen eine Spalte nur, wenn der Itemname breit genug bleibt, sonst stehen sie im Tooltip (veraltete Zeilen grau am Ende); Diese Woche zeigt je Tag mit Einträgen eine Zeile (wichtigster Eintrag, „+n", der Rest im Tooltip); die Leiste kürzt in Stufen („Jetzt entscheiden: n ›", ohne Postenzahl, „Deine Stunde" in den Tooltip von „Mehr"), der volle Text steht oben im Tooltip; „Gold dafür" in kurzen Beträgen. „Besuch am AH" und „Stand" der Leiste fehlen (Am AH bzw. Fußzeile). „Handelsgold frei" gibt es seit S20 auf beiden Seiten nicht mehr. Daten: Abschnitt `uebersicht` (`handel\grobexport\uebersicht.py`). | erledigt |
| Handeln › Alle | h1 · Reiter mit Zahl · Filter Zweck, Charakter, Zeit, Ansicht, Mindestens, Zeigen · Tabelle Rang, Aktion, Item, Menge, Grenze, Einsatz, Potenzial, Zweck, Charakter, Zustand (+ Aufklappzeile) · Gold dafür · Verdrängt | Filterleiste Zweck, Charakter, Mindestens, Zeigen (mit `handelnPlan` auch Zeit und Ansicht) · Tabelle Rang, Aktion, Item, Menge, Grenze, Einsatz, Potenzial, Zweck, Charakter, Zustand · Gold dafür · Karte „Verdrängt (n)" (mit `handelnWeg`, zugeklappt) | Aufklappzeile als Tooltip (Grund, Bestand, Frist, Datenstand). Rang, Zweck und Charakter fallen bei Platzmangel in den Tooltip. | erledigt |
| Handeln › Kaufen | Tabelle Aktion, Item, Markt, Grenze, Menge, Einsatz, Zweck, Preislage, Frist, Zustand | Kacheln der einen Kaufliste (Posten, Kosten, unter Limit) und Knopf „Zur Kaufliste" | Mit Absicht (Ein Fenster): gekauft wird nur in der Kaufliste Am AH; hier steht keine eigene Liste. | erledigt (Absicht) |
| Handeln › Verkaufen | Tabelle Aktion, Item, Charakter, Menge, frei, Einstand, Markt, ab, Potenzial, Chance, Zustand · Ansicht „Besuch am AH" | Tabelle Aktion, Item, Charakter, Menge, frei, Einstand, Markt, ab, Potenzial, Chance, Zustand · Ansicht „Besuch am AH" (mit `handelnPlan`: Kacheln und Zeilen nach Nr.) | frei, Einstand, Markt und Chance nur mit den freiwilligen Feldern; Preis, Gebühr und Händler des Besuchs hat das Paket nicht. | erledigt |
| Handeln › Herstellen | Produkt, Menge, Kosten, Erlös, Potenzial, fehlt, Charakter, Zweck, Zustand | Produkt, Menge, Kosten, Erlös, Potenzial, fehlt, Charakter, Zweck, Zustand | – | erledigt |
| Handeln › Prüfen | Item, Menge, Grenze, Einsatz, Potenzial, Zweck, Zustand | Item, Menge, Grenze, Einsatz, Potenzial, Zweck, Zustand | – | erledigt |
| Handeln › Chancen | Tabelle Marktchancen: Item, Art, Menge, Einsatz, Zielerlös, Potenzial, Ergebnis, Beleg, Zeitraum · Investition, Schmiede, Raidkorb, Prüfliste | Tabelle Marktchancen: Item, Art, Menge, Einsatz, Zielerlös, Potenzial, Ergebnis, Beleg, Zeitraum | Investition, Schmiede, Raidkorb und Prüfliste bleiben mit Grund im Browser. | erledigt |
| Handeln, Zeit 5/15/30 | Filter Zeit → Kacheln Plan, Spalte „Schritt", „Nicht im Plan" | Filter Zeit (mit `handelnPlan`) → Kacheln Plan, Gebraucht, Je Minute, Schritte · Spalte „Schritt" · „Nicht im Plan" | Nur mit dem Paketfeld `handelnPlan`. | erledigt |
| Lager › Bestand | h1 · Kacheln Lagerwert, davon frei, reserviert, Fürs AH, Für den Händler · Reiter · Filter Charakter, Ort, Kategorie, handelbar, Zweck, Empfehlung · Item, Menge, Charakter, Ort, frei, reserviert, Wert, liegt seit, Empfehlung | Kacheln Lagerwert, davon frei, reserviert, Fürs AH, Für den Händler (eine Reihe) · Filter Charakter, Ort, Empfehlung, Sortiert · Item, Menge, Charakter, Ort, frei, reserviert, Wert, liegt seit, Empfehlung | Filter Kategorie, handelbar und Zweck fehlen. Die Menge zählt laufende Auktionen mit wie die Seite. | erledigt |
| Lager › Reserviert | Item, Menge, Charakter, Ort, frei, reserviert, Grund, Wert, liegt seit | Item, Menge, Charakter, Ort, frei, reserviert, Grund, Wert, liegt seit · Filter Grund | Ohne Paket kommt die Reservierung aus den eigenen Vorratslisten. | erledigt |
| Lager › Liegt lange | Item, Menge, Charakter, Ort, Wert, eingestellt, verkauft, abgelaufen, Gebühren, liegt seit, Urteil, Empfehlung | Item, Menge, Charakter, Ort, Wert, eingestellt, verkauft, abgelaufen, Gebühren, liegt seit, Urteil, Empfehlung | eingestellt, verkauft und abgelaufen fallen bei Platzmangel in den Tooltip. | erledigt |
| Lager › Gebundenes Kapital | Item, Menge, Charakter, Ort, Einstand, Wert heute, Differenz, Urteil, Tage | Item, Menge, Charakter, Ort, Einstand, Wert heute, Differenz, Urteil, Tage · Je Charakter im Tooltip | – | erledigt |
| Versorgung › Vorrat | Kacheln (gedeckt, Rest kostet, reicht für, Raidabend kostet, Plätze) · Filter Profil · Platz, Item, Bestand(+Balken), Min., Ziel, Max., fehlt, bis Ziel, Zustand, Aktion · Tabelle „Was eine Raidstunde kostet" | Kacheln Posten gedeckt, Rest kostet, Raid reicht für, Ein Raidabend kostet, Plätze · Filter Profil (ab zwei Profilen) · „Was eine Raidstunde kostet" · Platz, Item, Bestand (mit Balken), Min., Ziel, Max., fehlt, bis Ziel, Zustand, Aktion | Bestand zählt das Addon für diesen Charakter live nach. | erledigt |
| Versorgung › Einkauf | Heute kaufen (Item, Menge, Grenze, Kosten, Preislage, Regel, Beleg) · Noch warten · Empfohlen und gekauft | Verweis auf die Kaufliste (Knopf „Zur Kaufliste") · zum Lesen Heute kaufen, Herstellen, Noch warten | Mit Absicht (Ein Fenster): gekauft wird nur in der Kaufliste Am AH. „Empfohlen und gekauft" fehlt. | erledigt (Absicht) |
| Versorgung › Verbrauch | Kacheln · Taschencheck · Gemessen gegen Katalog (Item, Katalog, gemessen, Spanne, Abende, Vorschlag, Urteil) · Dungeon und draußen · Abende | Kacheln (Raidabende gemessen, ein Abend kostet, laut Katalog) · Taschencheck · Gemessen gegen Katalog | „Dungeon und draußen" und „Abende" fehlen als eigene Tabellen. | k |
| Versorgung › Buffs | Paare · Verbrauchsgüter und ihr Buff · Gesehene Benutzungen | Verbrauchsgüter und ihr Buff · Gesehene Benutzungen | „Paare" fehlt. | k |
| Versorgung › Raidzettel | Kacheln Offene Raids, Raidkasse, Danach frei · je Raid eine Tabelle · Neuer Raid | Kacheln Offene Raids, Raidkasse, Danach frei · je offenem Raid eine Tabelle | „Neuer Raid" ist ein Formular und bleibt auf der Seite. | erledigt |
| Listen › Übersicht | Kacheln · Alle Listen (Liste, Art, Für, Zweck, Zeilen, offen, kostet, Frist) · Neue Liste · Budget | Kacheln (Offene Listen, Wagen auffüllen, Vorrat bis Ziel, Gekauft offene Wagen) · Alle Listen (Liste, Art, Für, Zweck, Zeilen, offen, kostet, Frist) · „+ Neue Liste" · Budget (mit `listenBudget`) · darunter die gewählte Liste zum Bearbeiten | Wörter der Seite (Wagen, Vorrat, Wunsch). Bearbeiten der Zeilen gibt es nur im Spiel in derselben Ansicht. | erledigt |
| Listen › Ziel | Formular · Kacheln · Zutaten (Mit, Zutat, Bedarf, frei, fehlt, Markt, Limit, Kosten, Weg) | Karte „Ziele" (gespeicherte Ziele) · Kacheln des gewählten Ziels · Zutaten | Neue Ziele legt nur die Seite an (Formular). | erledigt |
| Listen › Profile | Profile (Tabelle) · Neues Profil · Vorschau | Karte „Profile" (Tabelle) · Karte „Neues Profil" mit Assistent und Vorschau | – | erledigt |
| Listen › Itemsuche | Suche · Treffer (Item, Bestand, Markt, eintragen) | Suche · Treffer mit Listen, Bestand, Markt, „+ Liste" | Gesucht wird unter den Items, die das Addon kennt. | erledigt |
| Listen › Charaktere | Charakter, Realm, Klasse, Rasse, Fraktion, Level, Berufe, Berufe von Hand, Profil | Tabelle mit Charakter, Realm, Klasse, Rasse, Fraktion, Level, Berufe, Profil | „Berufe von Hand" wird nur auf der Seite gepflegt. | erledigt |
| Produktion › Rezepte | Kacheln · Filter · Produkt, Kosten, Erlös nach Abzug, Potenzial, Menge, fehlt, Urteil, Beleg | Kacheln (Rezepte bekannt, Aus dem Lager herstellbar, Lohnt) · Filter Beruf, Charakter, Zutaten, Potenzial · Produkt, Kosten, Erlös nach Abzug, Potenzial, Menge, fehlt, Urteil | Nicht im Paket: Zweck Eigenbedarf, unbekannte Rezepte, Beleg je Rezept, Kachel „Mit gekauften Zutaten im Plus". | k |
| Produktion › Chargen | Kacheln · Chargen (Produkt, Menge, Einsatz, Erlös bisher, Stand, Datum) · Produkte mit eigenem Absatz | Kacheln (Offene Chargen, Gebunden im Rest, Geldüberschuss bisher) · Deine Chargen (Produkt, Menge, Einsatz, Erlös bisher, Stand, Datum) · Charge anlegen (Produkte mit eigenem Absatz) | Angelegt wird eine Charge nur auf der Seite; die Kachel „Produkte" steht als Zahl im Kopf der zweiten Karte. | erledigt |
| Produktion › Kaufen oder herstellen | Item, je Woche, Kaufen, Herstellen, Herstellen lassen, Farmen, Urteil · Verweis Farm-Radar | Item, je Woche, Kaufen, Herstellen, Herstellen lassen, Farmen, Urteil · Verweis Farm-Radar | – | erledigt |
| Produktion › Rezept oder Beruf | Kacheln je Beruf · Rezepte, die dir fehlen (Rezept, Beruf, Ersparnis je Woche, Rezeptpreis, bezahlt in Wochen) | Kacheln je Beruf · Rezepte, die dir fehlen (Rezept, Beruf, Ersparnis je Woche, Rezeptpreis, bezahlt in Wochen) · nur im Spiel: Lernschritte | – | erledigt |
| Markt › Suche | h1 · Reiter · Kacheln (Treffer, Angeboten, Günstig, Teuer, In deinem Lager) · Suchfeld · Filter · Item, Preis, gegen 14 Tage, Angebot, verkauft je Tag, eigener Bestand, betrifft dich | Kacheln (Betreffen dich bzw. Treffer, Angeboten, Günstig, Teuer, In deinem Lager) · Suchfeld · Filter Sortieren, Umsatz je Tag, Betrifft · Item, Preis, gegen 14 Tage, Angebot, verkauft je Tag, eigener Bestand, betrifft dich | Shift-Klick füllt das Suchfeld nicht (Ziehen und Tippen gehen). | erledigt |
| Markt › Itemseite | Kacheln · Preisverlauf · Angebot · Tageszeit · Empfehlungen, Bestand, Einstand, Versorgung, Preislage · Rezepte · Quellen | Kopf (Zurück, Im AH suchen, Limit ändern) · Kacheln · links Preisverlauf (Liniengraph), Angebot, Tageszeit · rechts Empfehlungen (drei Beträge), Dein Bestand, Einstand, Versorgung, Preislage | Rezepte und Quellen fehlen. | k |
| Kalender › Woche | Diese Woche (7 Tage) · Danach (3 Wochen) · Versuch-Verweis | Diese Woche (sieben Zeilen, heute zuerst) · Danach (Tag, Termin, Art, Uhrzeit, betrifft) | Der Versuch-Verweis fehlt. | erledigt |
| Kalender › Termine | Alle Termine · Filter Art · Datum, Uhrzeit, Titel, Art, Sicherheit, betrifft | Alle Termine · Filter Art · Datum, Uhrzeit, Titel, Art, Sicherheit, betrifft | Countdown und Satz im Tooltip (statt Aufklappen). | erledigt |
| Kalender › Ziele | Deine Ziele: Ziel, Soll, Ist, fehlt, kostet, bis, Tage | Deine Ziele: Ziel, Soll, Ist, fehlt, kostet, bis, Tage | Fortschritt und Notiz im Tooltip. | erledigt |
| Aktivitäten › Runden | Filter · Kacheln · Runden (Datum, Tätigkeit, Zone, Dauer, Ertrag, realisiert, Gold je Stunde) · Je Tätigkeit · Je Tag, Bild, Je Zone | Filter Tätigkeit (und Charakter) · Kacheln · Runden (Datum, Tätigkeit, Zone, Dauer, Ertrag, realisiert, Gold je Stunde) · Je Tätigkeit · Je Zone · nur im Spiel: laufende Runde | Je Tag und Bild sind nicht im Paket. „realisiert" und Je Zone nur mit den freiwilligen Feldern. | erledigt |
| Aktivitäten › Farm-Radar | Kacheln „Deine Stunde ist wert" · Tätigkeit, Ort, Runden, je Stunde heute, damals, absetzbar, Eigenbedarf, Urteil | Kacheln „Deine Stunde ist wert" und je Tätigkeit · Tätigkeit, Ort, Runden, je Stunde heute, damals, absetzbar, Eigenbedarf, Urteil | – | erledigt |
| Analysen › Bilanz | Kacheln · Filter Zeige · Je Item (FIFO) · Weitere Auswertungen | Kacheln · Filter Zeitraum und Zeige · Je Item · Weitere Auswertungen (Je Woche, Goldänderung je Charakter) · mit `bilanz`: Umschalter Programm/Addon, Je Item mit „realisiert" (FIFO) | Ohne `bilanz` rechnet das Addon selbst („Ein minus Aus" statt „realisiert"). | erledigt |
| Analysen › Tag | Tagesabschluss eines Tages: Kacheln, Gold, Woher, Verkauft, Gekauft … | Filter Tag · Tagesabschluss: Kacheln, Verkauft am AH, Gekauft, Gold je Charakter, Je Tag · mit `tagesabschluss` (heute, gestern): Zweck der Käufe, Gebühren verloren, Zettel und Runden | „Woher der Unterschied kommt" steht im Tooltip. | erledigt |
| System › Status | Kacheln · Quellen · Lücken · Speicher · Meldungen | mit `sysStatus`: Kacheln (Sammler, Stundenstand, TSM-App, Lücken, Formatprüfung) · Quellen · Speicher · Meldungen; ohne „kommt" | Lücken als Kachel. | erledigt |
| System › Datenstand | Kacheln · Tipp · Je Bereich · Je Charakter · Je Thema · Quellen | Satz · Kacheln · Tipp · Je Bereich (mit `datenstandTab` auch Je Charakter, Je Thema) | Quellen im Tooltip der Zeile. | erledigt |

Nur im Spiel und ohne Gegenstück, mit Grund: **Am AH** (Bedienung am Auktionshaus) und **Gilde** (auf der Seite noch nicht da; Paritaet: Ziel voll). Beide stehen im Test unter `NUR_SPIEL`.

### Vorgeschlagene Reihenfolge für S2d

Erledigt mit Addon 0.32.0 (alle Bereiche umgebaut). Offen sind nur die Zeilen oben ohne „erledigt“ (Aufwand k). Die Liste bleibt als Rückblick stehen.

1. **Grundlagen (m), vor jeder Ansicht.** Entscheidungen D-G1 bis D-G3 treffen und die Farbkonstanten überall nutzen (keine `1, 0.82, 0` mehr). Danach `GB.Zahl`, die neue Geldregel, `GB.BaueTabelle` mit Spaltenarten, die Itemzeile nach Abschnitt 4 (Mengenspalte, Platz für den Preisgraphen) und eine Kachelreihe. Ohne diese Teile wiederholt jede Ansicht dieselbe Arbeit.
2. **Übersicht (m).** Das ist die erste Ansicht, die Rob sieht, und der Kopf ist schon gleich.
3. **Kleine Ansichten (k)**, in einem Zug: Handeln › Prüfen, Lager › Liegt lange und Kapital, Produktion › Chargen und Kaufen oder herstellen, Kalender › Ziele, Farm-Radar, Listen › Itemsuche.
4. **Mittlere Ansichten (m):** Handeln › Alle, Herstellen und Chancen, Produktion › Rezepte und Rezept oder Beruf, Markt › Suche, Kalender › Woche und Termine, Listen › Charaktere, Versorgung › Verbrauch, System › Datenstand.
5. **Große Ansichten (g)**, je mit eigenem Plan und meist mit neuen Exportdaten:
   - Erst müssen Entscheidungen fallen: Kaufen/Einkauf als Tabelle oder als Verweis auf die Kaufliste, Raidzettel tauschen.
   - Danach: Lager › Bestand und Reserviert, Versorgung › Vorrat und Buffs, Handeln › Verkaufen mit Besuch, Markt › Itemseite, Listen › Übersicht, Ziel und Profile, Aktivitäten › Runden, Analysen, System › Status.

Was eine Ansicht angleicht, streicht ihre Zeile hier und die passende Ausnahme im Test.

## 9. Symbolsatz (S13)

Ein Symbolsatz, eine Liste: `symbole.toml` im Projektordner (Begriff → Symbol). Die Seite liest sie über `handel\symbole.py`
(`symbol(begriff, groesse)`), das Spiel über `addon\RobsHandel\GrobSymbole.lua` (`GB.Sym(begriff, groesse)`, `GB.SymPfad`, `GB.SymKoord`,
`GB.SymText`). Die Lua-Datei wird aus der Liste erzeugt (`python -m handel.symbole schreiben`); `tests\test_symbole.py` prüft, dass sie
passt und dass jeder Beruf, jede Tätigkeit, jede Aktion, jeder Zustand, jede Instanz und jeder Menübereich aus dem Code einen Eintrag hat.
Nirgends ein eigenes, anderes Symbol für dieselbe Sache.

- **Herkunft (O7, „gemischt"):** Spiel-Icons für alles, was es im Spiel gibt (Münzen, Berufe, Tätigkeiten, Instanzen, Items);
  schlichte Zeichen für Menü, Aktionen und Zustände: ein Zeichen aus dem sicheren Vorrat der Spielschrift in einer Farbe aus Abschnitt 1
  oder eine kleine, flache Textur des Clients ohne Rahmen. Die Seite zeigt dieselben Bilder aus den lokalen Spieldaten (`/icon/<nummer>.png`, wie die Item-Bilder).
- **Stelle:** Das Symbol steht immer an derselben Stelle: **vor dem Wort** („[Symbol] Kaufen", „[Symbol] Alchemie"), bei Beträgen
  **hinter der Zahl** („12[Gold] 05[Silber]"). Nie hinter dem Wort, nie zwischen Wort und Zahl.
- **Größe:** gleich je Zeilenart. Seite: im Fließtext und in Tabellenzeilen 16 px, im Menü 18 px, in der Itemzeile wie das Bild (22 px).
  Spiel: im Text Schrifthöhe (`GB.Sym(b, 0)`), im Menü Knopfhöhe − 4 wie bisher.
- **Allein nur, wo eindeutig:** Wo Platz ist, steht das Wort dabei. Ein Symbol allein nur bei Münzen und im eingeklappten Menü am AH
  (dort nur `bereich_am_ah` und `menue_auf`, S11); das Wort steht dann in der Kurzinfo bzw. im Tooltip.
- **Chat und Eingabefelder** bekommen nie Texturen, sondern den ASCII-Ersatz (`GB.SymText`, Feld `text`).
- **Beleg:** Jeder Eintrag sagt `gemessen` (Pfad in den Spieldaten gefunden, Nummer passt, Bild angesehen; `python -m handel.symbole pruefen`),
  `nachgelesen` (Zeichen aus dem sicheren Vorrat) oder `vermutet`. Im Spiel ist noch keines der neuen Symbole angesehen.
