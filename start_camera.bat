@echo off
setlocal EnableExtensions
cd /d "%~dp0"
rem ASCII-only messages. Japanese in .bat breaks under cmd encoding.

set "LOG=%~dp0start_log.txt"
echo ==== start %DATE% %TIME% ==== > "%LOG%"

echo ========================================
echo  USB Camera App
echo ========================================

if not exist ".venv\Scripts\python.exe" (
  echo [bat] Setup not done yet.
  echo       Run setup.bat first.
  echo [bat] missing venv>> "%LOG%"
  goto :fail
)

set "PYTHON_EXE=.venv\Scripts\python.exe"

echo [bat] Checking for updates...
"%PYTHON_EXE%" apply_update.py >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [bat] Update check failed. Continuing to launch.
)

echo [bat] Checking packages...
"%PYTHON_EXE%" -m pip install -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [bat] Package check failed. Check network.
  goto :fail
)

echo [bat] Starting app...
"%PYTHON_EXE%" main.py
set "APP_EXIT=%ERRORLEVEL%"
echo [bat] app exit %APP_EXIT%>> "%LOG%"

if not "%APP_EXIT%"=="0" (
  echo [bat] App exited with code %APP_EXIT%.
  echo [bat] Log: %LOG%
  goto :fail
)

endlocal
exit /b 0

:fail
echo.
echo [bat] Failed or abnormal exit. Log:
echo       %LOG%
echo.
pause
exit /b 1
