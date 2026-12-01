@echo off
rem Construit l'application Windows (dossier dist\RepartitionBlocs).
rem Prérequis : python -m venv .venv  puis  .venv\Scripts\pip install -r requirements-dev.txt
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\pyinstaller.exe (
  echo Environnement manquant : executez d'abord  python -m venv .venv  et  .venv\Scripts\pip install -r requirements-dev.txt
  exit /b 1
)
.venv\Scripts\python -m pytest -q || exit /b 1
.venv\Scripts\pyinstaller RepartitionBlocs.spec --noconfirm --clean || exit /b 1
echo.
echo Termine : dist\RepartitionBlocs\RepartitionBlocs.exe
