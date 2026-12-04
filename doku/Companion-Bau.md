# GROB als Hintergrundprogramm, Programmfenster und .exe (GS9 = VT4, S2b)

Stand 03.12.2026. Pläne: `doku\GROB-Eigenstaendig-Plan-2026-12-02.md` Abschnitt 6 und Schritt GS9;
`doku\Gedanken-Oberflaeche-Berufslisten-2026-12-03.md` 4.1 (S2a/S2b) und Entscheidungen O1/O2.

## Was GROB im Hintergrund tut

`pythonw -m handel lauf` (Start.cmd) ist das Hintergrundprogramm (der Sammler). Seine Hauptaufgabe: `Daten.lua` für das Addon
frisch halten. Die Seiten zeigt seit 03.12.2026 das **Programmfenster GROB** (eigener Prozess, siehe unten); der Browser bleibt
möglich (O2), ist aber nicht mehr der normale Weg.

| Einstellung | Voreinstellung | Wirkung |
|---|---|---|
| `[fenster] seite` | `true` (wie bisher) | `false`: kein Port offen, keine Seiten; GROB schreibt nur `Daten.lua`. Wirkt nach einem Neustart. |
| `[fenster] tray` | `true` (wie bisher) | Symbol im Infobereich |
| `[fenster] art` | `"programm"` | womit sich die Seiten öffnen (Symbol, Start.cmd): `"programm"` = Programmfenster, `"browser"` = Standardbrowser |
| Autostart | **aus** | nur per Befehl, siehe unten |

Menü am Symbol (Rechtsklick; ohne Seite auch Linksklick):

- mit Seite: „Übersicht öffnen“, „Status öffnen“, „Vergleichsmärkte öffnen“ – je nach `art` im Programmfenster oder im Browser
- Infozeilen: Preise des eigenen Markts, Vergleichsmärkte, „Daten.lua geschrieben HH:MM“ (oder „Addon nicht installiert“)
- ohne Seite: „Seite aus: nur Daten.lua“
- „Daten jetzt schreiben“: legt `daten\export.anforderung` ab; der Sammler rechnet beim nächsten Takt (wenige Sekunden) neu und
  schreibt `Daten.lua`, auch wenn sich nichts geändert hat. Danach im Spiel `/reload`.
- „GROB beenden“ (wie Stopp.cmd)

Nur eine Instanz: Ein zweiter Start (zum Beispiel Autostart und dazu Start.cmd) endet sofort; im Protokoll steht
„Zweiter Start abgelehnt“. Das macht die Sperre `daten\sammler.sperre`.

## Das Programmfenster (S2b, O1)

`python -m handel fenster [/pfad] [--edge | --browser]`, im Paket `GROB.exe [/pfad]` (`handel\programmfenster.py`).

- Ein eigenes Fenster mit WebView2 (Edge-Engine von Windows) über `pywebview`: Titel „GROB“, kein Adressfeld, keine Tabs. Es zeigt
  die Seite des laufenden Sammlers (`http://127.0.0.1:<port>/`, Look 1:1 wie im Browser). Fenstersymbol: das
  Programmsymbol `handel\grob.ico` (S19), dasselbe wie im Infobereich und an den drei .exe; fehlt die Datei, das Symbol von Python.
- **Eigener Prozess**, nicht im Sammler: pywebview braucht den Hauptfaden; der Sammler bleibt unberührt und läuft weiter, wenn das
  Fenster zu ist. Das Fenster liest nur `daten\sammler.sperre` und `daten\lauf.json` (wie `handel status`), kein Netzabruf.
- **Sammler läuft nicht:** eigene kleine Hinweisseite „GROB sammelt gerade nicht“ mit Knopf „Sammler starten“ (startet ihn wie
  Start.cmd: `pythonw -m handel lauf`, im Paket `GROB-Companion.exe lauf`). Danach „GROB startet …“, dann die Übersicht von selbst.
  Läuft er nach 45 s nicht: „Der Sammler ist nicht angelaufen“ (Knopf noch einmal). Fällt der Sammler später aus, kommt derselbe
  Hinweis; läuft er wieder, kommt die Seite an derselben Stelle zurück. Mit `[fenster] seite = false` ein Hinweis dazu.
