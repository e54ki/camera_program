@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 932 >nul

rem 起動ログは launcher/ に置く（更新まわりと同じ場所）。
set "LOG=%~dp0launcher\start_log.txt"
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

rem %~1 … 第1引数。after_update のときは「更新後のやり直し」なので再再起動しない。
rem 【慣習ではない】after_update はこのプロジェクト独自の合図。
set "AFTER_UPDATE=0"
if /I "%~1"=="after_update" set "AFTER_UPDATE=1"

echo [bat] 更新を確認しています...
rem 本体は launcher/apply_update.py。-m でパッケージとして呼ぶ。
"%PYTHON_EXE%" -m launcher.apply_update >> "%LOG%" 2>&1
rem UPDATE_RC … update return code。更新スクリプトの終了コードをすぐ保存する。
set "UPDATE_RC=%ERRORLEVEL%"

rem 2 … 更新取り込み成功。古い bat の続きは読まず、新しい start_camera.bat でやり直す。
if "%UPDATE_RC%"=="2" if "%AFTER_UPDATE%"=="0" (
  echo [bat] 更新を取り込んだので、新しい起動ファイルでやり直します...
  echo [bat] restarting after update>> "%LOG%"
  rem call なしで自分を呼ぶと、制御が新しい bat に移り、ここには戻らない。
  "%~f0" after_update
  exit /b %ERRORLEVEL%
)

if not "%UPDATE_RC%"=="0" if not "%UPDATE_RC%"=="2" (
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
