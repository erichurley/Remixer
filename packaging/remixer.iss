; Inno Setup recipe for the installer. Installs for one person, so it needs no admin rights.
#include "made\version.iss"

[Setup]
AppId={{6F0B6C1E-6D0B-4B57-9B0E-3C0D5F1E7A42}
AppName=Remixer
AppVersion={#AppVersion}
AppVerName=Remixer {#AppVersion}
VersionInfoVersion={#AppVersion}
VersionInfoDescription=Remixer setup
UninstallDisplayName=Remixer
UninstallDisplayIcon={app}\Remixer.exe
PrivilegesRequired=lowest
DefaultDirName={autopf}\Remixer
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; the app holds this name while it is open, so files in use are never replaced
AppMutex=RemixerIsOpen
CloseApplications=no
SetupIconFile=made\remixer.ico
WizardStyle=modern dark
WizardSmallImageFile=made\wizard-55.png,made\wizard-110.png
Compression=lzma2/max
SolidCompression=yes
OutputDir=made\output
OutputBaseFilename=Remixer-{#AppVersion}-Setup

[Tasks]
Name: desktopicon; Description: "Add a desktop shortcut"; Flags: unchecked

[InstallDelete]
; nothing from an older version should be left behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "made\dist\Remixer\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Remixer"; Filename: "{app}\Remixer.exe"
Name: "{autodesktop}\Remixer"; Filename: "{app}\Remixer.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Remixer.exe"; Description: "Open Remixer"; Flags: nowait postinstall skipifsilent
; after an update from inside the app, which runs this silently
Filename: "{app}\Remixer.exe"; Flags: nowait; Check: IsUpdate

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

function IsUpdate: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:reopen|0}') = '1');
end;

function InitializeSetup: Boolean;
var
  Tries: Integer;
begin
  { Remixer starts this just before it closes, so give it a moment }
  if ExpandConstant('{param:reopen|0}') = '1' then
    for Tries := 1 to 100 do
    begin
      if not CheckForMutexes('RemixerIsOpen') then
        Break;
      Sleep(200);
    end;
  Result := True;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Command: String;
begin
  if Step <> usPostUninstall then
    Exit;
  { stop starting with Windows, unless that opens a portable copy }
  if RegQueryStringValue(HKCU, RunKey, 'Remixer', Command) then
    if Pos(Lowercase(ExpandConstant('{app}\')), Lowercase(Command)) > 0 then
      RegDeleteValue(HKCU, RunKey, 'Remixer');
  if DirExists(ExpandConstant('{localappdata}\Remixer')) then
    if SuppressibleMsgBox('Do you also want to delete your saved names, icons and settings?',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(ExpandConstant('{localappdata}\Remixer'), True, True, True);
end;
