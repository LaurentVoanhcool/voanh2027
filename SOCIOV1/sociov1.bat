@echo off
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
    echo [SOCIOV1] Python introuvable. Installe Python depuis python.org puis relance.
    pause
    exit /b 1
)

if not exist ".venv" (
    echo [SOCIOV1] Creation de l'environnement virtuel...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo [SOCIOV1] Installation des dependances...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt

echo [SOCIOV1] Demarrage du serveur sur http://127.0.0.1:8601
start "" http://127.0.0.1:8601
python -m app.main

pause
