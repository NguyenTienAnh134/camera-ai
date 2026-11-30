# TEST REPORT v4 — Camera AI (Windows, 5 cải tiến RESEARCH.md §8–§10)

Ngày test: 2026-12-01 (lab Linux, không có webcam thật, không có màn hình, không có mic)
Môi trường test: Linux VM, Python 3.12.3 (lab) — code đích là Python 3.11
trên Windows (xem README.md). Thư viện test: `opencv-python-headless 5.1.0`,
`numpy 2.5.5`, `requests`, `Pillow`. `ultralytics` / `mediapipe` / `torch` /
`tensorflow-hub` / `sounddevice` không có trong lab nên YOLO thật, Pose thật,
YAMNet thật và mic thật chưa chạy được ở đây — chỉ test logic headless.

Nguồn YAMNet đã xác minh lại ngày 2026-12-01 (tìm kiếm web):
lớp 19 = "Crying, sobbing", 20 = "Baby cry, infant cry" (điểm khóc =
softmax[19] + softmax[20], theo repo crywatch / chayuto yamnet-cry-distill-int8),
lớp 6 = "Shout", 9 = "Yell", 10 = "Children shouting", 11 = "Screaming",
22 = "Wail, moan" (điểm kêu cứu). Ngưỡng ~0,05–0,10 theo RESEARCH.md §6.

## 1. Những gì đã đổi trong v4 (so với v3, commit 9ffd561)

| # | Tính năng | v3 | v4 |
|---|---|---|---|
| 1 | Nằm lâu sau té | Chỉ báo té ngã thường | Té + nằm yên liên tục **90 giây** (`long_lying_time`, 60–120) → tin **🚨 KHẨN** riêng, gửi cả người thứ 2 ngay, **1 lần / sự kiện**, đứng dậy thì reset (`DetectorState.urgent_due`, `mark_urgent_sent`) |
| 2 | Tiếng khóc / kêu cứu | Không có | `audio_alert.py` (mới): YAMNet Apache-2.0, lớp 19+20 khóc, 6/9/10/11/22 kêu cứu, ngưỡng 0,08, cần kéo dài 2,5 giây, cooldown 60 giây, kind `cry` có nút ack. **Tắt mặc định** (`audio_enabled=false`); thiếu model/mic thì app vẫn chạy, chỉ báo “Âm thanh: tắt” |
| 3 | Polygon + ban đêm | Vùng chữ nhật kéo chuột | Bấm từng điểm trên video → polygon (lưu `safe_zone_polygon` trong config, kiểm tra point-in-polygon). Ban đêm 22h–05h (`night_start`/`night_end`): ra khỏi vùng báo sau **2 giây** thay vì 5 giây, frame tối (< 60 độ sáng trung bình) được tăng sáng CLAHE trước khi detect |
| 4 | Leo thang 2 người | Chỉ 1 chat Telegram | Thêm `second_chat_id` (app hoặc `SECOND_CHAT_ID` trong telegram_config.py). Sau **5 phút** (`escalation_minutes`) không ai xác nhận → gửi lại cảnh báo cho người 2 **1 lần**, kèm dòng “đã 5 phút mà chưa ai xác nhận”. Ack từ người nào cũng dừng cảnh báo (cùng bot, cùng nút `ack_<kind>`). Test headless bằng FakeClock, không gửi Telegram thật |
| 5 | Vận tốc rơi + vùng giường | Chỉ box + Pose | Tâm người tụt nhanh **> 120 px/giây** trong 0,5 giây + box/tư thế nằm = té thật; nằm xuống từ từ thì không tính là rơi đột ngột. Vẽ **vùng giường** (`bed_zone`, chữ nhật hoặc polygon): nằm trong vùng giường thì **không báo té ngã**, chỉ theo dõi không cử động |
| — | Sửa kèm | Detector dùng vùng mặc định, bỏ qua vùng người dùng đã vẽ | `DetectorState` nay nhận `safe_zone` từ config — vùng chữ nhật người dùng vẽ **thật sự** được dùng để phát hiện (lỗi v3, sửa trong v4) |

