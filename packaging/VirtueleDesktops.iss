; Inno Setup 6 script voor Virtuele desktops.
; Bouw via packaging\build.cmd; die geeft de versie mee met /DMyAppVersion=...

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0-dev"
#endif

#define MyAppName "Virtuele desktops"
#define MyAppExeName "VirtueleDesktops.exe"
#define MyAppPublisher "Brecht Parmentier"

[Setup]
AppId={{8D2F4C19-6B3A-4E71-9A0C-5F7D2E8B1A44}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\VirtueleDesktops
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
; Per gebruiker installeren: geen UAC-prompt, en dat past bij de
; VirtualDesktop-module die ook met -Scope CurrentUser staat.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
OutputBaseFilename=VirtueleDesktops-{#MyAppVersion}-setup
SetupIconFile=..\assets\virtuele-desktops.ico

; Codesigning: zonder handtekening waarschuwt SmartScreen bij de eerste start.
; Registreer eenmalig een sign tool in Inno Setup (Tools > Configure Sign Tools)
; onder de naam "signtool", en haal daarna de twee regels hieronder uit commentaar.
; De $f-placeholder vult Inno in met het te ondertekenen bestand.
;   Naam:  signtool
;   Waarde: "C:\Path\naar\signtool.exe" sign /fd sha256 /tr http://timestamp.digicert.com /td sha256 /a $f
;SignTool=signtool
;SignedUninstaller=yes
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter={#MyAppExeName}

[Languages]
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"

[Tasks]
Name: "desktopicon"; Description: "Snelkoppeling op het bureaublad"; GroupDescription: "Extra snelkoppelingen"; Flags: unchecked
Name: "autostart"; Description: "Starten bij aanmelden"; GroupDescription: "Extra snelkoppelingen"; Flags: unchecked

[Files]
Source: "..\dist\VirtueleDesktops\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\VirtueleDesktops\*"; DestDir: "{app}"; Excludes: "{#MyAppExeName}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; \
    ValueName: "VirtueleDesktops"; ValueData: """{app}\{#MyAppExeName}"""; \
    Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} nu starten"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Instellingen (config.json) blijven staan; enkel het foutlog gaat weg.
Type: files; Name: "{userappdata}\VirtualDesktopManager\launch-error.log"
