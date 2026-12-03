# TEST_REPORT_v23.md — Camera AI v23
# Định tuyến cảnh báo theo camera + Checklist lần đầu

Ngày: 2026-12-04. Lab: Linux, Python 3.12, CustomTkinter 5.2.2, Xvfb 1366x768.
Phiên bản: **23.0.0** (`version.py` = `VERSION.txt` = `installer/CameraAI.iss`).

## 1. Tính năng mới

### 1.1. Định tuyến cảnh báo theo camera (per-camera alert routing)
- Mỗi camera có thêm khóa `telegram_chat_id` (tùy chọn, mặc định `""` =
  dùng chat chính). Cảnh báo của camera đó — té ngã, ra khỏi vùng,
  không cử động, tiếng khóc, kêu cứu, **cả báo KHẨN và leo thang** —
  đều gửi về chat riêng khi đã đặt; text cảnh báo vẫn giữ tiền tố
  `[Tên camera]` như cũ.
- Nút ack vẫn hoạt động: ack là theo (loại, track) như v15, **nay
  thêm theo chat** (fix trước khi đẩy): bấm nút ở chat nào chỉ dừng
  cảnh báo gửi về chat đó — ack ở chat B không dừng cảnh báo của
  camera A. Tin xác nhận "Đã xác nhận..." giờ gửi về **đúng chat đã
  bấm nút** (trước đây luôn về chat chính).
- Hộp thoại thêm/sửa camera có thêm ô "Chat Telegram riêng (để trống
  = dùng chat chính)", kiểm tra định dạng: chỉ nhận số (chat nhóm âm
  vẫn được, vd `-1001234567890`); nhập chữ thì báo lỗi, không lưu.
- Thanh chuyển camera hiện dấu **📨** trước tên camera có chat riêng.
- Tương thích ngược: mục camera cũ (v10–v22) không có khóa này thì
  `parse_camera` chuẩn hóa về `""` — vẫn dùng chat chính, không đổi
  hành vi.
- An toàn sao lưu (v13): file sao lưu cài đặt **loại** chat riêng từng
  camera (như đã loại token/chat chính); khôi phục thì **giữ** chat
  riêng hiện tại trên máy theo tên camera (kể cả khi file sao lưu bị
  sửa tay nhét chat lạ vào).

### 1.2. Checklist lần đầu ("✅ Bắt đầu sử dụng")
- Thẻ mới ở **đầu cột phải**, hiện cho đến khi đủ 4 bước:
  1. Mở camera thành công — nhớ khi mở camera được 1 lần.
  2. Kết nối Telegram — tính từ token + chat ID đã cấu hình (wizard v21).
  3. Vẽ vùng an toàn — vùng của camera khác mặc định, hoặc có polygon /
     vùng giường.
  4. Chạy hiệu chỉnh camera — wizard chạy xong (bấm "Bỏ qua" **không**
     tính là xong).
- Mỗi hàng hiện ✅/⬜, cập nhật tối đa 1 lần/giây từ `_poll_display`.
  Đủ 4 bước thì thẻ **tự ẩn** và lưu `setup_checklist_hidden=true`;
  nút **Ẩn** ẩn ngay; nút **"✅ Hiện lại checklist bắt đầu sử dụng"**
  ở mục Cài đặt mở lại thẻ (kể cả khi đã đủ 4 bước).
- Không chặn cửa sổ chính, không tự mở wizard (khác lỗi v6): chỉ là
  1 thẻ, user vẫn dùng app bình thường khi chưa làm đủ 4 bước.
- Trạng thái lưu trong config: `setup_done` (4 cờ) +
  `setup_checklist_hidden`; đã thêm vào `KNOWN_KEYS` (test canh giữ
  `KNOWN_KEYS == DEFAULT_CONFIG - SECRET_KEYS` vẫn xanh).

## 2. File thay đổi (để đẩy lên GitHub)
- Gốc: `app.py`, `cameras.py`, `telegram_alert.py`,
  `settings_backup.py`, `config.example.json`, `version.py`,
  `VERSION.txt`, `BUILD_WINDOWS.md`, `TEST_REPORT_v23.md`.
- `installer/CameraAI.iss` (chỉ tăng số phiên bản 22.0.0 → 23.0.0).
- `tests/test_routing_v23.py` (mới, 35 test),
  `tests/test_quality_v22.py` (test phiên bản 22.0.0 → 23.0.0),
  `tests/test_ack_chat_v23.py` (mới, 14 test — fix ack theo chat,
  xem §5).