- **Nur ein Fenster:** Sperre `daten\fenster.sperre`. Ein zweiter Start (Symbol, Start.cmd, zweiter Doppelklick) legt den Pfad in
  `daten\fenster.anforderung` ab, holt das erste Fenster nach vorn (auch aus dem minimierten Zustand) und endet still; das erste
  zeigt dann diesen Pfad (z. B. „Status öffnen“ → `/system`).
- **Größe und Lage** merkt sich das Fenster beim Schließen in `daten\fenster.json` (Größe vor dem Maximieren, „maximiert“);
  erster Start 1280 × 860, kleinste Größe 720 × 480 (wie das GROB-Fenster im Spiel, Plan 4.2). Liegt die gemerkte Lage auf keinem
  Bildschirm mehr (zweiter Bildschirm abgesteckt), mittelt Windows das Fenster.
- **Links nach draußen** (heute gibt es keine) öffnen im Standardbrowser, das Fenster bleibt auf der Seite.
- Protokoll: Öffnen, Schließen, Rückfälle und Warnungen von pywebview stehen in `daten\protokoll.log` („Programmfenster …“).
- Nicht wie im Browser: F5, Strg+F und das Kontextmenü des Browsers sind aus (pywebview schaltet sie außerhalb des Debug-Modus ab);
  Strg+Mausrad zoomt. Cookies leben nur, solange das Fenster offen ist (privater Modus, nichts bleibt auf der Platte).

**Rückfälle**, jeweils mit einer Zeile im Protokoll und ohne Absturz:

1. pywebview oder pythonnet fehlt, oder die WebView2-Laufzeit (ab 86) bzw. .NET Framework 4.6.2 fehlt (Prüfung in der Registry,
   bevor pywebview still auf den alten Internet Explorer ausweichen würde) → **Edge im App-Modus** (`msedge --app=URL`, ebenfalls
   ohne Adressfeld). Läuft der Sammler nicht, startet GROB ihn und wartet bis 20 s auf die Seite.
2. Edge fehlt auch → **Standardbrowser**.
3. Das Fenster scheitert beim Öffnen → wie 1.

`--edge` bzw. `--browser` erzwingt einen Rückfall zum Ausprobieren. Windows 11 hat WebView2 und .NET 4.8 immer; Nutzer des Pakets
müssen nichts nachinstallieren.

**Start:** `Start.cmd` startet den Sammler und dann `python -m handel oeffne`; das öffnet bei `art = "programm"` das Fenster
(wartet bis 5 s, bis der Sammler seine Sperre hat, damit nicht kurz der Hinweis aufblitzt), bei `art = "browser"` wie bisher den
Browser. Das Symbol im Infobereich startet das Fenster als eigenen Prozess (`pythonw -m handel fenster /pfad`, im Paket
`GROB.exe /pfad`). Änderungen am Symbol wirken erst nach einem Neustart des Sammlers.

**Programmsymbol (S19):** `handel\grob.ico`, eine selbst gezeichnete Goldmünze mit „G“ in 16 bis 256 Punkten, ohne Bild aus dem
Spiel. Erzeugt wird sie von `bau\zeichne_symbol.py` (nur Standardbibliothek, Byte für Byte gleich bei jedem Lauf; `--pruefe` prüft
nur, ob die Datei zum Skript passt). Sie gilt für Infobereich, Programmfenster und die .exe (`icon=` in `bau\GROB-Companion.spec`).
Das alte Münzbild `daten\tray.ico` aus den Spieldaten wird nicht mehr geschrieben.

