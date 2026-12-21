#define Name "OpenCompute Network"
#define Version "1.0.1"
#define PG "node_modules\@embedded-postgres\windows-x64"

[Setup]
AppId=OpenComputeNetwork
AppName={#Name}
AppVersion={#Version}
VersionInfoVersion={#Version}.0
DefaultDirName={localappdata}\Programs\OpenCompute Network
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=Local\OpenComputeNetwork.Tray
CloseApplications=no
UninstallDisplayIcon={app}\OpenCompute.exe
OutputDir=..\..\dist
OutputBaseFilename=OpenCompute-Offline-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
DisableWelcomePage=no

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
WelcomeLabel2=Client complet : agents CPU/GPU manuels et moteurs IA CUDA et Vulkan. Aucun modèle fourni.%n%nPour le pilote Sonceboz, gardez le mode communautaire et choisissez le partage matériel à l’étape Azure. Aucun VPN nécessaire.%n%nFermez OCN avant de continuer. Les données locales seront conservées.

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"
Name: "autostart"; Description: "Activer le rôle choisi à chaque ouverture de session"; Flags: unchecked

[Files]
Source: "{#Runtime}\python\*"; DestDir: "{app}\python"; Flags: recursesubdirs; Excludes: "__pycache__,*.pyc,Lib\site-packages\bin"
Source: "{#Runtime}\cuda\*"; DestDir: "{app}\cuda"
Source: "{#Runtime}\vulkan\*"; DestDir: "{app}\vulkan"
Source: "{#Runtime}\LICENSE-llama.cpp"; DestDir: "{app}"
Source: "{#Runtime}\python\*140*.dll"; DestDir: "{app}\cuda"
Source: "{#Runtime}\python\*140*.dll"; DestDir: "{app}\vulkan"
Source: "{#Runtime}\python\*140*.dll"; DestDir: "{app}\scripts\windows\{#PG}\native\bin"
Source: "station.py"; DestDir: "{app}\scripts\windows"
Source: "model_manager.py"; DestDir: "{app}\scripts\windows"
Source: "..\..\apps\api\gguf_catalog.py"; DestDir: "{app}\apps\api"
Source: "cloud_agent.py"; DestDir: "{app}\scripts\windows"
Source: "cpu_worker.py"; DestDir: "{app}\scripts\windows"
Source: "gpu_worker.py"; DestDir: "{app}\scripts\windows"
Source: "..\gpu_pair.py"; DestDir: "{app}\scripts"
Source: "..\gpu_lab.py"; DestDir: "{app}\scripts"
Source: "..\..\docs\gpu-pair.md"; DestDir: "{app}"; DestName: "GPU-Pair.txt"
Source: "gpu_probe.py"; DestDir: "{app}\scripts\windows"
Source: "gpu_session.py"; DestDir: "{app}\scripts\windows"
Source: "..\..\OpenCompute.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\Demarrer-OCN.cmd"; DestDir: "{app}"
Source: "..\..\Arreter-OCN.cmd"; DestDir: "{app}"
Source: "..\..\Inventaire-OCN.cmd"; DestDir: "{app}"
Source: "launch.py"; DestDir: "{app}\scripts\windows"
Source: "requirements.txt"; DestDir: "{app}\scripts\windows"
Source: "{#Runtime}\{#PG}\native\*"; DestDir: "{app}\scripts\windows\{#PG}\native"; Flags: recursesubdirs
Source: "{#Runtime}\{#PG}\LICENSE.md"; DestDir: "{app}\scripts\windows\{#PG}"
Source: "..\..\apps\api\collector.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\database.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\desktop.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\distribution.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\inference.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\local_llama.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\main.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\monitoring.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\private_tls.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\telemetry.py"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\alembic.ini"; DestDir: "{app}\apps\api"
Source: "..\..\apps\api\migrations\env.py"; DestDir: "{app}\apps\api\migrations"
Source: "..\..\apps\api\migrations\versions\*.py"; DestDir: "{app}\apps\api\migrations\versions"
Source: "..\..\apps\node-agent\agent.py"; DestDir: "{app}\apps\node-agent"
Source: "..\..\apps\node-agent\report.py"; DestDir: "{app}\apps\node-agent"
Source: "..\..\apps\web\dist\index.html"; DestDir: "{app}\apps\web\dist"
Source: "..\..\apps\web\dist\assets\*"; DestDir: "{app}\apps\web\dist\assets"

[Run]
Filename: "{app}\OpenCompute.exe"; Description: "Démarrer OpenCompute Network"; Flags: nowait postinstall skipifsilent

[Icons]
Name: "{userprograms}\{#Name}"; Filename: "{app}\OpenCompute.exe"; WorkingDir: "{app}"
Name: "{userprograms}\OCN - Inventaire communautaire"; Filename: "{app}\Inventaire-OCN.cmd"; WorkingDir: "{app}"
Name: "{userdesktop}\{#Name}"; Filename: "{app}\OpenCompute.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{userstartup}\{#Name}"; Filename: "{app}\OpenCompute.exe"; WorkingDir: "{app}"; Tasks: autostart

[InstallDelete]
Type: files; Name: "{app}\station.json"; Check: not PreserveProfile
Type: files; Name: "{app}\apps\web\dist\assets\index-*.css"; Check: IsUpgrade
Type: files; Name: "{app}\apps\web\dist\assets\index-*.js"; Check: IsUpgrade
Type: files; Name: "{userstartup}\{#Name}.lnk"; Tasks: not autostart; Check: IsUpgrade
Type: files; Name: "{userdesktop}\{#Name}.lnk"; Tasks: not desktopicon; Check: IsUpgrade

[UninstallDelete]
Type: files; Name: "{app}\cloud-consent.txt"
Type: files; Name: "{app}\station.json"
Type: files; Name: "{app}\detection.txt"

[Code]
var
  RolePage, ConsentPage, CloudPage: TInputOptionWizardPage;
  AddressPage, ZonePage: TInputQueryWizardPage;
  ModelPage: TInputFileWizardPage;
  PreserveExisting: Boolean;

function PreserveProfile: Boolean;
begin
  Result := PreserveExisting;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if PreserveExisting and not (FileExists(ExpandConstant('{app}\station.json')) and
    FileExists(ExpandConstant('{app}\cloud-consent.txt')) and FileExists(ExpandConstant('{app}\OpenCompute.exe'))) then
    Result := 'Profil OCN existant introuvable. Mise à jour annulée.';
end;

procedure InitializeWizard;
begin
  PreserveExisting := WizardSilent and (ExpandConstant('{param:OCNPRESERVE|0}') = '1');
  RolePage := CreateInputOptionPage(wpWelcome, 'Rôle de cet ordinateur',
    'Choisissez une seule fonction.', 'Le coordinateur conserve le tableau de bord et les données. Un contributeur ne publie aucun port.', True, False);
  RolePage.Add('Coordinateur : tableau de bord, sonde et inférence locale');
  RolePage.Add('Contributeur : partager les mesures matérielles avec le coordinateur');
  RolePage.Add('Communauté Azure : télémétrie facultative et agents CPU/GPU manuels, sans VPN ni modèle');
  RolePage.SelectedValueIndex := 0;
  if (not WizardSilent) or (ExpandConstant('{param:OCNROLE|}') = 'observer') then
    RolePage.SelectedValueIndex := 2;
  ConsentPage := CreateInputOptionPage(RolePage.ID, 'Participation au calcul',
    'Par défaut, seules les mesures matérielles sont transmises.',
    'Si vous acceptez, le coordinateur approuvé pourra envoyer des requêtes au modèle local tant que cette application est active. Cela consomme de la mémoire GPU et de l’électricité.', False, False);
  ConsentPage.Add('J’autorise explicitement le calcul privé sur ce poste');
  AddressPage := CreateInputQueryPage(ConsentPage.ID, 'Connexion privée',
    'IPv4 Tailscale du coordinateur (100.64.0.0 à 100.127.255.255)',
    'Laissez vide uniquement pour un coordinateur isolé. Les clés privées sont générées localement. Échangez les certificats publics avant de lancer le réseau.');
  AddressPage.Add('Adresse du coordinateur :', False);
  ZonePage := CreateInputQueryPage(AddressPage.ID, 'Zone géographique facultative',
    'Aucune localisation automatique.',
    'Laissez vide pour ne rien déclarer. Sinon, cette zone sera transmise au coordinateur avec les mesures pour filtrer les demandes.');
  ZonePage.Add('Pays ou région (ex. FR ou FR-IDF) :', False);
  ModelPage := CreateInputFilePage(ZonePage.ID, 'Modèle local',
    'Choisissez un GGUF de confiance sur cet ordinateur.',
    'Le modèle ne sera ni copié ni téléchargé. Pour distribuer les calculs, tous les postes de calcul doivent utiliser exactement le même fichier.');
  ModelPage.Add('Fichier GGUF :', 'Modèles GGUF|*.gguf', '.gguf');
  CloudPage := CreateInputOptionPage(ModelPage.ID, 'Observatoire public Azure (facultatif)',
    'Aucun envoi par défaut. Modifiable depuis l’icône OCN.',
    'Envoi toutes les 20 s : charge CPU/GPU, RAM, VRAM, température et puissance. Dernier rapport conservé. Les agrégats publics peuvent refléter un seul PC. Aucun nom, pays, question ou réponse transmis par la sonde. L’administrateur OCN associe votre empreinte à votre compte Entra dans Administration → Ordinateurs.', False, False);
  CloudPage.Add('J’autorise la publication des mesures matérielles');
  CloudPage.Add('J’autorise aussi les tokens et le débit locaux sur 24 h');
  if WizardSilent then begin
    CloudPage.Values[1] := ExpandConstant('{param:OCNCONSENT|}') = 'tokens';
    CloudPage.Values[0] := CloudPage.Values[1] or (ExpandConstant('{param:OCNCONSENT|}') = 'hardware');
  end;
  if FileExists('D:\OCN\models\Qwen3-14B-Q5_K_M.gguf') then
    ModelPage.Values[0] := 'D:\OCN\models\Qwen3-14B-Q5_K_M.gguf';
end;

function Role: String;
begin
  if RolePage.SelectedValueIndex = 0 then Result := 'coordinator'
  else if RolePage.SelectedValueIndex = 2 then Result := 'observer'
  else if ConsentPage.Values[0] then Result := 'worker'
  else Result := 'agent';
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  if PreserveExisting and (PageID >= RolePage.ID) and (PageID <= CloudPage.ID) then begin
    Result := True;
    exit;
  end;
  Result := ((Role = 'observer') and ((PageID = ConsentPage.ID) or (PageID = AddressPage.ID) or (PageID = ZonePage.ID) or (PageID = ModelPage.ID))) or
    (((PageID = ConsentPage.ID) or (PageID = ZonePage.ID)) and (Role = 'coordinator')) or
    ((PageID = ModelPage.ID) and (Role = 'agent'));
end;

function ValidAddress(Value: String): Boolean;
var
  Parts: TArrayOfString;
  I, N: Integer;
begin
  Result := False;
  Parts := StringSplit(Value, ['.'], stAll);
  if GetArrayLength(Parts) <> 4 then exit;
  for I := 0 to 3 do begin
    N := StrToIntDef(Parts[I], -1);
    if (N < 0) or (N > 255) or (IntToStr(N) <> Parts[I]) then exit;
  end;
  Result := (Parts[0] = '100') and (StrToInt(Parts[1]) >= 64) and (StrToInt(Parts[1]) <= 127);
end;

function ValidZone(Value: String): Boolean;
var I: Integer;
begin
  Result := Value = '';
  if Result then exit;
  if (Length(Value) < 2) or (Length(Value) > 11) then exit;
  for I := 1 to 2 do if Pos(Value[I], 'ABCDEFGHIJKLMNOPQRSTUVWXYZ') = 0 then exit;
  if Length(Value) > 2 then begin
    if (Value[3] <> '-') or (Length(Value) < 4) then exit;
    for I := 4 to Length(Value) do if Pos(Value[I], 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789') = 0 then exit;
  end;
  Result := True;
end;

function NextButtonClick(PageID: Integer): Boolean;
var
  Address, Model: String;
begin
  Result := True;
  Address := Trim(AddressPage.Values[0]);
  Model := ModelPage.Values[0];
  if (PageID = CloudPage.ID) and CloudPage.Values[1] and not CloudPage.Values[0] then begin
    MsgBox('Le partage des statistiques nécessite le consentement matériel.', mbError, MB_OK);
    Result := False;
  end;
  if (PageID = ZonePage.ID) and not ValidZone(Uppercase(Trim(ZonePage.Values[0]))) then begin
    MsgBox('Utilisez deux lettres, puis éventuellement un tiret et 1 à 8 lettres ou chiffres.', mbError, MB_OK);
    Result := False;
  end;
  if (PageID = AddressPage.ID) and not ((Role = 'coordinator') and (Address = '')) and not ValidAddress(Address) then begin
    MsgBox('Utilisez l’adresse IPv4 Tailscale du coordinateur.', mbError, MB_OK);
    Result := False;
  end;
  if (PageID = ModelPage.ID) and ((Pos('"', Model) > 0) or (Copy(Model, 2, 2) <> ':\') or not FileExists(Model)) then begin
    MsgBox('Sélectionnez un fichier GGUF sur un disque local.', mbError, MB_OK);
    Result := False;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Args, Model, Address, Sharing, ConsentFile: String;
  ExitCode: Integer;
begin
  if (CurStep <> ssPostInstall) or PreserveExisting then exit;
  Address := Trim(AddressPage.Values[0]);
  Model := '';
  if Role = 'observer' then Address := ''
  else if Role <> 'agent' then Model := ModelPage.Values[0];
  Args := '-B -X utf8 scripts\windows\launch.py --configure ' + Role + ' "' + Address + '" "' + Model + '"';
  if (Role = 'worker') or (Role = 'agent') then Args := Args + ' "' + Uppercase(Trim(ZonePage.Values[0])) + '"';
  if not Exec(ExpandConstant('{app}\python\python.exe'), Args, ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ExitCode) or (ExitCode <> 0) then
    RaiseException('Configuration impossible. Vérifiez le pilote, le GGUF et le rapport : ' + ExpandConstant('{app}\detection.txt'));
  ConsentFile := ExpandConstant('{app}\cloud-consent.txt');
  Sharing := 'off';
  if CloudPage.Values[0] then begin
    Sharing := 'hardware';
    if CloudPage.Values[1] then Sharing := 'tokens';
  end;
  if not SaveStringToFile(ConsentFile, Sharing, False) then
    RaiseException('Impossible de mémoriser le choix Azure.');
  if Address <> '' then
    SuppressibleMsgBox('Avant le démarrage, échangez uniquement les certificats publics (.crt) après vérification. Dossier : ' + ExpandConstant('{localappdata}\OCN\desktop\network') + #13#10 +
      'Sur le coordinateur : ajouter les agent.crt approuvés sous beta.crt ou gamma.crt. Sur chaque contributeur : ajouter server.crt. Ne partagez jamais les .key.', mbInformation, MB_OK, IDOK);
end;

function IsUpgrade: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\OpenCompute.exe'));
end;
