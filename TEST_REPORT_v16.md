# TEST REPORT — Camera AI v16 (Family Care Dashboard)

Ngày: 2026-12-04. Phiên bản: **16.0.0** (version.py, VERSION.txt,
installer/CameraAI.iss — cả 3 chỗ).

## 1. Vấn đề v16 giải quyết

Từ v3 đến v15 app chỉ "báo khi có sự cố": té ngã, ra khỏi vùng,
không cử động. Gia đình không biết cả ngày người thân sinh hoạt
ra sao — vận động nhiều hay ngồi yên cả ngày, đêm qua ngủ được
mấy giờ, tuần này có tệ hơn tuần trước không. v16 biến app thành
"bức tranh hàng ngày": theo dõi hoạt động theo phút, theo dõi giấc
ngủ ban đêm, thẻ "Hôm nay" trong app và báo cáo tuần qua Telegram.

## 2. Thay đổi

### 2.1 Theo dõi hoạt động (mới: activity.py)
- `ActivityStore` — kho JSON nhỏ `alerts/activity.json` (thư mục dữ
  liệu của user, `.gitignore` đã có `alerts/`, không bao giờ lên
  GitHub). Ghi kiểu atomic (file tạm + `os.replace`), đọc file hỏng
  thì dùng dữ liệu trống thay vì crash app, thread-safe (khóa) vì
  worker loop ghi từ luồng camera, UI đọc từ luồng chính.
- `record_minute(day, camera, state)` — 1 phút giám sát = 1 dòng:
  `"active"` (thấy người, cử động trong 60 giây gần nhất),
  `"inactive"` (thấy người, không cử động ≥ 60 giây),
  `"absent"` (không thấy người). Ghi theo từng camera + tổng cả ngày;
  mỗi phút giám sát cũng là 1 phút uptime. Chỉ phân loại phút, KHÔNG
  phải cảnh báo (ngưỡng báo không cử động vẫn 300 giây như cũ).
- `record_alert(kind, day, camera)` — đếm sự kiện cảnh báo thật sự
  được gửi (`fall` / `zone` / `inactive`). Không đếm báo KHẨN
  (chỉ là tiếp nối của vụ té ngã), báo tiếng khóc, báo hệ thống.
- `classify_minute(person_found, inactive_seconds)` và
  `is_sleeping(state, box)` là hàm thuần túy, dùng đồng hồ EMA của
  `DetectorState` (đã chống nhiễu YOLO từ v4.1).

### 2.2 Theo dõi giấc ngủ (activity.py + app.py)
- Ngủ = người nằm yên trong vùng giường vào ban đêm (22h–05h):
  `person_found` + `is_night` + `in_bed` + không cử động ≥ 60 giây
  + hộp nằm ngang (rộng > cao, nếu có hộp). Ngồi trên giường đọc
  sách (hộp đứng) thì không tính là ngủ.
- Phiên ngủ ghi theo cặp (bắt đầu – kết thúc), thuộc về NGÀY KẾT
  THÚC (sáng hôm sau) để thẻ "Hôm nay" hiện "Ngủ đêm qua". Phiên
  ngắn hơn 1 phút thì bỏ. Đang ngủ thì hiện "Đang ngủ từ 22:30".
- Chỉ là ước lượng (nằm yên trên giường), KHÔNG phải đo giấc ngủ
  y tế / theo dõi hơi thở — ghi rõ trong code và báo cáo này.

