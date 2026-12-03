# TEST_REPORT_v18.md — Vòng cải tiến lớn v18: Always-On (khay hệ thống + khởi động cùng Windows + watcher)

Ngày: 2026-12-04. Trạng thái: **xong trong lab, CHƯA đẩy lên GitHub**
(phụ huynh đẩy sau khi kiểm tra). Phiên bản: **18.0.0**
(version.py, VERSION.txt, installer/CameraAI.iss — cả 3 đã đổi).

## 1. V18 làm gì (tóm tắt)

App phải **luôn bật** — vẫn giám sát cả khi user đóng cửa sổ,
khởi động lại máy, hoặc app crash:

| Tính năng | Chi tiết |
|---|---|
| Thu nhỏ xuống khay hệ thống | Đóng cửa sổ (nút X) thì app **ẩn xuống khay** thay vì thoát (mặc định **BẬT**, tắt trong Cài đặt). Icon khay đổi màu: **xanh lá** = đang giám sát, **đỏ** = lỗi / mất camera, **xám** = đã dừng giám sát; tooltip ghi trạng thái. Menu khay: “Mở Camera AI”, “Bắt đầu / Dừng giám sát”, “Thoát” (thoát thật). Callback menu chạy qua `root.after(0, ...)` nên `start()`/`stop()` an toàn trên thread Tk |
| Fallback khi thiếu pystray | Chưa cài `pystray` thì app vẫn chạy: đóng cửa sổ sẽ hiện **cửa sổ khôi phục Tkinter nhỏ** (“Camera AI đang chạy ẩn” + nút “Mở lại Camera AI”, luôn nổi trên cùng). App không bao giờ crash vì thiếu thư viện khay |
| Khởi động cùng Windows | Toggle trong Cài đặt ghi/xóa khóa Run `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\CameraAI` trỏ tới `CameraAI.exe` đã cài (hoặc `pythonw app.py` khi chạy từ source, không hiện cửa sổ đen). Tắt toggle thì xóa khóa. Trên máy không phải Windows thì chỉ lưu config + hiện ghi chú, không lỗi |
| Watcher — tự khởi động lại khi crash | `watcher.py` (gốc repo, chỉ dùng thư viện chuẩn): tự tìm `CameraAI.exe` cạnh nó, không có thì chạy `python app.py`. App thoát sạch (mã 0) → dừng, không khởi động lại. App crash (mã khác 0) → chờ **10 giây** rồi khởi động lại, tối đa **5 lần**, sau đó dừng + ghi log (`watcher.log`). Tùy chọn `--max-restarts N --backoff S --target ...` |
| Cài đặt mới | `minimize_to_tray` (mặc định True), `autostart` (mặc định False) — có trong `DEFAULT_CONFIG`, `load_config` (chuẩn hóa về bool), `config.example.json`, `settings_backup.KNOWN_KEYS` (không phải bí mật, sao lưu bình thường) |
| Đóng gói | `pystray` thêm vào `hiddenimports` của `CameraAI.spec` (tùy chọn — build thiếu pystray vẫn chạy, `.exe` dùng fallback Tkinter). `pystray>=0.19` thêm vào `requirements.txt` dạng tùy chọn (comment) |

## 2. File thay đổi (đẩy lên GitHub)

- Gốc: `app.py`, `tray.py` (mới), `autostart.py` (mới), `watcher.py` (mới),
  `settings_backup.py`, `config.example.json`, `requirements.txt`,
  `CameraAI.spec`, `BUILD_WINDOWS.md`, `version.py`, `VERSION.txt`,
  `TEST_REPORT_v18.md`.
- `installer/CameraAI.iss` (chỉ đổi số phiên bản 17.0.0 → 18.0.0 +
  **ghi chú** về khóa Run khi gỡ cài đặt — xem §5, không đổi chức năng).
- `tests/test_tray_v18.py` (mới, 37 test),
  `tests/test_audio_v17.py` (sửa test phiên bản cứng “17.0.0” thành
  kiểm tra động — xem §5).
- **KHÔNG đẩy:** `smoke_v18.png` (ảnh chạy thử, chỉ để xem), `config.json`,
  `telegram_config.py`, `yolov8n.pt`, `app.log`, `watcher.log`. Không tạo
  `config.json` hay `alerts/` trong workspace.

## 3. Kết quả kiểm tra trong lab

| Kiểm tra | Kết quả |
|---|---|
| `py_compile` toàn bộ `.py` + spec | OK |
| Suite đầy đủ headless | **403 test OK (skipped=16)** — trước v18 là 366, +37 test mới |
| Suite đầy đủ dưới Xvfb + CustomTkinter 5.2.2 | **403 test OK (skipped=4)** |
| Smoke Xvfb 1366×768 (`/tmp/smoke_v18.py`, 22 kiểm tra) | **SMOKE_V18_OK** — cửa sổ 1280×688, v18.0.0, video 203 px, toggle tray mặc định BẬT / autostart mặc định TẮT, đóng cửa sổ → cửa sổ chính withdrawn + cửa sổ khôi phục Tkinter hiện (lab không có pystray nên đường fallback được test thật), mở lại → cửa sổ hiện + cửa sổ khôi phục bị hủy, áp dụng autostart trên Linux trả False + hiện ghi chú (không crash), lưu cài đặt ghi đúng `minimize_to_tray`/`autostart` vào config, nạp lại cài đặt theo đúng config, toggle giám sát từ khay khi không có camera không crash, tắt toggle tray → đóng cửa sổ thoát thật, **0 lỗi callback Tk** |
| Ảnh chạy thử | `smoke_v18.png` (không đẩy): header v18.0.0, bố cục nguyên vẹn (video 203 px, đủ nút, lịch sử hiện) |

