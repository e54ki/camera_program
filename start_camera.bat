@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ========================================
echo  USBカメラ撮影 - 起動
echo ========================================

if not exist ".venv\Scripts\python.exe" (
  echo [bat] 初回セットアップがまだです。
  echo        先に setup.bat を実行してください。
  pause
  exit /b 1
)

set "PYTHON_EXE=.venv\Scripts\python.exe"

echo [bat] 更新を確認しています...
"%PYTHON_EXE%" apply_update.py
if errorlevel 1 (
  echo [bat] 更新スクリプトがエラーで終わりましたが、アプリ起動は続けます。
)

rem git pull で requirements.txt が変わったとき用に、起動前に揃える。
echo [bat] パッケージを確認しています...
"%PYTHON_EXE%" -m pip install -r requirements.txt
if errorlevel 1 (
  echo [bat] パッケージの確認に失敗しました。ネット接続を確認してください。
  pause
  exit /b 1
)

echo [bat] アプリを起動します...
"%PYTHON_EXE%" main.py
set "APP_EXIT=%ERRORLEVEL%"

if not "%APP_EXIT%"=="0" (
  echo [bat] アプリがコード %APP_EXIT% で終了しました。
  pause
)

endlocal
exit /b %APP_EXIT%
