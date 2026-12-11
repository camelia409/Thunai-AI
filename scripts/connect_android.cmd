@echo off
REM Thunai AI - connect the Android phone to the laptop backend over USB (owner: Abi).
REM Usage:  scripts\connect_android.cmd [device-serial] [port]      (default port 8010)
REM Uses "adb reverse": the phone's 127.0.0.1:PORT reaches the laptop's 127.0.0.1:PORT over the USB cable.
REM Nothing is opened on Wi-Fi or the internet; no firewall change is needed or made.
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.." || exit /b 1

set "SERIAL=%~1"
if "%SERIAL%"=="" set "SERIAL=%ANDROID_SERIAL%"
set "PORT=%~2"
if "%PORT%"=="" set "PORT=%THUNAI_PORT%"
if "%PORT%"=="" set "PORT=8010"

REM --- Find adb: PATH, then ANDROID_HOME / ANDROID_SDK_ROOT, then the Android Studio default ---
set "ADB="
for /f "delims=" %%A in ('where adb 2^>nul') do if not defined ADB set "ADB=%%A"
if not defined ADB if defined ANDROID_HOME if exist "%ANDROID_HOME%\platform-tools\adb.exe" set "ADB=%ANDROID_HOME%\platform-tools\adb.exe"
if not defined ADB if defined ANDROID_SDK_ROOT if exist "%ANDROID_SDK_ROOT%\platform-tools\adb.exe" set "ADB=%ANDROID_SDK_ROOT%\platform-tools\adb.exe"
if not defined ADB if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" set "ADB=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
if not defined ADB (
  echo [error] adb not found. Install Android Studio ^(SDK Platform-Tools^) or set ANDROID_HOME.
  exit /b 1
)
echo adb: %ADB%
"%ADB%" start-server >nul 2>&1

REM --- Device status and selection ---
set /a COUNT=0
set "ONLY="
echo Connected devices:
for /f "skip=1 tokens=1,2" %%a in ('"%ADB%" devices') do (
  echo   %%a  %%b
  if "%%b"=="device" ( set /a COUNT+=1 & set "ONLY=%%a" )
  if "%%b"=="unauthorized" echo     ^> unlock the phone and tap "Allow USB debugging"
  if "%%b"=="offline" echo     ^> unplug and replug the cable
)
if "%SERIAL%"=="" (
  if !COUNT! EQU 0 (
    echo [error] No ready device. Plug in USB, enable Developer options ^> USB debugging, tap Allow.
    exit /b 1
  )
  if !COUNT! GTR 1 (
    echo [error] Several devices are connected. Choose one:  scripts\connect_android.cmd ^<serial^> %PORT%
    exit /b 1
  )
  set "SERIAL=!ONLY!"
)
"%ADB%" -s "%SERIAL%" get-state 2>nul | findstr /x "device" >nul || (
  echo [error] Device %SERIAL% is not ready.
  exit /b 1
)

REM --- Port forwarding (USB only) and verification ---
"%ADB%" -s "%SERIAL%" reverse tcp:%PORT% tcp:%PORT% >nul || (
  echo [error] adb reverse failed for %SERIAL%.
  exit /b 1
)
"%ADB%" -s "%SERIAL%" reverse --list | findstr /c:"tcp:%PORT%" >nul || (
  echo [error] Port forwarding was not confirmed.
  exit /b 1
)
echo [ok] %SERIAL%: phone 127.0.0.1:%PORT% -^> laptop 127.0.0.1:%PORT% ^(USB^)

curl -s -m 3 http://127.0.0.1:%PORT%/health >nul 2>&1 && (
  echo [ok] Laptop backend answers on port %PORT%.
) || (
  echo [warn] No backend on laptop port %PORT% yet. Start scripts\start_demo_live.cmd or start_demo_mock.cmd.
)
echo.
echo If the cable is unplugged or the phone reconnects: run this script again ^(forwarding is lost on disconnect^).
endlocal