## 4. Cần test trên Windows (lab KHÔNG test được)

Tray / Registry / watcher là tính năng **chỉ có trên Windows** — lab
Linux chỉ test được logic bằng mock/fake. User test giúp 3 việc:

1. **Khay hệ thống:** `pip install pystray` (hoặc build `.exe` đã gồm
   pystray), chạy `python app.py`, bấm MỞ CAMERA, rồi đóng cửa sổ (nút X)
   → icon Camera AI phải hiện ở khay hệ thống (góc phải taskbar), màu
   **xanh lá**; bấm chuột phải icon → menu “Mở Camera AI / Dừng giám sát
   / Thoát”; bấm “Dừng giám sát” → icon đổi **xám**; rút webcam 60 giây
   → icon đổi **đỏ** (banner đỏ hiện khi mở lại app); bấm “Thoát” → app
   tắt hẳn, icon biến mất. Tắt `pystray` (gỡ cài) rồi đóng cửa sổ → phải
   hiện cửa sổ khôi phục Tkinter nhỏ thay vì icon khay.
2. **Khởi động cùng Windows:** bật toggle trong Cài đặt → kiểm tra bằng
   `regedit` khóa `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`
   có giá trị `CameraAI` trỏ tới file `.exe` (hoặc `pythonw app.py`);
   khởi động lại máy → app tự mở; tắt toggle → khóa biến mất.
3. **Watcher:** mở 2 cửa sổ cmd, 1 chạy `python watcher.py`, 1 chạy
   `taskkill /F /IM python.exe` (hoặc đóng app bằng Task Manager) →
   sau 10 giây app phải tự mở lại; xem `watcher.log` ghi đủ các lần
   khởi động lại. Đóng app bình thường (menu khay → Thoát) → watcher
   dừng, không khởi động lại nữa.

## 5. Lỗi / điểm cần lưu ý tìm thấy trong lúc làm v18

1. **Test v17 cứng số phiên bản “17.0.0”** (`test_version_17_everywhere`
   trong `tests/test_audio_v17.py`): sau khi tăng phiên bản lên 18.0.0
   thì test này fail — cùng lỗi đã gặp ở v12 (test v11) và v15 (test
   v14). Đã sửa thành kiểm tra động (số phiên bản khớp nhau ở cả 3 chỗ,
   không cứng số cụ thể), giống cách sửa của v12/v15.
2. **Test smoke viết sai 2 chỗ, không phải lỗi app:** (a) sau
   `_refresh_settings_entries()` thì `tray_var` phải theo đúng giá trị
   trong config (False sau khi lưu), test cũ kỳ vọng True; (b) gọi
   `root.winfo_exists()` sau khi `root.destroy()` thì Tkinter ném
   `TclError` — phải bắt ngoại lệ và coi là “đã hủy”. Đã sửa script
   smoke, app không đổi.
3. **Khóa Run còn sót sau khi gỡ cài đặt:** toggle “Khởi động cùng
   Windows” ghi khóa Registry, nhưng bộ cài đặt **không tự xóa khóa này
   khi gỡ** (chỉ xóa file). Nếu gỡ app khi toggle đang bật, khóa Run sẽ
   trỏ tới file `.exe` không còn tồn tại — Windows chỉ bỏ qua lệnh lỗi,
   không báo lỗi, nhưng vẫn là rác Registry. Đã ghi chú rõ trong
   `installer/CameraAI.iss` (mục `[UninstallDelete]`) và
   `BUILD_WINDOWS.md`: trước khi gỡ thì tắt toggle trong app, hoặc xóa
   tay giá trị `CameraAI` ở Registry. Vòng sau có thể thêm
   `[Registry] ... Flags: uninsdeletevalue` vào `.iss` để gỡ sạch tự động.
4. **2 cách “khởi động cùng Windows” song song:** bộ cài đặt đã có sẵn
   task “Mở Camera AI cùng Windows” (tạo shortcut trong thư mục Startup)
   từ v11; toggle Registry v18 là cách thứ hai, độc lập. Bật 1 trong 2
   là đủ; bật cả 2 cũng không sao (app chỉ mở 1 lần). Đã ghi chú trong
   `BUILD_WINDOWS.md` để user không nhầm là lỗi trùng.
5. **Watcher không được đóng gói vào bộ cài đặt:** theo yêu cầu vòng
   v18, `.iss` chỉ đổi số phiên bản (không thêm `[Files]` cho
   `watcher.py`). Muốn dùng watcher với bản đã cài thì copy tay
   `watcher.py` vào thư mục cài đặt (cạnh `CameraAI.exe`) rồi tạo
   shortcut trỏ tới `pythonw watcher.py` (xem `BUILD_WINDOWS.md` §1b).
   Vòng sau có thể thêm `watcher.py` vào `[Files]` + shortcut tùy chọn.

## 6. Không đổi trong v18 (cam kết)

- Ngưỡng phát hiện (fall aspect, góc Pose, `MOVE_THRESHOLD`, các
  mốc thời gian), hợp đồng cảnh báo (3 lần / 5 phút / ack, riêng từng
  người theo v15), watchdog sức khỏe v7, digest ngày/tuần v8/v16,
  đa camera v10, tự kiểm tra bản mới v11, detector ONNX v12, polish
  v13, lọc thú cưng + theo dõi nhiều người v14, sao lưu/license v13,
  âm thanh v17 — **đều giữ nguyên**, chỉ thêm code mới và 2 khóa config.
