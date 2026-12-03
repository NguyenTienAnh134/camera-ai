# TEST_REPORT_v17.md — Vòng cải tiến lớn v17: Cry & Help Audio

Ngày: 2026-12-04. Trạng thái: **xong trong lab, CHƯA đẩy lên GitHub**
(phụ huynh đẩy sau khi kiểm tra). Phiên bản: **17.0.0**
(version.py, VERSION.txt, installer/CameraAI.iss — cả 3 đã đổi).

## 1. V17 làm gì (tóm tắt)

Âm thanh từ tính năng "ẩn" (v4: chỉ ghi log) thành **cảnh báo chính thức**,
ngang hàng té ngã / ra khỏi vùng / không cử động:

| Tính năng | Chi tiết |
|---|---|
| Quy tắc kích hoạt mới | Điểm khóc HOẶC kêu cứu vượt ngưỡng **3 cửa sổ 1 giây liên tiếp** (mỗi cửa sổ ~0,96 giây = 1 patch YAMNet). 2 loại đếm riêng, loại nào đủ 3 cửa sổ trước thì báo loại đó. Sau khi báo, phải hạ xuống dưới ngưỡng rồi mới báo lại được (re-arm) — tiếng khóc kéo dài không spam |
| Ngưỡng riêng | `audio_cry_threshold` / `audio_help_threshold`, mặc định **0,5** mỗi loại; chỉnh trong Cài đặt > Âm thanh. Config cũ chỉ có `audio_threshold` thì 2 khóa mới kế thừa giá trị đó (giữ cách chỉnh của user) |
| Clip âm thanh kèm theo | Khi báo, app lưu clip **2–3 giây** (`alerts/audio_<kind>_*.wav`, 16 kHz mono) và gửi kèm **dạng voice** qua Telegram (1 lần, như video). Không có clip (clip_seconds=0 / ghi lỗi) thì chỉ gửi text + ảnh như cũ |
| Hợp đồng cảnh báo giữ nguyên | Dùng AlertManager v15 (3 lần / 5 phút / ack, không gắn người cụ thể — track_id=None). Leo thang người thứ 2 sau 5 phút không ack vẫn chạy như các loại khác |
| Đồng hồ mức ồn | Thẻ Trạng thái có thanh mức ồn + dòng "Âm thanh: đang nghe • mức ồn: thấp/vừa/cao", cập nhật **1 lần/giây** |
| Chip lọc "Âm thanh" | Lịch sử cảnh báo có chip riêng (cry/help/audio); nhãn mới: "Tiếng khóc em bé" / "Tiếng kêu cứu" |
| Nút bật | Cài đặt > Âm thanh: "🎤 Nghe tiếng khóc / kêu cứu" (mặc định **TẮT**) + 3 ô nhập ngưỡng/clip |
| Sao lưu | 3 khóa mới đã có trong `settings_backup.KNOWN_KEYS` |

## 2. File thay đổi (đẩy lên GitHub)

- Gốc: `app.py`, `audio_alert.py`, `camera_ai_core.py` (thêm kind `"help"`
  vào AlertManager), `telegram_alert.py` (`send_telegram_voice` +
  `send_alert_async(voice_path=...)`), `history_tools.py` (chip "Âm thanh"),
  `settings_backup.py`, `config.example.json`, `version.py`, `VERSION.txt`,
  `README.md`, `TEST_REPORT_v17.md`.
- `installer/CameraAI.iss` (chỉ đổi số phiên bản 16.0.0 → 17.0.0).
- `tests/test_audio_v17.py` (mới, 36 test), `tests/test_alerts_v15.py`
  (sửa marker test cho chữ ký `_trigger_alert` mới — xem §5).
- **KHÔNG đẩy:** `smoke_v17.png` (ảnh chạy thử, chỉ để xem), `config.json`,
  `telegram_config.py`, `yolov8n.pt`, `app.log`. Không tạo `config.json`
  hay `alerts/` trong workspace.

## 3. Kết quả kiểm tra trong lab

| Kiểm tra | Kết quả |
|---|---|
| `py_compile` toàn bộ `.py` | OK |
| Suite đầy đủ headless | **366 test OK (skipped=16)** — trước v17 là 330, +36 test mới |
| Suite đầy đủ dưới Xvfb + CustomTkinter 5.2.2 | **366 test OK (skipped=4)** |
| Smoke Xvfb 1366×768 (`/tmp/smoke_v17.py`, 17 kiểm tra) | **SMOKE_V17_OK** — cửa sổ 1280×688, v17.0.0, video 203 px, âm thanh tắt mặc định, clip .wav 3 giây ghi được (96.044 byte), cảnh báo khóc gửi đủ 3 lần với text "tiếng khóc em bé (điểm YAMNet 0.75)", chip "Âm thanh" hiện mục khóc / chip "Té ngã" ẩn mục khóc, đồng hồ mức ồn hiện "mức ồn: vừa", cảnh báo kêu cứu kind=help gửi được, **0 lỗi callback Tk** |
| Ảnh chạy thử | `smoke_v17.png` (không đẩy): header v17.0.0, 6 chip lọc có "Âm thanh", lịch sử có 2 dòng cry/help |

## 4. ⚠️ Ngưỡng 0,5 là mức BẢO THỦ — đọc kỹ trước khi test trên Windows

Softmax của YAMNet **bị phân tán** (ghi chú gốc trong `audio_alert.py`
từ v4: ngưỡng phải thấp ~0,05–0,08). Ngưỡng mặc định 0,5 theo đúng yêu
cầu vòng v17, nhưng **tiếng khóc thật có thể chỉ đạt điểm 0,1–0,3**
và sẽ không kích hoạt ở 0,5. Đây là rủi ro đã biết, không phải lỗi code:

