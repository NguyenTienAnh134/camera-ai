# Đóng gói và thương mại hoá — Camera AI (Windows)

## 1. Đóng gói thành file .exe + bộ cài đặt (v11, icon v13)

Trên máy Windows đã cài Python 3.11 và chạy được `python app.py`:

### Bước 1 — Build file .exe bằng PyInstaller (dùng file spec)

```cmd
venv\Scripts\activate
pip install pyinstaller
pyinstaller CameraAI.spec
```

Dùng file `CameraAI.spec` ở gốc repo (đừng dùng lệnh `pyinstaller app.py`
trực tiếp nữa — spec đã gom đủ `collect-all` cho CustomTkinter /
MediaPipe / Ultralytics và loại TensorFlow ra, xem ghi chú đầu file
spec). Kết quả: `dist\CameraAI.exe` (1 file duy nhất, vài trăm MB vì
kèm Python + Torch + YOLO, đây là bình thường với app AI Python).

**v5 — build kèm CustomTkinter (giao diện mới):** spec đã có
`collect-all customtkinter`. Nếu thiếu, app chạy từ source vẫn đẹp
nhưng `.exe` sẽ lỗi hoặc tự về giao diện ttk cũ. Kiểm tra `.exe` trên
**máy không có Python và không có CustomTkinter**: giao diện
CustomTkinter phải hiện đúng (không về ttk, không lỗi thiếu file).
Nếu máy đó không cài được CustomTkinter thì app vẫn chạy bằng fallback
ttk — tính năng không đổi, chỉ kém đẹp hơn. Xem `TEST_REPORT_v5.md`
mục “cần test trên Windows”.

Giải thích các cờ trong spec:
- onefile: gom thành 1 file `.exe` duy nhất, dễ gửi cho khách.
- console=False: không hiện cửa sổ đen khi chạy app.
- name `CameraAI`: tên file exe.
- excludes TensorFlow: YAMNet (phát hiện tiếng khóc) là tùy chọn, mặc
  định TẮT, không đóng gói vào `.exe` (nặng hàng trăm MB). Ai muốn bật
  âm thanh thì cài thêm `tensorflow-hub` + `sounddevice` rồi chạy
  `app.py` từ source (xem requirements.txt).

### Bước 2 — Đóng gói thành bộ cài đặt bằng Inno Setup

1. Cài **Inno Setup 6** (miễn phí, jrsoftware.org/isdl.php).
2. Kiểm tra thư mục gốc có đủ 2 file: `dist\CameraAI.exe` (vừa build
   ở bước 1) và `yolov8n.pt` (~6 MB, model YOLO — nếu thiếu, app sẽ
   tự tải về lần đầu chạy, cần mạng).
3. Mở `installer\CameraAI.iss` bằng Inno Setup Compiler rồi bấm
   Build (hoặc chạy lệnh):
   ```cmd
   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\CameraAI.iss
   ```
4. File cài đặt ra ở: `installer\Output\CameraAI-Setup-20.0.0.exe`.

**v13 — icon app:** bộ cài đặt đã có icon riêng (`assets/icon.ico`,
ảnh trái wizard `assets/wizard.bmp`). Script `.iss` tự copy
`assets/icon.ico` + `assets/icon.png` vào thư mục cài đặt để app
hiện icon ở header và taskbar; `CameraAI.spec` cũng nhúng icon vào
`.exe`. Kiểm tra sau khi cài: icon Camera AI hiện ở Start Menu,
Desktop (nếu chọn) và taskbar khi chạy app.

Bộ cài đặt sẽ:
- Cài app vào `C:\Program Files\CameraAI` (hoặc thư mục user chọn),
  tạo shortcut ở Start Menu, tùy chọn shortcut Desktop và tùy chọn
  “Mở Camera AI cùng Windows”.
- **Giữ lại dữ liệu của user khi gỡ cài đặt:** `config.json` (chứa
  token Telegram + vùng an toàn) và thư mục `alerts/` (ảnh/video
  cảnh báo) KHÔNG bị xóa khi gỡ. Muốn xóa sạch hoàn toàn thì xóa
  tay thư mục `C:\Program Files\CameraAI` sau khi gỡ.

### Bước 3 — Test bộ cài đặt trước khi gửi cho khách

1. Chạy `CameraAI-Setup-20.0.0.exe` trên **một máy Windows khác chưa
   cài Python** (tốt nhất là máy ảo hoặc máy của người nhà).
2. Mở app từ Start Menu, kiểm tra: giao diện CustomTkinter hiện đúng,
   bấm MỞ CAMERA mở được webcam, vẽ vùng an toàn được, cảnh báo
   Telegram tới điện thoại, nút “Kiểm tra cập nhật” trong mục Bản
   quyền báo đúng phiên bản.
