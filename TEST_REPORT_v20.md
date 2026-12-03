# TEST_REPORT_v20.md — Vòng cải tiến lớn v20
# (Giờ yên lặng ở main.py + cắt tỉa dữ liệu + dọn media cũ)

Ngày: 2026-12-04. Lab: Linux, Python 3, headless + Xvfb 1366x768
(CustomTkinter 5.2.2). KHÔNG đẩy lên GitHub trong vòng này.

## 1. Tính năng mới

### 1.1. Giờ yên lặng trong main.py (ngang app.py v19)
- `main.py` dùng chung helper `is_alert_muted` / `is_quiet_hour`
  trong `camera_ai_core.py`, chung config (`quiet_hours_enabled`,
  `quiet_start`, `quiet_end`, `quiet_mute_kinds`) và chung luật
  cứng: **té ngã / kêu cứu / báo KHẨN không bao giờ bị tắt**.
- Cả 5 điểm báo trong vòng lặp (`fall`, `urgent`, `inactive`,
  `zone` × 2) giờ đi qua `_maybe_trigger()` thay vì gọi thẳng
  `manager.trigger()`: trong giờ yên lặng, loại bị tắt tiếng thì
  KHÔNG gửi Telegram (không tiêu cooldown, không cần ack), chỉ
  ghi vào Lịch sử (hậu tố "(giờ yên lặng — chưa gửi Telegram)")
  + đếm vào hoạt động ngày + in 1 dòng log, tối đa 1 lần / 5
  phút / (kind, track) — giống hệt app.py v19.
- `main.py` giờ cũng ghi cảnh báo THẬT vào `ActivityStore`
  (alerts/activity.json) như app.py v16, nên chạy headless vẫn
  có số liệu cho thẻ "Hôm nay" và báo cáo tuần.

### 1.2. Cắt tỉa dữ liệu hoạt động (activity.py)
- `ActivityStore.prune(keep_days=30, today=None)`: chỉ giữ
  `keep_days` ngày gần nhất (tính cả hôm nay), xóa ngày cũ hơn,
  trả về số ngày đã xóa. Khóa ngày sai định dạng thì GIỮ LẠI.
- `ActivityStore.day_count()`: số ngày đang lưu (để hiện ghi chú).
- `app.py` gọi prune khi mở app (luồng riêng) + 1 lần / ngày
  (kiểm tra trong `_poll_display`); `main.py` gọi prune khi
  khởi động. Config mới `activity_keep_days` (mặc định 30,
  kẹp 1–365).

### 1.3. Dọn ảnh / clip cảnh báo cũ (camera_ai_core.py + app.py)
- `cleanup_old_alert_media(alerts_dir, keep_days=30, now=None)`:
  chỉ xóa file media (`.jpg` / `.jpeg` / `.png` / `.mp4` /
  `.wav`) nằm trực tiếp trong `alerts/`, cũ hơn `keep_days`
  ngày. KHÔNG BAO GIỜ xóa: file của NGÀY HÔM NAY,
  `history.json` / `activity.json`, file không phải media,
  thư mục con. Trả về số file đã xóa, không bao giờ raise.
- `app.py` chạy dọn cùng lúc với cắt tỉa (khi mở app + 1 lần /
  ngày, luồng riêng). Config mới `alert_media_keep_days`
  (mặc định 30, kẹp 1–365). Đúng khuyến nghị bảo mật trong
  RESEARCH.md (tự xóa media cảnh báo sau 7–30 ngày).

### 1.4. Ghi chú Cài đặt (app.py)
- Thẻ "Cài đặt" có thêm dòng: "💾 Dữ liệu hoạt động: đang lưu
  N ngày (giữ tối đa 30 ngày, tự cắt tỉa khi mở app). Ảnh /
  clip / ghi âm cảnh báo cũ hơn 30 ngày tự xóa (không xóa file
  hôm nay)." — cập nhật khi mở app, khi khôi phục cài đặt và
  1 lần / phút trong `_poll_display`.

### 1.5. Phiên bản
- `20.0.0` ở cả 3 chỗ: `version.py`, `VERSION.txt`,
  `installer/CameraAI.iss` (+ `BUILD_WINDOWS.md` đã đổi tên
  file cài đặt `CameraAI-Setup-20.0.0.exe` theo).
- Sửa test `test_version_19_everywhere` (v19) từ kiểm tra số
  cố định "19.0.0" sang kiểm tra động theo `version.VERSION`
  (cùng cách sửa ở v12/v15/v18).

## 2. File thay đổi (để đẩy lên GitHub)
- Gốc: `app.py`, `main.py`, `activity.py`, `camera_ai_core.py`,
  `settings_backup.py`, `config.example.json`, `version.py`,
  `VERSION.txt`, `BUILD_WINDOWS.md`, `TEST_REPORT_v20.md`.
- `installer/CameraAI.iss` (chỉ tăng số phiên bản + ghi chú).
- `tests/test_quiet_main_v20.py` (mới, 27 test),
  `tests/test_quiet_v19.py` (sửa test phiên bản động).
