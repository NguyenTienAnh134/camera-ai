# TEST REPORT v3 — Camera AI (Windows, bản cải tiến toàn diện)

Ngày test: 2026-12-01 (lab Linux, không có webcam thật, không có màn hình)
Môi trường test: Linux VM, Python 3.12.3 (lab) — code đích là Python 3.11
trên Windows (xem README.md). Thư viện test: `opencv-python-headless 5.1.0`,
`numpy 2.5.5`, `requests`, `Pillow` (cài tạm vào user site-packages của lab,
không nằm trong thư mục project). `ultralytics` / `mediapipe` / `torch`
không có trong lab nên YOLO thật và Pose thật chưa chạy được ở đây.

## 1. Những gì đã đổi trong v3 (so với v2, commit daaa62e)

| Hạng mục | v2 | v3 |
|---|---|---|
| Té ngã | Chỉ tỉ lệ khung (rộng/cao > 1.2) | Khung **+ tư thế MediaPipe Pose** (góc thân vai–hông > 60°), cần cả 2 tín hiệu khi có Pose; lọc phiếu 5 frame; không có Pose thì tự về box-only |
| Tracking | Mất dấu là reset ngay | Mất dấu ≤ 15 frame thì giữ đồng hồ; tâm nhảy > 150 px thì coi là người khác, reset |
| Hộp người | Bỏ hộp cao < 120 px (kể cả người nằm thật) | Chỉ bỏ hộp quá nhỏ (rộng < 50 hoặc cao < 40 px); người nằm 200×100 px vẫn tính |
| Hiệu năng | YOLO mọi frame, vẽ UI từ thread camera | YOLO **mỗi 3 frame** (`frame_skip`, chỉnh được 1–10), giữ hộp ở frame giữa; camera+YOLO ở thread riêng, giao diện chỉ vẽ ảnh; hiện FPS |
| Video cảnh báo | Chỉ ảnh `.jpg` | Thêm **clip `.mp4` 10 giây** (ring buffer 150 frame) trong `alerts/`, gửi Telegram 1 lần |
| Lịch sử | Chỉ ô log trong phiên chạy | `alerts/history.json` (tối đa 200 mục) + bảng Lịch sử trong app + nút mở thư mục alerts |
| Vùng an toàn | Khung cố định | **Kéo chuột trên video** để vẽ vùng mới, lưu vào `config.json`; nút đặt lại mặc định |
| Âm báo / test | Luôn kêu bíp | Bật/tắt âm báo; nút **Test cảnh báo** gửi 1 đợt té ngã giả |
| Giao diện | Cửa sổ cố định, sáng | **Đổi kích thước được**, video tự co giãn, chuyển **sáng/tối**, tiếng Việt |
| Bản quyền | Chưa có | **Dùng thử 7 ngày** từ lần chạy đầu (`first_run_date` trong config) + nhập mã `CAMERA-AI-...` (`license.py`, kiểm tra định dạng demo) |
| Mất camera | `continue` mãi / đứng hình | Sau 30 frame lỗi thì **tự mở lại camera**, mở không được thì báo lỗi rồi dừng gọn |
| Lỗi | In ra console | Ghi vào **`app.log`** |
| Headless (`main.py`) | YOLO mọi frame | frame_skip, hộp lớn nhất, clip video, lịch sử, tự mở lại camera |
| Telegram | Gửi tin + ảnh | Thêm `send_telegram_video` (gửi clip `.mp4`) |

Cấu hình cũ vẫn dùng được: `load_config()` tự thêm các khóa mới
(`frame_skip=3`, `alarm_sound=true`, `record_video=true`, `theme="light"`,
`safe_zone`, `license_key=""`, `first_run_date`) và giữ nguyên các khóa cũ
(`fall_time`, `out_time`, `inactivity_time`, `telegram_token`, `telegram_chat_id`).
Logic Telegram 3 lần / 5 phút / nút ack không đổi.

