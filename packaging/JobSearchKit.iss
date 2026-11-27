; Job Search Kit installer (Inno Setup 6). Build it with: python scripts/build_installer.py
; That script stages build\payload, compiles the launcher and writes build\files.iss, which this includes.

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif

[Setup]
AppId={{6B1E2F0C-4D7A-4C2E-9F3B-8A5D1C7E2B94}
AppName=Job Search Kit
AppVersion={#AppVersion}
AppPublisher=Job Search Kit
AppVerName=Job Search Kit {#AppVersion}
; Per-user, so no admin password is needed and the kit can write into its own folder.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Job Search Kit
DisableDirPage=yes
DisableProgramGroupPage=yes
OutputDir=..\build
OutputBaseFilename=JobSearchKit-Setup-{#AppVersion}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\Job Search Kit.exe
UninstallDisplayName=Job Search Kit
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
#include "..\build\files.iss"

[Icons]
Name: "{autodesktop}\Job Search Kit"; Filename: "{app}\Job Search Kit.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\Job Search Kit"; Filename: "{app}\Job Search Kit.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\Finish installing Job Search Kit"; Filename: "{app}\Install.bat"; WorkingDir: "{app}"

[Run]
Filename: "{app}\Job Search Kit.exe"; Description: "Open the Job Search Kit"; Flags: postinstall nowait skipifsilent; Check: ProgramsReady

[UninstallRun]
; Close a running dashboard and remove the daily task, which would otherwise keep firing at a deleted script.
Filename: "{sysnative}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\stop-app.ps1""";  Flags: runhidden waituntilterminated; RunOnceId: "StopApp"
Filename: "{sysnative}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\schedule.ps1"" -Remove"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveDailyTask"

[Code]
var
  Ready: Boolean;

// Setup is a 32-bit program: {sys} would start 32-bit PowerShell, where winget and the Claude Code
// installer misbehave. {sysnative} is the real 64-bit one (and the same folder on 32-bit Windows).
function PowerShell: String;
begin
  Result := ExpandConstant('{sysnative}\WindowsPowerShell\v1.0\powershell.exe');
end;

// An upgrade replaces the code under a running dashboard; close it first so the new version starts next time.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  StopScript: String;
begin
  StopScript := ExpandConstant('{app}\scripts\stop-app.ps1');
  if FileExists(StopScript) then
    Exec(PowerShell, '-NoProfile -ExecutionPolicy Bypass -File "' + StopScript + '"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;

// install.ps1 installs Python, Claude Code, MiKTeX, Bun and Git with winget, in a window she can watch.
// It exits 0 only when nothing is missing, so the app is offered only when it can start.
procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.StatusLabel.Caption := 'Installing Python, Claude Code and the PDF tools. This can take 10 to 15 minutes...';
    Ready := Exec(PowerShell,
      '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\scripts\install.ps1') + '" -FromInstaller',
      ExpandConstant('{app}'), SW_SHOW, ewWaitUntilTerminated, Code) and (Code = 0);
    if not Ready then
      MsgBox('Some programs could not be installed yet. Restarting the computer often fixes it.' + #13#10#13#10 +
        'Then open "Finish installing Job Search Kit" from the Start menu, and after that the Job Search Kit.',
        mbInformation, MB_OK);
  end;
end;

function ProgramsReady: Boolean;
begin
  Result := Ready;
end;
