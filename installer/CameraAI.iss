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
;   2. File cai dat ra o: installer\Output\CameraAI-Setup-22.0.0.exe
;
; KHI RA BAN MOI: doi so phien ban o 3 cho — version.py, VERSION.txt
; (o goc repo) va #define MyAppVersion ben duoi (test
; test_updater_v11.py chi kiem tra 2 cho dau; cho nay phai doi
; tay, xem TEST_REPORT_v11.md).
#define MyAppName "Camera AI"
#define MyAppVersion "22.0.0"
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
; Hien "Camera AI 22.0.0" o Add/Remove Programs.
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
; v19: shortcut chay chuong trinh canh (watcher) — tu khoi dong
; lai app neu app sap. Mac dinh TAT. Can Python tren may (xem
; BUILD_WINDOWS.md muc 1b): watcher.py chay bang Python, khong
; phai file .exe.
Name: "watcher"; Description: "Tạo shortcut chạy chương trình canh (tự khởi động lại app khi sập)"; GroupDescription: "Giám sát:"; Flags: unchecked

[Registry]
; v19: go sach khoa Run khoi dong cung Windows khi go cai dat
; (v18 de sot — khoa tro den .exe da xoa). uninsdeletevalue chi
; xoa gia tri CameraAI, khong xoa ca khoa Run (khoa nay cua
; Windows, co san). Chi chay luc go cai dat, khong anh huong
; luc cai dat.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "CameraAI"; Flags: uninsdeletevalue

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
; v19: script canh (watcher) — di kem bo cai dat de shortcut
; "Camera AI (Giam sat)" chay duoc; chay bang Python tren may
; (xem BUILD_WINDOWS.md muc 1b). Khong can dong goi .exe rieng.
Source: "..\watcher.py"; DestDir: "{app}"; Flags: ignoreversion
; Tai lieu di kem (de user doc offline).
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\DISCLAIMER.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Camera AI"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,Camera AI}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Camera AI"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{commonstartup}\Camera AI"; Filename: "{app}\{#MyAppExeName}"; Tasks: startup
; v19: shortcut chay app qua watcher (tu khoi dong lai khi sap).
; Can Python tren may de chay watcher.py (mo bang file
; association .py); khong co Python thi shortcut nay bao loi —
; bo chon o muc Tasks luc cai dat neu may khong co Python.
Name: "{group}\Camera AI (Giám sát)"; Filename: "{app}\watcher.py"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: watcher

[Run]
; Mo app ngay sau khi cai xong (mac dinh bat).
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,Camera AI}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Chi xoa file tam / log cua app. KHONG xoa config.json (chua
; token Telegram + vung an toan cua user) va KHONG xoa thu muc
; alerts/ (anh/video canh bao) — 2 thu nay do app tao ra luc
; chay, khong phai file cai dat, nen go cai dat van giu lai.
; Muon xoa sach hoan toan thi xoa tay thu muc {app} sau khi go.
; v18 — Khoa Run khoi dong cung Windows: toggle "Khoi dong cung
; Windows" trong Cai dat ghi khoa Registry
; HKCU\Software\Microsoft\Windows\CurrentVersion\Run\CameraAI
; (xem autostart.py). Tat toggle thi app tu xoa khoa. Tu v19,
; go cai dat cung tu xoa khoa nay (muc [Registry] ben tren,
; uninsdeletevalue) — khong con sot khoa tro den .exe da xoa.
; v19: xoa ca shortcut "Mo Camera AI cung Windows" trong thu muc
; Startup (v11 tao o {commonstartup}); bo cai dat cua Inno Setup
; von tu xoa icon o [Icons], 2 dong nay la phong thu sau (de
; phong shortcut duoc tao bang cach khac / tu ban cu).
Type: files; Name: "{commonstartup}\Camera AI.lnk"
Type: files; Name: "{userstartup}\Camera AI.lnk"
Type: files; Name: "{app}\app.log"
Type: files; Name: "{app}\*.pyc"
