# Bausteine für das Spielfenster (GROB im Spiel)

Kurze Gebrauchsanleitung für die Bausteine aus `addon\RobsHandel\GrobBausteine.lua` (Teil „S2d").
Sie sind die Paare zu den Bausteinen der Seite (`doku\Gestaltung-Regeln.md`, Bausteintabelle).
Die Übersicht (`Grob.lua`, `BaueUebersicht` / `ZeichneUebersicht`) ist das Muster.

## Grundregeln

- **Bauen und Zeichnen getrennt:** `GB.Baue…` nur in Funktionen, die `Baue…` heißen (dort entstehen alle Rahmen).
  `GB.Fuelle…` darf überall stehen und legt keine neuen Rahmen an.
- **Kampfregel:** `GB.FuelleTabelle` zeichnet im Kampf nicht. Die Tabelle merkt sich das (`t.wartet`) und holt es beim nächsten Zeigen nach.
- **Farben** nur über die Namen in `GB` (`GB.GOLD`, `GB.GRAU`, `GB.GELB`, `GB.GRUEN`, `GB.ROT` …), keine Farbzahlen.
- **Texte** nur über `L` / `RH.LF`, Schlüssel in `GrobSprache.lua` auf Deutsch und Englisch.
- **Symbole** nur über den einen Symbolsatz (`GB.Sym`, aus `GrobSymbole.lua`). Fehlt er, steht nur der Text.

## Zahl und Belegwort

```lua
GB.Zahl(n, stellen)      -- 1234567 -> "1.234.567"; GB.Zahl(1234.5, 1) -> "1.234,5"; nil -> "-"; nie "-0"
GB.BelegWort(wort)       -- "gemessen" -> Wort in der Sprache des Spiels, ohne Farbe
GB.Beleg(wort)           -- dasselbe, leise (grau); "veraltet" und "keine Daten" gelb
```

Wörter: gemessen, nachgelesen, geschätzt, vermutet, veraltet, keine Daten (wie `bausteine.beleg`).

**Tausenderpunkt auch im englischen Spiel.** `GB.TAUSENDER, GB.DEZIMAL = ".", ","` gilt für beide Sprachen. Gründe:
das Spiel schreibt Gold schon so (`RH.Geld`: „1.234g"), die Seite schreibt Zahlen so (`seiten.zahl`), und Rob liest beides
nebeneinander. Ein Komma als Tausendertrenner im englischen Spiel hieße: dieselbe Zahl sieht auf der Seite und im Spiel anders aus.
Wer es anders will, ändert nur die eine Zeile `GB.TAUSENDER, GB.DEZIMAL`.

## Tabelle

```lua
local t = GB.BaueTabelle(eltern, spalten, o)    -- in Baue...
GB.FuelleTabelle(t, zeilen, o)                  -- in Zeichne...; gibt true zurück, wenn alle Itemnamen geladen sind
GB.TabellenHoehe(t)                             -- Höhe, wie gerade gezeigt (Kopf + Zeilen + Fuß)
```

**spalten** = Liste von `{ titel, art, breite, geldart, weg, kompakt, tipp }`

| Feld | Bedeutung |
| --- | --- |
| `art` | `text`, `zahl`, `geld`, `item`, `zustand`, `aktion` (`GB.SPALTEN_ARTEN`). Zahl und Geld rechtsbündig, sonst links. |
| `breite` | Pixel. Genau eine Spalte ohne Breite nimmt den Rest (meist die Itemspalte). |
| `geldart` | nur bei `geld`: `regel` (Standard, `GB.Geld`), `genau` (`GB.GeldGenau`), `kurz` (`GB.Kurz`). |
| `weg` | darf bei Platzmangel wegfallen. `true` oder ein Rang (höherer Rang fällt zuerst, gleiche von rechts nach links). Ihr Wert steht dann im Tooltip als „Titel: Wert". |
| `kompakt` | nur bei `zustand`: nur das Symbol (Spalte etwa 16 px, Kopf leer, Titel in der Kurzinfo des Kopfes); das Wort steht im Tooltip der Zeile. |
| `tipp` | Kurzinfo am Spaltenkopf. |

**o (Bauen)** = `{ breite = 330, zeilen = 8, hoehe = 24 mit Itemspalte sonst 18, kopf = true, blaettern = true, klick = function(zeile, taste, rahmen), beimBlaettern = function(seite), itemMin = 160, fussUnten = true }`.
`itemMin`: so breit bleibt die Itemspalte, bevor eine `weg`-Spalte stehen darf (sonst fällt sie in den Tooltip). `fussUnten`: Fußzeile und
Blättern stehen immer unter der letzten gebauten Zeile, also unten rechts in der Karte, auch wenn weniger Zeilen da sind.
`zeilen` ist die Zahl der gebauten Zeilen; mehr werden nie gebaut, Blättern füllt dieselben Zeilen neu.

**zeilen (Füllen)** = Liste von `{ zellen = { Wert je Spalte }, tipp = Text oder { Texte }, item = Item-ID, leise = true }`.
Leise Zeilen (erledigt, veraltet) wandern ans Ende und sind grau.

| Art | Wert in `zellen` |
| --- | --- |
| text | `"Wort"` oder `{ text, farbe, symbol }` |
| zahl | `1234` (mit `GB.Zahl`) |
| geld | Kupfer oder `{ kupfer, vor = "bis", art = "genau", farbe }` |
| item | `{ item = ID, name, q = Qualität, spark = false }`; Bild, Name in Qualitätsfarbe, Preisgraph nur wenn der ganze Name Platz hat |
| zustand | Text, `{ beleg = "gemessen" }` oder `{ status = "ok", text }` |
| aktion | `"Kaufen"` oder `{ wort, symbol }` |
| (leer) | `nil` oder `false` zeigt „-" |

**o (Füllen)** = `{ zeilen = sichtbare Zeilen, seite = n, leer = Satz ohne Zeilen, fuss = Text links unten }`.

Tooltip je Zeile: Item-Tooltip (wenn `item`), dann `tipp`, dann die weggefallenen Spalten. Klick: `o.klick`, sonst der Item-Klick (Link in den Chat mit Umschalt).

### Beispiel

```lua
local SPALTEN = {
  { titel = L.sp_aktion, art = "aktion", breite = 72 },                   -- Symbol und "Zum Händler"
  { titel = L.sp_item,   art = "item" },                                  -- nimmt den Rest
  { titel = L.sp_menge,  art = "zahl",   breite = 26 },
  { titel = L.sp_grenze, art = "geld",   breite = 98, geldart = "genau" }, -- "≤ 1.234g 56s 78c"
  { titel = L.sp_zweck,  art = "text",   breite = 60, weg = true },
}

local function BaueBeispiel(p)
  p.tab = GB.BaueTabelle(p, SPALTEN, { breite = 330, zeilen = 5 })
  p.tab:SetPoint("TOPLEFT", p, "TOPLEFT", 0, -20)
end

local function ZeichneBeispiel(p, liste)
  local zeilen = {}
  for _, e in ipairs(liste) do
    table.insert(zeilen, { zellen = { L.ue_aktion_kaufen, { item = e.i, name = e.n, q = e.q }, e.m, { e.g, vor = L.ue_bis }, e.zweck },
                           tipp = e.grund, leise = e.veraltet })
  end
  GB.FuelleTabelle(p.tab, zeilen, { leer = L.tab_leer })
  return GB.TabellenHoehe(p.tab)          -- für den nächsten Block darunter
end
```

## Karte

```lua
local k = GB.BaueKarte(eltern, titel, verweis, { breite = 444, hoehe = GB.KartenHoehe(inhalt), bereich = "handeln", reiter = "alle" })
local x, y, w = GB.KartenInnen(k)                 -- Lage des Inhalts in der Karte (ab TOPLEFT) und seine Breite
GB.FuelleKarte(k, { verweis = "Alle 10 Aktionen ›", tipp = "Marktstand …" })   -- zeigt die Karte; nil versteckt sie
```

Wie `.karte`/`.block` der Seite: Grund `GB.KARTE`, Rand `GB.RAND`, Innenabstand. Oben eine Titelzeile: Titel links (s4,
`GameFontHighlight`, weiß), Verweis rechts (s2 leise, „Bereich ›"). Ein Klick auf die Titelzeile springt nach `bereich`/`reiter`
(oder ruft `o.klick(karte)`), die Maus darüber zeigt `tipp`. Ohne Titel und Verweis (`nil, nil`) hat die Karte keine Titelzeile
(Gold-Graph, Leiste). Eine Tabelle in der Karte baut man mit `fussUnten = true`: Blättern steht dann unten rechts in der Karte.

| Maß | Wert |
| --- | --- |
| zwischen Karten | `GB.KARTE_ABSTAND` = 8 |
| innen waagrecht / senkrecht | `GB.KARTE_INNEN` = 8 / `GB.KARTE_INNEN_Y` = 6 |
| Titelzeile | `GB.KARTE_KOPF` = 16, dann 4 bis zum Inhalt |
| Höhe für einen Inhalt | `GB.KartenHoehe(inhalt)` = inhalt + 12 + 20 (ohne Titelzeile `GB.KartenHoehe(inhalt, false)` = inhalt + 12) |

**Schriftleiter:** Titel (s4, weiß), Text (s3, `GameFontHighlightSmall`), Kleines (s2/s1, `GameFontHighlightSmall` leise:
Verweis, Spaltenköpfe, Datum, „+n", Fußzeile). Keine anderen Größen in einer Karte.

## Kachelreihe

```lua
local r = GB.BaueKachelReihe(eltern, n, breite, { abstand = 8, bezug = rahmen, punkt = "BOTTOMLEFT", x = 0, y = -4 })
GB.FuelleKachelReihe(r, liste, { breite = 760 })   -- gibt die Zahl der gezeigten Kacheln zurück
```

`liste` = Kacheln wie bei `GB.FuelleKennzahl` (`titel`, `wert`, `klein`, `farbe`, `tipp`) und `symbol` (Begriff des Symbolsatzes, steht vor dem Titel).
Die gezeigten Kacheln teilen sich die Breite. Die Liste des Aufrufers bleibt unverändert (`r.hoehe` = 42).
Passt eine Zeile (Titel, Wert, kleine Zeile) nicht in die Kachel, kürzt der Client mit „..."; dann stehen alle drei voll oben im
Tooltip (`k.gekuerzt`).

**Wie viele Kacheln in eine Reihe passen.** Keine Kachel wird schmaler als 96 px (`RH.GrobKopf.KACHEL_MIN`; der Wert
„12.345g 67s" passt noch). In 760 px passen also höchstens sieben (je 101 px); eine achte wäre 88 px breit und fällt weg
(`RH.GrobKopf.KachelnMoeglich(breite)`). Steht rechts ein Zusatz (56 + 8), passen sechs. Der Kopf der Übersicht hat Platz für
sieben (`KACHELN_MAX`); heute sind es sechs (je 120 px).

## Filterleiste

```lua
local f = GB.BaueFilterLeiste(eltern, gruppen, klick, { breite = 760 })
local w = GB.FuelleFilterLeiste(f, { charakter = "alle", art = "kaufen" })   -- gibt die belegte Breite zurück
```

`gruppen` = `{ { schluessel, titel, wahl = { { schluessel, text, symbol } ... } } ... }`; `klick(gruppe, wahl)` beim Umschalten.
Je Gruppe ein leises Wort, dann kleine Knöpfe; der gewählte steht in Gold.

## Auswahl (Aufklappliste)

```lua
local a = GB.BaueAuswahl(flaeche, { spalten = 3, zeilen = 15, klick = function(wert, eintrag, von) … end })   -- in Baue..., zuletzt
GB.ZeigeAuswahl(a, eintraege, { x = 8, y = 158, h = 20, breite = 326, gewaehlt = wert, von = "vorlage" })   -- im Klick des Knopfs
GB.SchliesseAuswahl(a)                            -- zu (Faenger, Esc und Verstecken der Flaeche tun das selbst)
GB.AuswahlOffen(a, von)                           -- true, wenn offen (mit von: fuer diesen Knopf)
```

Paar zum `<select>` der Seite, für Knöpfe, die früher bei jedem Klick zur nächsten Möglichkeit schalteten. Ein Klick auf den Knopf
zeigt **alle** Möglichkeiten auf einmal über dem Inhalt, bei vielen spaltenweise in bis zu drei Spalten (je höchstens `zeilen`), damit
nichts geblättert werden muss. Der gewählte Eintrag steht in Gold; `zusatz` (farbiger Text, etwa „ungeprüft") steht rechts im Eintrag
und bleibt ganz sichtbar, gekürzt wird nur der Name (voll im Tooltip, dazu `tipp`). Ein Klick auf einen Eintrag ruft `klick` und
schließt; Esc (nur außerhalb des Kampfes; andere Tasten gehen ans Spiel), ein Klick daneben (ein Fänger über der ganzen Fläche, auch
über dem Knopf), derselbe Knopf noch einmal und das Verstecken der Fläche (Bereich oder Reiter gewechselt) schließen ebenfalls.

- `flaeche` ist der Rahmen, in dem die Auswahl bleibt (Größe `o.breite`/`o.hoehe`, sonst `flaeche.breite`/`hoehe`, sonst 760 × 500).
  `x`, `y`, `h` sind Lage und Höhe des Knopfs in dieser Fläche (y nach unten positiv); der Aufrufer merkt sie sich beim Bauen.
- Lage: unter dem Knopf; passt es dort nicht, darüber, sonst so tief es geht; rechts wird sie nach links geschoben.
- Spaltenbreite nach dem längsten Eintrag (6,5 px je Zeichen, wenn der Client weniger misst), wenigstens `breite`, höchstens die
  Flächenbreite geteilt durch die Zahl der Spalten. Mehr Einträge als gebaut: der letzte Platz zeigt „+n" und wählt nichts.
- `eintraege` = `{ { wert, text, zusatz, tipp } ... }`. Gebaut werden `spalten × zeilen` Einträge einmal; Zeigen setzt nur Texte,
  Lage und Sichtbarkeit. Im Kampf öffnet sie nicht (`GB.ZeigeAuswahl` gibt `false`).
- Strata `DIALOG`: sie liegt über allem im Fenster. Am besten als Letztes im `Baue…` des Bereichs bauen.

Heute nutzt sie Listen › Profile (Charakter, Klasse, Rolle, Vorlage, Aktivität, „Reicht für"). Eine Regel für alle Wahlknöpfe dort:
Jeder Knopf mit „ ›" am Ende öffnet die Auswahl, auch bei zwei oder drei Möglichkeiten.

## Breitenraster

Eine Stelle sagt, wie groß die Fläche eines Bereichs ist: `local w, h = RH.Grob.Flaeche()` (in `Grob.lua`).

| Lage | Fenster | Fläche (Breite × Höhe) | Aufteilung |
| --- | --- | --- | --- |
| außerhalb des AH | 936 × 600 | 760 × 500 (Übersicht ohne Reiter 760 × 528) | zwei Spalten Karten (Übersicht: 444 und 308, 8 Abstand); Kachelreihen über die ganze Breite |
| Am AH, breit | 360 × 480 | 316 × 380 | eine Spalte; Tabellen mit `weg`-Spalten verlieren diese zuerst |
| Am AH, schmal | 300 × 480 | 256 × 380 | eine Spalte; nur Aktion, Item, Menge/Geld; der Rest steht im Tooltip |

**Bereiche mit altem Raster.** Handeln, Lager, Listen, Analysen, Aktivitäten und die anderen Bereiche rechnen noch mit festen
544 × 380 (Konstanten `BREITE`/`HOEHE` in ihren Dateien). Im größeren Fenster zeichnen sie vorerst unverändert oben links in der
Fläche; rechts und unten bleibt Platz frei. Wer einen Bereich umbaut, nimmt `RH.Grob.Flaeche()` und Karten wie die Übersicht.

**Fensterlage.** Eine gemerkte Lage aus einer Fassung mit kleinerem Fenster wird geprüft: Ragt das Fenster über den Rand von
UIParent, steht GROB in der Mitte und die alte Lage wird vergessen.

Spalten mit fester Breite plus 6 px Zellenabstand müssen in die Fläche passen. Die Itemspalte braucht Bild und 12 Zeichen
(bei 24 px Zeilen 86 px, bei 18 px 80 px), mit `itemMin` mehr; sonst fallen `weg`-Spalten weg (nach Rang, sonst von rechts nach links).
Im Spiel ist ein Zeichen etwa 6,5 px breit (die Tests schätzen 5,2 und prüfen die Übersicht zusätzlich mit 6,5). Reicht es auch ohne sie nicht,
setzt die Tabelle `t.zuEng = true` (dann ist sie falsch geplant; die Tests prüfen das für jede Tabelle der Übersicht).
Geld in Tabellenspalten nach der Regel oder genau, nie kurz (kurz nur in Leiste, Fußzeile und kleiner Zeile einer Kachel).

## Muster: Höhenbudget der Übersicht

Seite 760 × 528 (die Übersicht hat keine Reiter). Kopf (Statuszeile und eine Kachelreihe mit allen sechs Kacheln) 68, unten die
Leiste als eigene Karte (24 hoch, über die ganze Breite). Dazwischen mit je 8 Abstand 428 für zwei Spalten Karten (links 444,
rechts 308):

| Spalte | Karte | Höhe | Inhalt |
| --- | --- | --- | --- |
| links | Heute handeln | 256 | Tabelle Aktion 84, Item (Rest, wenigstens 160), Menge 36, Grenze 98 genau (ohne Grenze leer), Zweck 64 (`weg`), Zustand 16 (`kompakt`: Haken gemessen, Fragezeichen vermutet, Uhr veraltet, – keine Daten, „geschätzt" ohne Zeichen); 8 Zeilen à 24, Fußzeile „Gold dafür" |
| links | Diese Woche | 164 (der Rest) | je Tag mit Einträgen eine Zeile à 18: Datum (leise), der wichtigste Eintrag, rechts „+n" (leise); alles im Tooltip |
| rechts | Versorgung | 122 | drei Profile nebeneinander (voller Name, darunter ein Balken), die knappsten drei (Item, fehlt, kostet) |
| rechts | Markt-Radar | 154 | Item, 7 Tage, „betrifft dich als" (`weg`); 5 Zeilen à 18 wie die Seite |
| rechts | Gold, 7 Tage | 136 (der Rest) | Graph ohne Titelzeile der Karte; Zahlen der Hilfslinien links neben der Fläche (40 px), Fläche 72 hoch |

Was nur das Spiel hat, steht hinten in der Leiste, damit die Reihenfolge der Seite erhalten bleibt. Leiste: 8 px Rand, gleicher
Abstand (16) zwischen den Einträgen, „Mehr ›" rechts. Fehlt Platz, kürzt sie in Stufen: 1. alles voll; 2. „Jetzt entscheiden: n ›";
3. ohne die Zahl der Posten; 4. „Deine Stunde" in den Tooltip von „Mehr"; erst danach teilen sich die Einträge den Rest (der Client
kürzt mit „..."). Der volle Text steht dann oben im Tooltip.

**Zusatz im Kopf.** Rechts in der Kachelreihe ist Platz für eine schmale Kachel (56 × 42). Ein Modul meldet sich mit
`RH.GrobKopf.ZusatzZeichne(function(rahmen) … end)` an; die Kacheln davor werden schmaler. Heute nutzt ihn niemand.

**Titelleiste.** Rechts in der Titelleiste, links neben dem X, ist Platz für eine kleine Anzeige (56 × 20, Symbol und Zahl in
einer Zeile), in allen Bereichen: `RH.Grob.TitelZusatz(function(rahmen) … end)`. Grob.lua ruft die Funktion bei jedem Zeichnen
(in pcall, nie im Kampf); sie zeigt den Rahmen selbst. Am AH bleibt der Platz leer, wenn Titel und Untertitel ihn brauchen.
Dort steht der Dübel Counter (S14, `GrobDuebel.lua`).

**Statuszeile: „Companion hat deine letzten Daten noch nicht gesehen".** Direkt nach einem /reload ist die geladene Daten.lua
immer von vorher; ihre Quittung kann die Einträge der letzten Sitzung nicht kennen. Die Warnung kommt deshalb erst, wenn ein
Eintrag nicht quittiert ist, der schon beim vorigen Laden in der Ablage stand, und die vorige Sitzung wenigstens 5 Minuten lang
war (`GB.UNGESEHEN_AB`; `GB.CompanionLage().ungesehen`). Läuft der Companion gar nicht, wird die Daten.lua alt; das meldet
„älter als zwei Stunden".
