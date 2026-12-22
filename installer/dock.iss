; File: installer/dock.iss
;
; Installer di Dock Launcher (Inno Setup 6), usato da build.py (v0.15.0).
; Valori passati da riga di comando: AppVersion, SourceDir (cartella
; impacchettata da PyInstaller), OutputDir, IconFile.
;
; Installazione per il solo utente, senza amministratore, in
; %LOCALAPPDATA%\Programs\DockLauncher. Collegamento nel menu Start, avvio con
; Windows facoltativo (chiave Run "DockLauncher" dell'utente). La
; configurazione in %APPDATA%\dock non fa parte del pacchetto: alla prima
; esecuzione il dock la crea dall'esempio; alla disinstallazione si chiede se
; cancellarla.
; v0.15.1: pagina con la licenza MIT (LICENSE.txt dalla cartella impacchettata).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F1C9A52-3B7E-4D21-9A6C-D0C4B7E15A33}
AppName=Dock Launcher
AppVersion={#AppVersion}
AppVerName=Dock Launcher {#AppVersion}
AppPublisher=Roberto Agria
AppPublisherURL=https://github.com/deartibusnovis/dock-launcher
DefaultDirName={localappdata}\Programs\DockLauncher
DefaultGroupName=Dock Launcher
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=DockLauncher-Setup-{#AppVersion}
SetupIconFile={#IconFile}
LicenseFile={#SourceDir}\LICENSE.txt
UninstallDisplayIcon={app}\DockLauncher.exe
UninstallDisplayName=Dock Launcher
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "autostart"; Description: "Avvia Dock Launcher all'accesso a Windows"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Dock Launcher"; Filename: "{app}\DockLauncher.exe"; WorkingDir: "{app}"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "DockLauncher"; ValueData: """{app}\DockLauncher.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\DockLauncher.exe"; Description: "Avvia Dock Launcher"; Flags: nowait postinstall skipifsilent
; v0.17.2: aggiornamento lanciato dal dock (updater.py) con /SILENT /RELAUNCH, riapre il dock
Filename: "{app}\DockLauncher.exe"; Flags: nowait runasoriginaluser; Check: ShouldRelaunch

[InstallDelete]
; v0.17.4: i temi ora sono zip estratti dal dock; via le vecchie cartelle estratte
Type: filesandordirs; Name: "{app}\_internal\themes"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Code]
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (Pos('/RELAUNCH', UpperCase(GetCmdTail)) > 0);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
    if MsgBox('Cancellare anche la configurazione del dock, la cronologia della Clipboard e le icone in cache?' + #13#10 +
              ExpandConstant('{userappdata}\dock'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\dock'), True, True, True);
end;