3. Khởi động lại máy, kiểm tra app có tự mở cùng Windows không (nếu
   đã tích chọn lúc cài đặt).
4. Gỡ cài đặt từ Settings → Apps, kiểm tra `config.json` và thư mục
   `alerts/` vẫn còn trong `C:\Program Files\CameraAI` (đúng thiết kế
   v11 — dữ liệu user không bị mất khi gỡ).

**Lưu ý quan trọng khi đóng gói:**
- File `yolov8n.pt` (~6 MB) phải đi kèm, hoặc app sẽ tự tải lần đầu chạy
  (cần mạng). Bộ cài đặt v11 đã copy file này cạnh `.exe` (xem
  `installer/CameraAI.iss`); nếu build tay thì dùng
  `--add-data "yolov8n.pt;."`.
- File `camera_ai_core.py`, `telegram_alert.py`, `license.py` phải nằm cùng
  thư mục với `app.py` khi build (PyInstaller tự gom vì `app.py` import chúng).
- **v3, thêm `--hidden-import` nếu PyInstaller báo thiếu:** `mediapipe`
  khá nặng, lần đầu build có thể cần
  `pyinstaller --onefile --windowed --name "CameraAI" --collect-all mediapipe app.py`.
  Nếu file `.exe` quá nặng / build lỗi vì mediapipe, có thể gỡ `mediapipe`
  khỏi `requirements.txt` — app vẫn chạy bằng box-only (chỉ báo nhầm nhiều hơn).
- Khi build, **không** để `config.json` / `telegram_config.py` của máy bạn
  lọt vào gói (2 file này đã có trong `.gitignore`; kiểm tra thư mục build
  trước khi gửi cho khách).
- Test file `.exe` trên **một máy Windows khác chưa cài Python** trước khi
  gửi cho khách. Nếu máy đó báo thiếu `VCRUNTIME140.dll` / `c10.dll`,
  khách cần cài Microsoft Visual C++ Redistributable x64 trước.
- Ký số (code signing) cho `.exe` nếu muốn Windows SmartScreen không cảnh
  báo — cần chứng chỉ ký số, có phí hàng năm, làm sau khi bán được.
- **Khi ra bản mới:** đổi số phiên bản ở 3 chỗ — `version.py`,
  `VERSION.txt` (gốc repo) và `#define MyAppVersion` trong
  `installer/CameraAI.iss` — rồi build lại `.exe` + bộ cài đặt.
  App sẽ tự báo có bản mới cho user đang dùng bản cũ (v11, xem
  `updater.py`).

## 1b. Luôn bật — khay hệ thống, khởi động cùng Windows, watcher (v18)

App giám sát phải chạy liên tục cả khi user đóng cửa sổ, khởi động
lại máy, hoặc app crash:

### Khay hệ thống (system tray)

- Đóng cửa sổ (nút X) thì app **ẩn xuống khay hệ thống** thay vì
  thoát (mặc định bật, tắt trong Cài đặt → “Thu nhỏ xuống khay hệ
  thống khi đóng cửa sổ”). Icon khay đổi màu theo trạng thái:
  xanh lá = đang giám sát, đỏ = lỗi / mất camera, xám = đã dừng.
- Bấm chuột phải icon khay: “Mở Camera AI” (mở lại cửa sổ),
  “Bắt đầu / Dừng giám sát”, “Thoát” (thoát thật).
- Cần cài `pystray` (`pip install pystray`, xem requirements.txt).
  Thiếu pystray thì app vẫn chạy: đóng cửa sổ sẽ hiện cửa sổ khôi
  phục Tkinter nhỏ (“Camera AI đang chạy ẩn” + nút “Mở lại”).

### Khởi động cùng Windows

