# TEST_REPORT_v13.md — Camera AI v13: Thuong mai (branding + sao luu + ban quyen + lich su)

Vong cai tien LON v13: bien app thanh san pham thuong mai that su —
co icon/nhan dien rieng, sao luu cai dat an toan, ma ban quyen co
checksum, ngay het dung thu chinh xac, lich su loc + xuat CSV.
Khong doi nguong phat hien, khong doi co che canh bao (3 lan / 5 phut
/ ack), watchdog v7, digest v8, multi-camera v10, updater v11, ONNX v12.

## 1. Da lam gi

### 1.1. Branding + icon (moi: thu muc `assets/`)
- `assets/icon.png` (512x512, RGBA, 6,6 KB): ve bang Pillow — hinh
  vuong bo tron, nen gradient teal -> xanh la, camera trang o giua,
  huy hieu check dam o goc duoi phai. Khong tai anh tu mang.
- `assets/icon.ico` (16/32/48/256, 22 KB): sinh tu cung ban ve.
- `assets/wizard.bmp` (164x314): anh trai cua so wizard Inno Setup
  (gradient + camera mini + chu "Camera AI / Family Safety").
- `app.py`: icon cua so (taskbar/title bar) tu `assets/icon.ico`
  (uu tien) roi moi toi `icon.png`; icon 32x32 canh tieu de "Camera
  AI" o header. Ca 2 deu co fallback im lang — thieu file/Pillow
  thi app van chay, khong crash. Duong dan qua `_asset_path()`:
  chay tu source thi canh `app.py`, chay `.exe` thi trong
  `sys._MEIPASS` (assets gom vao datas cua spec).
- `CameraAI.spec`: `icon="assets/icon.ico"` + datas gom icon.png/.ico.
- `installer/CameraAI.iss`: `SetupIconFile` + `WizardImageFile` +
  copy `assets/icon.ico` + `icon.png` vao `{app}\assets` luc cai.
- Phien ban tang len **13.0.0** o ca 3 cho (version.py, VERSION.txt,
  installer/CameraAI.iss) theo quy tac v11.

### 1.2. Sao luu / khoi phuc cai dat (moi: `settings_backup.py`)
- Nut "💾 Sao lưu cài đặt" / "📥 Khôi phục cài đặt" o muc Cai dat
  (the thu gon cot phai).
- `export_settings(config)`: chi xuat khoa da biet (KNOWN_KEYS),
  LOAI BO toan bo bi mat: `telegram_token`, `telegram_chat_id`,
  `second_chat_id`, `license_key`. File JSON co marker
  `{"format": "camera-ai-backup", "version": 1, ...}`.
- `import_settings(backup, current)`: chi nhan khoa trong KNOWN_KEYS,
  bo qua khoa la, chap nhan ca dang `{"settings": {...}}` va dang
  phang; bi mat tren may HIEN TAI luon giu nguyen du file sao luu
  co chua (phong thu sau). Sau khoi phuc, cac o nhap duoc nap lai
  (`_refresh_settings_entries`) va config duoc luu ngay.
- Test bao ve: `test_backup_keys_match_default_config` bat
  KNOWN_KEYS phai khop DEFAULT_CONFIG tru bi mat — quen them khoa
  moi vao KNOWN_KEYS thi test bao ngay. (Phat hien nho luc viet
  test: `detector_backend` chua co trong DEFAULT_CONFIG cua app.py
  (v12 chi chuan hoa o `load_config`) — da them vao DEFAULT_CONFIG.)

### 1.3. Ban quyen: checksum + ngay het dung thu chinh xac (`license.py`)
- Key MOI v13: `CAMERA-AI-AAAA-BBBB-CCCC-DDDD` (4 nhom, moi nhom 4 ky
  tu chu/so); DDDD la checksum base36 cua 3 nhom truoc — sua 1 ky tu
  bat ky thi key hong ngay. `make_license_key()` (dung `secrets`)
  de nguoi ban cap key cho khach, chay tren may cua minh, khong mang.
- Key CU (demo) van dung duoc: `CAMERA-AI-DEMO-2026-XXXX`,
  `camera-ai-abcdefgh`... — chi kiem tra dinh dang nhu cu.
