[Setup]
AppId=WorldComputingNetwork.Full
AppName=World Computing Network Full
AppVersion=2.6.0
VersionInfoVersion=2.6.0.0
DefaultDirName={localappdata}\Programs\World Computing Network Full
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=Local\WorldComputingNetwork.Public
DisableProgramGroupPage=yes
DisableDirPage=yes
OutputDir=..\..\dist\wcn
OutputBaseFilename=WCN-Full-2.6.0-x64
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
UninstallDisplayIcon={app}\WCN.exe
DisableWelcomePage=no

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
WelcomeLabel2=Full 2.6.0 : portail local, chat IA et client WCN 2.5.0. Aucun modèle fourni.%n%nFermez WCN et le portail avant l’installation. Les deux éditions Windows partagent la même identité de poste et ne fonctionnent pas simultanément.

[Files]
Source: "{#Runtime}\WCN.exe"; DestDir: "{app}"
Source: "{#Runtime}\portal.*"; DestDir: "{app}"
Source: "{#Runtime}\gguf_catalog.py"; DestDir: "{app}"
Source: "{#Runtime}\cpsf.svg"; DestDir: "{app}"
Source: "{#Runtime}\python\*"; DestDir: "{app}\python"
Source: "{#Runtime}\cuda\*"; DestDir: "{app}\cuda"
Source: "{#Runtime}\vulkan\*"; DestDir: "{app}\vulkan"
Source: "{#Runtime}\LICENSE-llama.cpp"; DestDir: "{app}"
Source: "local_ai.py"; DestDir: "{app}"
Source: "Full.txt"; DestDir: "{app}"

[Icons]
Name: "{userprograms}\WCN - Portail local et chat"; Filename: "{app}\python\python.exe"; Parameters: "-I ""{app}\portal.py"""; WorkingDir: "{app}"
Name: "{userprograms}\World Computing Network Full"; Filename: "{app}\WCN.exe"
Name: "{userprograms}\WCN - IA locale"; Filename: "{app}\python\python.exe"; Parameters: "-I ""{app}\local_ai.py"""; WorkingDir: "{app}"
Name: "{userprograms}\WCN - Guide Full"; Filename: "{app}\Full.txt"

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  Startup = 'WorldComputingNetwork.Public';

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Command: String;
begin
  if (CurUninstallStep = usUninstall) and
     RegQueryStringValue(HKCU, RunKey, Startup, Command) and
     (CompareText(Command, ExpandConstant('"{app}\WCN.exe" --tray')) = 0) then
    RegDeleteValue(HKCU, RunKey, Startup);
end;