**Einrichtungsseite ausprobieren:** `python -m handel einrichten --probe` zeigt die Einrichtungsseite des ersten Starts im eigenen
Fenster. Sie schreibt dann nur nach `daten\einrichtung_probe\` (`einstellungen.toml`) und ändert sonst nichts.

**Fremdbibliothek:** `pywebview` (mit `pythonnet`, `clr_loader`, `bottle`, `proxy_tools`) ist die einzige Ausnahme von „nur
Standardbibliothek“ (O1). Nur `handel\programmfenster.py` importiert `webview`, und nur innerhalb von `Programm.zeige()`; der Test
`tests\test_programmfenster.py` (`NurEineFremdbibliothek`) prüft, dass kein anderes Modul etwas außerhalb der Standardbibliothek
importiert. Entwicklung: `python -m pip install pywebview` (getestet mit pywebview 6.2.1, pythonnet 3.2.1, Python 3.12).

## Autostart (wahlweise, Voreinstellung aus)

```
python -m handel autostart status
python -m handel autostart an
python -m handel autostart aus
```

`an` trägt unter dem eigenen Benutzer einen Wert `GROB` im Schlüssel
`HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run` ein (keine Adminrechte, nichts für andere Benutzer). Beim
Anmelden startet dann `pythonw` mit dem Projektordner als Arbeitsordner (`handel\autostart.py`, `befehlszeile`); beim
gepackten Programm `"…\GROB-Companion.exe" lauf`. Zu sehen und abzuschalten auch im Task-Manager unter „Autostart“.
Wird der Projektordner verschoben, zeigt `status` „zeigt auf einen anderen Ordner“; dann einmal `autostart an`.

## Paket bauen (PyInstaller)

Auf Robs Rechner installiert (03.12.2026): PyInstaller 6.22.3 (mit pyinstaller-hooks-contrib 2026.10), pywebview 6.2.1,
pythonnet 3.2.1. Auf einem anderen Rechner einmalig installieren, dann bauen (im Projektordner):

```
python -m pip install pyinstaller pywebview
bau\baue.cmd
```

`baue.cmd` prüft, ob PyInstaller und pywebview da sind, und ruft nacheinander
`python -m PyInstaller --noconfirm --clean --distpath bau\dist --workpath bau\build bau\GROB-Companion.spec` (das Programmpaket)
und `… bau\GROB-Setup.spec` (der Installer, siehe „Installer“ unten) auf.
Ergebnis `bau\dist\GROB\` und `bau\dist\GROB-Setup.exe` (beides nicht in Git, `bau\.gitignore`):

| Datei | Zweck |
|---|---|
| `GROB.exe` | das Programmfenster, ohne Konsolenfenster (Einstieg `bau\grob_fenster.py` = `handel fenster`); das, was Nutzer doppelklicken |
| `GROB-Companion.exe` | der Sammler, ohne Konsolenfenster; ohne Befehl = `lauf` (Einstieg `bau\grob_start.py`) |
| `GROB-Konsole.exe` | mit Konsolenfenster, Befehle wie `python -m handel …`: `einrichten`, `status`, `autostart an` (Einstieg `bau\grob_konsole.py`) |
| `*.toml` | nur die Vorlagen: `einstellungen.beispiel.toml`, `vorlagen.toml`, `versorgung.toml`, `verbrauchsgueter.toml`, `instanzen.toml` |
| `addon\` | das Addon zum Installieren ins Spiel (`GROB-Konsole.exe addon installieren`) |
| `webview\`, `pythonnet\`, `clr_loader\` | pywebview mit `WebView2Loader.dll` und `Microsoft.Web.WebView2.*.dll`, `Python.Runtime.dll` (nur für `GROB.exe`) |

Eigene `GROB.exe` statt eines Schalters der Companion-exe, weil (a) Nutzer genau eine Datei zum Doppelklicken brauchen, die das
Fenster öffnet (Name GROB, eigene Gruppe in der Taskleiste), (b) Companion und Konsole ohne pywebview gebaut werden (`excludes`)
und so nie davon abhängen, und (c) die Programme nur einmal im Ordner liegen (COLLECT teilt Python und DLLs). Die WebView2-Laufzeit
kommt nicht ins Paket (Windows 11 hat sie; „Evergreen“ wird von Windows aktuell gehalten).

Warum ein Ordner (onedir) mit `contents_directory="."` und keine einzelne .exe: `konfig.PROJEKT` und `schranke.PROJEKT` sind
der Ordner über dem Paket `handel`. Liegt alles neben der .exe, ist das der Programmordner; `einstellungen.toml`, `daten\` und
`berichte\` entstehen dort wie heute im Projektordner. Eine einzelne .exe entpackt sich bei jedem Start in einen Temp-Ordner,
die Daten lägen dort und wären beim nächsten Start weg. Außerdem schlagen Virenscanner bei onedir und ohne UPX seltener an.

Ausprobieren nach dem Bau: `bau\dist\GROB\GROB-Konsole.exe einrichten`, dann `GROB-Companion.exe` und `GROB.exe` doppelklicken.
Für die Probe auf einem frischen Windows-Konto (Prüfpunkt von GS9) den Ordner `bau\dist\GROB` dorthin kopieren.

**Achtung beim Ausprobieren neben dem echten Sammler:** Das Paket hat seinen eigenen `daten\`-Ordner neben den .exe. Ein
`GROB-Companion.exe lauf` (oder der Knopf „Sammler starten“ in `GROB.exe`) aus `bau\dist\GROB` mit einer `einstellungen.toml`
darin wäre ein zweiter Sammler mit eigener Sperre: Er stieße auf den belegten Port 8765 und schriebe trotzdem `Daten.lua` ins Spiel.
Deshalb im Projektordner nur mit einer Sperr-Attrappe probieren (wie beim Probebau unten) oder ohne `einstellungen.toml`.

## Installer `GROB-Setup.exe` (IN1, 03.12.2026)

Plan: `doku\Installation-fuer-Laien-Plan-2026-12-03.md` (Abschnitt 0: Gilden-Alpha über einen festen GitHub-Downloadlink).
Inno Setup und NSIS gibt es auf dem Baurechner nicht; der Installer ist deshalb ein eigenes kleines Python-Skript
(`bau\grob_setup.py`, nur Standardbibliothek: tkinter, ctypes, winreg, zipfile), das PyInstaller als **eine Datei** packt
(`bau\GROB-Setup.spec`). Das fertige Programmpaket `bau\dist\GROB` steckt darin als `paket.zip` (LZMA).

**Für den Nutzer:** `GROB-Setup.exe` doppelklicken → kleines Fenster „GROB installieren“ (Haken „Auch eine Verknüpfung auf dem
Desktop“, aus; „GROB danach starten“, an) → „Installieren“. Keine Administratorrechte, kein Ordner zu wählen:

- Programm nach `%LOCALAPPDATA%\GROB`, Liste der Programmdateien mit Prüfsummen in `grob-installation.json`
- Startmenü-Verknüpfung „GROB“ auf `GROB.exe` (mit derselben AppUserModelID wie das Programmfenster, damit ein angeheftetes
  Symbol und das offene Fenster zusammenfallen), auf Wunsch auch auf dem Desktop
- Eintrag „GROB“ in Apps & Features unter `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\GROB` (Version, Symbol,
  Größe, `GROB-Deinstallation.exe` im Programmordner)
- am Ende startet `GROB.exe`; der erste Start zeigt die Einrichtungsseite (`handel\einrichtung.py`)
- Die vom Setup ausgepackten Dateien tragen kein „Mark of the Web“; SmartScreen fragt höchstens einmal, beim Setup selbst.

**Update** (dieselbe oder eine neuere `GROB-Setup.exe` noch einmal ausführen, immer von Hand: das Programm zeigt nur den Link
„Neue Fassung ist da – Herunterladen“ bzw. im Spiel „Neue Fassung x – /grob hallo“, es lädt und installiert nichts selbst). Das
Fenster sagt dann „Aktualisieren von 0.34.0 auf 0.35.0“ (alte Fassung aus `grob-installation.json`; gleiche Fassung: „GROB 0.35.0
neu installieren“, ältere: „Zurück von … auf die ältere Fassung …“) und zählt die Schritte auf:

1. Ein laufendes GROB **aus diesem Ordner** wird beendet: der Sammler wie `handel stopp` (`daten\stopp.anforderung`, warten bis
   `daten\sammler.sperre` frei ist, höchstens 60 s, sonst Abbruch mit Hinweis „GROB beenden“), dann `GROB.exe` und
   `GROB-Konsole.exe` über WM_CLOSE (10 s), was danach noch läuft, wird beendet. Ein GROB aus einem anderen Ordner (der
   Entwicklungsordner) wird nicht angefasst: gesucht werden nur Prozesse, deren .exe im Zielordner liegt.
2. Ersetzt werden nur Dateien, die das Setup selbst hingelegt hat (laut `grob-installation.json`); alte Programmdateien, die es
   nicht mehr gibt, verschwinden. **Nie angefasst:** `daten\`, `berichte\`, `einstellungen.toml` und jede Datei, die nicht aus dem
   Paket stammt (persönliche Listen `merkliste.toml`, `beobachtung.toml`, `ereignisse.toml` …).
3. Eine mitgelieferte Vorlage (`versorgung.toml`, `vorlagen.toml` …), die der Nutzer von Hand geändert hat, bleibt; die neue
   Fassung liegt daneben als `versorgung.toml.neu`, und das Fertig-Fenster nennt sie.
4. Addon im Spiel (seit 0.35.0, Welle 5): Hat das Programm das Addon schon einmal ins Spiel kopiert (`daten\addon_installation.json`
   und `einstellungen.toml` vorhanden), ruft das Setup danach `GROB-Konsole.exe addon installieren` des **neuen** Programms auf
   (unsichtbar, Ausgabe im Protokoll). Das kopiert nur GROBs eigene Dateien in den Spielordner aus `einstellungen.toml`. Läuft WoW
   und kommen neue Dateien dazu, bricht dieser Schritt ab, und das Fertig-Fenster sagt „WoW beenden, dann dieses Setup noch einmal
   starten“; nur geänderte Dateien gehen auch bei laufendem Spiel („/reload genügt“). Das Update bleibt in jedem Fall
   gültig. Abschalten: `--ohne-addon`. Beim ersten Installieren kopiert die Einrichtungsseite das Addon, nicht das Setup.
5. Lief der Sammler vorher, startet er danach wieder (nach dem Addon-Schritt), auch ohne „GROB danach starten“ (der Haken gilt
   nur für das Fenster). Bricht das Warten auf den Sammler ab, wird `daten\stopp.anforderung` wieder gelöscht, damit er weiterläuft.

**Deinstallation** (Apps & Features oder `GROB-Deinstallation.exe`): zwei Windows-Fragen („GROB entfernen?“, dann „Sollen deine
Daten und Einstellungen bleiben?“ – Ja ist der Standard). Sie kopiert sich vorher nach `%TEMP%`, damit sie den Ordner leeren
kann, und löscht die Kopie danach. Sie entfernt Verknüpfungen, den Eintrag in Apps & Features (nur wenn er auf diesen Ordner
zeigt) und den Autostart-Wert `GROB` (nur wenn er in diesen Ordner zeigt; Vergleich auf den ganzen Ordnerpfad, `…\GROB`
trifft nicht `…\GROB2\`). „Daten bleiben“: übrig bleiben `daten\`, `berichte\`, `einstellungen.toml`, eigene Listen,
geänderte Vorlagen und ein Rest von `grob-installation.json` (`entfernt = true`); daran nimmt ein neues Setup den Ordner wieder
an und macht dort weiter. „Alles löschen“ entfernt Junctions und Symlinks nur selbst und löscht nie darin. War der Ordner schon
vor der ersten Installation nicht leer (von Hand kopiertes Paket, im Manifest `uebernommen`), löscht es nur Programmdateien,
`daten\`, `berichte\`, `einstellungen.toml` und die eigenen Listen, nie Unbekanntes.
Ohne tkinter gebaut (nur MessageBox), damit sie klein bleibt (5,3 MB).

**Schalter** (für Tests und zum Ausprobieren neben einer echten Installation):

```
GROB-Setup.exe --ziel <ordner> --ohne-registry --ohne-verknuepfung [--still] [--ohne-start] [--protokoll <datei>]
GROB-Setup.exe --deinstallieren --ziel <ordner> --ohne-registry --ohne-verknuepfung --still [--daten-loeschen]
```

`--still` zeigt kein Fenster (Rückgabe 0 gut, 1 Fehler, 2 abgebrochen) und startet GROB nur mit `--starten`; das Protokoll steht
sonst in `%TEMP%\GROB-Setup.log`. `--desktop` legt auch die Desktop-Verknüpfung an. In einen fremden, nicht leeren Ordner
installiert das Setup nicht (nur leer, mit `grob-installation.json` oder als von Hand kopiertes Paket mit
allen drei GROB-.exe und `python3*.dll`); entfernen geht nur mit
`grob-installation.json`. Aus dem Quelltext: `python bau\grob_setup.py --paket <zip> --ziel …`.

**Dateiname und Version:** immer `GROB-Setup.exe` (für `…/releases/latest/download/GROB-Setup.exe`); die Version steht nur in
den Dateieigenschaften, in `paket.json`, im Manifest `grob-installation.json` und als „DisplayVersion“ in Apps & Features. Es ist
die EINE Fassung von Programm und Addon: `handel.VERSION` (oberster nummerierter Eintrag in `handel\aenderungen.py`); der Bau
bricht ab, wenn `## Version` in `RobsHandel.toc` eine andere Nummer trägt. Dieselbe Zahl zeigen der Kopf der Übersicht (Seite
und Spiel), `daten\lauf.json` und die Update-Prüfung.