### 2.3 Thẻ "📊 Hôm nay" (app.py)
- Card mới ở cột phải, ngay sau card Điều khiển: số cảnh báo hôm
  nay (té ngã / ra khỏi vùng / không cử động), 3 thanh tiến độ
  vận động / ngồi yên / vắng mặt (tỉ lệ trong thời gian đã giám
  sát), dòng giấc ngủ đêm qua, dòng uptime ("chỉ tính lúc app đang
  giám sát"). Cập nhật 1 lần / phút (chung nhịp kiểm tra digest),
  mở app lên đã hiện số hôm nay từ lần chạy trước.
- Nút "📊 Gửi báo cáo tuần" trong thẻ.

### 2.4 Báo cáo tuần (digest.py + app.py)
- `build_weekly_digest(activity_store, end_day)` — 7 ngày kết thúc
  `end_day`: tổng té ngã / ra khỏi vùng / không cử động, vận động /
  ngồi yên / vắng trung bình mỗi ngày, ngủ trung bình mỗi đêm (kèm
  số đêm có dữ liệu), ngày tệ nhất (nhiều té ngã nhất, hòa thì
  nhiều cảnh báo nhất; cả tuần 0 cảnh báo thì báo "cả tuần bình
  thường"), 1 dòng / ngày. Tối đa ~1500 ký tự. Không có dữ liệu
  giám sát thì báo thẳng là chưa có số liệu, không giả vờ có.
- `should_send_weekly_digest` — chỉ gửi vào **Chủ nhật ≥ 21h**
  (dùng chung `digest_hour` và `digest_enabled`), 1 lần / tuần
  (lưu ngày Chủ nhật đã gửi vào `last_weekly_digest_date`).
  Config mới: `weekly_digest_enabled` (tắt riêng nếu chỉ muốn báo
  cáo ngày) + `last_weekly_digest_date` — đã thêm vào
  `DEFAULT_CONFIG`, `load_config`, `config.example.json` và
  `settings_backup.KNOWN_KEYS`.
- `_send_digest_async` / `_digest_send_done` thêm tham số
  `weekly=False` (dùng chung luồng gửi + cờ `_digest_sending` với
  báo cáo ngày; báo cáo tuần ghi `last_weekly_digest_date`, báo
  cáo ngày ghi `last_digest_date` như cũ).

### 2.5 Ghi dữ liệu từ worker loop (app.py)
- Mỗi frame, worker loop lấy mẫu hoạt động mới nhất
  (`_sample_activity_tracks` / `_sample_activity_single`): có người
  không, số giây không cử động lớn nhất, có ai đang ngủ không.
- `_activity_tick(now)` ghi 1 phút vào store khi sang phút
  wall-clock mới + cập nhật phiên ngủ. Ghi 1 lần / phút, file JSON
  nhỏ — không làm chậm vòng lặp camera.
- `_trigger_alert` thêm tham số `count=True`; `test_alert` gọi
  `count=False` nên báo test không làm đẹp số liệu hôm nay.
- `start()` xóa phút đã ghi cũ; `stop()` đóng phiên ngủ đang mở
  (không để phiên ngủ kéo dài qua lúc app dừng) và cập nhật thẻ
  "Hôm nay" ngay.

### 2.6 Không đổi (theo yêu cầu)
- Ngưỡng phát hiện (fall aspect, góc torso, MOVE_THRESHOLD, các mốc
  thời gian), hợp đồng cảnh báo (3 lần / 10 giây / 5 phút / ack —
  riêng từng người từ v15), watchdog v7, digest ngày v8, đa camera
  v10, updater v11, ONNX v12, polish v13, tracker v14, main.py v15
  không đụng tới. `main.py` (chạy không giao diện) chưa ghi hoạt
  động — để vòng sau nếu cần.

## 3. Kiểm tra trong lab

| Kiểm tra | Kết quả |
|---|---|
| `py_compile` toàn bộ `.py` | OK |
| Full suite headless | **330 test OK (skipped=16)** — v15 là 292, +38 test mới |
| Full suite dưới Xvfb + CustomTkinter 5.2.2 | **330 test OK (skipped=4)** |
| Test mới `tests/test_activity_v16.py` (38 test) | OK: phân loại phút (absent/active/inactive, mốc 60 giây), ngủ (đủ điều kiện / ban ngày / ngoài giường / mới cử động / ngồi trên giường / không có người), format phút + giấc ngủ, ghi phút + tổng hợp ngày (cả lọc theo camera), file hỏng bắt đầu trống, đếm cảnh báo (chỉ fall/zone/inactive), phiên ngủ qua nửa đêm (thuộc ngày kết thúc), phiên < 1 phút bị bỏ, phiên đang mở, tổng hợp tuần (tổng + ngủ TB + ngày tệ nhất), báo cáo tuần (7 dòng ngày, ngày tệ nhất, không dữ liệu, không store), điều kiện gửi tuần (Chủ nhật ≥ 21h / thứ 7 không gửi / trước 21h không gửi / đã gửi rồi / tắt / Chủ nhật trước không chặn Chủ nhật này), marker app.py + version 16.0.0 + config.example.json + KNOWN_KEYS, không có config.json trong workspace |
| Xvfb smoke 1366×768 (`/tmp/smoke_v16.py`, 21 kiểm tra) | **SMOKE_V16_OK**: cửa sổ 1280×688, v16.0.0, video 203 px, store tồn tại, 3 thanh tiến độ, nút báo cáo tuần, mẫu phút active/absent, ghi 1 phút active + 1 phút absent, té ngã thật đếm 1 vụ (gửi 3 tin), báo test không đếm, đóng phiên ngủ 8 tiếng → 480 phút, thẻ Hôm nay hiện "Té ngã: 1" + uptime, báo cáo tuần đủ 7 dòng ngày + "Té ngã 1", chỉ gửi Chủ nhật ≥ 21h, nút gửi tuần không crash khi thiếu Telegram, 0 lỗi callback Tk. Ảnh: `smoke_v16.png` (**không đẩy lên GitHub**) |

### Sửa trong lúc test
- `record_alert` ban đầu ghi key `"falls"`/`"zone_exits"` vào dict
  `alerts` nhưng `day_summary` đọc key `"fall"`/`"zone"` → đếm
  luôn 0. Sửa: ghi đúng key kind (`fall`/`zone`/`inactive`).
- Test marker v15 `test_app_trigger_alert_takes_track_id` kiểm tra
  đúng chữ ký cũ 1 dòng của `_trigger_alert` → cập nhật theo chữ
  ký mới 2 dòng (`count=True`, v16).
- Smoke lần đầu: đặt `fall_time = 0.5` SAU khi tạo runtime
  (DetectorState chụp `fall_time` lúc tạo) nên té ngã không báo,
  và đồng hồ giả nhảy 940 giây tạo "zone alert ma" (người biến mất
  quá `missing_zone_time`). Sửa smoke: đặt `fall_time` trước khi
  tạo runtime, đồng hồ giả liên tục (1000 → 1001 → 1002...).
  App không có lỗi ở 2 chỗ này.
- Smoke: `mss` chưa có trong venv CTk → cài thêm `mss` để chụp
  màn hình (chỉ dùng trong lab, không ảnh hưởng app).

## 4. Cần kiểm tra trên Windows (lab không làm được)

Không có webcam, cv2, ultralytics, Telegram thật trong lab nên các
kiểm tra sau phải làm trên máy Windows của người dùng sau `git pull`:

1. **Để app chạy cả ngày:** sáng hôm sau mở thẻ "Hôm nay" xem số
   phút vận động / ngồi yên / vắng mặt có cộng dồn đúng không,
   uptime có bằng thời gian đã bấm Bắt đầu không (chỉ tính lúc
   đang giám sát, lúc Dừng thì không cộng).
2. **Giấc ngủ:** người nằm trên giường ngủ qua đêm (vùng giường đã
   vẽ) → sáng hôm sau thẻ hiện "Ngủ đêm qua: 22:30 – 06:15 (7h45)"
   (giờ thật sẽ khác). Lưu ý: đây chỉ là ước lượng nằm yên trên
   giường, không phải đo giấc ngủ y tế.
3. **Báo cáo tuần:** đợi đến Chủ nhật 21h xem app có tự gửi báo
   cáo tuần qua Telegram không (7 dòng ngày + ngày tệ nhất), hoặc
   bấm nút "Gửi báo cáo tuần" trong thẻ Hôm nay để gửi ngay.
4. **Hồi quy:** cảnh báo té ngã / ra khỏi vùng / không cử động vẫn
   3 lần / 5 phút / ack như v15; báo test (nút "Test cảnh báo")
   không làm tăng số đếm trên thẻ Hôm nay.
5. **Số liệu sau khởi động lại:** đóng app rồi mở lại — số hôm nay
   vẫn còn (đọc từ `alerts/activity.json`).

## 5. File đẩy lên GitHub (9 file)

- Gốc: `app.py`, `activity.py` (mới), `digest.py`,
  `settings_backup.py`, `config.example.json`, `version.py`,
  `VERSION.txt`, `TEST_REPORT_v16.md`.
- `installer/CameraAI.iss` (chỉ đổi số phiên bản 15.0.0 → 16.0.0).
- `tests/test_activity_v16.py` (mới), `tests/test_alerts_v15.py`
  (sửa test marker chữ ký `_trigger_alert` theo v16).

Không đẩy `smoke_v16.png`, `telegram_config.py`, `config.json`,
`yolov8n.pt`, `app.log`, `alerts/activity.json` (dữ liệu user).
