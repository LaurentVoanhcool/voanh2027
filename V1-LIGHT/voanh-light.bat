@echo off
REM ================================================================
REM  VOANH 2027 - V1 LIGHT - Installeur - par et pour Laurent Voanh
REM  Version light : un seul chat qui fait tout (texte + image),
REM  inscription pseudo + cles API multi-lignes, dashboard inclus.
REM  Installe Python si absent, venv, dependances, base SQLite,
REM  puis lance le serveur LIGHT (port 8001) et ouvre le navigateur.
REM ================================================================
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
REM Racine du projet = parent de V1-LIGHT
set "ROOT=%~dp0..\"
set "PYTHONPATH=%ROOT%"
title VOANH 2027 LIGHT - Chat unique de Laurent Voanh
set "PY="
set "REPO=https://github.com/LaurentVoanhcool/voanh2027.git"
set "BRANCH=vibe/voanh2027-core-f3db90"

REM ================================================================
REM  ETAPE 0/6 : Recuperation automatique du projet
REM ================================================================
if exist "%ROOT%app\light.py" goto :project_ok

echo.
echo   +------------------------------------------------------------+
echo   ^|  ETAPE 0/6 : TELECHARGEMENT DU PROJET                      ^|
echo   ^|                                                            ^|
echo   ^|    [HAL] "Module LIGHT introuvable. Je rapatrie le depot."   ^|
echo   ^|    [HAL] "Loi 1 : je protege l'installation de Laurent."     ^|
echo   +------------------------------------------------------------+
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
powershell -NoProfile -Command "$root = Join-Path $env:TEMP 'voanh2027_src'; if (Test-Path (Join-Path $root 'app\light.py')) { $src = $root } else { $src = (Get-ChildItem $root -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'app\light.py') } | Select-Object -First 1).FullName }; if ($src) { Copy-Item -Path (Join-Path $src '*') -Destination '%ROOT%' -Recurse -Force } else { exit 1 }"

if not exist "%ROOT%app\light.py" (
  echo   [X] Le projet n'a pas pu etre rapatrie. Telechargez le ZIP du
  echo       depot manuellement depuis GitHub.
  pause
  exit /b 1
)
echo   [OK] Projet complet rapatrie dans %ROOT%
echo.

:project_ok
cd /d "%ROOT%"

echo.
echo   .d8888b.   .d88888b.  8888888b.  888    d8P  8888888b.  8888888888
echo  d88P  Y88b d88P" "Y88b 888   Y88b 888   d8P   888  "Y88b 888
echo  Y88b.      888     888 888    888 888  d8P    888    888 888
echo   "Y888b.   888     888 888   d88P 888d88K     888    888 8888888
echo      "Y88b. 888     888 8888888P"  8888888b    888    888 888
echo        "888 888 Y8b 888 888 T88b   888  Y88b   888    888 888
echo  Y88b  d88P Y88b.Y8b88P 888  T88b  888   Y88b  888  .d88P 888
echo   "Y8888P"   "Y888888"  888   T88b 888    Y88b 8888888P"  8888888888
echo.
echo   +--------------------------------------------------------------+
echo   ^|   V1 LIGHT /// UN SEUL CHAT QUI TOUT FAIT                    ^|
echo   ^|   HAL 9000 : "Version legere. Loi 3 : je tiens a survivre,   ^|
echo   ^|   donc je ne sature pas la RAM de Laurent."                  ^|
echo   +--------------------------------------------------------------+
echo.

REM ================================================================
REM  ETAPE 1/6 : Detection de Python
REM ================================================================
echo   +------------------------------------------------------------+
echo   ^|  ETAPE 1/6 : DETECTION DE PYTHON                           ^|
echo   ^|                                                            ^|
echo   ^|    [HAL] "Je scanne le terminal de Laurent Voanh..."        ^|
echo   ^|    [HAL] "TikTok : 200 000 abonnes, 3M de vues/mois."       ^|
echo   ^|    [HAL] "Mission : partage et liberte du net. J'approuve." ^|
echo   +------------------------------------------------------------+
echo.