**Fassung hochzählen** (nur diese Stellen): `addon\RobsHandel\Kern.lua` (`RH.version = "…"`), `addon\RobsHandel\RobsHandel.toc`
(`## Version: …`), ein neuer oberster Eintrag in `handel\aenderungen.py` und die Tests mit fester Nummer;
`tests\test_fassung.py` meldet, wenn eine der drei Stellen fehlt.

**Probebau vom 03./04.12.2026:** Programmpaket 43 s (98 Dateien, 37 MB, jetzt mit Münzsymbol), Installer 35 s.
`GROB-Setup.exe` **33,4 MB** (davon `paket.zip` 26,6 MB; die drei Programm-.exe bringen je ein eigenes Python-Archiv mit und
lassen sich kaum packen), `GROB-Deinstallation.exe` 5,3 MB. Geprüft mit den Schaltern in einem Temp-Ordner: Installation,
`GROB-Konsole.exe` ohne Befehl zeigt die Befehlsliste, zweiter Lauf lässt `einstellungen.toml` und `daten\` stehen, laufendes
`GROB.exe` (Einrichtungsseite) wurde beim Update per WM_CLOSE geschlossen, Deinstallation aus dem Programmordner (über die
Kopie in `%TEMP%`) mit und ohne Daten. Das Fenster „GROB installieren“ mit Münzsymbol per Bildschirmaufnahme gesehen.
Test: `tests\test_installer.py`; die gebaute Datei prüft er nur mit `GROB_SETUP_PROBE=1` (eine anderswo gebaute Datei mit
`GROB_SETUP_EXE=<pfad>`), darunter das Update mit Addon-Kopie in einen Test-Spielordner unter `tests\tmp`.

**Noch nicht geprüft:** SmartScreen auf einem fremden Rechner (die Datei ist unsigniert; erwartet: „Der Computer wurde durch
Windows geschützt“ → „Weitere Informationen“ → „Trotzdem ausführen“), Virenscanner anderer Hersteller, ein Rechner ohne
WebView2-Laufzeit (Windows 10 ohne Edge-Update; GROB fällt dann auf Edge im App-Modus bzw. den Browser zurück), echte Einträge
in Startmenü und Apps & Features (die Tests nehmen Attrappen).

## Probebau vom 03.12.2026

Gebaut mit `python -m PyInstaller --noconfirm --clean --distpath bau\dist --workpath bau\build bau\GROB-Companion.spec`
(PyInstaller 6.22.3, Python 3.12, Windows 11):

- **Bauzeit 38 s**, Exit 0. Warnungen: nur `Hidden import "pycparser.lextab"/"pycparser.yacctab" not found` (über clr_loader → cffi;
  harmlos, bekannte Meldung). Fehlende optionale Module stehen wie üblich in `bau\build\GROB-Companion\warn-GROB-Companion.txt`.
- **Größe:** `bau\dist\GROB` 93 Dateien, 35,4 MB (davon `GROB.exe` 6,8 MB, `GROB-Companion.exe` und `GROB-Konsole.exe` je 4,0 MB,
  pywebview mit WebView2-DLLs 0,9 MB, pythonnet 0,6 MB, das Addon 1,1 MB).
- **Probe** (der echte Sammler lief dabei unberührt weiter; für das Paket ein kurzlebiger Prozess, der in `bau\dist\GROB\daten`
  die Sammler-Sperre hielt und `lauf.json` mit Port 8765 schrieb, dazu eine Kopie von `einstellungen.toml`; beides danach entfernt):
  - `GROB-Companion.exe` endete mit Code 2, Protokoll „Zweiter Start abgelehnt … GROB läuft schon“ – wie erwartet.
  - `GROB-Konsole.exe status`: „Sammler: läuft …, Statusseite: http://127.0.0.1:8765/“.
  - `GROB.exe`: Fenster „GROB“ nach rund 2 s, zeigte die laufende Übersicht von Port 8765 (Bildschirmaufnahme geprüft);
    Protokoll „Programmfenster geoeffnet (http://127.0.0.1:8765/)“, nach dem Schließen „Programmfenster geschlossen“ und
    `daten\fenster.json` geschrieben. Fenstersymbol im Paket: das PyInstaller-Symbol (es gab dort noch kein Münzbild).
- **Windows Defender:** keine Meldung (`Get-MpThreatDetection` und das Defender-Ereignisprotokoll der Probezeit leer). SmartScreen
  kam nicht, weil die Dateien hier gebaut und nicht heruntergeladen wurden; auf einem anderen Rechner fragt es (siehe unten).
- Aus dem Quelltext (nicht im Paket) ebenfalls geprüft: Fenster mit der laufenden Seite und dem Münzbild, zweiter Start mit
  `/system` (erstes Fenster wechselte auf „System“, zweiter Prozess endete mit 0), Hinweisseite mit leerem Datenordner,
  Rückfall `--edge` (Edge-App-Fenster „System · Status“ ohne Adressfeld).

## Offen (nicht Teil von GS9)

- **Signatur / SmartScreen:** `GROB.exe` und die beiden anderen sind unsigniert. Auf einem fremden Rechner (Datei aus dem Netz,
  Mark of the Web) fragt SmartScreen beim ersten Start („Weitere Informationen“ → „Trotzdem ausführen“). Abhilfe nur mit einem
  Code-Signing-Zertifikat (kostet Geld; ein OV-Zertifikat braucht anfangs trotzdem Ansehen bei SmartScreen).
- ~~**Installer:**~~ gebaut (IN1, siehe „Installer `GROB-Setup.exe`“ oben). Offen dazu: Probe auf einem fremden Rechner
  (SmartScreen, WebView2) und ein getrennter Datenordner (heute liegen `daten\` und `einstellungen.toml` im Programmordner;
  das Setup schützt sie beim Update und fragt bei der Deinstallation).
- ~~**Symbol der .exe:**~~ erledigt (S19): die .exe tragen `handel\grob.ico` (siehe „Programmsymbol“ oben). Der Probebau unten
  ist älter und hatte noch das PyInstaller-Symbol.
- Ein Fenster-Test auf einem frischen Windows-Konto steht noch aus (wie der Prüfpunkt von GS9).

- Name nach außen (D12): Paket und Ordner heißen weiter `handel`; nur die Anzeige im Symbol sagt „GROB“.
- Ein Programmordner unter `C:\Program Files` wäre schreibgeschützt; GROB gehört in einen Ordner des Benutzers (z. B.
  `%LOCALAPPDATA%\GROB`); dorthin installiert `GROB-Setup.exe`. Ein getrennter Datenordner kommt mit VT8.
- Persönliche Listen (`merkliste.toml`, `beobachtung.toml`, `ereignisse.toml`) sind nicht im Paket; das Tool muss ohne sie
  starten (bei Bedarf prüfen, sobald es ein erstes Paket gibt).