Ngưỡng / cài đặt mặc định v3:
- Té ngã: aspect > 1.0 (core) / > 1.2 (app v2 giữ nguyên trong core? — xem chú thích),
  góc thân Pose > 60°, cần 3/5 phiếu, liên tục 3 giây (`fall_time`).
  Chú thích: `camera_ai_core.FALL_ASPECT = 1.0` như bản gốc; app v3 dùng
  `DetectorState` nên ngưỡng áp dụng là 1.0 + Pose. Ngưỡng 1.2 của app v2
  không còn dùng riêng nữa — Pose là lớp chống nhầm chính.
- Ra khỏi vùng: liên tục 5 giây (`out_time`); vùng mặc định (0.15, 0.20, 0.85, 0.95).
- Không cử động: di chuyển < 25 px, 300 giây mặc định trong app (`inactivity_time`).
- YOLO: `frame_skip = 3`; hộp cũ hết hạn sau 10 frame không detect lại.
- Tracking: grace 15 frame, nhảy tâm tối đa 150 px.
- Clip: 10 giây, 15 fps, 640×480, codec mp4v.
- Dùng thử: 7 ngày; key demo `CAMERA-AI-` + ít nhất 8 ký tự (chữ/số/gạch ngang).

## 2. Kết quả tổng quát

| Kiểm tra | Kết quả |
|---|---|
| `python -m py_compile` cho mọi file `.py` (app, core, telegram, license, main, tests) | ✅ PASS |
| Unit test headless `tests/test_core.py` | ✅ **36/36 PASS** (v2 có 16, v3 thêm 20) |
| Import `app`, `main`, `camera_ai_core`, `telegram_alert`, `license` (không cần YOLO, không cần màn hình) | ✅ PASS |
| End-to-end với frame giả 640×480 (OpenCV thật): nằm + Pose nằm → báo té ngã, gửi 3 lần, lưu ảnh jpg + clip mp4 + history.json | ✅ PASS |
| Tương thích config cũ (chỉ có khóa v2) | ✅ PASS — đủ khóa mới, giữ giá trị cũ, `first_run_date` tự điền |
| Quét token thật trong repo (regex `<số>:<chuỗi dài>`) | ✅ PASS — không tìm thấy token thật nào |
| File cấu hình thật (`telegram_config.py`, `config.json`, `app.log`) có trong thư mục project không | ✅ PASS — không có, chỉ có file `.example` với placeholder |
| `.gitignore` | ✅ PASS — đã có `*.pt`, `alerts/`, `telegram_config.py`, `config.json`, thêm `*.log` |

Lệnh chạy lại test (trên Windows, sau khi `pip install -r requirements.txt`):
```cmd
python -m unittest tests.test_core -v
```

## 3. Chi tiết 20 unit test mới trong v3

**Tư thế / chống báo nhầm (`TestPoseFall`)**
- `test_torso_angle_upright_vs_horizontal`: thân đứng góc ~0°, thân ngang ~90°,
  chéo 45° đúng 45°; `pose_is_lying` đúng cho cả 3, `None` khi thiếu điểm.
- `test_fall_score_needs_both_signals_when_pose_available`: có Pose thì cần
  cả 2 tín hiệu mới 1.0, chỉ 1 tín hiệu thì 0.5, không có Pose thì box-only.
- `test_pose_veto_prevents_false_fall`: hộp nằm nhưng tư thế đứng (cúi nhặt đồ)
  thì sau 5 giây vẫn không báo; cùng hộp đó + tư thế nằm thì báo sau đủ 3 giây.
- `test_vote_smoothing_ignores_single_flicker`: nằm 1 frame rồi đứng ngay
  thì `smoothed_lying=False`, đồng hồ té ngã = 0.
- `test_valid_box_filter`: hộp đứng 100×200 và hộp nằm 200×100 đều hợp lệ;
  hộp tí 30×30 bị loại.
- `test_tracking_new_person_resets_timers`: hộp nằm ở góc khác hoàn toàn
  (tâm nhảy > 150 px) thì `track_id` đổi và hết báo té ngã.

**Hiệu năng (`TestFrameSkip`)**
- `test_should_run_detection`: skip=3 thì chạy ở frame 0, 3, 6...; skip=1 chạy
  mọi frame; skip=0 không chia cho 0.