- Bật trong Cài đặt → “Khởi động cùng Windows”: app ghi khóa Run
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\CameraAI`
  trỏ tới `CameraAI.exe` đã cài (hoặc `pythonw app.py` khi chạy từ
  source). Tắt đi thì app tự xóa khóa.
- Khác với tùy chọn “Mở Camera AI cùng Windows” lúc cài đặt (tạo
  shortcut trong thư mục Startup): 2 cách độc lập, bật 1 trong 2 là
  đủ, bật cả 2 cũng không sao (app chỉ mở 1 lần).
- Gỡ cài đặt (v19): bộ cài đặt **tự xóa** khóa Run (`[Registry]
  uninsdeletevalue`) và shortcut trong thư mục Startup, nên không
  còn sót khóa trỏ đến `.exe` đã xóa như v18. Kiểm tra sau khi gỡ:
  khóa `Run\CameraAI` không còn trong Registry và không còn
  shortcut “Camera AI” trong thư mục Startup.

### Watcher — tự khởi động lại khi app crash

`watcher.py` (gốc repo, chỉ dùng thư viện chuẩn) là script giám sát
riêng, chạy độc lập với app:

```cmd
python watcher.py
```

- Tự tìm `CameraAI.exe` cạnh nó, không có thì chạy `python app.py`.
- App thoát sạch (mã 0, user tắt chủ động) → watcher dừng, không
  khởi động lại. App crash (mã khác 0) → chờ 10 giây rồi khởi động
  lại, tối đa 5 lần, sau đó dừng + ghi log (`watcher.log`).
- Tùy chọn: `python watcher.py --max-restarts 3 --backoff 30`.
- Khi dùng bản đã cài đặt (v19): `watcher.py` đã đi kèm bộ cài đặt
  (nằm trong thư mục cài đặt, cạnh `CameraAI.exe`). Lúc cài đặt có
  thêm tùy chọn “Tạo shortcut chạy chương trình canh” — tích chọn
  thì Start Menu có thêm “Camera AI (Giám sát)”, bấm vào là chạy
  app qua watcher (tự khởi động lại khi sập). Shortcut này chạy
  `watcher.py` bằng Python trên máy (file association `.py`); máy
  không có Python thì bỏ chọn, dùng `.exe` trực tiếp như cũ.

## 2. Trước khi bán — checklist

- [x] Thêm màn hình kích hoạt: dùng thử 7 ngày, sau đó nhập mã bản quyền
      (**đã có trong v3**, `license.py` — nhưng chỉ kiểm tra *định dạng*
      key demo `CAMERA-AI-...`. Trước khi bán thật, thay bằng key riêng
      cho từng khách + kiểm tra trên server của bạn, vì key demo ai biết
      dạng cũng nhập được.)
- [x] Vẽ vùng an toàn bằng chuột ngay trên video (đã có trong v3),
      xem lại lịch sử cảnh báo + ảnh/video trong app (đã có trong v3).
- [ ] Đổi tên thương hiệu, logo, tiêu đề cửa sổ app (hiện là “Camera AI”).
- [ ] Thêm trang “Giới thiệu / Điều khoản” trong app, dẫn tới DISCLAIMER.md:
      phần mềm hỗ trợ, không phải thiết bị y tế, không thay thế người trông.
- [ ] Đặt giá: tham khảo thị trường Việt Nam — ví dụ 99.000đ/tháng hoặc
      990.000đ/năm cho 1 camera; gói gia đình 2–3 camera giá cao hơn.
      Bán 1 lần trọn đời cũng được, nhưng thuê bao giúp bạn có thu nhập
      duy trì và hỗ trợ khách.
- [ ] Kênh bán: landing page đơn giản (giới thiệu + video demo + nút mua),
      thanh toán qua chuyển khoản / MoMo / Stripe, gửi key qua email.
- [ ] Hỗ trợ khách: video hướng dẫn cài đặt 2 phút, Zalo / Telegram hỗ trợ,
      FAQ cho các lỗi thường gặp (không mở được camera, lỗi C++ Redistributable,
      Telegram không nhận tin).
- [ ] Bảo mật: **không bao giờ** thu thập video của khách lên server của bạn
      nếu chưa có sự đồng ý rõ ràng. Video xử lý local, chỉ ảnh cảnh báo
      gửi qua Telegram của chính khách.
- [ ] Pháp lý Việt Nam: tuân thủ Luật Bảo vệ dữ liệu cá nhân (PDPD) —
      video trẻ em / người già là dữ liệu nhạy cảm, cần sự đồng ý của
      người giám hộ, không chia sẻ, không bán dữ liệu.

## 3. Lộ trình sau MVP

1. **App Windows v1 (hiện tại):** 1 camera, Telegram, dùng thử 7 ngày.
2. **v3 — đã xong:** té ngã 2 tín hiệu (box + tư thế Pose), YOLO mỗi 3 frame,
   clip video 10 giây, lịch sử cảnh báo, vẽ vùng bằng chuột, sáng/tối,
   dùng thử 7 ngày + mã bản quyền demo, mất camera tự mở lại.
3. **v2 — Mobile + Cloud:** app điện thoại xem trực tiếp, push notification
   thay Telegram, tài khoản + đăng ký gói trên server, kiểm tra key thật
   trên server.
4. **v3 — B2B:** viện dưỡng lão / nhà trẻ: nhiều camera, nhiều phòng,
   dashboard quản lý, báo cáo theo ca.
