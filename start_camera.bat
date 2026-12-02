@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 932 >nul

set "LOG=%~dp0start_log.txt"
echo ==== start %DATE% %TIME% ==== > "%LOG%"

echo ========================================
echo  USBカメラ撮影 - 起動
echo ========================================

if not exist ".venv\Scripts\python.exe" (
  echo [bat] 初回セットアップがまだです。
  echo        先に setup.bat を実行してください。
  echo [bat] missing venv>> "%LOG%"
  goto :fail
)

set "PYTHON_EXE=.venv\Scripts\python.exe"
set "PYTHONW_EXE=.venv\Scripts\pythonw.exe"
if not exist "%PYTHONW_EXE%" set "PYTHONW_EXE=%PYTHON_EXE%"

echo [bat] 更新を確認しています...
"%PYTHON_EXE%" apply_update.py >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [bat] 更新チェックに失敗しましたが起動は続けます。
)

echo [bat] パッケージを確認しています...
"%PYTHON_EXE%" -m pip install -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [bat] パッケージ確認に失敗しました。
  goto :fail
)

echo [bat] アプリを起動します...
echo [bat] launching app>> "%LOG%"
rem start で切り離して起動し、この cmd はすぐ閉じる。
rem pythonw ならアプリ用の黒い窓も出ない。
start "" "%PYTHONW_EXE%" "%~dp0main.py"
endlocal
exit /b 0

:fail
echo.
echo [bat] 失敗または異常終了です。ログ:
echo       %LOG%
echo.
pause
exit /b 1