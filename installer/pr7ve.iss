; Paragon PR7-VE installer (Inno Setup 6): a video editor, the way DaVinci Resolve works.
;   iscc /DAppVersion=0.1.0 installer\pr7ve.iss      (after pyinstaller pr7ve.spec has made dist\PR7-VE)
;
; Per-user (no admin rights) into %LOCALAPPDATA%\Programs\PR7-VE, with a Start menu entry. PR7-VE projects (.pr7ve)
; open in it (HKCU\Software\Classes only, removed on uninstall); settings stay behind (they're the user's).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; AppId is permanent: it's how a new version finds and upgrades the installed one (and how the family's family.py
; and PR7-U find PR7-VE). Never change it.
AppId={{81B0A48F-F199-4B8E-879D-41691F6BD453}
AppName=Paragon PR7-VE
AppVersion={#AppVersion}
AppVerName=Paragon PR7-VE {#AppVersion}
AppPublisher=Paragon
VersionInfoVersion={#AppVersion}
PrivilegesRequired=lowest
DefaultDirName={autopf}\PR7-VE
DefaultGroupName=Paragon PR7-VE
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
UsePreviousTasks=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=PR7-VE-Setup-{#AppVersion}
SetupIconFile=..\pr7ve\icons\app.ico
UninstallDisplayIcon={app}\PR7-VE.exe
UninstallDisplayName=Paragon PR7-VE
WizardStyle=modern
WizardImageFile=wizard-large-1x.bmp,wizard-large-2x.bmp
WizardSmallImageFile=wizard-small-1x.bmp,wizard-small-2x.bmp
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
ChangesAssociations=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\PR7-VE\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; an update replaces the whole program folder (the engine's DLLs change between MLT / FFmpeg versions)
Type: filesandordirs; Name: "{app}\_internal"

[Registry]
; .pr7ve projects open in PR7-VE (per user)
Root: HKCU; Subkey: "Software\Classes\.pr7ve"; ValueType: string; ValueName: ""; ValueData: "Paragon.PR7VE.Project"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\Paragon.PR7VE.Project"; ValueType: string; ValueName: ""; ValueData: "PR7-VE project"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Paragon.PR7VE.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\PR7-VE.exe"",0"
Root: HKCU; Subkey: "Software\Classes\Paragon.PR7VE.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\PR7-VE.exe"" ""%1"""

[Icons]
Name: "{autoprograms}\Paragon PR7-VE"; Filename: "{app}\PR7-VE.exe"; Comment: "Video editor"
Name: "{autodesktop}\Paragon PR7-VE"; Filename: "{app}\PR7-VE.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PR7-VE.exe"; Description: "{cm:LaunchProgram,Paragon PR7-VE}"; Flags: nowait postinstall skipifsilent
; Updates (Check for updates runs this installer with /SILENT /relaunch=1): start PR7-VE again when done.
Filename: "{app}\PR7-VE.exe"; Flags: nowait runasoriginaluser; Check: Relaunch

[Code]
// True only when the updater asked for it (/relaunch=1): normal and CI installs behave as before.
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;