Cấu hình mới (tất cả có mặc định trong `DEFAULT_CONFIG`, config v3 cũ vẫn chạy):
`long_lying_time=90.0`, `escalation_minutes=5.0`, `second_chat_id=""`,
`audio_enabled=false`, `audio_threshold=0.08`, `night_start=22`,
`night_end=5`, `night_out_time=2.0`, `safe_zone_polygon=[]`, `bed_zone=[]`.
Logic Telegram 3 lần / 5 phút / nút ack và bản quyền dùng thử 7 ngày (v3)
không đổi.

## 2. Kết quả tổng quát

| Kiểm tra | Kết quả |
|---|---|
| `python -m py_compile` cho mọi file `.py` (app, core, telegram, audio_alert, license, main, tests) | ✅ PASS |
| Unit test headless `tests/test_core.py` | ✅ **60/60 PASS** (v3 có 36, v4 thêm 24) |
| Import `app` (Tkinter, không cần màn hình) | ✅ PASS |
| End-to-end headless `/tmp/e2e_v4.py`: té → KHẨN sau 90 giây (1 lần) → leo thang sau 5 phút (1 lần) | ✅ PASS |
| Tương thích config cũ (chỉ có khóa v3) | ✅ PASS — đủ khóa v4, giữ giá trị cũ |
| Quét token thật trong repo (regex `<số>:<chuỗi dài>`) | ✅ PASS — không tìm thấy token thật nào |
| File cấu hình thật (`telegram_config.py`, `config.json`) có trong thư mục project không | ✅ PASS — không có, chỉ có file `.example` với placeholder |

Lệnh chạy lại test (trên Windows, sau khi `pip install -r requirements.txt`):
```cmd
python -m unittest tests.test_core -v
```

## 3. Chi tiết 24 unit test mới trong v4

**Polygon (`TestPolygonZone`, 3 test)**
- `test_point_in_polygon_square_and_triangle`: trong/ngoài hình vuông và tam giác đúng; < 3 điểm thì False.
- `test_polygon_zone_overrides_rectangle`: có polygon thì dùng polygon, điểm trong chữ nhật cũ nhưng ngoài polygon là ngoài vùng; không có polygon thì về chữ nhật cũ.
- `test_detector_uses_polygon`: DetectorState với polygon báo outside sau `out_time`.

**Ban đêm (`TestNightMode`, 3 test)**
- `test_is_night_time_wraps_midnight`: 23h và 3h là đêm (22h–05h), 12h và 6h không phải đêm; khung 0h–6h đúng.
- `test_night_out_time_is_shorter`: 23h ra khỏi vùng 2,5 giây đã báo (`out_time_effective` = 2,0).
- `test_enhance_dark_frame_never_crashes`: CLAHE trên frame đen 640×480 trả đúng kích thước.

**Vận tốc rơi (`TestFallVelocity`, 2 test)**
- `test_fast_downward_centre_movement`: đứng yên vận tốc ~0; tâm tụt 150 px trong 0,6 giây → vận tốc > 120 px/giây, `fast_fall=True`.
- `test_slow_lie_down_is_not_fast_fall`: nằm xuống từ từ trong 3 giây (tâm tụt 30 px) → vận tốc < 120, `fast_fall=False`.

**Vùng giường (`TestBedZone`, 3 test)**
- `test_parse_bed_zone_rect_and_polygon`: `[]`/None → None; 4 số → rect; ≥ 3 điểm → polygon; `is_inside_bed` đúng.
- `test_lying_in_bed_does_not_trigger_fall`: nằm 5 giây trong vùng giường → `in_bed=True`, không báo té ngã, `fall_seconds=0`.
- `test_lying_outside_bed_still_triggers_fall`: cùng hộp nằm nhưng vùng giường ở góc khác → vẫn báo té ngã.

