# TEST_REPORT_v19.md — Vòng cải tiến lớn v19: Dọn dẹp bộ cài đặt + Giờ yên lặng + Nhắc dùng thử sắp hết

Ngày: 2026-12-04. Trạng thái: **xong trong lab, CHƯA đẩy lên GitHub**
(phụ huynh đẩy sau khi kiểm tra). Phiên bản: **19.0.0**
(version.py, VERSION.txt, installer/CameraAI.iss — cả 3 đã đổi).

## 1. V19 làm gì (tóm tắt)

V19 dọn các đầu mối còn dở ở v18 và cho gia đình quyền quyết định
**khi nào cảnh báo được phép kêu**:

| Tính năng | Chi tiết |
|---|---|
| Gỡ cài đặt sạch (installer) | `[Registry] uninsdeletevalue` xóa khóa Run `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\CameraAI` khi gỡ cài đặt (v18 tạo khóa này nhưng bộ gỡ cũ không xóa). `[UninstallDelete]` xóa shortcut `Camera AI.lnk` ở cả Startup chung (`{commonstartup}`) và Startup của user (`{userstartup}`) — dọn cả shortcut v11 tạo. `watcher.py` giờ được đóng gói vào bộ cài (`[Files]`, v18 quên) |
| Task cài đặt watcher (tùy chọn) | Task mới `"watcher"` trong installer: khi user tích chọn, tạo shortcut Start Menu **“Camera AI (Giám sát)”** chạy `watcher.py` — app crash thì watcher tự khởi động lại (10 giây, tối đa 5 lần, xem v18). Không tích thì không tạo, app vẫn chạy bình thường |
| Giờ yên lặng | Cài đặt mới `quiet_hours_enabled` (mặc định **TẮT**), `quiet_start` `"22:00"`, `quiet_end` `"07:00"`, `quiet_mute_kinds` mặc định `["zone", "inactive", "cry"]`. Trong giờ yên lặng, cảnh báo thuộc loại bị tắt tiếng **KHÔNG gửi Telegram** nhưng **vẫn ghi vào Lịch sử** (dòng chữ thêm `"(giờ yên lặng — chưa gửi Telegram)"`) **và vẫn đếm vào kho hoạt động** (báo cáo ngày/tuần không mất số liệu), vẫn hiện trên màn hình. Ghi lịch sử giới hạn **1 dòng / 5 phút / (loại, người)** để không spam khi điều kiện kéo dài |
| Quy tắc an toàn cứng: té ngã + kêu cứu KHÔNG BAO GIỜ bị tắt tiếng | `fall`, `help`, `urgent` **không bao giờ** nằm trong danh sách tắt tiếng — `normalize_quiet_mute_kinds` tự loại chúng ra kể cả khi config ghi tay sai; `is_alert_muted` trả `False` cho 3 loại này trong mọi trường hợp. Ghi rõ trong giao diện: “Té ngã và kêu cứu luôn báo, không tắt được” |
| Mục Cài đặt “🌙 Giờ yên lặng” | Toggle bật/tắt + ô nhập giờ bắt đầu / kết thúc + ghi chú an toàn trên. Giờ sai định dạng (`25:99`, chữ) thì giữ giá trị cũ, không crash; `load_config` chuẩn hóa về mặc định khi đọc config cũ/hỏng |
| Nhắc dùng thử sắp hết | Khi dùng thử còn **≤ 3 ngày**, banner vàng hiện ở đầu cột trái: “⏰ Dùng thử còn X ngày (hết ngày DD/MM/YYYY) — nhập mã bản quyền để tiếp tục.” + nút **“Nhập mã bản quyền”** mở mục Bản quyền và đưa con trỏ vào ô nhập mã. Hết hạn thì banner đỏ/vàng nói rõ: “⛔ Đã hết hạn dùng thử (hết ngày DD/MM/YYYY) — nhập mã bản quyền vào mục Bản quyền rồi bấm 'Kích hoạt mã' để tiếp tục giám sát.” Có key hợp lệ → banner ẩn. Không có luồng thanh toán — người bán cấp key bằng `make_license_key()` như cũ |
| Hết hạn vẫn giữ hành vi cũ | App hết hạn thì dừng giám sát như trước (không đổi); chỉ thêm banner nói rõ phải làm gì tiếp |

