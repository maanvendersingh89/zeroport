#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
[Setup]
AppId={{A2E6D730-6B20-45AD-9272-71C3F9D1F5B0}
AppName=ZeroPort
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\ZeroPort
DefaultGroupName=ZeroPort
PrivilegesRequired=lowest
OutputDir=..\installer
OutputBaseFilename=ZeroPort-Windows-x64-Setup
SetupIconFile=..\assets\zeroport.ico
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\ZeroPort.exe
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
[Files]
Source: "..\dist\ZeroPort\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\ZeroPort"; Filename: "{app}\ZeroPort.exe"
Name: "{autodesktop}\ZeroPort"; Filename: "{app}\ZeroPort.exe"; Tasks: desktopicon
[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked
[Run]
Filename: "{app}\ZeroPort.exe"; Description: "Launch ZeroPort"; Flags: nowait postinstall skipifsilent