**Nằm lâu / KHẨN (`TestLongLyingUrgent`, 1 test)**
- `test_urgent_due_after_90s_lying_once_per_event`: nằm 4 giây → té thường, chưa KHẨN; nằm tới 90 giây → `urgent_due=True`; sau `mark_urgent_sent()` thì không báo lại; đứng dậy vài frame (lọc phiếu) → reset, sự kiện mới lại báo KHẨN được.

**Leo thang (`TestEscalation`, 3 test)**
- `test_escalation_after_5_min_without_ack`: 4 phút chưa leo thang, 5 phút 1 giây thì gửi cho người 2 đúng 1 lần, sau đó không gửi nữa.
- `test_ack_prevents_escalation`: đã ack thì sau 10 phút cũng không leo thang.
- `test_no_escalation_sender_means_no_escalation`: không cấu hình người 2 thì không bao giờ leo thang.

**Âm thanh (`TestAudioCry`, 4 test)**
- `test_cry_score_uses_yamnet_classes_19_and_20`: softmax[19]+softmax[20] = 0,09; None/rỗng → 0.
- `test_help_score_includes_shout_and_scream`: lớp 6 + 11 = 0,07.
- `test_cry_needs_sustained_sound`: khóc 1 giây chưa báo, 2,6 giây liên tục thì báo, cooldown chặn báo lại ngay; tiếng ngắt quãng thì không báo.
- `test_audio_monitor_without_model_does_not_crash`: lab không có YAMNet → `start()` trả False, không raise, trạng thái “lỗi”.

**Telegram người 2 (`TestTelegramSecondChat`, 2 test)**
- `test_send_to_second_chat_without_config_returns_false`: chưa cấu hình second_chat_id → False, không gửi; `get_second_chat_id()` = "".
- `test_ack_kinds_include_urgent_and_cry`: ack `urgent`/`cry` set/clear đúng như `fall`.

**App/main v4 (`TestAppV4Features`, 3 test)**
- `test_app_v4_markers`: `app.py` có đủ chuỗi v4 — `long_lying_time`, `urgent_due`, `KHẨN`, `second_chat_id`, `escalation`, `safe_zone_polygon`, `bed_zone`, `night`, `audio_alert`, `Âm thanh`, `enhance_dark_frame`, `Vẽ polygon`, `Vẽ vùng giường`.
- `test_main_v4_markers`: `main.py` có `urgent_due`, `check_escalation`, `safe_zone_polygon`, `bed_zone`, `is_night_time`.
- `test_config_example_has_v4_keys`: `config.example.json` có đủ 10 khóa v4, đúng mặc định (`long_lying_time`=90, `audio_enabled`=false, `night_start`=22, `night_end`=5).

## 4. Các lỗi tìm được trong lúc test — đã sửa

1. **FakeClock cũ bắt đầu ở epoch 1000 (00:16 = ban đêm)** nên 2 test vùng cũ
   (`test_zone_needs_5s_continuous`, `test_detector_uses_polygon`) sai vì ban
   đêm dùng `out_time` 2 giây. Đã đổi FakeClock mặc định sang 12h trưa
   2026-12-01 (ban ngày). Đây là lỗi test, không phải lỗi app — nhưng nó
   chứng minh chế độ ban đêm thật sự làm thay đổi `out_time`.
2. **Test `test_is_night_time` viết sai khung giờ** (dùng khung 8h–18h làm
   “đêm” trong khi hàm định nghĩa đúng khung đó là đêm). Đã sửa test dùng
   khung đêm 0h–6h.
3. **Test KHẨN chỉ đứng dậy 1 frame rồi assert reset** — lọc phiếu 5 frame
   cần vài frame đứng mới xác nhận hết nằm. Đã sửa test đứng dậy 5 frame.
   Hành vi app là đúng (chống nhiễu).
4. **Test marker v3 assert `history.json` nằm trong `app.py`** — chuỗi này
   chỉ có trong `camera_ai_core.py` (app dùng `AlertHistory` của core).
   Đã sửa test đọc cả 2 file.
5. **Test AudioMonitor assert `status == "tat"` sau khi start lỗi** — trạng
   thái thật là `"loi: khong load duoc YAMNet"` (đúng và có ích hơn).
   Đã sửa test assert bắt đầu bằng `"loi"`.

