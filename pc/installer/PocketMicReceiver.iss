; Inno Setup 6 installer script for PocketMic Receiver (Windows).
; Build with:
;   iscc /DAppVersion=1.1.0 pc\installer\PocketMicReceiver.iss

#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif

#define AppName "PocketMic Receiver"
#define AppPublisher "PocketMic contributors"
#define AppURL "https://github.com/CosmicElectron/PocketMic"
#define AppExeName "PocketMicReceiver.exe"

[Setup]
AppId={{8F9C3A4E-2B7D-4C12-9E5A-4B21F7A8E601}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/discussions
AppUpdatesURL={#AppURL}/releases
DefaultDirName={autopf}\PocketMicReceiver
DefaultGroupName={#AppName}
AllowNoIcons=yes
LicenseFile=..\..\LICENSE
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\release
OutputBaseFilename=PocketMicReceiver-v{#AppVersion}-windows-setup
SetupIconFile=..\build\PocketMic.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=Local\PocketMicReceiver
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\PocketMicReceiver\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Registry]
; Clean up the per-user autostart Run value on uninstall if the user had enabled "Start with Windows".
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "PocketMic"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
