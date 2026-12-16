@echo off
setlocal enabledelayedexpansion
title SOCIOV1 - Centre de recherche sociologique
cd /d "%~dp0"

echo.
echo  ============================================
echo   S O C I O V 1  -  Laurent Voanh
echo   Centre de recherche : climat, justice
echo   environnementale, actions urgentes
echo  ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [SOCIOV1] Python introuvable. Installe Python depuis python.org
    echo           en cochant "Add Python to PATH", puis relance ce fichier.
    pause
    exit /b 1
)

if exist "app\main.py" goto :deps

echo [SOCIOV1] Fichiers absents : installation automatique depuis GitHub...
set "REPO=LaurentVoanhcool/voanh2027"
set "BRANCH=vibe/sociov1-research-center-b5545b"
set "ZIP=sociov1-repo.zip"

set "GOT="
echo [SOCIOV1] Essai de la branche main...
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/!REPO!/archive/refs/heads/main.zip' -OutFile '!ZIP!' } catch { exit 1 }" >nul 2>nul
if exist "!ZIP!" (
    if exist "_tmp" rmdir /s /q "_tmp"
    powershell -NoProfile -Command "Expand-Archive -Force -Path '!ZIP!' -DestinationPath '_tmp'" >nul 2>nul
    set "SRC="
    for /d %%D in ("_tmp\*") do set "SRC=%%D"
    if exist "!SRC!\SOCIOV1\app\main.py" set "GOT=1"
)
if defined GOT goto :extracted

echo [SOCIOV1] SOCIOV1 pas encore sur main : essai de la branche de la PR...
if exist "_tmp" rmdir /s /q "_tmp"
if exist "!ZIP!" del "!ZIP!"
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/!REPO!/archive/refs/heads/!BRANCH!.zip' -OutFile '!ZIP!' } catch { exit 1 }" >nul 2>nul
if exist "!ZIP!" (
    powershell -NoProfile -Command "Expand-Archive -Force -Path '!ZIP!' -DestinationPath '_tmp'" >nul 2>nul
    set "SRC="
    for /d %%D in ("_tmp\*") do set "SRC=%%D"
    if exist "!SRC!\SOCIOV1\app\main.py" set "GOT=1"
)
if not defined GOT (
    echo [SOCIOV1] Echec du telechargement. Verifie ta connexion internet
    echo           puis relance, ou telecharge le dossier SOCIOV1 manuellement.
    if exist "_tmp" rmdir /s /q "_tmp"
    if exist "!ZIP!" del "!ZIP!"
    pause
    exit /b 1
)

:extracted
echo [SOCIOV1] Installation des fichiers SOCIOV1 a cote du lanceur...
robocopy "!SRC!\SOCIOV1" . /E /NFL /NDL /NJH /NJS /NP /XF sociov1.bat >nul
if errorlevel 8 (
    echo [SOCIOV1] Erreur pendant la copie des fichiers.
    pause
    exit /b 1
)
if exist "_tmp" rmdir /s /q "_tmp"
if exist "!ZIP!" del "!ZIP!"
echo [SOCIOV1] Installation terminee.

:deps
if not exist ".venv" (
    echo [SOCIOV1] Creation de l'environnement virtuel...
    python -m venv .venv
    if errorlevel 1 (
        echo [SOCIOV1] Impossible de creer le venv.
        pause
        exit /b 1
    )
)

call .venv\Scripts\activate.bat

echo [SOCIOV1] Verification des dependances...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt
if errorlevel 1 (
    echo [SOCIOV1] Echec de l'installation des dependances. Verifie ta connexion.
    pause
    exit /b 1
)

echo.
echo [SOCIOV1] Demarrage du serveur sur http://127.0.0.1:8601
echo           (laisse cette fenetre ouverte ; Ctrl+C pour arreter)
echo.
start "" http://127.0.0.1:8601
python -m app.main

pause
