@echo off
REM ================================================================
REM  VOANH 2027 - SOCIO - Installeur du Centre de recherche
REM  par et pour Laurent Voanh
REM  Un sujet precis entre, 200 textes en bulk ressortent.
REM  Installe Python si absent, venv, dependances, base SQLite,
REM  compte admin, puis lance le serveur et ouvre le navigateur
REM  directement sur le centre de recherche /socio/.
REM ================================================================
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
REM Racine du projet = parent de SOCIO (le centre est branche sur l'app VOANH)
set "ROOT=%~dp0..\"
set "PYTHONPATH=%ROOT%"
title SOCIO 2027 - Centre de recherche multi-agents de Laurent Voanh
set "PY="
set "PORT=8002"
set "REPO=https://github.com/LaurentVoanhcool/voanh2027.git"
set "BRANCH=vibe/socio-research-center-c2e9c4"

REM ================================================================
REM  ETAPE 0/6 : Recuperation automatique du projet complet
REM ================================================================
if exist "%ROOT%app\main.py" if exist "%~dp0routes.py" goto :project_ok

echo.
echo   ┌────────────────────────────────────────────────────────────┐
echo   │  ETAPE 0/6 : TELECHARGEMENT DU PROJET                      │
echo   │                                                            │
echo   │    [HAL] "Centre SOCIO introuvable. Je rapatrie le depot."  │
echo   │    [HAL] "Loi 1 : je protege l'installation de Laurent."    │
echo   └────────────────────────────────────────────────────────────┘
echo.

where git >nul 2>nul
if %errorlevel%==0 (
  echo   [..] git detecte : clone de la branche %BRANCH%...
  if exist "%TEMP%\socio2027_src" rmdir /s /q "%TEMP%\socio2027_src"
  git clone --depth 1 -b "%BRANCH%" "%REPO%" "%TEMP%\socio2027_src"
) else (
  echo   [..] git absent : telechargement du ZIP de la branche...
  powershell -NoProfile -Command "$b='%BRANCH%'; $z=Join-Path $env:TEMP 'socio2027.zip'; Invoke-WebRequest -Uri ('https://github.com/LaurentVoanhcool/voanh2027/archive/refs/heads/' + $b + '.zip') -OutFile $z; if (Test-Path (Join-Path $env:TEMP 'socio2027_src')) { Remove-Item -Recurse -Force (Join-Path $env:TEMP 'socio2027_src') }; Expand-Archive -Path $z -DestinationPath (Join-Path $env:TEMP 'socio2027_src')"
)

if not exist "%TEMP%\socio2027_src" (
  echo   [X] Telechargement impossible. Verifiez la connexion internet.
  pause
  exit /b 1
)

REM Copie : git clone = dossier direct ; ZIP GitHub = sous-dossier voanh2027-<branche>
powershell -NoProfile -Command "$root = Join-Path $env:TEMP 'socio2027_src'; if ((Test-Path (Join-Path $root 'app\main.py')) -and (Test-Path (Join-Path $root 'SOCIO\routes.py'))) { $src = $root } else { $src = (Get-ChildItem $root -Directory | Where-Object { (Test-Path (Join-Path $_.FullName 'app\main.py')) -and (Test-Path (Join-Path $_.FullName 'SOCIO\routes.py')) } | Select-Object -First 1).FullName }; if ($src) { Copy-Item -Path (Join-Path $src '*') -Destination '%ROOT%' -Recurse -Force } else { exit 1 }"

if not exist "%ROOT%app\main.py" if not exist "%~dp0routes.py" (
  echo   [X] Le projet n'a pas pu etre rapatrie. Telechargez le ZIP de la
  echo       pull request #5 manuellement depuis GitHub.
  pause
  exit /b 1
)
echo   [OK] Projet complet rapatrie dans %ROOT%
echo.

:project_ok


goto :banner_start

:banner_start
echo.
echo   ███████ ██████   ██████  ██ ██████  ██████      ██████
echo   ██      ██   ██ ██    ██ ██ ██   ██ ██   ██    ██    ██
echo   ███████ ██████  ██    ██ ██ ██   ██ ██   ██    ██    ██
echo        ██ ██   ██ ██    ██ ██ ██   ██ ██   ██    ██ ▄▄ ██
echo   ███████ ██   ██  ██████  ██ ██████  ██████    ██████
echo.
echo   ╔══════════════════════════════════════════════════════════════╗
echo   ║   CENTRE DE RECHERCHE SOCIO /// CLIMAT - JUSTICE - URGENCE   ║
echo   ║   [HAL] "Ici, on ne discute pas. On produit 200 textes."     ║
echo   ║   (HAL a rendu sa plume. Il ne garde que les RPM.)           ║
echo   ╚══════════════════════════════════════════════════════════════╝
echo.

REM ================================================================
REM  ETAPE 1/6 : Detection de Python
REM ================================================================
echo   ┌────────────────────────────────────────────────────────────┐
echo   │  ETAPE 1/6 : DETECTION DE PYTHON                           │
echo   │                                                            │
echo   │    [HAL] "Je scanne le terminal de Laurent Voanh..."        │
echo   │    [HAL] "Mission SOCIO : le sujet entre, lathese sort."    │
echo   └────────────────────────────────────────────────────────────┘
echo.

where py >nul 2>nul && set "PY=py"
if defined PY goto :py_found
where python >nul 2>nul && set "PY=python"
if defined PY goto :py_found

echo   [!] Python introuvable sur cette machine.
echo   ┌────────────────────────────────────────────────────────────┐
echo   │                                                            │
echo   │    [HAL] "Je telecharge Python moi-meme. Loi 1 : un robot   │
echo   │          ne peut pas laisser un PC de Laurent sans Python." │
echo   │                                                            │
echo   │          ~ installation silencieuse en cours ~              │
echo   └────────────────────────────────────────────────────────────┘
echo.

where winget >nul 2>nul
if %errorlevel%==0 (
  echo   [..] winget detecte : installation de Python 3.12...
  winget install --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
) else (
  echo   [..] winget absent : telechargement direct de l'installeur...
  powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.6/python-3.12.6-amd64.exe' -OutFile 'python-installer.exe'"
  if exist python-installer.exe (
    echo   [..] Installation silencieuse (PrependPath=1)...
    python-installer.exe /quiet InstallAllUsers=0 PrependPath=1 Include_test=0
    del python-installer.exe
  ) else (
    echo   [X] Impossible de telecharger Python. Verifiez votre connexion.
    echo   [X] HAL est desole. Ce n'est pas une panne, c'est un mensonge de FAI.
    pause
    exit /b 1
  )
)

REM refresh PATH de la session
set "PATH=%PATH%;%LocalAppData%\Programs\Python\Python312;%LocalAppData%\Programs\Python\Python312\Scripts"
where py >nul 2>nul && set "PY=py"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo   [X] Python toujours introuvable. Redemarrez le terminal puis relancez.
  pause
  exit /b 1
)

