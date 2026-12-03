# TEST REPORT — Camera AI v15 (Headless parity + per-person alerts)

Ngày: 2026-12-04. Phiên bản: **15.0.0** (version.py, VERSION.txt,
installer/CameraAI.iss — cả 3 chỗ).

## 1. Vấn đề v15 giải quyết

v14 đã theo dõi nhiều người độc lập (mỗi người 1 DetectorState) nhưng
cơ chế cảnh báo vẫn tính theo LOẠI toàn cục: Người 2 té ngã trong lúc
Người 1 đang trong 5 phút cooldown thì chỉ hiện trên màn hình, không
gửi đợt Telegram mới; bấm xác nhận của Người 1 cũng dừng luôn cảnh báo
của Người 2. Ngoài ra bản headless `main.py` vẫn dùng DetectorState đơn
và ghi đè frame hiển thị bằng bản tăng sáng (lỗi từ v4–v13, v14 chỉ sửa
ở app.py); 2 script demo `safe_zone.py` / `inactivity_detection.py`
vẫn mở webcam ngay khi import.

## 2. Thay đổi

### 2.1 Cảnh báo riêng từng người (per-track)
- `camera_ai_core.py` — `AlertManager`: toàn bộ trạng thái gửi / ack /
  leo thang key theo `(kind, track_id)` thay vì chỉ `kind`. `trigger`,
  `is_acknowledged`, `set_ack`, `clear_ack`, `escalation_due`,
  `check_escalation`, `_repeat` đều nhận thêm `track_id=None`.
  `track_id=None` = cảnh báo không gắn người cụ thể (1 người / chế độ
  cũ / báo test / báo tiếng khóc) — hành vi giống hệt v14.
  - Tên file ảnh thêm hậu tố `_t<id>` khi có track để 2 người báo cùng
    lúc không ghi đè ảnh nhau.
  - `clear_track(track_id)` / `clear_all_tracks()` để dọn trạng thái
    của track đã biến mất.
  - Sender / escalation_sender / ack_check cũ chỉ nhận 3 / 1 đối số
    vẫn chạy được (gọi thử 4 đối số, `TypeError` thì gọi lại kiểu cũ).
- `telegram_alert.py` — cờ ack key theo `(kind, track_id)`; nút xác
  nhận mang callback `ack_<kind>_t<id>` (ví dụ `ack_fall_t2`), giải mã
  bằng `_parse_ack_callback()`; bấm nút của Người 2 chỉ dừng cảnh báo
  của Người 2. `send_telegram_message/photo/video`, `send_alert_async`,
  `send_to_second_chat` đều nhận thêm `track_id=None`.
- `app.py` — `_trigger_alert` / `_trigger_urgent` / `_telegram_sender` /
  `_escalation_sender` nhận `track_id`; `_last_alert_text` /
  `_last_alert_photo` key theo `(kind, track_id)`; `_check_escalations`
  duyệt từng (kind, track_id) nên Người 2 leo thang độc lập với Người 1.
  `_handle_track_results`: truyền `track_id=tid` cho mọi cảnh báo; **xóa
  ack riêng từng track** (track nào hết tình trạng thì xóa ack của track
  đó, track khác đang té ngã vẫn giữ ack); track biến mất khỏi kết quả
  thì gọi `manager.clear_track` + `telegram_alert.clear_track`.
  Đường fallback (thiếu tracker.py) giữ nguyên `track_id=None`.

### 2.2 main.py ngang app.py
- Dùng `PersonTracker` (mỗi người 1 DetectorState), fallback về
  DetectorState đơn nếu thiếu `tracker.py`.
- YOLO xin thêm lớp thú vật (bird 14 / cat 15 / dog 16) + lọc
  `is_animal_overlap` như app.py v14.
- Tăng sáng ban đêm chỉ trên bản sao `detect_frame` (dùng
  `should_enhance_dark` + config `night_enhance` mới, mặc định True);
  frame hiển thị / clip / ảnh cảnh báo giữ nguyên màu.
- Cảnh báo, ack, leo thang, đồng hồ đếm ngược, vẽ hộp (nhãn N1/N2)
  đều theo từng track. CLI, log, cờ chạy giữ nguyên.

### 2.3 Demo scripts
- `safe_zone.py`, `inactivity_detection.py`: toàn bộ code demo (nạp
  YOLO, mở webcam, vòng lặp) chuyển vào `main()` dưới
  `if __name__ == "__main__":`, import lười bên trong `main()` — giống
  `fall_detection.py` ở v14. Import không mở webcam, không cần cv2.
  Hằng số (`SAFE_ZONE`, `OUT_TIME`, `INACTIVITY_TIME`,
  `MOVE_THRESHOLD`) và hành vi khi chạy trực tiếp giữ nguyên.

