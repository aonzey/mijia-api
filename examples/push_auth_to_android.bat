@echo off
chcp 936 >nul
setlocal
echo ============================================================
echo   MijiaApiApp  -  push saved login to Android (no QR scan)
echo ============================================================
echo.

set ADB=/d/platform-tools/adb.exe
if not exist "%ADB%" set ADB=adb

echo [1/4] Checking phone connection...
"%ADB%" get-state >nul 2>&1
if errorlevel 1 (
    echo   [ERROR] No phone connected.
    echo   Enable USB debugging, connect via USB, then run again.
    echo.
    pause
    exit /b 1
)
echo   OK: phone connected.

set AUTH=%USERPROFILE%\.config\mijia-api\auth.json
if not exist "%AUTH%" (
    echo   [ERROR] Saved login not found: %AUTH%
    echo   Log in once on Windows first, then run this again.
    echo.
    pause
    exit /b 1
)
echo [2/4] Found saved login (%AUTH%).

echo [3/4] Pushing to app private storage...
"%ADB%" push "%AUTH%" /data/local/tmp/mijia_auth.json >nul
if errorlevel 1 (
    echo   [ERROR] push failed
    pause
    exit /b 1
)
echo (y)>nul
"%ADB%" shell run-as com.mijiaapi.app mkdir -p files >nul 2>&1
"%ADB%" shell run-as com.mijiaapi.app cp /data/local/tmp/mijia_auth.json files/auth.json
if errorlevel 1 (
    echo   [WARN] run-as failed. Phone may not allow debugging this app.
    echo   Fallback: use the QR login in the test console.
    "%ADB%" shell rm -f /data/local/tmp/mijia_auth.json >nul 2>&1
    pause
    exit /b 1
)
"%ADB%" shell rm -f /data/local/tmp/mijia_auth.json >nul 2>&1
echo   OK: credentials installed.

echo [4/4] Restarting app so it reloads the login...
"%ADB%" shell am force-stop com.mijiaapi.app >nul 2>&1
"%ADB%" shell monkey -p com.mijiaapi.app -c android.intent.category.LAUNCHER 1 >nul 2>&1

echo.
echo   DONE. Reopen the test console, click "Test connection",
echo   and the auth pill should show "Logged in".
echo.
pause
