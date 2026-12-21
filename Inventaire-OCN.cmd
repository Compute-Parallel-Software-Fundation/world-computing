@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=python\python.exe"
if not exist "%PY%" set "PY=.venv\Scripts\python.exe"
choice /C SA /M "S : suivre une machine associee ; A : nouvelle association"
if errorlevel 3 exit /b 1
if errorlevel 2 (
  "%PY%" -B apps\node-agent\report.py --pair
) else (
  "%PY%" -B apps\node-agent\report.py
)
if errorlevel 1 pause
