[Setup]
AppId=WorldComputingNetwork.Full
AppName=World Computing Network Full
AppVersion=2.8.0
VersionInfoVersion=2.8.0.0
DefaultDirName={localappdata}\Programs\World Computing Network Full
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=Local\WorldComputingNetwork.Public
DisableProgramGroupPage=yes
DisableDirPage=yes
OutputDir=..\..\dist\wcn
OutputBaseFilename=WCN-Full-2.8.0-x64
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
UninstallDisplayIcon={app}\wcn.ico
DisableWelcomePage=no

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
WelcomeLabel2=Full 2.8.0 stable : pièces jointes PDF texte, DOCX, JSON, CSV, TXT et Markdown dans le chat local, jusqu’à 25 Mio par fichier. Classification CSV expérimentale, progression, annulation et export conservés. Aucun modèle fourni. La 2.7.0 reste LTS.%n%nFermez WCN et le portail avant l’installation. Les deux éditions Windows partagent la même identité de poste et ne fonctionnent pas simultanément.

[Files]
Source: "{#Runtime}\WCN.exe"; DestDir: "{app}"
Source: "{#Runtime}\portal.*"; DestDir: "{app}"
Source: "{#Runtime}\jobs.py"; DestDir: "{app}"
Source: "{#Runtime}\attachments.py"; DestDir: "{app}"
Source: "{#Runtime}\pypdf\*"; DestDir: "{app}\pypdf"; Flags: recursesubdirs createallsubdirs
Source: "{#Runtime}\LICENSE-pypdf"; DestDir: "{app}"
Source: "{#Runtime}\gguf_catalog.py"; DestDir: "{app}"
Source: "{#Runtime}\cpsf.svg"; DestDir: "{app}"
Source: "{#Runtime}\wcn.ico"; DestDir: "{app}"
Source: "{#Runtime}\launch_client.py"; DestDir: "{app}"
Source: "{#Runtime}\python\*"; DestDir: "{app}\python"
Source: "{#Runtime}\cuda\*"; DestDir: "{app}\cuda"
Source: "{#Runtime}\vulkan\*"; DestDir: "{app}\vulkan"
Source: "{#Runtime}\LICENSE-llama.cpp"; DestDir: "{app}"
Source: "local_ai.py"; DestDir: "{app}"
Source: "Full.txt"; DestDir: "{app}"

[Icons]
Name: "{userprograms}\WCN - Portail local et chat"; Filename: "{app}\python\pythonw.exe"; Parameters: "-I portal.py"; WorkingDir: "{app}"; IconFilename: "{app}\wcn.ico"
Name: "{userprograms}\World Computing Network Full"; Filename: "{app}\python\pythonw.exe"; Parameters: "-I portal.py"; WorkingDir: "{app}"; IconFilename: "{app}\wcn.ico"
Name: "{userprograms}\WCN - Client de partage"; Filename: "{app}\python\pythonw.exe"; Parameters: "-I launch_client.py"; WorkingDir: "{app}"; IconFilename: "{app}\wcn.ico"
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
     ((CompareText(Command, ExpandConstant('"{app}\WCN.exe" --tray')) = 0) or
      (CompareText(Command, ExpandConstant('"{app}\python\pythonw.exe" -I "{app}\launch_client.py"')) = 0)) then
    RegDeleteValue(HKCU, RunKey, Startup);
end;