- KHÔNG đẩy: `smoke_v20.png`, `config.json`,
  `telegram_config.py`, `yolov8n.pt`, `app.log`.

## 3. Kết quả test trong lab
- `py_compile` tất cả file `.py`: OK.
- Headless full suite: **474 test OK (skipped=15)** — trước
  v20 là 447, +27 test mới trong `tests/test_quiet_main_v20.py`.
- Xvfb + CustomTkinter 5.2.2 full suite: **474 test OK
  (skipped=3)**.
- Smoke Xvfb 1366x768 (`/tmp/smoke_v20.py`, 9 kiểm tra):
  **SMOKE_V20_OK** — app mở lên hiện v20.0.0, video 839x203,
  ghi chú Cài đặt hiện "đang lưu 30 ngày", hygiene thread chạy
  xong: cắt tỉa 35 ngày → 30 ngày, xóa 2 file media cũ (40 và
  35 ngày), giữ file 3 ngày + file hôm nay + history.json,
  0 lỗi callback Tk. Ảnh: `smoke_v20.png` (KHÔNG đẩy).

### Test mới bao gồm
- main.py với đồng hồ giả: zone/inactive/cry bị tắt lúc 23:30
  và 03:00, không bị tắt lúc 12:00 / 07:00, tắt giờ yên lặng
  thì không bao giờ tắt, fall/help/urgent không bao giờ tắt
  (kể cả khi có trong danh sách), giờ sai định dạng về mặc
  định 22:00–07:00, `_load_config` mặc định đúng.
- Marker main.py: chỉ còn đúng 1 chỗ gọi `manager.trigger`
  (bên trong `_maybe_trigger`); 5 điểm báo đi qua cổng đó.
- Prune: 40 ngày → giữ đúng 30 ngày (ngày cũ nhất còn lại
  05/11 khi hôm nay 04/12), không có gì cũ thì trả 0, giữ 1
  ngày, khóa ngày sai định dạng được giữ, ghi file bền vững.
- Báo cáo tuần khi tuần thiếu ngày: vẫn đủ 7 dòng ngày, tổng
  đúng (Té ngã 1); tuần trống thì báo "chưa giám sát phút nào".
- Dọn media: chỉ xóa media cũ (`.jpg`/`.mp4`/`.wav`), giữ
  file hôm nay, giữ `.json`/`.log`/`.txt`, giữ thư mục con,
  đúng 30 ngày tuổi thì GIỮ (chỉ xóa khi CŨ HƠN 30 ngày),
  thư mục không tồn tại trả 0.
- Config: mặc định 30/30, kẹp 0→1 và 999→365, chuỗi sai→30;
  `config.example.json` + sao lưu/khôi phục giữ đúng 2 khóa
  mới và vẫn loại token.

## 4. Lỗi gặp trong lúc làm (đã sửa)
1. `test_enhance_dark_frame...` (v14) bỗng fail sau khi thêm
   test v20: `_load_main()` chèn stub `cv2` rỗng vào
   `sys.modules` và không gỡ ra, nên test kia `import cv2`
   thành công với stub rỗng → hàm tăng sáng trả về ảnh gốc
   → fail thay vì skip. Sửa: gỡ stub ngay sau khi import
   `main` xong (`sys.modules.pop("cv2")`).
2. `test_packaging_files_exist_and_mention_spec` (v11) fail:
   `BUILD_WINDOWS.md` còn ghi `CameraAI-Setup-19.0.0.exe`
   trong khi phiên bản đã là 20.0.0. Sửa: đổi 2 chỗ trong
   `BUILD_WINDOWS.md` + ghi chú trong `.iss` lên 20.0.0.
3. Smoke lần đầu: prune giữ 31 ngày thay vì 30 — do script
   smoke dùng ngày cứng 04/12 trong khi máy lab đang ở ngày
   UTC 03/12. Lỗi script, không phải lỗi app: sửa smoke dùng
   `date.today()` thì đủ 30 ngày. (Prune tính theo ngày thật
   của máy chạy app — đúng thiết kế.)

## 5. Cần test trên Windows (lab không làm được)
1. Chạy `python main.py` vào ban đêm (bật giờ yên lặng trong
   `config.json`): ra khỏi vùng / không cử động thì KHÔNG có
   tin Telegram nhưng có dòng log "Da tat tieng canh bao..."
   và có trong `alerts/history.json`; té ngã thì vẫn nhận đủ
   3 tin Telegram.
2. Mở `app.py`, để chạy qua 0 giờ: sáng hôm sau kiểm tra
   `alerts/activity.json` chỉ còn 30 ngày gần nhất (xóa tay
   1 ngày cũ vào trước rồi xem có bị cắt không).
3. Đặt 1 file `.jpg` cũ (> 30 ngày) vào `alerts/`, mở app:
   file bị xóa, file hôm nay còn nguyên, `history.json` và
   `activity.json` còn nguyên.
4. Thẻ Cài đặt hiện đúng số ngày dữ liệu đang lưu.
5. `python main.py` với 2 người (như v15) vẫn báo riêng từng
   người sau khi đổi sang `_maybe_trigger` (không đổi logic
   báo, chỉ thêm cổng giờ yên lặng).