**Không đổi:** ngưỡng phát hiện té ngã / vùng an toàn / không cử động,
hợp đồng cảnh báo (gửi 3 lần, nhắc lại mỗi 5 phút, nút xác nhận ack,
cảnh báo riêng từng người), cơ chế báo cáo ngày/tuần. Giờ yên lặng
chỉ **không gửi** với loại bị tắt tiếng trong khung giờ đó, không
đổi số lần gửi hay cooldown của các loại còn lại.

## 2. File thay đổi (đẩy lên GitHub)

- Gốc: `app.py`, `camera_ai_core.py` (helper `is_quiet_hour`,
  `is_alert_muted`, `normalize_quiet_mute_kinds`, `parse_quiet_time`),
  `license.py` (`trial_reminder_state`, `TRIAL_REMINDER_DAYS=3`),
  `settings_backup.py` (4 khóa quiet vào `KNOWN_KEYS`),
  `config.example.json` (4 khóa quiet), `version.py`, `VERSION.txt`,
  `BUILD_WINDOWS.md` (hành vi gỡ cài đặt mới + task watcher),
  `TEST_REPORT_v19.md`.
- `installer/CameraAI.iss` (uninsdeletevalue khóa Run, UninstallDelete
  2 shortcut Startup, task watcher + `watcher.py` trong `[Files]`,
  số phiên bản 18.0.0 → 19.0.0).
- `tests/test_quiet_v19.py` (mới, 44 test),
  `tests/test_tray_v18.py` (sửa test phiên bản cứng “18.0.0” thành
  kiểm tra động), `tests/test_updater_v11.py` (sửa test đóng gói cứng
  “11.0.0” thành kiểm tra động theo phiên bản hiện tại).
- **KHÔNG đẩy:** `smoke_v19.png` (ảnh chạy thử, chỉ để xem),
  `config.json`, `telegram_config.py`, `yolov8n.pt`, `app.log`.
  Không tạo `config.json` hay `alerts/` trong workspace.

## 3. Kết quả kiểm tra trong lab

| Kiểm tra | Kết quả |
|---|---|
| `py_compile` toàn bộ `.py` | OK |
| Suite đầy đủ headless | **447 test OK (skipped=16)** — trước v19 là 403, +44 test mới (37 quiet/trial/installer + 7 hồi quy bố cục banner, xem §5) |
| Suite đầy đủ dưới Xvfb + CustomTkinter 5.2.2 | **447 test OK (skipped=3)** |
| Smoke Xvfb 1366×768 (`/tmp/smoke_v19.py`, 25 kiểm tra) | **SMOKE_V19_OK** — cửa sổ 1240×780, v19.0.0, video ≥ 200 px cả khi banner hiện, banner “còn 2 ngày” đúng chữ, nút banner mở mục Bản quyền + ô nhập mã hiện ra, banner hết hạn vẫn hiện + nói rõ cách tiếp tục, có key hợp lệ → banner ẩn, mục Giờ yên lặng tồn tại + toggle mặc định TẮT + lưu được, zone ban đêm chỉ ghi Lịch sử (0 tin Telegram gửi), té ngã ban đêm vẫn gửi đủ 3 lần, tắt giờ yên lặng → zone lại gửi 3 lần, **cột phải đủ 360 px khi banner hiện, nhãn vàng hiệu chỉnh không bị cắt, 0 lỗi callback Tk** (xem §5) |
| Ảnh chạy thử | `smoke_v19.png` (không đẩy): header v19.0.0 + pill “Hết hạn dùng thử — nhập mã bản quyền”, banner hết hạn 2 dòng + nút, nhãn vàng hiệu chỉnh đầy đủ chữ, Lịch sử có 3 dòng (zone giờ yên lặng / fall / zone thường) |

## 4. Cần test trên Windows (lab KHÔNG test được)

`.iss` biên dịch và hành vi giờ yên lặng thật là tính năng **chỉ có
trên Windows** — lab Linux chỉ test được logic bằng mock/đồng hồ giả.
User test giúp 4 việc:

1. **Gỡ cài đặt sạch:** cài bản v19 bằng Inno Setup (tích cả task
   watcher nếu muốn), bật “Khởi động cùng Windows” trong app rồi
   gỡ cài đặt bằng Windows Settings → kiểm tra bằng `regedit` khóa
   `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` **không còn**
   giá trị `CameraAI`; thư mục Startup (`Win+R` → `shell:startup`)
   **không còn** `Camera AI.lnk`. Cài lại với task watcher được tích
   → Start Menu có **“Camera AI (Giám sát)”**.
