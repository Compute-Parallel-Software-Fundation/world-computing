@echo off
setlocal
if not exist "%LOCALAPPDATA%\OCN\desktop\launch.lock" exit /b 0
type nul > "%LOCALAPPDATA%\OCN\desktop\stop"
if errorlevel 1 pause
