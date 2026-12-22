$ErrorActionPreference = 'Stop'
Push-Location "$PSScriptRoot\..\.."
try {
    if (Test-Path dist\wcn\WCN-2.5.0-x64.exe) {
        throw 'WCN 2.5.0 est figé. Utilisez une nouvelle version pour toute reconstruction.'
    }
    $key = ((Get-Content apps\web\network\.env.local | Where-Object { $_ -like 'VITE_SUPABASE_PUBLISHABLE_KEY=*' }) -split '=',2)[1]
    if ($key -cnotmatch '^sb_publishable_[A-Za-z0-9_-]+$') { throw 'Clé publique requise' }
    New-Item dist\wcn -ItemType Directory -Force | Out-Null
    Set-Content dist\wcn\publishable.txt $key -Encoding ascii
    $compiler = "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    & $compiler /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 /out:dist\wcn\WCN.exe /resource:dist\wcn\publishable.txt,publishable /resource:scripts\wcn\dashboard.html,dashboard /reference:System.Management.dll /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Security.dll scripts\wcn\Client.cs scripts\wcn\Tray.cs scripts\wcn\Gpu.cs
    if ($LASTEXITCODE) { throw 'Compilation WCN' }
    & "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" /Qp scripts\wcn\installer.iss
    if ($LASTEXITCODE) { throw 'Compilation Inno Setup' }
    (Get-FileHash dist\wcn\WCN-2.5.0-x64.exe).Hash
} finally {
    Pop-Location
}
