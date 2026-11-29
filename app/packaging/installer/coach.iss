; AI Presentation Coach installer (issue #49).
; Build with build_installer.py, which passes:
;   /DAppVersion=<from app/backend/pyproject.toml>
;   /DBundleDir=<assembled bundle folder>
; Unsigned build: see app/packaging/RELEASE_NOTES.md (SmartScreen).

#ifndef AppVersion
  #error AppVersion is not defined. Pass /DAppVersion=x.y.z (build_installer.py does this).
#endif
#ifndef BundleDir
  #error BundleDir is not defined. Pass /DBundleDir=<bundle folder> (build_installer.py does this).
#endif

#define AppName "AI Presentation Coach"
#define AppExe "AI Presentation Coach.exe"
#define AppFallback "start-coach.cmd"
#if FileExists(BundleDir + "\" + AppExe)
  #define StartTarget AppExe
#else
  #pragma message "Launcher exe not found in the bundle; the Start Menu entry will use start-coach.cmd."
  #define StartTarget AppFallback
#endif

[Setup]
; Stable identity. Never change this value: upgrades and uninstall depend on it.
AppId={{94D2E4A6-B697-4081-8C5C-5C2AF320F3F2}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=AI Presentation Coach contributors
AppPublisherURL=https://github.com/realelbowmacaroni/ai-presentation-coach
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=AI-Presentation-Coach-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
UninstallDisplayName={#AppName}
; Unsigned build: no SignTool.

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\{#StartTarget}"; WorkingDir: "{app}"

[Run]
; Optional and unchecked by default. Models are never bundled. They are downloaded
; from their publishers by the AI model installer, which shows each licence and asks
; before it downloads. Files go to the per-user app data folder, not the install dir.
Filename: "{app}\python\python.exe"; Parameters: """{app}\tools\install_models.py"" --manifest ""{app}\config\models.yaml"""; WorkingDir: "{app}"; Description: "Download the AI models now (about 5 GB; includes CrisperWhisper, licence CC-BY-NC-4.0, non-commercial use only)"; Flags: postinstall skipifsilent unchecked

[UninstallDelete]
; Only folders inside the install dir that the app may add files to after install
; (for example Python bytecode caches). The per-user data folder is NOT touched.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\frontend"
Type: filesandordirs; Name: "{app}\launcher"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\config"
Type: filesandordirs; Name: "{app}\bin"