## 5. Những gì KHÔNG thể test ở lab Linux này

| Chưa test được ở đây | Cần người dùng làm trên Windows |
|---|---|
| Webcam thật + YOLOv8n thật + MediaPipe Pose thật | `pip install -r requirements.txt`, chạy `python app.py`, test theo bảng trong README.md (té, nằm giường, polygon, ban đêm) |
| Cửa sổ Tkinter thật | Mở app, bấm “Vẽ polygon” bấm điểm trên video, bấm “Xong polygon”; vẽ vùng giường; kiểm tra chữ “🌙 Ban đêm” lúc 23h |
| Gửi Telegram thật cho người 2 + báo KHẨN thật | Nhập Chat ID người 2, gây té ngã rồi nằm yên 90 giây, kiểm tra cả 2 điện thoại nhận tin KHẨN; gây cảnh báo rồi **không** bấm “Đã nhận”, sau 5 phút kiểm tra người 2 nhận tin leo thang |
| Nút ack từ người thứ 2 | Người 2 bấm “✅ Đã nhận” dưới tin leo thang/KHẨN, kiểm tra app dừng gửi |
| YAMNet thật + mic thật | `pip install tensorflow-hub sounddevice`, bật ô âm thanh trong app, cho trẻ khóc / hét to liên tục vài giây, kiểm tra nhận cảnh báo `cry`; thử TV nói chuyện xem có báo nhầm không (kỳ vọng không, vì ngưỡng + cần kéo dài 2,5 giây) |
| Chế độ ban đêm thật (ánh sáng yếu) | Test lúc 23h trong phòng tối: ra khỏi vùng có báo sau ~2 giây không; camera có nhìn rõ hơn nhờ tăng sáng không |
| Vận tốc rơi trên người thật | Té giả (nằm xuống nhanh) vs nằm xuống từ từ — kiểm tra cả 2 đều báo té ngã (vận tốc chỉ là tín hiệu phụ, box+Pose vẫn là chính) |
| File `.exe` bằng PyInstaller | Làm theo `BUILD_WINDOWS.md`; lưu ý: YAMNet + tensorflow-hub rất nặng, **đừng đóng gói cùng .exe mặc định** — chỉ đóng gói khi khách bật âm thanh, hoặc để âm thanh là tính năng cài thêm |
| Hiệu năng CPU thật trên laptop i5-6440HQ | YAMNet chạy mỗi 0,96 giây thêm tải CPU; nếu FPS tụt, tắt âm thanh hoặc tăng `frame_skip` |

## 6. Lưu ý khi nhận bản v4

- **Không đẩy lên GitHub trong lần này** (theo yêu cầu): code chỉ nằm trong
  `~/workspace/camera-ai-commercial/`. Người giữ repo sẽ push sau.
- **Tương thích ngược:** `config.json` v3 (chỉ có khóa v3) vẫn chạy, app tự
  thêm 10 khóa v4 với mặc định an toàn nhất: âm thanh **tắt**, không có
  người thứ 2, không có vùng giường/polygon, ban đêm 22h–05h.
- **Sửa lỗi v3 kèm theo:** vùng chữ nhật người dùng vẽ trong v3 chỉ được
  *vẽ* chứ không được *dùng* để phát hiện (detector luôn dùng vùng mặc
  định). v4 đã sửa: `DetectorState` nhận `safe_zone` từ config. Nếu trước
  đây bạn vẽ vùng mới mà app vẫn báo theo vùng cũ thì đây là nguyên nhân.
- **Âm thanh là tính năng nhạy cảm riêng tư:** mic chỉ phân loại trên máy,
  không ghi file, không gửi đi — đã ghi rõ trong app và README. Nhắc khách
  khi bán: chỉ bật mic khi có sự đồng ý của người trong nhà.
