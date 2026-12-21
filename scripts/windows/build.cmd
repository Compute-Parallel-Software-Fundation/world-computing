@echo off
setlocal
cd /d "%~dp0..\.." || exit /b 1
"%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /codepage:65001 /out:OpenCompute.exe /reference:System.Windows.Forms.dll /reference:System.Drawing.dll scripts\windows\Tray.cs
exit /b %errorlevel%
