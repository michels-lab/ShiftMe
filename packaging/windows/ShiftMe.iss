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
#ifdef LegacyList
Source: "{#LegacyList}"; DestDir: "{tmp}"; DestName: "legacy-v025.txt"; Flags: dontcopy
#endif
[Icons]
Name: "{autoprograms}\ShiftMe"; Filename: "{app}\ShiftMe.exe"
Name: "{autodesktop}\ShiftMe"; Filename: "{app}\ShiftMe.exe"; Tasks: desktopicon
[Code]
function Overlaps(A, B: String): Boolean;
begin
  A := AddBackslash(Lowercase(ExpandFileName(A)));
  B := AddBackslash(Lowercase(ExpandFileName(B)));
  Result := (Pos(A, B) = 1) or (Pos(B, A) = 1);
end;

#ifdef LegacyList
var
  LegacyRows: TArrayOfString;
  LegacyLoaded: Boolean;

function LegacyAttributes(Name: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';

procedure RequirePlainPath(Name: String);
var
  Attributes: LongWord;
  Parent: String;
begin
  repeat
    Attributes := LegacyAttributes(Name);
    if (Attributes <> $FFFFFFFF) and ((Attributes and $400) <> 0) then
      RaiseException('Reparse point in migration path: ' + Name);
    Parent := ExtractFileDir(Name);
    if (Parent = '') or (CompareText(Parent, Name) = 0) then Exit;
    Name := Parent;
  until False;
end;

procedure LoadLegacyRows;
begin
  if LegacyLoaded then Exit;
  ExtractTemporaryFile('legacy-v025.txt');
  if not LoadStringsFromFile(ExpandConstant('{tmp}\legacy-v025.txt'), LegacyRows) then
    RaiseException('Cannot read verified historical inventory.');
  if (GetArrayLength(LegacyRows) = 0) or (GetArrayLength(LegacyRows) > 20000) then
    RaiseException('Invalid historical inventory.');
  LegacyLoaded := True;
end;

procedure LegacyEntry(Index: Integer; var SourceName, TargetName, Digest: String);
var
  Line, RelativeName, AppDir: String;
  Split: Integer;
begin
  Line := LegacyRows[Index];
  Split := Pos('|', Line);
  if Split = 0 then RaiseException('Invalid historical inventory entry.');
  RelativeName := Copy(Line, 1, Split - 1);
  Digest := Copy(Line, Split + 1, Length(Line));
  if ((Length(Digest) <> 64) and ((Length(Digest) <> 129) or (Copy(Digest, 65, 1) <> '|'))) or
     ((Pos('_internal\', RelativeName) <> 1) and
      (Pos('third-party-notices\', RelativeName) <> 1)) or
     (Pos('..', RelativeName) <> 0) or (Pos(':', RelativeName) <> 0) then
    RaiseException('Unsafe historical inventory entry.');
  AppDir := ExpandConstant('{app}');
  SourceName := AddBackslash(AppDir) + RelativeName;
  TargetName := AddBackslash(AppDir + '.legacy-v025') + RelativeName;
  if Overlaps(AppDir + '.legacy-v025', ExpandConstant('{localappdata}\ShiftMe')) then
    RaiseException('Migration quarantine overlaps user profile.');
  RequirePlainPath(SourceName);
  RequirePlainPath(TargetName);
end;

function MatchesLegacyDigest(Name, Digests: String): Boolean;
var
  Actual: String;
begin
  Actual := GetSHA256OfFile(Name);
  Result := CompareText(Actual, Copy(Digests, 1, 64)) = 0;
  if (not Result) and (Length(Digests) = 129) then
    Result := CompareText(Actual, Copy(Digests, 66, 64)) = 0;
end;

procedure VerifyLegacy;
var
  I: Integer;
  SourceName, TargetName, Digest: String;
begin
  LoadLegacyRows;
  for I := 0 to GetArrayLength(LegacyRows) - 1 do
  begin
    LegacyEntry(I, SourceName, TargetName, Digest);
    if DirExists(SourceName) or DirExists(TargetName) then
      RaiseException('Unexpected directory at historical file path.');
    if FileExists(SourceName) then
      if not MatchesLegacyDigest(SourceName, Digest) then
        RaiseException('Historical file changed; migration stopped: ' + SourceName);
    if FileExists(TargetName) then
      if (not MatchesLegacyDigest(TargetName, Digest)) or FileExists(SourceName) then
        RaiseException('Existing quarantine conflict: ' + TargetName);
  end;
end;

procedure QuarantineLegacy;
var
  I: Integer;
  SourceName, TargetName, Digest: String;
begin
  { Never remove or overwrite historical data. Move exact verified obsolete
    bytes to a sibling directory; an interrupted run can safely resume. }
  VerifyLegacy;
  for I := 0 to GetArrayLength(LegacyRows) - 1 do
  begin
    LegacyEntry(I, SourceName, TargetName, Digest);
    if FileExists(SourceName) then
    begin
      if not ForceDirectories(ExtractFileDir(TargetName)) then
        RaiseException('Cannot create migration quarantine.');
      RequirePlainPath(TargetName);
      if FileExists(TargetName) or
         (not MatchesLegacyDigest(SourceName, Digest)) then
        RaiseException('Historical inventory changed during migration.');
      if not RenameFile(SourceName, TargetName) then
        RaiseException('Cannot quarantine historical file: ' + SourceName);
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then QuarantineLegacy;
end;
#endif

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if CheckForMutexes('Local\MichelLab.ShiftMe.InstallGuard.v1') then
  begin
    Result := 'Close ShiftMe before continuing installation.';
    Exit;
  end;
  if Overlaps(ExpandConstant('{app}'), ExpandConstant('{localappdata}\ShiftMe')) then
  begin
    Result := 'Installation directory must not overlap the ShiftMe user profile.';
    Exit;
  end;
#ifdef LegacyList
  try
    VerifyLegacy;
  except
    Result := GetExceptionMessage;
  end;
#endif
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