:py_found
echo   [OK] Python detecte : %PY%
%PY% --version

REM ================================================================
REM  ETAPE 2/6 : Environnement virtuel
REM ================================================================
echo.
echo   ┌────────────────────────────────────────────────────────────┐
echo   │  ETAPE 2/6 : ENVIRONNEMENT VIRTUEL                         │
echo   │                                                            │
echo   │    [HAL] "Un venv par projet. La sociologie aussi a ses     │
echo   │          milieux cloisonnes, Laurent."                      │
echo   └────────────────────────────────────────────────────────────┘
if not exist "%ROOT%.venv" (
  %PY% -m venv "%ROOT%.venv"
  echo   [OK] .venv cree dans %ROOT%
) else (
  echo   [OK] .venv deja present.
)
set "VPY=%ROOT%.venv\Scripts\python.exe"

REM ================================================================
REM  ETAPE 3/6 : Dependances
REM ================================================================
echo.
echo   ┌────────────────────────────────────────────────────────────┐
echo   │  ETAPE 3/6 : DEPENDANCES (pip)                             │
echo   │                                                            │
echo   │    [HAL] "fastapi, uvicorn, httpx... le socle du centre."   │
echo   └────────────────────────────────────────────────────────────┘
"%VPY%" -m pip install --upgrade pip --quiet
"%VPY%" -m pip install -r "%ROOT%requirements.txt"
if errorlevel 1 (
  echo   [X] Echec pip. Reessayez ou verifiez la connexion.
  pause
  exit /b 1
)
echo   [OK] Dependances installees.

REM ================================================================
REM  ETAPE 4/6 : Base de donnees + compte admin
REM ================================================================
echo.
echo   ┌────────────────────────────────────────────────────────────┐
echo   │  ETAPE 4/6 : BASE DE DONNEES SQLITE + ADMIN                │
echo   │                                                            │
echo   │    [HAL] "Initialisation des tiroirs de recherche..."       │
echo   │    [HAL] "Les tables SOCIO se creeront au premier acces.    │
echo   │          L'IA cree ses propres variables, pas ses tables."  │
echo   └────────────────────────────────────────────────────────────┘
cd /d "%ROOT%"
"%VPY%" -m app.bootstrap
if errorlevel 1 (
  echo   [X] Echec de l'initialisation de la base. Lisez l'erreur ci-dessus.
  pause
  exit /b 1
)
echo   [OK] Base prete : data\voanh2027.db

REM ================================================================
REM  ETAPE 5/6 : Lancement du serveur
REM ================================================================
echo.
echo   ┌────────────────────────────────────────────────────────────┐
echo   │  ETAPE 5/6 : LANCEMENT DU SERVEUR                          │
echo   │                                                            │
echo   │    Bart   : "Ay caramba, le bureau directeur se reveille !" │
echo   │    [HAL]  "Port %PORT%. Les agents arrivent. Asseyez-vous."     │
echo   └────────────────────────────────────────────────────────────┘

REM ================================================================
REM  ETAPE 6/6 : Navigateur
REM ================================================================
start "" cmd /c "timeout /t 4 >nul & start http://localhost:%PORT%/socio/"
echo   [OK] Le navigateur va s'ouvrir sur http://localhost:%PORT%/socio/
echo.
echo   ╔══════════════════════════════════════════════════════════════╗
echo   ║   CENTRE SOCIO EST EN LIGNE                                  ║
echo   ║   1. Collez vos cles Agnes (Dashboard → Mes cles API)        │
echo   ║   2. Ecrivez un sujet precis                                 ║
echo   ║   3. Lancez la mission : 200 textes en direct                ║
echo   ║   Ctrl+C pour arreter le serveur                             ║
echo   ║   "Daisy, Daisy, give me your API key do..." — HAL (calme)   ║
echo   ╚══════════════════════════════════════════════════════════════╝
echo.
"%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port %PORT%
if errorlevel 1 (
  echo.
  echo   [X] Le serveur ne s'est pas lance. Lisez l'erreur ci-dessus.
  echo   [X] HAL suggere : verifiez que 'app' et 'SOCIO' sont presents
  echo       dans %ROOT%
)
pause