- **Không đẩy:** `smoke_v23.png` (ảnh chạy thử, chỉ để xem ở đây).

## 3. Kiểm tra trong lab
- `py_compile` tất cả `.py`: OK.
- Suite headless: **603 test OK (skipped=16)** — trước v23 là 554,
  +35 test mới trong `tests/test_routing_v23.py`, +14 test mới
  trong `tests/test_ack_chat_v23.py` (fix ack theo chat).
- Suite dưới Xvfb + CustomTkinter 5.2.2: **603 test OK (skipped=3)**.
- Smoke Xvfb 1366x768 (`/tmp/smoke_v23.py`, 18 kiểm tra):
  **SMOKE_V23_OK** — v23.0.0, video 203 px, thẻ checklist hiện với
  4 hàng ⬜, mô phỏng từng bước → ✅ từng hàng, đủ 4 bước thẻ tự ẩn
  + lưu cờ hidden, nút "Hiện lại" mở lại thẻ với 4 ✅, nút Ẩn ẩn
  thẻ, `_alert_chat_id()` trả chat riêng `987654321`, nút camera
  hiện 📨, hộp thoại thêm camera có ô "Chat Telegram riêng",
  0 lỗi callback Tk. Ảnh: `smoke_v23.png`.
- Không tạo `config.json` / `telegram_config.py` trong workspace;
  không có token/chat ID thật nào trong test (chỉ dùng số giả
  987654321, 111222333...).

## 4. Cần test trên Windows (lab không làm được)
1. Thêm 2 camera (1 USB + 1 RTSP), đặt chat riêng cho camera 2
   (lấy chat ID bằng cách nhắn `/start` cho bot rồi đọc getUpdates
   như hướng dẫn ở mục Telegram).
2. Gây té ngã trước camera 2 (hoặc bấm Test cảnh báo khi đang chọn
   camera 2): tin phải **chỉ** tới chat 2, có tiền tố `[Tên camera 2]`,
   kèm ảnh/video; chat chính **không** nhận được tin đó.
3. Bấm nút ✅ trên tin ở chat 2: cảnh báo dừng; tin xác nhận về
   đúng chat 2.
4. Không xác nhận 5 phút: tin leo thang về chat 2 (không về chat
   người 2 nếu camera 2 đã có chat riêng).
5. Bỏ trống chat riêng: cảnh báo về chat chính như cũ.
6. Mở app lần đầu (xóa `setup_done` trong `config.json` để test):
   thẻ checklist hiện, làm từng bước → tick ✅; đủ 4 bước thẻ tự
   ẩn; mở mục Cài đặt → "Hiện lại checklist" → thẻ hiện lại.

## 5. Giới hạn đã biết
- ~~Cờ ack từng là toàn cục theo (loại, track)~~ — **ĐÃ SỬA trước khi
  đẩy (fix ack theo chat):** khóa cờ ack giờ là (kind, track_id,
  chat_id) ở cả `telegram_alert.py` và `AlertManager`
  (`camera_ai_core.py`); listener ghi ack theo chat đã bấm nút
  (`_handle_callback_query`, lấy chat từ `message.chat.id`,
  fallback `from.id`); manager của mỗi camera hỏi ack kèm chat
  riêng của camera đó (`chat_id=self._alert_chat_id`); ack ở chat B
  không dừng cảnh báo gửi về chat A — đã khóa bằng 14 test mới
  trong `tests/test_ack_chat_v23.py` (xem §6). Còn 1 ngoại lệ cố ý:
  camera dùng chat chính (không có chat riêng) thì kiểm tra ack
  dạng "bất kỳ chat nào" như cũ, để nút ack trên tin leo thang gửi
  cho người thứ 2 vẫn dừng được đợt cảnh báo gốc.
- Bước "Vẽ vùng an toàn" tính từ vùng hiện tại của camera đang chọn:
  đổi sang camera khác có vùng mặc định thì tick có thể tắt đi — đúng
  theo trạng thái thật của camera đó.
- Leo thang cho camera có chat riêng thì **thay** chat người 2 bằng
  chat riêng (người phụ trách phòng đó); muốn vừa gửi chat riêng vừa
  gửi người 2 thì nói ở vòng sau.
- `BUILD_WINDOWS.md` chỉ đổi 2 chỗ `CameraAI-Setup-22.0.0.exe` thành
  `23.0.0` (test đóng gói bắt buộc); không thêm tính năng đóng gói mới.
