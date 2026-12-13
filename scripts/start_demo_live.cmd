@echo off
REM Thunai AI - LIVE demo backend (owner: Abi). SYNTHETIC demo users only.
REM Usage:  scripts\start_demo_live.cmd [port]        (default port 8010, bound to 127.0.0.1)
REM Optional: set THUNAI_HOST=<laptop private hotspot IPv4> first for the hotspot backup (never 0.0.0.0).
REM Keys are read by the backend from the root .env (git-ignored). This script never prints them.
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
if not exist ".env" (
  echo [error] Live mode needs the git-ignored .env with free-tier GROQ_API_KEY, GEMINI_API_KEY, SARVAM_API_KEY.
  echo         Copy .env.example to .env and fill the keys yourself. Or use scripts\start_demo_mock.cmd.
  exit /b 1
)

REM --- Explicit live configuration (shell values win over .env; .env supplies only the keys) ---
set "THUNAI_ENV=demo"
REM Local launch sessions: the app opens Voice and Support with no typed token. The operator picks which roles
REM exist for this run (default both). Loopback requests only; synthetic identities; short-lived. Set
REM THUNAI_LOCAL_ROLES=patient (or caregiver) before running this script to allow only one.
set "THUNAI_LOCAL_SESSIONS=%THUNAI_LOCAL_ROLES%"
if "%THUNAI_LOCAL_SESSIONS%"=="" set "THUNAI_LOCAL_SESSIONS=patient,caregiver"
set "MOCK_MODE=false"
set "THUNAI_MOCK_MODE=false"
REM Language routing (A08): English -> Groq then Gemini; Tamil/Tanglish -> Gemini then Groq.
set "LLM_PROVIDER=groq"
set "LLM_FALLBACK_PROVIDERS=gemini"
set "LLM_PROVIDER_EN=groq"
set "LLM_PROVIDER_TA=gemini"
REM Voice: Sarvam (codemix) with Groq speech-to-text as backup; Sarvam stock voices for replies.
REM If Sarvam credits run out (HTTP 402), the backups are used automatically. To skip Sarvam entirely:
REM   set THUNAI_DEMO_STT=groq   and/or   set THUNAI_DEMO_TTS=edge_tts   before running this script.
set "STT_PROVIDER=%THUNAI_DEMO_STT%"
if "%STT_PROVIDER%"=="" set "STT_PROVIDER=sarvam"
set "TTS_PROVIDER=%THUNAI_DEMO_TTS%"
if "%TTS_PROVIDER%"=="" set "TTS_PROVIDER=sarvam"
REM Persistent memory: local ChromaDB + local Ollama nomic-embed-text, prewarmed in the background.
set "MEMORY_BACKEND=chroma"
set "MEMORY_PREWARM=true"
set "OLLAMA_KEEP_ALIVE=30m"
REM Synthetic demo data lives in data\demo-live (git-ignored). Existing files are reused, never overwritten.
set "THUNAI_SQLITE_PATH=data\demo-live\thunai.db"
set "THUNAI_CHROMA_DIR=data\demo-live\chroma"
if not exist "data\demo-live" mkdir "data\demo-live"

".venv\Scripts\python.exe" scripts\demo_check.py --live --port %PORT% --preflight
if errorlevel 1 (
  echo [error] Live preflight failed. Fix the items above, or use scripts\start_demo_mock.cmd.
  exit /b 1
)

echo.
echo  THUNAI AI - LIVE DEMO   http://%HOST%:%PORT%   (env=demo, synthetic users only)
echo  English: Groq then Gemini. Tamil/Tanglish: Gemini then Groq. Memory: Chroma + Ollama.
echo  Data: data\demo-live   Stop: Ctrl+C
echo.
".venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host %HOST% --port %PORT%
endlocal
