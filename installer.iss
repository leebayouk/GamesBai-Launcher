[Setup]
AppId={{A7F3C9B2-4E1D-4A89-9C3E-8B2F1D5E6A01}
AppName=GamesBai Launcher
AppVersion=6.9.1
AppPublisher=GamesBai Launcher
DefaultDirName={autopf}\GamesBai Launcher
DefaultGroupName=GamesBai Launcher
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename=GamesBaiLauncher_Setup
Compression=lzma2/max
SolidCompression=yes
LZMADictionarySize=65536
LZMAUseSeparateProcess=yes
WizardStyle=modern
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\GamesBaiLauncher.exe
CloseApplications=force
CloseApplicationsFilter=GamesBaiLauncher.exe

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "dist\GamesBaiLauncher\GamesBaiLauncher.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\GamesBaiLauncher\*"; DestDir: "{app}"; Excludes: "GamesBaiLauncher.exe"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\GamesBai Launcher"; Filename: "{app}\GamesBaiLauncher.exe"; IconFilename: "{app}\GamesBaiLauncher.exe"
Name: "{autodesktop}\GamesBai Launcher"; Filename: "{app}\GamesBaiLauncher.exe"; IconFilename: "{app}\GamesBaiLauncher.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GamesBaiLauncher.exe"; Description: "Launch GamesBai Launcher"; Flags: nowait postinstall skipifsilent
Filename: "{app}\GamesBaiLauncher.exe"; Flags: nowait skipifnotsilent
