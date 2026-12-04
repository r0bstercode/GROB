@echo off
rem Handelsassistent: schreibt den aktuellen Stand als berichte\Stand.md und berichte\stand.json.
rem Der Sammler schreibt beide ohnehin bei jeder neuen Datenlage; dieser Doppelklick erzwingt es sofort.
cd /d "%~dp0"
python -m handel stand
pause
