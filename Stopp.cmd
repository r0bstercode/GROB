@echo off
rem Handelsassistent: beendet den Sammler sauber. Die gesammelten Daten bleiben erhalten.
cd /d "%~dp0"
python -m handel stopp
pause
