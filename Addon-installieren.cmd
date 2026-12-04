@echo off
rem Handelsassistent: kopiert das Addon RobsHandel aus dem Projekt in den Spielordner (Interface\AddOns\RobsHandel).
rem Zeigt zuerst, was sich aendert. Bitte vorher WoW beenden.
rem Legt daneben Interface\AddOns\RobsHandelDaten an und uebernimmt eine vorhandene Daten.lua dorthin.
cd /d "%~dp0"
python -m handel addon plan
if errorlevel 1 goto ende
echo.
set /p ANTWORT=Jetzt installieren? (j/n) 
if /i not "%ANTWORT%"=="j" goto ende
python -m handel addon installieren
:ende
pause