**Bản quyền (`TestLicense`)**
- `test_key_format`: `CAMERA-AI-DEMO-2026-XXXX` hợp lệ (kể cả chữ thường);
  quá ngắn / sai tiền tố / rỗng / None đều không hợp lệ.
- `test_trial_7_days`: ngày đầu còn 7 ngày, ngày thứ 4 còn 4 ngày,
  ngày thứ 8 trở đi còn 0 ngày; chưa có ngày chạy đầu thì còn 7 ngày.
- `test_license_status`: trial → `trial` (còn 5 ngày, ngày 2026-12-03);
  hết hạn → `expired`; có key hợp lệ → `licensed` (kể cả khi đã quá 7 ngày);
  nhãn hiển thị “còn 5 ngày”.
- `test_ensure_first_run_sets_today`: chưa có ngày thì điền hôm nay; đã có
  thì giữ nguyên.

**Lịch sử (`TestAlertHistory`)**
- `test_append_and_load`: ghi 1 mục (kèm ảnh + video) rồi đọc lại đúng.
- `test_corrupt_file_returns_empty`: file history hỏng thì trả `[]`, không crash.
- `test_max_entries_cap`: tối đa 3 mục thì ghi 5 mục chỉ giữ 3 mục mới nhất.

**Clip video (`TestVideoClipRecorder`)**
- `test_ring_buffer_keeps_last_frames`: buffer 5 frame, thêm 8 frame thì chỉ
  giữ 5 frame cuối.
- `test_save_clip_real_mp4_when_cv2_available`: ghi 5 frame đen 640×480 ra
  `.mp4`, file > 0 byte, mở lại bằng `VideoCapture` đọc được frame.
- `test_save_clip_empty_buffer_is_false`: buffer rỗng thì trả `False`.

**App v3 (`TestAppV3Features`)**
- `test_app_v3_markers`: `app.py` có đủ chuỗi đặc trưng v3 — `frame_skip`,
  `should_run_detection`, `threading.Thread`, `FPS:`, `mediapipe`,
  `pose_is_lying`, `VideoClipRecorder`, `save_clip`, `AlertHistory`,
  `history.json`, `ButtonPress-1`/`ButtonRelease-1`, `safe_zone`, `minsize`,
  `Giao diện`, `Test canh bao`, `alarm_sound`, `license`, `CAMERA-AI-`,
  `Mat ket noi camera`, `app.log`.
- `test_telegram_video_sender_exists`: có hàm `send_telegram_video`; gọi khi
  không có cấu hình / không có file thì trả `False`, không raise.
- `test_main_uses_frame_skip_and_history`: `main.py` có `should_run_detection`,
  `AlertHistory`, `VideoClipRecorder`, `Mat ket noi camera`.

**Thay đổi so với test v2 (có chủ ý, đã ghi trong code):**
- `test_no_person_resets_all` → `test_no_person_grace_then_reset`: v3 giữ
  đồng hồ khi mất dấu ≤ 15 frame, chỉ reset khi mất dấu quá grace. Đây là
  hành vi mới, không phải lỗi.

## 4. Các lỗi tìm được trong lúc test — đã sửa

1. **Check end-to-end của tôi assert sai, không phải lỗi app:** script kiểm tra
   gọi `trigger` ở frame nằm thứ 2 và assert phải thành công, nhưng đợt đó
   đã bị chặn đúng luật cooldown 5 phút (đồng hồ giả đứng yên). Đã sửa script
   chỉ assert lần trigger đầu; app đúng — gửi 3 lần, 1 ảnh, 1 clip, 1 lịch sử.
2. **Hàm `_toggle_theme` viết thừa 2 dòng gán `theme_name` mâu thuẫn** trong
   bản nháp đầu của `app.py`. Đã gọn lại thành 1 dòng đảo sáng/tối.
3. **Lab hết dung lượng `/tmp` (tmpfs 512 MB)** khi cài `opencv-python-headless`
   vào venv trong `/tmp` — cài dở, import lỗi. Đã chuyển sang cài
   `--user --break-system-packages` (user site bị tắt với root nên test chạy
   bằng `PYTHONPATH=$HOME/.local/lib/python3.12/site-packages`). Thư mục
   project không bị ảnh hưởng; venv lỗi đã xoá.