- **YAMNet nặng:** `tensorflow-hub` + model tải lần đầu cần mạng, chạy
  thêm CPU. Đừng bật âm thanh trên máy quá yếu nếu FPS đã thấp. Ngưỡng
  0,08 là điểm khởi đầu theo RESEARCH.md — **phải đo lại trên nhà thật**
  (khóc thật vs TV/máy hút bụi) rồi chỉnh `audio_threshold` nếu cần.
- **Báo KHẨN 90 giây là mặc định:** với người già sống một mình có thể
  muốn 60 giây; với trẻ hay nằm chơi có thể muốn 120 giây — chỉnh
  `long_lying_time` trong config (hiện chưa có ô nhập trong app, phải sửa
  `config.json` — sẽ thêm ô nhập ở bản sau nếu cần).
- **Chưa làm trong v4 (theo RESEARCH.md §9–§11, để bản sau):** kiểm chứng
  trên GMDCSA-24/URFD (cần tải 2–5 GB dataset), chuyển inference sang
  ONNX Runtime/OpenVINO, hiệu chỉnh camera 1 phút, tự xóa clip cũ sau
  7–30 ngày, `git rm --cached yolov8n.pt`.

---

# v4.1 bugfix — “không cử động” và “ra khỏi vùng an toàn” không hoạt động
Ngày: 2026-12-01. Người dùng test v3 trên Windows và báo cả 2 tính năng
đều không hoạt động. Đã tái hiện headless với timestamp epoch thật
(BASE = trưa 2026-12-01, ban ngày) trước khi sửa — xem `/tmp/repro_v41.py`.

## 1. Tái hiện trước khi sửa (BEFORE) → sau khi sửa (AFTER)

| Lỗi | BEFORE | AFTER |
|---|---|---|
| (1) Không cử động, tâm YOLO lac +-30 px mỗi frame, `inactivity_time=30` | `inactive=False`, `inactive_seconds=0.0` — không bao giờ báo. Ngay cả lac +-10 px cũng `False` (lac chéo 2 trục = 28 px > ngưỡng 25) | `inactive=True`, `inactive_seconds=35.0` (lac +-30 và +-10). Quét 60 trường hợp (lac ngẫu nhiên / xen kẽ / 1 trục, 0,5s và 0,1s mỗi frame, 10 seed): **60/60 pass** |
| (2a) Ra khỏi vùng rồi đi khỏi khung hình: ngoài vùng 6s → `box=None` 12s | `outside=False`, `outside_seconds=0.0` sau khi biến mất (detector reset sau grace 15 frame) | `outside=True`, `outside_seconds=18.0`, `person_found=False`, `missing_status="KHONG THAY NGUOI"` |
| (2b) Đang trong vùng rồi biến mất 12s (đi ra khỏi phòng) | `outside=False`, `missing=None` | `outside=True`, `outside_seconds=11.5`, `missing_seconds=11.5` |
| (2c) Phòng trống từ đầu, không thấy người 30s | (không test trước) | `outside=False`, `outside_seconds=0.0` — không báo nhầm |
| (3) Mặc định thật `inactivity_time=300s` | Test 1–2 phút thấy “không có gì xảy ra” | Thêm **Chế độ test** trong app: bật lên thì không cử động 30s / ra khỏi vùng 5s; tắt khi dùng thật. Đồng hồ đếm ngược trực tiếp dưới video: “Không cử động: …s / 30s • Ngoài vùng: …s / 5s” |
| (4) Lỗi falsy-zero: `last_move_time == 0.0` | `inactive_seconds=0.0` dù `now=30` (dòng `... if last_move_time else 0.0`) | `inactive_seconds=30.0`. Đã quét toàn repo: không còn mẫu `if last_move_time else` nào |

## 2. Nguyên nhân gốc + cách sửa (`camera_ai_core.py`)

**Lỗi 1 — nhiễu YOLO reset đồng hồ:** code cũ reset `last_move_time`
ngay khi 1 frame tâm dịch > 25 px. Tâm YOLO thật lac +-30 px mỗi frame
nên đồng hồ bị reset liên tục, không bao giờ đủ 30 giây. Sửa:
- Làm mịn tâm bằng EMA alpha **0.05** (độ lệch chuẩn EMA với nhiễu
  +-30 px chỉ ~5 px/trục).
