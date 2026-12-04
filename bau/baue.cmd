@echo off
rem GROB: baut bau\dist\GROB\ mit GROB.exe (Programmfenster), GROB-Companion.exe und GROB-Konsole.exe
rem und danach den Installer bau\dist\GROB-Setup.exe (eine Datei, bringt bau\dist\GROB mit). Siehe doku\Companion-Bau.md.
rem Einmal installieren: python -m pip install pyinstaller pywebview
cd /d "%~dp0.."
python -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
  echo PyInstaller ist nicht installiert. Einmalig: python -m pip install pyinstaller pywebview
  pause
  exit /b 1
)
python -c "import webview, clr" >nul 2>nul
if errorlevel 1 (
  echo pywebview fehlt; ohne pywebview kann GROB.exe kein eigenes Fenster zeigen. Einmalig: python -m pip install pywebview
  pause
  exit /b 1
)
python -m PyInstaller --noconfirm --clean --distpath bau\dist --workpath bau\build bau\GROB-Companion.spec
if errorlevel 1 (
  echo Der Bau ist fehlgeschlagen. Die Meldungen stehen oben.
  pause
  exit /b 1
)
python -m PyInstaller --noconfirm --clean --distpath bau\dist --workpath bau\build bau\GROB-Setup.spec
if errorlevel 1 (
  echo Der Bau des Installers ist fehlgeschlagen. Die Meldungen stehen oben.
  pause
  exit /b 1
)
echo Fertig: bau\dist\GROB\GROB.exe (Fenster), GROB-Companion.exe (Sammler) und bau\dist\GROB-Setup.exe (Installer)
pause
