@echo off
setlocal EnableExtensions

rem FlagShield local launcher. It never installs packages, modifies .env,
rem downloads images, stops processes, or touches Flagsmith data.
cd /d "%~dp0"
set "ROOT=%CD%"
set "PYTHON=%ROOT%\.venv\Scripts\python.exe"
set "FRONTEND=%ROOT%\frontend"
set "CHECK_ONLY=0"
if /I "%~1"=="--check" set "CHECK_ONLY=1"
if not "%~1"=="" if /I not "%~1"=="--check" (
  echo ERROR: Unknown argument "%~1".
  echo Usage: start-local.bat [--check]
  exit /b 2
)

if not exist "%PYTHON%" (
  echo ERROR: Python virtual environment not found at .venv\Scripts\python.exe.
  echo Create it with: py -3.12 -m venv .venv
  echo Then install: .venv\Scripts\python.exe -m pip install -r backend\requirements-lock.txt
  exit /b 1
)

"%PYTHON%" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>&1
if errorlevel 1 (
  echo ERROR: .venv must use supported CPython 3.12.x.
  exit /b 1
)

where node.exe >nul 2>&1
if errorlevel 1 (
  echo ERROR: Node.js 22.12 or newer within 22.x is required.
  exit /b 1
)
node.exe -e "const version = process.versions.node.split('.').map(Number); process.exit(version[0] === 22 ? (Math.sign(version[1] - 12) === -1 ? 1 : 0) : 1)" >nul 2>&1
if errorlevel 1 (
  echo ERROR: Node.js 22.12 or newer within 22.x is required.
  exit /b 1
)

where npm.cmd >nul 2>&1
if errorlevel 1 (
  echo ERROR: npm 10.x is required.
  exit /b 1
)
npm.cmd --version | findstr /R "^10\." >nul
if errorlevel 1 (
  echo ERROR: npm 10.x is required.
  exit /b 1
)

if not exist "%FRONTEND%\node_modules\vite\package.json" (
  echo ERROR: Frontend dependencies are missing.
  echo Install them with: cd frontend ^&^& npm ci
  exit /b 1
)

if not exist "%ROOT%\.env" (
  echo ERROR: .env is missing. Copy .env.example to .env and add local credentials.
  exit /b 1
)

echo Checking configured Flagsmith service...
"%PYTHON%" -c "import urllib.request; from backend.app.config import FlagsmithSettings; s=FlagsmithSettings.from_env(); urllib.request.urlopen(s.base_url, timeout=5).close()" >nul 2>&1
if errorlevel 1 (
  echo ERROR: Flagsmith is unavailable or .env configuration is invalid.
  echo Confirm the local Flagsmith service and the five FLAGSMITH_* settings.
  exit /b 1
)
echo Flagsmith is reachable.

call :check_service 8080 "FlagShield API" backend
if errorlevel 2 exit /b 1
if errorlevel 1 (set "START_BACKEND=1") else (set "START_BACKEND=0")

call :check_service 8082 "FlagShield Checkout Demo" demo
if errorlevel 2 exit /b 1
if errorlevel 1 (set "START_DEMO=1") else (set "START_DEMO=0")

call :check_frontend 5173
if errorlevel 2 exit /b 1
if errorlevel 1 (set "START_FRONTEND=1") else (set "START_FRONTEND=0")

if "%CHECK_ONLY%"=="1" (
  echo Check complete. No processes were started.
  exit /b 0
)

if "%START_BACKEND%"=="1" (
  echo Starting FlagShield backend on http://127.0.0.1:8080 ...
  start "FlagShield backend" /D "%ROOT%" "%ComSpec%" /k ""%PYTHON%" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --workers 1"
)

if "%START_DEMO%"=="1" (
  echo Starting checkout demo on http://127.0.0.1:8082 ...
  start "FlagShield checkout demo" /D "%ROOT%" "%ComSpec%" /k ""%PYTHON%" -m uvicorn demo.app:app --host 127.0.0.1 --port 8082 --workers 1"
)

if "%START_FRONTEND%"=="1" (
  echo Starting dashboard on http://127.0.0.1:5173 ...
  start "FlagShield frontend" /D "%FRONTEND%" "%ComSpec%" /k "npm run dev"
)

if "%START_BACKEND%%START_DEMO%%START_FRONTEND%"=="000" (
  echo All FlagShield services are already running. Nothing was started.
) else (
  echo Startup commands issued. Keep the three service windows open.
)
exit /b 0

:check_service
set "PORT=%~1"
set "TITLE=%~2"
set "LABEL=%~3"
powershell.exe -NoProfile -Command "$ErrorActionPreference='SilentlyContinue'; try { $doc=Invoke-RestMethod -Uri 'http://127.0.0.1:%PORT%/openapi.json' -TimeoutSec 2; if ($doc.info.title -eq '%TITLE%') { exit 0 } } catch {}; $occupied=Test-NetConnection -ComputerName 127.0.0.1 -Port %PORT% -InformationLevel Quiet -WarningAction SilentlyContinue; if ($occupied) { exit 2 }; exit 1" >nul 2>&1
if errorlevel 2 (
  echo ERROR: Port %PORT% is occupied by an unknown service; %LABEL% was not started.
  exit /b 2
)
if errorlevel 1 (
  echo Port %PORT% is available for %LABEL%.
  exit /b 1
)
echo %LABEL% is already running on port %PORT%; it will not be duplicated.
exit /b 0

:check_frontend
set "PORT=%~1"
powershell.exe -NoProfile -Command "$ErrorActionPreference='SilentlyContinue'; try { $response=Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:%PORT%/' -TimeoutSec 2; if ($response.Content -match '<title>FlagShield') { exit 0 } } catch {}; $occupied=Test-NetConnection -ComputerName 127.0.0.1 -Port %PORT% -InformationLevel Quiet -WarningAction SilentlyContinue; if ($occupied) { exit 2 }; exit 1" >nul 2>&1
if errorlevel 2 (
  echo ERROR: Port %PORT% is occupied by an unknown service; frontend was not started.
  exit /b 2
)
if errorlevel 1 (
  echo Port %PORT% is available for frontend.
  exit /b 1
)
echo frontend is already running on port %PORT%; it will not be duplicated.
exit /b 0
