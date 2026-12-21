@echo off
setlocal
title OpenCompute Network
cd /d "%~dp0"
if errorlevel 1 goto error
if /i "%~1"=="--console" goto console
if not exist OpenCompute.exe call scripts\windows\build.cmd
if errorlevel 1 goto error
start "" "%~dp0OpenCompute.exe"
if errorlevel 1 goto error
exit /b 0
:console
if exist python\python.exe (
  python\python.exe -B -u scripts\windows\launch.py
  if errorlevel 1 goto error
  exit /b 0
)
uv run --no-project --python ">=3.12" --with-requirements "scripts\windows\requirements.txt" python -u "scripts\windows\launch.py"
if not errorlevel 1 exit /b 0
:error
echo Demarrage interrompu. Consultez le message ci-dessus.
pause
exit /b 1