2. **Biên dịch .iss:** mở `installer/CameraAI.iss` bằng Inno Setup
   Compiler (ISCC) → phải biên dịch sạch, ra `CameraAI-Setup-19.0.0.exe`.
3. **Giờ yên lặng:** bật Giờ yên lặng 22:00–07:00, để người ra khỏi
   vùng an toàn lúc 23:00 → **không** có tin Telegram, nhưng mở app
   thấy Lịch sử có dòng “(giờ yên lặng — chưa gửi Telegram)” và mục
   “Hôm nay” vẫn đếm. Giả vờ té ngã cùng lúc đó → tin Telegram té ngã
   **vẫn đến** đủ 3 lần. Sáng 07:05 ra khỏi vùng → tin lại gửi bình thường.
4. **Nhắc dùng thử:** (chỉ test được khi key sắp hết) khi còn ≤ 3 ngày
   thì banner vàng hiện ở đầu app; bấm nút “Nhập mã bản quyền” → mục
   Bản quyền mở ra, con trỏ nằm trong ô nhập mã.

## 5. Hai lỗi tìm thấy khi smoke v19 (đã sửa trong v19)

Smoke đầu chạy 22/25 kiểm tra, nhưng soi ảnh chụp thì thấy 2 lỗi thật
— cả hai đã sửa xong và smoke chạy lại **25/25**:

1. **Banner dùng thử bóp cột phải, nhãn vàng bị cắt 2 bên.**
   `trial_banner_text` đặt `wraplength=700`, cộng nút ~150 px nên
   banner xin ~866 px; packer bóp cột phải từ 360 xuống 341 px, nhãn
   vàng “Chưa hiệu chỉnh camera” (wraplength 320) rộng hơn thẻ
   (301 px) nên Tk căn giữa chữ → cắt cả bên trái (“Chưa” thành
   “hưa”) lẫn bên phải. Cùng họ lỗi với pill trạng thái ở v11.
   Sửa: hàm mới `_fit_banner_wraps()` chạy mỗi lần `_fit_video_height`
   (sau mỗi Configure), đặt `wraplength` theo chiều rộng thật của cửa
   sổ trừ cột phải 360 px; wraplength mặc định hạ xuống trial 480,
   banner sức khỏe / cập nhật 900 → 700. Sau sửa: cột phải đủ 360 px,
   nhãn vàng đủ 336 px. Có 7 test hồi quy trong
   `tests/test_quiet_v19.py` (`TestBannerLayoutFixV19`, gồm test hành
   vi bằng widget giả ở cửa sổ 1240/1024 px và khi chưa map).
2. **RecursionError trong Tk callback (5 lần / lần chạy smoke).**
   `_fit_video_height` chạy qua `after_idle` và gọi `update_idletasks()`
   ngay dòng đầu; khi banner ẩn/hiện liên tục, sự kiện Configure dồn
   lại, `after_idle` xếp hàng, `update_idletasks` chạy lại hàm này
   lồng trong lần chạy trước → đệ quy đến giới hạn. Lỗi bị Tk nuốt
   (chỉ in ra stderr) nhưng làm `_fit_video_height` dở dang.
   Sửa: cờ `_fitting_video` — lần lồng trả về ngay; lần ngoài chạy
   xong thì Configure mới xếp `after_idle` mới. Logic tách ra
   `_fit_video_height_inner()`. Smoke giờ đếm lỗi Tk callback và
   yêu cầu **0 lỗi**.

## 6. Giới hạn đã biết / việc tiếp theo

- `main.py` (chạy headless, không giao diện) **chưa áp dụng giờ yên
  lặng** — cảnh báo từ `main.py` vẫn gửi đủ trong giờ yên lặng. Đây là
  việc tiếp theo (v20): đưa cùng helper `is_alert_muted` vào `main.py`.
- `.iss` chưa biên dịch trong lab (không có ISCC trên Linux) — xem §4.2.
- `yolov8n.pt` vẫn còn được track trên GitHub (từ trước v19, thêm vào
  trước khi `.gitignore` có hiệu lực) — vẫn cần `git rm --cached
  yolov8n.pt` + commit riêng, chưa làm trong vòng này.
- Ngưỡng YAMNet khóc/kêu cứu mặc định 0.5 vẫn dè dặt như v17 (tiếng
  khóc thật thường chỉ 0.1–0.3) — nếu không kích hoạt trên Windows thì
  hạ xuống 0.1–0.2.
