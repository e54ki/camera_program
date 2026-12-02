@echo off
setlocal EnableExtensions
cd /d "%~dp0"
rem UTF-8 + chcp 65001. BOM 付きだと @echo off が効かず全行が表示されるので BOM なし。
chcp 65001 >nul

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

echo [bat] 更新を確認しています...
"%PYTHON_EXE%" apply_update.py >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [bat] 更新スクリプトがエラーで終わりましたが、アプリ起動は続けます。
)

echo [bat] パッケージを確認しています...
"%PYTHON_EXE%" -m pip install -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [bat] パッケージの確認に失敗しました。ネット接続を確認してください。
  goto :fail
)

echo [bat] アプリを起動します...
"%PYTHON_EXE%" main.py
set "APP_EXIT=%ERRORLEVEL%"
echo [bat] app exit %APP_EXIT%>> "%LOG%"

if not "%APP_EXIT%"=="0" (
  echo [bat] アプリがコード %APP_EXIT% で終了しました。
  echo [bat] ログ: %LOG%
  goto :fail
)

endlocal
exit /b 0

:fail
echo.
echo [bat] 失敗または異常終了です。ログ:
echo       %LOG%
echo.
pause
exit /b 1
