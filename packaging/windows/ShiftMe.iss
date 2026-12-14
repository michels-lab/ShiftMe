; ShiftMe normal per-user installer. Approved full legal text is mandatory.
#ifndef AppVersion
  #error AppVersion must come from the source-bound builder
#endif
#ifndef BundleDir
  #error BundleDir must come from the source-bound builder
#endif
#ifndef VerifiedLicenseDigest
  #error Approved license and matching receipt are mandatory
#endif
[Setup]
AppId={{D83AF497-DF51-4BCC-9FB7-9F117172AF65}
AppName=ShiftMe
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName=ShiftMe
VersionInfoProductVersion={#AppVersion}.0
VersionInfoTextVersion={#AppVersion}
VersionInfoProductTextVersion={#AppVersion}
AppPublisher=Michel's Lab
DefaultDirName={localappdata}\Programs\ShiftMe
DefaultGroupName=ShiftMe
PrivilegesRequired=lowest
DisableWelcomePage=no
DisableDirPage=yes
UsePreviousAppDir=no
LicenseFile=..\..\LICENSE.txt
AppMutex=Local\MichelLab.ShiftMe.InstallGuard.v1
SetupMutex=Local\MichelLab.ShiftMe.SetupGuard.v1
CloseApplications=no
RestartApplications=no
SetupIconFile=..\..\build\product-brand\ShiftMe.ico
UninstallDisplayIcon={app}\ShiftMe.exe
OutputDir=..\..\dist\setup
OutputBaseFilename=ShiftMe-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"; LicenseFile: "..\..\LICENSE.en.txt"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"; LicenseFile: "..\..\LICENSE.es.txt"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
[Files]
Source: "..\..\LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\LICENSE.es.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\LICENSE.en.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "TaskbarPinning.txt"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\ShiftMe"; Filename: "{app}\ShiftMe.exe"
Name: "{autodesktop}\ShiftMe"; Filename: "{app}\ShiftMe.exe"; Tasks: desktopicon
[Run]
Filename: "{sys}\notepad.exe"; Parameters: """{app}\TaskbarPinning.txt"""; Description: "{cm:TaskbarHelp}"; Flags: nowait postinstall skipifsilent unchecked
[CustomMessages]
english.TaskbarHelp=Show how to pin ShiftMe to taskbar
spanish.TaskbarHelp=Ver cómo anclar ShiftMe a la barra de tareas
[Code]
function Overlaps(A, B: String): Boolean;
begin
  A := AddBackslash(Lowercase(ExpandFileName(A)));
  B := AddBackslash(Lowercase(ExpandFileName(B)));
  Result := (Pos(A, B) = 1) or (Pos(B, A) = 1);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if CheckForMutexes('Local\MichelLab.ShiftMe.InstallGuard.v1') then
  begin
    Result := 'Close ShiftMe before continuing installation.';
    Exit;
  end;
  if Overlaps(ExpandConstant('{app}'), ExpandConstant('{localappdata}\ShiftMe')) then
    Result := 'Installation directory must not overlap the ShiftMe user profile.';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    if not Exec(ExpandConstant('{app}\ShiftMe.exe'), '--remove-owned-startup', '',
        SW_HIDE, ewWaitUntilTerminated, Code) then
      RaiseException('Cannot verify ShiftMe startup cleanup. Close ShiftMe and retry.');
    if Code <> 0 then
      RaiseException('Cannot verify ShiftMe startup cleanup. Close ShiftMe and retry.');
  end;
end;
