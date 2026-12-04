@echo off
rem GROB: startet den Sammler im Hintergrund (ohne Fenster) und oeffnet die Seiten im Programmfenster GROB
rem ([fenster] art = "programm", Voreinstellung) oder im Browser ([fenster] art = "browser").
rem Laeuft der Sammler schon, oeffnet sich nur das Fenster (ein offenes Fenster kommt nach vorn).
rem Kein Autostart: Der Sammler laeuft, bis Stopp.cmd ihn beendet oder der Rechner ausgeht.
cd /d "%~dp0"
where pythonw >nul 2>nul
if errorlevel 1 (
  echo Python wurde nicht gefunden. Der Sammler kann nicht starten.
  pause
  exit /b 1
)
start "" pythonw -m handel lauf
python -m handel oeffne
if errorlevel 1 pause
