@echo off
REM Thunai AI - demo readiness check (owner: Abi). Prints availability only, never key values.
REM Usage:  scripts\check_demo.cmd [port]
setlocal EnableExtensions
cd /d "%~dp0.." || exit /b 1
set "PORT=%~1"
if "%PORT%"=="" set "PORT=%THUNAI_PORT%"
if "%PORT%"=="" set "PORT=8010"
if not exist ".venv\Scripts\python.exe" (
  echo [FAIL] Project virtual environment .venv not found.
  exit /b 1
)
".venv\Scripts\python.exe" scripts\demo_check.py --live --port %PORT%
endlocal & exit /b %ERRORLEVEL%
