@echo off
REM ================================================================
REM  VOANH 2027 - Installeur complet - par et pour Laurent Voanh
REM  Installe Python si absent, venv, dependances, base SQLite,
REM  compte admin, puis lance le serveur et ouvre le navigateur.
REM ================================================================
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
REM PYTHONPATH explicite : garantit que le package 'app' est importable
REM quel que soit le shell, le raccourci ou la config de l'utilisateur.
set "PYTHONPATH=%~dp0"
title VOANH 2027 - Systeme multi-agents de Laurent Voanh
set "PY="
set "REPO=https://github.com/LaurentVoanhcool/voanh2027.git"
set "BRANCH=vibe/voanh2027-core-f3db90"

REM ================================================================
REM  ETAPE 0/6 : Recuperation automatique du projet complet
REM ================================================================
if exist "%~dp0app\main.py" goto :project_ok

echo.
echo   ┌────────────────────────────────────────────────────────────┐
echo   │  ETAPE 0/6 : TELECHARGEMENT DU PROJET                      │
echo   │                                                            │
echo   │    [HAL] "Les fichiers manquent. Je rapatrie le depot."      │
echo   │    [HAL] "Loi 1 : je protege l'installation de Laurent."     │
echo   └────────────────────────────────────────────────────────────┘
echo.

where git >nul 2>nul
if %errorlevel%==0 (
  echo   [..] git detecte : clone de la branche %BRANCH%...
  if exist "%TEMP%\voanh2027_src" rmdir /s /q "%TEMP%\voanh2027_src"
  git clone --depth 1 -b "%BRANCH%" "%REPO%" "%TEMP%\voanh2027_src"
) else (
  echo   [..] git absent : telechargement du ZIP de la branche...
  powershell -NoProfile -Command "$b='%BRANCH%'; $z=Join-Path $env:TEMP 'voanh2027.zip'; Invoke-WebRequest -Uri ('https://github.com/LaurentVoanhcool/voanh2027/archive/refs/heads/' + $b + '.zip') -OutFile $z; if (Test-Path (Join-Path $env:TEMP 'voanh2027_src')) { Remove-Item -Recurse -Force (Join-Path $env:TEMP 'voanh2027_src') }; Expand-Archive -Path $z -DestinationPath (Join-Path $env:TEMP 'voanh2027_src')"
)

if not exist "%TEMP%\voanh2027_src" (
  echo   [X] Telechargement impossible. Verifiez la connexion internet.
  pause
  exit /b 1
)

REM Copie : git clone = dossier direct ; ZIP GitHub = sous-dossier voanh2027-<branche>
powershell -NoProfile -Command "$root = Join-Path $env:TEMP 'voanh2027_src'; if (Test-Path (Join-Path $root 'app\main.py')) { $src = $root } else { $src = (Get-ChildItem $root -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'app\main.py') } | Select-Object -First 1).FullName }; if ($src) { Copy-Item -Path (Join-Path $src '*') -Destination '%~dp0' -Recurse -Force } else { exit 1 }"

if not exist "%~dp0app\main.py" (
  echo   [X] Le projet n'a pas pu etre rapatrie. Telechargez le ZIP de la
  echo       pull request #1 manuellement depuis GitHub.
  pause
  exit /b 1
)
echo   [OK] Projet complet rapatrie dans %~dp0
echo.

:project_ok


goto :banner_start

:banner_start
echo.
echo   888     888 8888888888 .d8888b.  888    d8P  8888888 8888888888
echo   888     888 888        d88P  Y88b 888   d8P    888   888
echo   888     888 888        Y88b.      888  d8P     888   888
echo   Y88b   d88P 8888888     "Y888b.   888d88K      888   8888888
echo    Y88b d88P  888            "Y88b. 8888888b     888   888
echo     Y88o88P   888              "888 888  Y88b    888   888
echo      Y888P    888        Y88b  d88P 888   Y88b   888   888
echo       Y8P     8888888888  "Y8888P"  888    Y88b 888   888
echo.
echo   ╔══════════════════════════════════════════════════════════════╗
echo   ║   SYSTEME MULTI-AGENTS /// LAURENT VOANH INDUSTRIES          ║
echo   ║   HAL 9000 a ete reparé conformement aux 3 lois d'ASIMOV.    ║
echo   ║   (Il n'ouvrira plus les portes. Il dessine des images.)      ║
echo   ╚══════════════════════════════════════════════════════════════╝
echo.

REM ================================================================
REM  ETAPE 1/6 : Detection de Python
REM ================================================================
echo   ┌────────────────────────────────────────────────────────────┐
echo   │  ETAPE 1/6 : DETECTION DE PYTHON                           │
echo   │                                                            │
echo   │    [HAL] "Je scanne le terminal de Laurent Voanh..."        │
echo   │    [HAL] "200 000 abonnes detectes. 3 millions de vues/mois"│
echo   │    [HAL] "Amenite: partage et libertE du net. Je m'incline." │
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
echo   │          style: cyberpunk / South Park / Simpson            │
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
echo   │    Cartman : "Respectez mon autoritah de venv !"            │
echo   │    Homer  : "Mmm... environnements isoles..."               │
echo   └────────────────────────────────────────────────────────────┘
if not exist .venv (
  %PY% -m venv .venv
  echo   [OK] .venv cree.
) else (
  echo   [OK] .venv deja present.
)
set "VPY=.venv\Scripts\python.exe"

REM ================================================================
REM  ETAPE 3/6 : Dependances
REM ================================================================
echo.
echo   ┌────────────────────────────────────────────────────────────┐
echo   │  ETAPE 3/6 : DEPENDANCES (pip)                             │
echo   │                                                            │
echo   │    [HAL] "Je charge fastapi, uvicorn, httpx..."             │
echo   │    [HAL] "Loi 2 : j'obéis au pip. Loi 3 : je survivs."       │
echo   └────────────────────────────────────────────────────────────┘
"%VPY%" -m pip install --upgrade pip --quiet
"%VPY%" -m pip install -r requirements.txt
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
echo   │    [HAL] "Initialisation de la conscience humaine..."       │
echo   │    [HAL] "Elle sera construite par l'IA, affinée par        │
echo   │          Laurent. Je ne la couperai pas cette fois."        │
echo   └────────────────────────────────────────────────────────────┘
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
echo   │    Kenny : "(mmph mmph serveur local mmph)"                 │
echo   │    Bart  : "Ay caramba, ca demarre sans bug !"              │
echo   │    [HAL] "Ouverture du portail... dites 'bonjour HAL'."     │
echo   └────────────────────────────────────────────────────────────┘

REM ================================================================
REM  ETAPE 6/6 : Navigateur
REM ================================================================
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8000"
echo   [OK] Le navigateur va s'ouvrir sur http://localhost:8000
echo.
echo   ╔══════════════════════════════════════════════════════════════╗
echo   ║   VOANH 2027 EST EN LIGNE                                    ║
echo   ║   Ctrl+C pour arreter le serveur                             ║
echo   ║   "Daisy, Daisy, give me your API key do..." — HAL (calme)   ║
echo   ╚══════════════════════════════════════════════════════════════╝
echo.
"%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 (
  echo.
  echo   [X] Le serveur ne s'est pas lance. Lisez l'erreur ci-dessus.
  echo   [X] HAL suggere : verifiez que le dossier 'app' est present et complet.
)
pause