- Dòng cảnh báo luôn ghi điểm YAMNet (ví dụ "điểm YAMNet 0.22") để
  user căn chỉnh.
- Nếu trên Windows bật âm thanh mà **không bao giờ báo**: hạ ngưỡng
  khóc/kêu cứu xuống **0,1–0,2** trong Cài đặt > Âm thanh rồi thử lại.
- Nếu báo nhầm quá nhiều (TV, tiếng cười): tăng ngưỡng lên.
- Hướng dẫn này đã ghi trong `audio_alert.py`, `app.py` (mục Âm thanh)
  và `README.md`.

## 5. Sửa trong lúc làm v17

1. **3 test mới viết sai, không phải lỗi app:** 2 test assert text
   "Tiếng khóc em bé" (viết hoa) trong khi app dùng chữ thường như các
   cảnh báo khác ("tiếng khóc em bé"); 1 test hiểu sai "liên tiếp"
   (1 cửa sổ kêu cứu xen giữa làm đứt chuỗi khóc — đúng hành vi).
   Đã sửa test.
2. **Marker test v15 hỏng:** `test_app_trigger_alert_takes_track_id`
   assert đúng từng ký tự chữ ký `_trigger_alert` (2 dòng, có
   `count=True`); v17 thêm tham số `voice_path` thành 3 dòng. Đã cập
   nhật marker test (cùng cách sửa như v16).
3. **README nói sai về riêng tư:** câu "Âm thanh chỉ phân loại trên
   máy, không ghi file, không gửi đi" (v4) không còn đúng — v17 lưu
   clip 2–3 giây và gửi voice khi báo động. Đã sửa README + ghi chú
   trong `audio_alert.py` / mục Âm thanh: **bình thường (không báo)
   thì không ghi file nào**; chỉ khi báo mới lưu clip làm bằng chứng.
4. **Phiên bản:** tăng 16.0.0 → 17.0.0 ở cả 3 chỗ (version.py,
   VERSION.txt, installer/CameraAI.iss).

## 6. Chưa kiểm chứng được trong lab — user test trên Windows

Lab không có mic, sounddevice, tensorflow-hub, YAMNet, Telegram thật.
Các bước test trên máy Windows (sau `git pull` + `pip install -r requirements.txt`):

1. **Cài thêm (chỉ khi muốn bật âm thanh):**
   ```cmd
   pip install tensorflow-hub sounddevice
   ```
   Lần đầu chạy, model YAMNet tải về từ TensorFlow Hub (cần mạng).
   **tensorflow-hub KHÔNG đóng gói trong file .exe** (quá nặng).
2. **Bật mic trong Windows:** Cài đặt > Quyền riêng tư > Micro >
   cho phép Camera AI / Python dùng mic. Nếu không bật, mic sẽ im
   lặng dù đã bật trong app.
3. **Bật trong app:** Cài đặt > Âm thanh > bật "🎤 Nghe tiếng khóc /
   kêu cứu" > Lưu cài đặt > bấm MỞ CAMERA. Thẻ Trạng thái phải hiện
   "Âm thanh: đang nghe • mức ồn: ..." và thanh mức ồn nhảy khi có
   tiếng động.
4. **Test khóc:** mở video/đoạn ghi tiếng trẻ khóc to (hoặc trẻ khóc
   thật) liên tục **3 giây** trước mic → nhận cảnh báo "tiếng khóc
   em bé" **3 lần**, kèm **voice 2–3 giây** nghe được tiếng khóc.
   Nếu không báo: xem điểm YAMNet trong text cảnh báo / log, hạ
   ngưỡng xuống 0,1–0,2 rồi thử lại (xem §4).
5. **Test kêu cứu:** hét to "cứu!" / "cứu với!" liên tục 3 giây →
   nhận cảnh báo "tiếng kêu cứu" kèm voice.
6. **Mic thiếu:** tắt mic trong Quyền riêng tư > Micro (hoặc rút mic
   USB) rồi bấm MỞ CAMERA → app vẫn chạy bình thường, thẻ Trạng
   thái báo "Âm thanh: tắt (lỗi...)", không hiện lỗi lặp lại.
7. **Tắt âm thanh:** tắt ô "Nghe tiếng khóc / kêu cứu" → không còn
   cảnh báo âm thanh, các tính năng video chạy bình thường.
8. **Lịch sử:** bấm chip "Âm thanh" trong Lịch sử cảnh báo → chỉ hiện
   mục khóc/kêu cứu; bấm "Té ngã" → các mục âm thanh bị ẩn.

## 7. Ghi chú khác

- `CryDetector` cũ (v4: kéo dài 2,5 giây + cooldown 60 giây) vẫn giữ
  nguyên trong `audio_alert.py` để tương thích (test cũ vẫn pass);
  app v17 dùng `AudioEventDetector` mới.
- `AudioMonitor._process_chunk` không cần numpy (dùng `array`) để
  test headless được; đường chạy thật (`load_yamnet`) vẫn dùng numpy
  như cũ.
- Clip âm thanh lưu trong `alerts/` (đã có trong `.gitignore`, không
  bao giờ đẩy lên GitHub).
- Không đổi ngưỡng video (fall aspect, góc Pose, MOVE_THRESHOLD,
  thời gian), không đổi số lần cảnh báo (3× / 5 phút / ack).
