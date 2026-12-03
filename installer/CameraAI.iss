; CameraAI.iss — Script cai dat Camera AI (Inno Setup 6, Windows).
;
; v11: bien dich SAU KHI chay `pyinstaller CameraAI.spec` o goc repo
; (xem BUILD_WINDOWS.md muc 1). Truoc khi bien dich, thu muc goc
; phai co san 2 file: dist\CameraAI.exe (PyInstaller vua build) va
; yolov8n.pt (model YOLO ~6 MB, app can file nay o cung thu muc
; .exe — neu thieu, lan dau chay app se tu tai ve, can mang).
;
; Cach bien dich (tren Windows, da cai Inno Setup 6):
;   1. Mo file nay bang Inno Setup Compiler (hoac chay:
;      "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\CameraAI.iss)
;   2. File cai dat ra o: installer\Output\CameraAI-Setup-18.0.0.exe
;
; KHI RA BAN MOI: doi so phien ban o 3 cho — version.py, VERSION.txt
; (o goc repo) va #define MyAppVersion ben duoi (test
; test_updater_v11.py chi kiem tra 2 cho dau; cho nay phai doi
; tay, xem TEST_REPORT_v11.md).
#define MyAppName "Camera AI"
#define MyAppVersion "18.0.0"
#define MyAppPublisher "Camera AI"
#define MyAppExeName "CameraAI.exe"

[Setup]
AppId={{C4A11A11-2026-4A11-9A11-C4A11A11A11B}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com/NguyenTienAnh134/camera-ai
AppSupportURL=https://github.com/NguyenTienAnh134/camera-ai
DefaultDirName={autopf}\CameraAI
DefaultGroupName=Camera AI
AllowNoIcons=yes
; File cai dat ra o installer\Output (tuong doi tu thu muc .iss).
OutputDir=Output
OutputBaseFilename=CameraAI-Setup-{#MyAppVersion}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
; Can quyen admin de ghi vao Program Files.
PrivilegesRequired=admin
; Windows 10 tro len (app dung Python 3.11).
MinVersion=10.0
; Hien "Camera AI 13.0.0" o Add/Remove Programs.
VersionInfoVersion={#MyAppVersion}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
; v13: icon app (hien o Add/Remove Programs + shortcut) va anh
; trai cua so wizard (assets/wizard.bmp 164x314).
SetupIconFile=..\assets\icon.ico
WizardImageFile=..\assets\wizard.bmp

[Languages]
Name: "vietnamese"; MessagesFile: "compiler:Languages\Vietnamese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
; Mo app cung Windows (shortcut o thu muc Startup). Mac dinh TAT
; vi app giam sat lien tuc — user bat len neu muon mo may la chay.
Name: "startup"; Description: "Mở Camera AI cùng Windows"; GroupDescription: "Khởi động cùng Windows:"; Flags: unchecked

[Files]
; File .exe chinh (PyInstaller --onefile, xem CameraAI.spec).
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
; Model YOLO (~6 MB): de canh .exe, app doc truc tiep, khong can tai.
; Neu thieu file nay luc bien dich, bo dong nay di — app se tu tai
; model lan dau chay (can mang), chi cham lan dau.
Source: "..\yolov8n.pt"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
; v13: icon app de canh .exe (app doc luc chay de hien icon header
; va icon cua so — neu chay .exe truc tiep ma khong qua installer).
Source: "..\assets\icon.ico"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "..\assets\icon.png"; DestDir: "{app}\assets"; Flags: ignoreversion
; Tai lieu di kem (de user doc offline).
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\DISCLAIMER.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Camera AI"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,Camera AI}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Camera AI"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{commonstartup}\Camera AI"; Filename: "{app}\{#MyAppExeName}"; Tasks: startup

[Run]
; Mo app ngay sau khi cai xong (mac dinh bat).
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,Camera AI}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Chi xoa file tam / log cua app. KHONG xoa config.json (chua
; token Telegram + vung an toan cua user) va KHONG xoa thu muc
; alerts/ (anh/video canh bao) — 2 thu nay do app tao ra luc
; chay, khong phai file cai dat, nen go cai dat van giu lai.
; Muon xoa sach hoan toan thi xoa tay thu muc {app} sau khi go.
; v18 — LUU Y ve khoa Run khoi dong cung Windows: toggle
; "Khoi dong cung Windows" trong Cai dat ghi khoa Registry
; HKCU\Software\Microsoft\Windows\CurrentVersion\Run\CameraAI
; (xem autostart.py). Tat toggle thi app tu xoa khoa. Bo cai dat
; KHONG tu xoa khoa nay (chi xoa file): neu go cai dat khi toggle
; dang bat, khoa Run se tro den file .exe khong con ton tai
; (Windows bo qua lenh loi, khong bao loi) — truoc khi go, tat
; toggle trong app, hoac xoa tay gia tri CameraAI o Registry
; (regedit). Vong sau co the them [Registry] uninsdeletevalue
; de go sach tu dong.
Type: files; Name: "{app}\app.log"
Type: files; Name: "{app}\*.pyc"
