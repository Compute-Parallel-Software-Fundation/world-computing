[Setup]
AppId=WorldComputingNetwork.Public
AppName=World Computing Network
AppVersion=2.5.0
VersionInfoVersion=2.5.0.0
DefaultDirName={localappdata}\Programs\World Computing Network
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=Local\WorldComputingNetwork.Public
DisableProgramGroupPage=yes
OutputDir=..\..\dist\wcn
OutputBaseFilename=WCN-2.5.0-x64
WizardStyle=modern
UninstallDisplayIcon={app}\WCN.exe

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "..\..\dist\wcn\WCN.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\World Computing Network"; Filename: "{app}\WCN.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "WorldComputingNetwork.Public"; Flags: dontcreatekey uninsdeletevalue

[UninstallDelete]
Type: files; Name: "{localappdata}\WorldComputingNetwork\device.bin"
Type: files; Name: "{localappdata}\WorldComputingNetwork\dashboard.html"
Type: files; Name: "{localappdata}\WorldComputingNetwork\dashboard.html.tmp"