### 2.4 Không đổi (theo yêu cầu)
- Ngưỡng phát hiện (fall aspect, góc torso, MOVE_THRESHOLD, các mốc
  thời gian), số lần gửi (3 lần), khoảng lặp (10 giây), cooldown
  (5 phút), cơ chế ack — chỉ đổi PHẠM VI từ theo-loại sang theo-người.
  Watchdog v7, digest v8, đa camera v10, updater v11, ONNX v12,
  polish v13 không đụng tới.

## 3. Kiểm tra trong lab

| Kiểm tra | Kết quả |
|---|---|
| `py_compile` toàn bộ `.py` | OK |
| Full suite headless | **292 test OK (skipped=16)** — v14 là 274, +18 test mới |
| Full suite dưới Xvfb + CustomTkinter 5.2.2 | **292 test OK (skipped=4)** |
| Test mới `tests/test_alerts_v15.py` (18 test) | OK: 2 track trigger độc lập (6 tin), cooldown riêng từng track, ack track 1 không chặn track 2, ack giữa đợt chỉ dừng track đó, tên ảnh có `_t1_`/`_t2_`, `clear_track`, 1 người text giống hệt v14, sender 3 đối số cũ vẫn chạy, leo thang riêng từng track, ack của Người 1 không chặn leo thang Người 2, `_parse_ack_callback`, keyboard `ack_fall_t2`, cờ ack riêng từng track, marker app.py/main.py, demo scripts import được không cần cv2 |
| Xvfb smoke 1366×768 (`/tmp/smoke_v15.py`, 18 kiểm tra) | **SMOKE_V15_OK**: cửa sổ 1280×688, v15.0.0, video 203 px, 2 người cùng té ngã → 6 tin (tids [1, 2]), `_last_alert_text` có `('fall', 1)` + `('fall', 2)`, ack Người 1 xong Người 2 té ngã vẫn báo đủ 3 lần, Người 1 đã ack không gửi thêm, nút ack `ack_fall_t2`, 1 người text không tên, chó nằm sàn bị lọc, nhãn tăng sáng ban đêm hiện, demo scripts import được, 0 lỗi callback Tk. Ảnh: `smoke_v15.png` (**không đẩy lên GitHub**) |

### Sửa trong lúc test
- Test marker của v15 ban đầu kiểm tra `assertNotIn("frame = enhance_dark_frame(frame)")`
  nhưng chuỗi này là chuỗi con của `detect_frame = enhance_dark_frame(frame)`
  → sửa assertion kiểm tra đúng đầu dòng.
- Test v14 `test_version_14_everywhere` hardcode `"14.0.0"` → sửa để
  bám theo `version.VERSION` hiện tại (giống cách đã sửa test v13 ở v12).

## 4. Cần kiểm tra trên Windows (lab không làm được)

Không có webcam, cv2, ultralytics, Telegram thật trong lab nên các
kiểm tra sau phải làm trên máy Windows của người dùng sau `git pull`:

1. **2 người té ngã lệch thời gian:** Người 1 té ngã → nhận 3 tin.
   Trong 5 phút sau, Người 2 té ngã → phải nhận thêm 3 tin riêng
   (ghi "Người 2"), không bị cooldown của Người 1 chặn.
2. **Ack riêng:** bấm "Đã nhận" trên tin của Người 1 → Người 1 dừng
   gửi; Người 2 té ngã sau đó vẫn báo đủ 3 lần.
3. **Báo KHẨN riêng:** 1 người nằm lâu 90 giây sau té → báo KHẨN
   ghi tên đúng người đó, gửi cả người thứ 2.
4. **1 người (hồi quy):** chỉ 1 người trong khung hình → text cảnh
   báo không có tên người, 3 lần / 5 phút / ack như v14.
5. **main.py:** chạy `python main.py` với 2 người trong khung hình,
   kiểm tra log in đúng tên track, video hiển thị không bị đổi màu
   khi trời tối (tăng sáng chỉ dùng để detect).
6. **Demo scripts:** `python safe_zone.py` và
   `python inactivity_detection.py` vẫn chạy trực tiếp như cũ.

## 5. File đẩy lên GitHub (12 file)

- Gốc: `app.py`, `camera_ai_core.py`, `telegram_alert.py`,
  `main.py`, `safe_zone.py`, `inactivity_detection.py`,
  `version.py`, `VERSION.txt`, `TEST_REPORT_v15.md`.
  (`config.example.json` KHÔNG thay đổi trong v15 — `night_enhance`
  đã có từ v14 ở app.py, main.py tự có mặc định trong
  `_load_config` — nên không cần đẩy lại.)
- `installer/CameraAI.iss` (chỉ đổi số phiên bản 14.0.0 → 15.0.0).
- `tests/test_alerts_v15.py` (mới), `tests/test_tracking_v14.py`
  (sửa test version bám theo phiên bản hiện tại).

Không đẩy `smoke_v15.png`, `telegram_config.py`, `config.json`,
`yolov8n.pt`, `app.log`.
