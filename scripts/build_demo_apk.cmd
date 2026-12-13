@echo off
REM Thunai AI - build the COMPLETE app (lib\main.dart: Voice, dashboards, memory, legacy) as a demo APK.
REM Usage:  scripts\build_demo_apk.cmd [backend-url] [install] [patient|caregiver]
REM   backend-url default http://127.0.0.1:8010 (USB with adb reverse). Hotspot: http://<laptop-hotspot-ip>:8010
REM   install     also installs on the single connected phone (or ANDROID_SERIAL).
REM No API keys and no tokens are built in. The app opens its own short-lived session from the local backend.
REM The third argument is the role this build launches Support as (default patient); the backend must enable it.
REM Debug build on purpose: it allows plain http to the laptop; release builds would block it.
setlocal EnableExtensions
cd /d "%~dp0.." || exit /b 1
set "URL=%~1"
if "%URL%"=="" set "URL=http://127.0.0.1:8010"
set "DO_INSTALL=%~2"
set "ROLE=%~3"
if "%ROLE%"=="" set "ROLE=patient"

where flutter >nul 2>&1 || (
  echo [blocked] flutter is not on PATH.
  exit /b 1
)
echo Building lib\main.dart for backend %URL% ...
pushd frontend
call flutter build apk --debug -t lib\main.dart --dart-define=THUNAI_API_BASE_URL=%URL% --dart-define=THUNAI_LAUNCH_ROLE=%ROLE%
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo.
  echo [blocked] APK build failed. Most common causes on this laptop:
  echo   - Android SDK missing: install Android Studio, open SDK Manager, install SDK + Platform-Tools,
  echo     then: flutter config --android-sdk "%%LOCALAPPDATA%%\Android\Sdk"  and  flutter doctor --android-licenses
  echo   - JDK 17 missing: flutter config --jdk-dir "C:\Program Files\Android\Android Studio\jbr"
  echo   Run: flutter doctor -v
  exit /b 1
)
if not exist "dist" mkdir "dist"
copy /y "frontend\build\app\outputs\flutter-apk\app-debug.apk" "dist\thunai-demo-debug.apk" >nul
echo [ok] dist\thunai-demo-debug.apk  ^(git-ignored; do not share it publicly^)

if /i not "%DO_INSTALL%"=="install" goto :done
set "ADB="
for /f "delims=" %%A in ('where adb 2^>nul') do if not defined ADB set "ADB=%%A"
if not defined ADB if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" set "ADB=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
if not defined ADB (
  echo [error] adb not found; install the APK manually.
  exit /b 1
)
set "SEL="
if not "%ANDROID_SERIAL%"=="" set "SEL=-s %ANDROID_SERIAL%"
"%ADB%" %SEL% install -r "dist\thunai-demo-debug.apk" || exit /b 1
"%ADB%" %SEL% shell monkey -p ai.thunai.thunai_ai -c android.intent.category.LAUNCHER 1 >nul
echo [ok] Installed and opened Thunai AI.
:done
endlocal
