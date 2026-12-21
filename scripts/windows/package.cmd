@echo off
setlocal
cd /d "%~dp0..\.." || exit /b 1
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo Inno Setup 6 requis : winget install --id JRSoftware.InnoSetup --exact --scope user
  exit /b 1
)
call scripts\windows\build.cmd || exit /b 1
call npm.cmd --prefix apps\web run build || exit /b 1
set "RUNTIME=%CD%\dist\runtime-%RANDOM%-%RANDOM%"
uv run --no-project --python ">=3.12" python scripts\windows\runtime.py "%RUNTIME%" || exit /b 1
copy /Y scripts\windows\package.json "%RUNTIME%\" >nul || exit /b 1
copy /Y scripts\windows\package-lock.json "%RUNTIME%\" >nul || exit /b 1
call npm.cmd ci --prefix "%RUNTIME%" --ignore-scripts --no-audit --no-fund || exit /b 1
"%ISCC%" /Qp "/DRuntime=%RUNTIME%" scripts\windows\installer.iss || exit /b 1
uv run --no-project --python ">=3.12" python scripts\portal.py --pilot-runtime "%RUNTIME%"
exit /b %errorlevel%
