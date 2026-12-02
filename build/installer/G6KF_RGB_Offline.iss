; G6 KF RGB Control Centre - Full Offline Windows Installer (Inno Setup 6)
; Builds: G6KF_RGB_Offline_Setup.exe

#ifndef AppName
  #define AppName "G6 KF RGB Control Centre"
#endif
#ifndef AppVersion
  #define AppVersion "3.0.0"
#endif
#ifndef AppPublisher
  #define AppPublisher "Krish Kumar Saw (@krishkumarsaw)"
#endif
#ifndef AppURL
  #define AppURL "https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre"
#endif
#ifndef AppExeName
  #define AppExeName "G6 KF RGB Control Centre.exe"
#endif
#ifndef DistDir
  #define DistDir "..\..\dist\G6 KF RGB Control Centre"
#endif
#ifndef OutputDirPath
  #define OutputDirPath "..\..\release\v3.0.0"
#endif

[Setup]
AppId={{7B8E4D12-5F3A-4C9E-9A1D-8E2C4F6B1029}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
DisableProgramGroupPage=auto
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
LicenseFile=..\..\LICENSE
OutputDir={#OutputDirPath}
OutputBaseFilename=G6KF_RGB_Offline_Setup
SetupIconFile=..\..\assets\g6kf_icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll
RestartApplications=no
VersionInfoVersion={#AppVersion}.0
VersionInfoCompany={#AppPublisher}
VersionInfoDescription=G6 KF RGB Control Centre Offline Installer
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}
VersionInfoCopyright=Copyright (C) 2026 Krish Kumar Saw

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\DEVICE_COMPATIBILITY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; AppUserModelID: "G6KF.RGB.ControlCenter"; Comment: "Control compatible laptop and keyboard RGB lighting"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; AppUserModelID: "G6KF.RGB.ControlCenter"; Tasks: desktopicon; Comment: "G6 KF RGB Control Centre"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent shellexec

[Code]
const
  UNINSTALL_SUBKEY = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7B8E4D12-5F3A-4C9E-9A1D-8E2C4F6B1029}_is1';
  RUN_SUBKEY = 'Software\Microsoft\Windows\CurrentVersion\Run';
  RUN_VALUE_NAME = 'G6KF RGB';

function HasCmdSwitch(const SwitchName: string): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
  begin
    if CompareText(ParamStr(I), SwitchName) = 0 then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

function SplitNextPart(var S: string): Integer;
var
  DotPos: Integer;
  Part: string;
begin
  DotPos := Pos('.', S);
  if DotPos > 0 then
  begin
    Part := Copy(S, 1, DotPos - 1);
    Delete(S, 1, DotPos);
  end
  else
  begin
    Part := S;
    S := '';
  end;
  Result := StrToIntDef(Part, 0);
end;

function CompareSemanticVersions(V1, V2: string): Integer;
var
  N1, N2, I: Integer;
begin
  for I := 1 to 4 do
  begin
    N1 := SplitNextPart(V1);
    N2 := SplitNextPart(V2);
    if N1 < N2 then
    begin
      Result := -1;
      Exit;
    end
    else if N1 > N2 then
    begin
      Result := 1;
      Exit;
    end;
  end;
  Result := 0;
end;

function GetInstalledVersion(): string;
var
  Val: string;
begin
  Result := '';
  if RegQueryStringValue(HKEY_CURRENT_USER, UNINSTALL_SUBKEY, 'DisplayVersion', Val) then
  begin
    Result := Val;
    Exit;
  end;
  if IsWin64 and RegQueryStringValue(HKEY_LOCAL_MACHINE_64, UNINSTALL_SUBKEY, 'DisplayVersion', Val) then
  begin
    Result := Val;
    Exit;
  end;
  if RegQueryStringValue(HKEY_LOCAL_MACHINE, UNINSTALL_SUBKEY, 'DisplayVersion', Val) then
  begin
    Result := Val;
  end;
end;

function StopRunningApplication(const AskUser: Boolean): Boolean;
var
  ResultCode: Integer;
begin
  Result := True;
  { Try graceful close first; fall back to forced close if still active }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM "{#AppExeName}"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  if ResultCode = 0 then
    Sleep(800);
  if Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM "{#AppExeName}"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    if (ResultCode = 0) and AskUser then
      Log('Stopped running instance of {#AppExeName}.');
  end;
end;

function InitializeSetup(): Boolean;
var
  InstalledVer: string;
  Cmp: Integer;
begin
  Result := True;
  InstalledVer := GetInstalledVersion();
  if InstalledVer <> '' then
  begin
    Cmp := CompareSemanticVersions(InstalledVer, '{#AppVersion}');
    if Cmp > 0 then
    begin
      if not HasCmdSwitch('/ALLOWDOWNGRADE') then
      begin
        if WizardSilent then
        begin
          Log('Blocked downgrade from installed version ' + InstalledVer + ' to {#AppVersion} (pass /ALLOWDOWNGRADE to override).');
          Result := False;
          Exit;
        end
        else if MsgBox('A newer version of {#AppName} (' + InstalledVer + ') is already installed.' #13#10#13#10 +
                       'Do you want to downgrade to v{#AppVersion}?',
                       mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then
        begin
          Result := False;
          Exit;
        end;
      end;
    end
    else if Cmp = 0 then
    begin
      if not WizardSilent then
      begin
        if MsgBox('{#AppName} v{#AppVersion} is already installed.' #13#10#13#10 +
                  'Do you want to repair / reinstall it? Your saved settings and presets in %APPDATA%\G6KF_RGB will be preserved.',
                  mbConfirmation, MB_YESNO or MB_DEFBUTTON1) <> IDYES then
        begin
          Result := False;
          Exit;
        end;
      end;
    end
    else
    begin
      if not WizardSilent then
      begin
        if MsgBox('Upgrading {#AppName} from v' + InstalledVer + ' to v{#AppVersion}.' #13#10#13#10 +
                  'Your existing RGB presets, schedules, and preferences in %APPDATA%\G6KF_RGB will be preserved.',
                  mbInformation, MB_OKCANCEL) <> IDOK then
        begin
          Result := False;
          Exit;
        end;
      end;
    end;
  end;
  StopRunningApplication(not WizardSilent);
end;

function InitializeUninstall(): Boolean;
begin
  Result := StopRunningApplication(not UninstallSilent);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  UserDataDir: string;
  ShouldPurge: Boolean;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { Clean up autostart Run entry left by Settings -> Launch on startup }
    RegDeleteValue(HKEY_CURRENT_USER, RUN_SUBKEY, RUN_VALUE_NAME);

    UserDataDir := ExpandConstant('{userappdata}\G6KF_RGB');
    if DirExists(UserDataDir) then
    begin
      ShouldPurge := HasCmdSwitch('/PURGEUSERDATA');
      if (not UninstallSilent) and (not ShouldPurge) then
      begin
        ShouldPurge := MsgBox(
          'Do you also want to delete your saved RGB presets, schedules, and configuration in:' #13#10 +
          UserDataDir + #13#10#13#10 +
          'Choose "No" (recommended) to keep your settings if you plan to reinstall later.',
          mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
      end;
      if ShouldPurge then
      begin
        DelTree(UserDataDir, True, True, True);
      end;
    end;
  end;
end;
