@echo off
REM Thunai AI - type a SHORT-LIVED synthetic demo token into the phone's focused text field (owner: Abi).
REM Usage:  scripts\send_token_android.cmd patient_a|caregiver_a|trusted_a|patient_b [device-serial] [ttl-seconds]
REM First tap the token field in the app (Voice or Support), then run this. Default lifetime: 2 hours.
REM The token is never printed, saved or built into the APK. It is a prototype token for a synthetic user.
setlocal EnableExtensions
cd /d "%~dp0.." || exit /b 1
set "USERNAME_DEMO=%~1"
if "%USERNAME_DEMO%"=="" (
  echo Usage: scripts\send_token_android.cmd patient_a^|caregiver_a^|trusted_a^|patient_b [serial] [ttl-seconds]
  exit /b 1
)
set "SERIAL=%~2"
if "%SERIAL%"=="" set "SERIAL=%ANDROID_SERIAL%"
set "TTL=%~3"
if "%TTL%"=="" set "TTL=7200"

set "ADB="
for /f "delims=" %%A in ('where adb 2^>nul') do if not defined ADB set "ADB=%%A"
if not defined ADB if defined ANDROID_HOME if exist "%ANDROID_HOME%\platform-tools\adb.exe" set "ADB=%ANDROID_HOME%\platform-tools\adb.exe"
if not defined ADB if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" set "ADB=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
if not defined ADB (
  echo [error] adb not found. See docs\DEMO_RUNBOOK.md.
  exit /b 1
)
set "SEL="
if not "%SERIAL%"=="" set "SEL=-s %SERIAL%"

REM Same THUNAI_ENV as the demo backend, so the token is signed with the same key.
set "THUNAI_ENV=demo"
set "TOKEN="
for /f "delims=" %%T in ('".venv\Scripts\python.exe" scripts\issue_demo_token.py %USERNAME_DEMO% --ttl %TTL%') do set "TOKEN=%%T"
if "%TOKEN%"=="" (
  echo [error] Could not issue a token for %USERNAME_DEMO%.
  exit /b 1
)
"%ADB%" %SEL% shell input text "%TOKEN%" || (
  set "TOKEN="
  echo [error] Could not type on the phone. Is it connected and unlocked?
  exit /b 1
)
set "TOKEN="
echo [ok] Typed a %TTL%-second token for synthetic user %USERNAME_DEMO%. Now tap Connect / Open dashboard.
endlocal