4. **Nút “Test Telegram” cũ không kiểm tra kết quả gửi** (luôn báo thành công).
   v3 kiểm tra giá trị trả về của `send_telegram_message` rồi mới báo.

## 5. Những gì KHÔNG thể test ở lab Linux này

| Chưa test được ở đây | Cần người dùng làm trên Windows |
|---|---|
| Webcam thật + YOLOv8n thật + MediaPipe Pose thật (cần `torch`/`ultralytics`/`mediapipe`, nặng, và camera) | `pip install -r requirements.txt` (có thêm `mediapipe`), chạy `python app.py`, test nằm / cúi nhặt đồ / ra khỏi vùng / ngồi im (xem README.md bảng test v3) |
| Cửa sổ Tkinter thật (lab không có màn hình) | Mở app, kiểm tra video to 640×480 và tự co giãn khi kéo cửa sổ, đổi sáng/tối, kéo chuột vẽ vùng an toàn |
| Gửi Telegram thật: tin + ảnh + clip video (cần token + chat ID thật) | Nhập token/chat ID, bấm Test Telegram, gây 1 cảnh báo thật, kiểm tra điện thoại nhận đủ tin + ảnh + video |
| Nút ack thật trên điện thoại | Gây 1 cảnh báo thật, bấm “✅ Đã nhận”, kiểm tra app dừng gửi |
| Dùng thử 7 ngày / hết hạn (cần chờ 7 ngày thật) | Kiểm tra nhãn “Dùng thử: còn X ngày” ở đầu app; muốn test hết hạn nhanh thì sửa `first_run_date` trong `config.json` về 8 ngày trước rồi mở app lại |
| File `.exe` bằng PyInstaller (chỉ build đúng trên Windows; mediapipe có thể cần `--collect-all mediapipe`) | Làm theo `BUILD_WINDOWS.md` trên máy Windows, test `.exe` trên máy khác chưa cài Python |
| Hiệu năng CPU thật trên laptop i5-6440HQ | Chạy app 10–15 phút, xem CPU/RAM, FPS hiển thị trong app, độ trễ phát hiện (kỳ vọng nhẹ hơn v2 nhờ YOLO mỗi 3 frame) |
| Âm báo trên Windows (`winsound`) | Bật/tắt ô “Âm báo” rồi gây cảnh báo |

## 6. Lưu ý khi nhận bản v3

- **Không đẩy lên GitHub trong lần này** (theo yêu cầu): code chỉ nằm trong
  `~/workspace/camera-ai-commercial/`. Người giữ repo sẽ push sau.
- **Tương thích ngược:** `config.json` cũ (chỉ có khóa v2) vẫn chạy, app tự
  thêm khóa mới. Lần đầu chạy v3, `first_run_date` được điền bằng ngày hôm đó
  và **bắt đầu tính 7 ngày dùng thử ngay** — nếu chỉ muốn test mà chưa muốn
  tính dùng thử, xoá `first_run_date` trong `config.json` sau khi test.
- **Key bản quyền v3 chỉ là demo định dạng:** bất kỳ key nào dạng
  `CAMERA-AI-` + 8 ký tự trở lên cũng được chấp nhận. Đừng bán với cơ chế
  này — cần key riêng từng khách + kiểm tra server (xem `BUILD_WINDOWS.md`).
- **MediaPipe là tuỳ chọn:** nếu `pip install mediapipe` lỗi trên máy khách,
  gỡ dòng `mediapipe` khỏi `requirements.txt`, app vẫn chạy bằng box-only.
- **Clip video gửi Telegram:** Bot API giới hạn file video (thường 50 MB);
  clip 10 giây 640×480 thường chỉ vài MB nên an toàn.
- **Ngưỡng té ngã trong core là 1.0 + Pose** (thay cho 1.2 riêng của app v2):
  nếu thấy vẫn báo nhầm nhiều, tăng `POSE_LYING_ANGLE` lên 70° hoặc tăng
  `fall_time` lên 4–5 giây trong app.
