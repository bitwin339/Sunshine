; Inno Setup 6.7.4 script for Sunshine Launcher 2
; Сборка: ISCC.exe installer\SunshineLauncher.iss  (или build_installer.bat)
; Установщик совместим с Windows 7 SP1 x64 и новее, права администратора не требует.
; Устанавливается отдельно от Sunshine Launcher 1 (свой AppId, папка и данные).

#define MyAppName "Sunshine Launcher 2"
#define MyAppVersion "2.2.0"
#define MyAppPublisher "Sunshine Launcher"
#define MyAppExeName "SunshineLauncher2.exe"
#define MyAppId "{{B4F1D2C3-7A55-4E61-9C2B-5D8E1F3A7B42}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
VersionInfoVersion=2.2.0.0
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion=2.2.0.0
VersionInfoDescription=Установщик {#MyAppName}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=6.1sp1
OutputDir=..\dist
OutputBaseFilename=SunshineLauncher2-Setup-{#MyAppVersion}
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes
LanguageDetectionMethod=uilanguage

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; DestName: "README.md"; Flags: ignoreversion
Source: "..\docs\screenshots\*"; DestDir: "{app}\docs\screenshots"; Flags: ignoreversion
Source: "..\examples\source-example.json"; DestDir: "{app}\examples"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\Удалить {#MyAppName}"; Filename: "{uninstallexe}"; WorkingDir: "{app}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\SunshineLauncher2');
    if DirExists(DataDir) then
    begin
      if SuppressibleMsgBox(
        'Удалить также данные Sunshine Launcher 2?' + #13#10 + #13#10 +
        'Библиотека игр, коллекции, избранное, настройки, JSON-источники, кэш и журнал ошибок:' + #13#10 +
        DataDir + #13#10 + #13#10 +
        'Если выбрать «Нет», данные останутся и будут доступны после повторной установки.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      begin
        DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