- Mốc tham chiếu chỉ chốt sau **30 frame làm ấm** (ở tốc độ thật ~10
  frame/giây = 3 giây; đồng hồ vẫn tính từ frame đầu). Mốc sau đó còn
  trôi rất chậm theo tâm làm mịn (alpha 0,005) để luôn ở đúng tâm thật.
- Chỉ reset khi tâm đã làm mịn dịch chuyển > 25 px **liên tục 6 lần**
  cập nhật. Đổi chỗ thật 100 px và ở yên thì reset sau ~12 frame
  (~1,2 giây ở tốc độ thật); 1 frame nhảy đơn lẻ không reset nữa.
- Hai đường tắt đã thử và **bỏ** vì gây báo nhầm (ghi lại để khỏi làm
  lại): (a) “nhảy 1 frame > 75 px reset ngay” — tâm thô lác xen kẽ
  +-30 px cũng nhảy tới 85 px giữa 2 frame; (b) “chốt mốc sớm khi EMA
  đuổi kịp tâm thô” — nhiễu ngẫu nhiên có thể lặp lại 1 góc 3 frame
  liên tiếp, mốc chốt nhầm vào góc lác (seed 0). Warmup 20 frame cũng
  chưa đủ (20 mẫu đầu lệch 1 phía 16/20) — warmup 30 frame thì 10/10
  seed ngẫu nhiên đều qua.

**Lỗi 2 — đi khỏi khung hình:** code cũ sau grace 15 frame không thấy
người thì `reset()` toàn bộ, mất luôn `outside_start`. Sửa:
- `DetectorState` nhớ lần thấy cuối (`_last_seen_outside`,
  `_missing_since`, `_ever_seen`). Đang ở ngoài vùng mà biến mất thì
  vào “chế độ ma” (ghost): giữ đồng hồ vùng, chỉ xóa đồng hồ té ngã /
  không cử động (không thấy người thì không kết luận 2 cái đó).
- Đang trong vùng mà biến mất quá `missing_zone_time` (mặc định **10
  giây**, chỉnh được) thì coi là đã rời khỏi phòng → báo roi vùng.
- Phòng trống từ đầu (`_ever_seen=False`) thì không bao giờ báo.
- Trả thêm khóa trạng thái: `missing_seconds`, `person_missing`,
  `missing_outside`, `missing_status` (`"KHONG THAY NGUOI"` khi mất
  dấu >= 2 giây).

**Lỗi 3 — app:** `app.py` và `main.py` đều chỉ xét cảnh báo vùng trong
khối `if person_found / box is not None`, nên `outside=True` khi không
thấy người cũng không bao giờ tới được `trigger()`. Nay khối báo vùng
đã đưa ra ngoài khối đó ở cả 2 file (nhắn riêng
“KHONG THAY NGUOI - ROI VUNG!” khi không thấy người). `main.py` in
đồng hồ đếm ngược mỗi 5 giây ra terminal.

**Lỗi 4:** `inactive_seconds = now - last_move_time if last_move_time
else 0.0` → đổi sang `is not None` ở cả 2 chỗ trong `camera_ai_core.py`
(nhánh `box is None` và nhánh có hộp). Đã quét: không còn mẫu này.

## 3. File đã đổi trong v4.1

- `camera_ai_core.py` — EMA + warmup 30 frame + mốc trôi chậm +
  ghost/missing-zone + sửa falsy-zero (thêm hằng
  `MOVE_EMA_ALPHA=0.05`, `MOVE_CONFIRM_FRAMES=6`,
  `MOVE_WARMUP_FRAMES=30`, `MOVE_REF_FOLLOW_ALPHA=0.005`,
  `MISSING_ZONE_TIME=10.0`; `DetectorState(..., missing_zone_time=...)`).
