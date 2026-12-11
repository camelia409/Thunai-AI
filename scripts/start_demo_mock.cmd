@echo off
REM Thunai AI - OFFLINE MOCK demo backend (owner: Abi). No internet, no keys, no Ollama.
REM Usage:  scripts\start_demo_mock.cmd [port]        (default port 8010, bound to 127.0.0.1)
REM Every reply, transcript and voice is a labelled sample. Say so out loud when demonstrating.
setlocal EnableExtensions
cd /d "%~dp0.." || exit /b 1

set "PORT=%~1"
if "%PORT%"=="" set "PORT=%THUNAI_PORT%"
if "%PORT%"=="" set "PORT=8010"
set "HOST=%THUNAI_HOST%"
if "%HOST%"=="" set "HOST=127.0.0.1"

if not exist ".venv\Scripts\python.exe" (
  echo [error] Project virtual environment .venv not found. See docs\DEMO_RUNBOOK.md, one-time preparation.
  exit /b 1
)

REM --- Explicit mock configuration. THUNAI_DOTENV=0: the .env file (and its keys) is NOT loaded at all. ---
set "THUNAI_DOTENV=0"
set "THUNAI_ENV=demo"
set "MOCK_MODE=true"
set "THUNAI_MOCK_MODE=true"
set "LLM_PROVIDER=mock"
set "LLM_FALLBACK_PROVIDERS="
set "STT_PROVIDER=mock"
set "TTS_PROVIDER=mock"
set "MEMORY_BACKEND=memory"
set "MEMORY_PREWARM=false"
REM Mock data is kept apart from live data, in data\demo-mock (git-ignored).
set "THUNAI_SQLITE_PATH=data\demo-mock\thunai.db"
if not exist "data\demo-mock" mkdir "data\demo-mock"

echo.
echo  ************************************************************
echo  *  THUNAI AI - MOCK MODE (sample replies, no real AI/voice) *
echo  *  http://%HOST%:%PORT%   data: data\demo-mock              *
echo  ************************************************************
echo  The app shows a yellow MOCK MODE banner on the voice screen. Stop: Ctrl+C
echo.
".venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host %HOST% --port %PORT%
endlocal
