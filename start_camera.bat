@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo  USBカメラ撮影 - 起動前アップデート
echo ========================================

if exist ".venv\Scripts\python.exe" (
  set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
  set "PYTHON_EXE=python"
)

echo [bat] Python: %PYTHON_EXE%
echo [bat] 更新を確認しています...
"%PYTHON_EXE%" apply_update.py
if errorlevel 1 (
  echo [bat] 更新スクリプトがエラーで終わりましたが、アプリ起動は続けます。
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