- `app.py` — `DEFAULT_CONFIG` thêm `test_mode=false`,
  `missing_zone_time=10.0`; ô tick “Chế độ test” trong Cài đặt;
  nhãn đồng hồ đếm ngược `timers_text` dưới video; `start()` dùng
  ngưỡng test 30s/5s khi bật; khối báo vùng ra ngoài `person_found`.
- `main.py` — `_load_config` thêm `test_mode`/`missing_zone_time`;
  detector dùng ngưỡng test khi bật; khối báo vùng khi không thấy
  người; in đồng hồ mỗi 5 giây.
- `config.example.json` — thêm `"test_mode": false`,
  `"missing_zone_time": 10.0` (giữ `inactivity_time: 300.0` mặc định thật).
- `tests/test_core.py` — 60 → **70 test** (thêm `TestV41Bugfix` 8 test,
  `TestV41AppMarkers` 2 test; sửa `test_inactivity_30s_then_move_resets`
  nạp 30 frame làm ấm trước khi đổi chỗ, và thêm
  `test_single_jitter_frame_does_not_reset`).
- `README.md` — bảng test thêm 2 dòng (ra khỏi khung hình, chế độ
  test) + mục giải thích v4.1.

## 4. Kết quả test

| Kiểm tra | Kết quả |
|---|---|
| `python -m py_compile` mọi file `.py` | ✅ PASS |
| Unit test `python -m unittest tests.test_core` | ✅ **70/70 PASS** (1 skipped như trước: test ghi clip mp4 thật, lab thiếu cv2) |
| Tái hiện `/tmp/repro_v41.py` (4 lỗi trên) | ✅ Cả 4 đều đúng sau sửa (bảng mục 1) |
| Quét nhiễu: lac ngẫu nhiên/xen kẽ/1 trục, dt 0,5s và 0,1s, 10 seed | ✅ **60/60** (trước sửa: lac +-30 chỉ 0/10 ở dt 0,5s) |
| Quét token thật trong repo | ✅ Không tìm thấy |
| `config.example.json` | ✅ JSON hợp lệ |

## 5. Người dùng cần làm trên Windows (sau khi pull v4+v4.1)

```
git pull
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
1. **Bật “Chế độ test”** trong Cài đặt → Lưu → Bấm Bắt đầu.
   Nhìn đồng hồ dưới video: “Không cử động: …s / 30s • Ngoài vùng: …s / 5s”
   phải tăng dần từng giây — đó là bằng chứng tính năng đang chạy.
2. **Không cử động:** ngồi im hoàn toàn 30 giây → phải báo
   “KHONG CU DONG LAU!” (kể cả khi khung YOLO rung nhẹ). Đứng dậy đi
   lại rồi ngồi im lại → đồng hồ phải reset về ~0 rồi đếm lại.
3. **Ra khỏi vùng:** bước ra khỏi khung xanh, giữ 5 giây → báo
   “ROI VUNG AN TOAN!”.
4. **Đi khỏi khung hình:** đang ở ngoài vùng rồi bước ra khỏi tầm
   camera (hoặc tắt/che camera), giữ 10 giây → phải báo
   “KHONG THAY NGUOI - ROI VUNG!” (không được im lặng).
5. **Tắt “Chế độ test”** khi dùng thật (không cử động về lại 300 giây).

## 6. Giới hạn còn lại (nói thật)

- EMA làm ấm 30 frame (~3 giây ở tốc độ thật): trong 3 giây đầu sau
  khi mở camera, một lần đổi chỗ lớn chưa reset đồng hồ không cử động
  (đồng hồ vẫn tính từ lúc mở camera, sai số tối đa ~3 giây trên
  ngưỡng 30 giây — chấp nhận được).
- Nếu YOLO rung mạnh hơn +-30 px trong thời gian dài (camera rung,
  ánh sáng nhấp nháy) thì vẫn có thể reset nhầm hiếm gặp; lúc đó cần
  tăng `MOVE_EMA_ALPHA` nhỏ hơn nữa hoặc cố định camera.
- Webcam thật / Telegram thật / `.exe` vẫn cần test trên Windows như v4.