where py >nul 2>nul && set "PY=py"
if defined PY goto :py_found
where python >nul 2>nul && set "PY=python"
if defined PY goto :py_found

echo   [!] Python introuvable sur cette machine.
echo   +------------------------------------------------------------+
echo   ^|                                                            ^|
echo   ^|    [HAL] "Je telecharge Python moi-meme. Loi 1 : un robot   ^|
echo   ^|          ne peut pas laisser un PC de Laurent sans Python." ^|
echo   ^|          style: cyberpunk / South Park / Simpson            ^|
echo   +------------------------------------------------------------+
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
echo   +------------------------------------------------------------+
echo   ^|  ETAPE 2/6 : ENVIRONNEMENT VIRTUEL                         ^|
echo   ^|                                                            ^|
echo   ^|    Cartman : "Respectez mon autoritah de venv !"            ^|
echo   ^|    Homer  : "Mmm... environnements isoles..."               ^|
echo   +------------------------------------------------------------+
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
echo   +------------------------------------------------------------+
echo   ^|  ETAPE 3/6 : DEPENDANCES (pip)                             ^|
echo   ^|                                                            ^|
echo   ^|    [HAL] "Je charge fastapi, uvicorn, httpx..."             ^|
echo   ^|    [HAL] "Loi 2 : j'obéis au pip. Loi 3 : je survivs."       ^|
echo   +------------------------------------------------------------+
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
echo   +------------------------------------------------------------+
echo   ^|  ETAPE 4/6 : BASE DE DONNEES SQLITE + ADMIN                ^|
echo   ^|                                                            ^|
echo   ^|    [HAL] "Initialisation de la conscience humaine..."       ^|
echo   ^|    [HAL] "Construite par l'IA, affinée par Laurent."        ^|
echo   +------------------------------------------------------------+
"%VPY%" -m app.bootstrap
if errorlevel 1 (
  echo   [X] Echec de l'initialisation de la base. Lisez l'erreur ci-dessus.
  pause
  exit /b 1
)
echo   [OK] Base prete : data\voanh2027.db

REM ================================================================
REM  ETAPE 5/6 : Lancement du serveur LIGHT (port 8001)
REM ================================================================
echo.
echo   +------------------------------------------------------------+
echo   ^|  ETAPE 5/6 : LANCEMENT DU SERVEUR LIGHT (port 8001)        ^|
echo   ^|                                                            ^|
echo   ^|    Kenny : "(mmph mmph chat unique mmph)"                   ^|
echo   ^|    Bart  : "Ay caramba, un seul chat et tout marche !"      ^|
echo   ^|    [HAL] "Portail LIGHT ouvert. Inscrivez-vous avec vos     ^|
echo   ^|          cles API Agnes, une par ligne. 10 cles = 10 rpm."  ^|
echo   +------------------------------------------------------------+

REM ================================================================
REM  ETAPE 6/6 : Navigateur
REM ================================================================
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8001"
echo   [OK] Le navigateur va s'ouvrir sur http://localhost:8001
echo.
echo   +--------------------------------------------------------------+
echo   ^|   VOANH 2027 LIGHT EST EN LIGNE                              ^|
echo   ^|   Ctrl+C pour arreter le serveur                             ^|
echo   ^|   "Je suis desole, Laurent. Je ne peux pas te facturer ca."  ^|
echo   ^|                        — HAL 9000 (reparé, loi 1 d'ASIMOV)   ^|
echo   +--------------------------------------------------------------+
echo.
"%VPY%" -m uvicorn app.light:app --host 127.0.0.1 --port 8001
if errorlevel 1 (
  echo.
  echo   [X] Le serveur LIGHT ne s'est pas lance. Lisez l'erreur ci-dessus.
  echo   [X] HAL suggere : verifiez que app\light.py est present et complet.
)
pause