- `trial_end_date` (ngay dung thu CUOI CUNG = first_run_date + 6
  ngay): tinh 1 lan luc chay dau (`ensure_first_run`), luu vao
  config; hien chinh xac o muc Ban quyen ("Dùng thử đến hết ngày
  09/12/2026"). `trial_days_left` co the tinh tu ngay ket thuc,
  cho cung ket qua voi cong thuc cu (test doi chieu ca 2 cach).
  Config cu tu v12 (chua co trial_end_date) van tinh duoc ngay ket
  thuc tu first_run_date qua `trial_end_date_for()`.

### 1.4. Lich su canh bao: loc + xuat CSV (moi: `history_tools.py`)
- Chip loc tren the Lich su: Tat ca / Te nga / Ra khoi vung /
  Khong cu dong / He thong (segmented, cao 28 px). "Te nga" gom ca
  `fall` + `urgent` (nam lau sau te); "He thong" gom `system` +
  `health`; tieng khoc (`cry`/`audio`) chi hien o "Tat ca" (am
  thanh tat mac dinh, rat hiem — tranh lam hang chip qua dai).
- Bam doi van mo dung anh/clip cua dong dang hien: `_open_history_entry`
  dung danh sach da loc (`_history_visible`), khong phai recent(20) tho.
- Nut "⬇ Xuất CSV": xuat lich su DANG HIEN ra CSV, cot Thoi gian /
  Camera / Loai / Ghi chu; ten camera tach tu tien to "[Ten camera] "
  (v10); file utf-8-sig de Excel tren Windows mo dung tieng Viet.
- Nut "📋 Xem nhật ký" chuyen vao hang nut Lich su (cung nhom thao
  tac) thay vi 1 hang rieng — tiet kiem ~40 px chieu doc (xem muc 3).

## 2. Ket qua test (lab)

| Kiem tra | Ket qua |
|---|---|
| `py_compile` tat ca `.py` + `CameraAI.spec` | OK |
| Suite day du, headless | **246 test OK (skipped=15)** — truoc v13: 215, +31 test moi |
| Suite day du, Xvfb + CustomTkinter 5.2.2 | **246 test OK (skipped=3)** |
| Test moi `tests/test_polish_v13.py` (31 test) | OK: backup cat bi mat, import giu token + bo khoa la, checksum key moi (tao/hop le/sua la hong), key demo cu van dung, toan ngay het thu, loc lich su, tach ten camera, xuat CSV, icon load duoc, marker tich hop, version 13.0.0 o 3 cho |
| Smoke Xvfb 1366×768 (`/tmp/smoke_v13.py`, 23 kiem tra) | **SMOKE_V13_OK**: icon header hien, v13.0.0, nhan ngay het thu, video 203 px, the Lich su 188 px, loc Te nga chi con 1 muc, CSV xuat dung 1 dong co cot Camera, backup khong chua token, khoi phuc doi fall_time va giu token cu, 0 loi callback Tkinter |

## 3. Loi tim thay trong luc test (da sua trong v13)

**Chip loc lam video co xuong 163 px (pha test v9).** Nguyen nhan:
segmented mac dinh cao 40 px + pady lam "chrome" cua the Lich su
tang ~36 px; `_fit_video_height` bu lai bang cach ha video xuong
duoi nguoc 200 px (test v9 yeu cau > 200). Sua 3 cho:
1. `ui_kit.make_segmented(..., height=40)` — them tham so `height`
   (mac dinh 40, che do ve khong doi); chip loc Lich su dung 28 px.
2. Nut "Xem nhật ký" chuyen vao hang nut Lich su (bo 1 hang rieng
   ~40 px); `_fit_video_height` khong tinh nut nay o `fixed` nua
   (no nam trong "chrome" cua the Lich su). Ten bien `self._btn_log`
   giu nguyen (test v9 kiem tra ten nay o muc source).
3. Ket qua: video 203 px, the Lich su 188 px, 5 nut hang Lich su
   cao 35 px, tat ca viewable o 1366x768.

**2 loi nho luc viet test (khong phai loi app):** test dem nhom key
sai (prefix `CAMERA-AI-` da chua 1 dau `-`); `detector_backend`
thieu trong DEFAULT_CONFIG (xem muc 1.2). Da sua ca 2.

**Smoke lan dau treo 90 giay:** `messagebox.showinfo` mo hop thoai
cho bam OK duoi Xvfb (giong v12) — da stub messagebox trong script
smoke, app that tren Windows user bam OK binh thuong.

## 4. Can test tren Windows (lab khong lam duoc)

1. `git pull`, chay `python app.py`: icon camera hien o header +
   taskbar; goc phai hien **v13.0.0**; muc Ban quyen hien
   "Dùng thử đến hết ngày DD/MM/YYYY" dung ngay chay dau + 6.
2. The Lich su: bam tung chip loc, kiem tra so muc doi dung; bam doi
   1 muc sau khi loc — phai mo dung anh/clip cua muc do.
3. Nut "⬇ Xuất CSV": mo file bang Excel, kiem tra tieng Viet +
   cot Camera dung ten camera.
4. Muc Cai dat: "Sao lưu cài đặt" -> mo file JSON bang Notepad,
   kiem tra KHONG co token/chat ID/ma ban quyen; doi 1 gia tri trong
   file roi "Khôi phục cài đặt" -> gia tri doi theo, token giu nguyen.
5. Cap key moi: chay `python -c "import license; print(license.make_license_key())"`,
   nhap key vao o Ma ban quyen -> kich hoat duoc; sua 1 ky tu trong
   key -> bao "Ma khong hop le". Key demo cu `CAMERA-AI-DEMO-2026-XXXX`
   van kich hoat duoc.
6. Build `.exe` + bo cai dat theo BUILD_WINDOWS.md muc 1: icon hien o
   Start Menu / Desktop / taskbar; anh wizard hien luc cai dat.
   (Lab Linux khong build duoc PyInstaller/Inno Setup, khong co
   code signing — chua kiem tra.)

## 5. File day len GitHub (v13)

- Goc: `app.py`, `license.py`, `settings_backup.py` (moi),
  `history_tools.py` (moi), `version.py`, `VERSION.txt`,
  `CameraAI.spec`, `config.example.json`, `TEST_REPORT_v13.md`,
  `BUILD_WINDOWS.md`, `ui_kit.py`.
- `assets/icon.png`, `assets/icon.ico`, `assets/wizard.bmp` (moi).
- `installer/CameraAI.iss` (version 13.0.0 + icon + wizard + copy assets).
- `tests/test_polish_v13.py` (moi).
- KHONG day: `smoke_v13.png` (anh lab), `config.json`,
  `telegram_config.py`, `yolov8n.pt`, `app.log`.
