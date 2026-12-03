# TEST_REPORT_v21.md — Vòng cải tiến lớn v21
# (Hướng dẫn kết nối Telegram từng bước + cứng hóa config)

Ngày: 2026-12-04. Lab: Linux, Python 3, headless + Xvfb 1366x768
(CustomTkinter 5.2.2). KHÔNG đẩy lên GitHub trong vòng này.

## 1. Tính năng mới

### 1.1. Wizard "Kết nối Telegram" 3 bước (mới)
Trước đây muốn nhận cảnh báo Telegram phải tự sửa tay file
`telegram_config.py` / `config.json`. Giờ bấm nút **"🔗 Kết nối
Telegram (hướng dẫn từng bước)"** trong thẻ Telegram (Cài đặt),
app mở cửa sổ wizard 560x620:
- **Bước 1/3 — Nhập token của bot:** dán token BotFather trả về
  (ô nhập che bằng `*`). Chỉ kiểm tra ĐỊNH DẠNG, chưa gọi mạng:
  phải có dạng `<số>:<chữ>`, phần số ≥ 5 chữ số, phần chữ ≥ 30
  ký tự `[A-Za-z0-9_-]`, tổng ≥ 35 ký tự. Sai thì ở lại bước 1
  với lỗi tiếng Việt + ví dụ ngắn. Nút "📖 Mở hướng dẫn
  BotFather" mở `https://t.me/BotFather` bằng trình duyệt.
- **Bước 2/3 — Chọn chat nhận cảnh báo:** bấm "🔍 Lấy Chat ID
  tự động" → app gọi Telegram `getUpdates` (luồng riêng, kết quả
  trả về qua `queue.Queue`, luồng UI lấy bằng `_tgwiz_poll` —
  cùng mẫu với wizard hiệu chỉnh camera, KHÔNG gọi `win.after`
  từ luồng chạy nền). Danh sách hiện tên + Chat ID của mọi chat
  đã nhắn `/start` cho bot (người, nhóm, kênh đều được, không
  trùng). Chọn 1 dòng hoặc nhập Chat ID tay (nhóm có ID âm vẫn
  được). Chưa chọn gì mà bấm Tiếp tục thì báo lỗi rõ.
- **Bước 3/3 — Gửi tin thử:** hiện tóm tắt "Bot token:
  ••••••<4 ký tự cuối> • Chat nhận cảnh báo: <id>". Bấm
  "📤 Gửi tin thử" → gửi 1 tin nhắn thử, kèm ảnh khung hình
  hiện tại nếu camera đang chạy (lưu tạm
  `alerts/test_telegram.jpg`, bỏ qua nếu không có khung hình).
  Thành công thì hiện "✅ Đã gửi tin thử — kiểm tra điện thoại!",
  nút "💾 Lưu và đóng" mới mở; thất bại thì hiện ĐÚNG lỗi
  Telegram trả về (ví dụ "bot was blocked by the user").
- **Lưu:** chỉ khi gửi thử thành công mới lưu được. Token +
  Chat ID ghi vào `config.json` TRÊN MÁY NGƯỜI DÙNG (đã có
  trong `.gitignore`, không bao giờ lên GitHub), rồi đóng
  wizard, nhãn trạng thái đổi thành
  "Telegram: ● Đã kết nối (chat 5722…)". Đóng cửa sổ giữa
  chừng thì KHÔNG lưu gì.
- Nút mở lại wizard khi đã mở rồi thì đưa cửa sổ cũ lên trước
  thay vì mở cửa sổ mới.

### 1.2. Module mới `telegram_setup.py` (không có Tk, test được)
- `validate_token_format(token)` → `(True, "")` hoặc
  `(False, lý do tiếng Việt)`.
- `parse_updates_for_chats(payload)` → danh sách chat duy nhất
  theo thứ tự, đọc từ `message` / `edited_message` /
  `channel_post` / `my_chat_member` / `callback_query.message`;
  chat người hiện "Tên (@username)", nhóm/kênh hiện tiêu đề.
- `build_test_message()` → tin thử tiếng Việt.
- `mask_chat_id(chat_id)` → `"5722224456"` → `"5722…"`,
  ID ngắn giữ nguyên.
- `resolve_chat_id(selected, manual)` → chat đã chọn thắng,
  không thì ID gõ tay (chỉ số, cho phép số âm), không có gì
  thì trả lỗi "Hãy chọn...".
- `fetch_updates` / `send_test_message` / `send_test_photo`:
  gọi Bot API bằng `requests` (có thể chích hàm HTTP giả vào
  để test, không cần mạng thật); lỗi trả về đúng chữ
  `description` của Bot API hoặc mã HTTP.
- Module KHÔNG BAO GIỜ ghi token ra file. Test chỉ dùng token
  giả.

### 1.3. Cứng hóa `load_config` + `config_version` (app.py)
- Với MỌI khóa trong `DEFAULT_CONFIG`, nếu giá trị đã lưu SAI
  KIỂU (ví dụ chuỗi ở chỗ cần số, danh sách ở chỗ cần bool)
  thì thay bằng mặc định + ghi `log.warning`, KHÔNG BAO GIỜ
  crash vì config hỏng (config cũ v3–v20 có thể thiếu khóa
  hoặc sai kiểu). Quy tắc theo kiểu của giá trị mặc định:
  int không nhận bool/float/str; float nhận int/float; str
  chỉ nhận str; list chỉ nhận list; dict chỉ nhận dict; bool
  nhận bool/int/str (giữ quy ước `bool()` cũ, xem mục 4.2),
  chỉ thay khi gặp list/dict/None/float. `cameras` xử lý
  riêng (chỉ None hoặc list, còn lại → None rồi chuẩn hóa).
- Thêm khóa `config_version` (hiện tại = 21) vào
  `DEFAULT_CONFIG` và `config.example.json`; `load_config`
  luôn đóng dấu lên 21. Các vòng sau có thể di trú có chủ
  đích theo số này.
- `settings_backup.py`: thêm `"config_version"` vào
  `KNOWN_KEYS` (test v13 bắt `KNOWN_KEYS` phải khớp
  `DEFAULT_CONFIG` trừ khóa bí mật).

### 1.4. "Test cảnh báo" chạy được khi chưa có Telegram
- Trước đây nút "Test cảnh báo" khi chưa cấu hình Telegram có
  thể im lặng không làm gì. Giờ: vẫn kêu bíp (nếu bật âm báo)
  + vẫn ghi 1 dòng vào Lịch sử, đồng thời hiện trạng thái
  "Chưa cấu hình Telegram — mở Kết nối Telegram để cài đặt"
  để người dùng biết phải làm gì. Khi đã cấu hình thì hành vi
  cũ giữ nguyên.

### 1.5. Nút "Âm báo khi có cảnh báo" giữ được sau khôi phục
- Kiểm tra: `alarm_sound` đã có trong
  `settings_backup.KNOWN_KEYS`, `_refresh_settings_entries`
  đã đặt lại `self.alarm_var` và `save_settings` đã lưu nó —
  KHÔNG cần sửa code. Khóa lại bằng test hồi quy: sao lưu →
  khôi phục vẫn giữ `alarm_sound: False`.

### 1.6. Nhãn trạng thái Telegram (app.py)
- Thẻ Telegram hiện "Telegram: ● Đã kết nối (chat 5722…)"
  (Chat ID che bớt, chỉ hiện 4 số đầu) hoặc
  "Telegram: ○ Chưa kết nối".

### 1.7. Phiên bản
- `21.0.0` ở cả 3 chỗ: `version.py`, `VERSION.txt`,
  `installer/CameraAI.iss` (+ `BUILD_WINDOWS.md` đã đổi tên
  file cài đặt `CameraAI-Setup-21.0.0.exe` theo).

## 2. File thay đổi (để đẩy lên GitHub)
- Gốc: `app.py`, `telegram_setup.py` (mới), `settings_backup.py`,
  `config.example.json`, `version.py`, `VERSION.txt`,
  `BUILD_WINDOWS.md`, `TEST_REPORT_v21.md`.
- `installer/CameraAI.iss` (chỉ tăng số phiên bản).
- `tests/test_telegram_setup_v21.py` (mới, 43 test).
- KHÔNG đẩy: `smoke_v21.png`, `config.json`,
  `telegram_config.py`, `yolov8n.pt`, `app.log`.

## 3. Kết quả test trong lab
- `py_compile` tất cả file `.py`: OK.
- Headless full suite: **517 test OK (skipped=16)** — trước
  v21 là 474, +43 test mới trong
  `tests/test_telegram_setup_v21.py`.
- Xvfb + CustomTkinter 5.2.2 full suite: **517 test OK
  (skipped=4)**.
- Smoke Xvfb 1366x768 (`/tmp/smoke_v21.py`, 21 kiểm tra):
  **SMOKE_V21_OK (21/21)** — app mở lên hiện v21.0.0, video
  840x203, nhãn Telegram ban đầu "Chưa kết nối", Test cảnh báo
  khi chưa cấu hình hiện đúng hướng dẫn + vẫn ghi Lịch sử,
  wizard mở ở bước 1, token sai ở lại bước 1 có lỗi, token
  đúng sang bước 2, `getUpdates` giả trả 2 chat, listbox hiện
  2 chat, chọn chat đầu tiên, bước 3 hiện đúng Chat ID, gửi
  tin thử qua API giả thành công, nút Lưu mở ra, lưu xong
  `config.json` có đúng token + chat `5722224456`, nhãn đổi
  thành "Đã kết nối (chat 5722…)", 0 lỗi callback Tk. Ảnh:
  `smoke_v21.png` (KHÔNG đẩy) chụp wizard ở bước 3, chữ hướng
  dẫn đã xuống dòng đúng, nút "Lưu và đóng" đang bật.

### Test mới bao gồm
- Token: đúng (Telegram mẫu), thiếu `:`, phần số có chữ,
  phần số ngắn, phần chữ ngắn, tổng ngắn, ký tự lạ, khoảng
  trắng 2 đầu vẫn nhận.
- Parse updates: nhiều chat (người + nhóm), không có update,
  update không có chat, chat trùng chỉ lấy 1 lần, kênh dùng
  tiêu đề, `callback_query.message` vẫn đọc được.
- Tin thử + che Chat ID + chọn Chat ID (đã chọn thắng, gõ
  tay, ID nhóm âm, cả 2 trống → lỗi "Hãy chọn").
- HTTP giả: `fetch_updates` lỗi 401 trả đúng chữ Bot API,
  `send_test_message` lỗi mạng, `send_test_photo` thiếu file.
- Di trú config: chuỗi ở chỗ số → mặc định, list ở chỗ bool
  → mặc định, `cameras` kiểu chuỗi → chuẩn hóa, khóa lạ được
  GIỮ, `config_version` kiểu chuỗi → 21.
- Test cảnh báo không Telegram: hiện hướng dẫn + vẫn ghi
  Lịch sử + vẫn kêu bíp khi bật âm báo (dùng mẫu stub-app
  của test v17).
- Sao lưu/khôi phục giữ `alarm_sound: False`.
- Marker: đủ phương thức wizard, nhãn che Chat ID, wizard
  dùng đúng module `telegram_setup`, nhãn wizard xuống dòng
  (`wraplength`), phiên bản 21.0.0 ở 3 chỗ.

## 4. Lỗi gặp trong lúc làm (đã sửa)
1. `test_no_real_token_in_repo_files` (test_core) fail: chuỗi
   token ví dụ ĐẦY ĐỦ trong 1 thông báo lỗi của
   `telegram_setup.py` trùng mẫu quét bí mật (số:chuỗi dài).
   Sửa: rút ví dụ còn `123456789:AAEhBOweik6ad9r_QXMENQjcr...`
   (25 ký tự sau dấu `:`, dưới ngưỡng 30). Token giả đầy đủ
   chỉ còn trong `tests/` (không bị quét) và script smoke ở
   `/tmp`.
2. `test_load_config_normalizes_new_keys` (v18) fail: test v18
   khóa hành vi `{"minimize_to_tray": "yes", "autostart": 1}`
   → cả 2 thành True theo `bool()`. Sửa: quy tắc bool trong
   di trú nới ra — nhận bool/int/str, chỉ thay khi gặp
   list/dict/None/float (đúng ví dụ "list ở chỗ bool" trong
   yêu cầu). Test di trú của v21 đổi ca bool thành
   `alarm_sound: ["yes"]`.
3. Test của v21: `test_neither` khẳng định "Chọn" nhưng thông
   báo thật là "Hãy chọn" (chữ "chọn" thường). Sửa test.
4. Smoke lần 1 (10/21): luồng chạy nền của wizard gọi
   `win.after(0, ...)` trực tiếp → `RuntimeError: main thread
   is not in main loop` (script smoke ngủ giữa các lần
   `root.update()`). Sửa: kết quả luồng nền bỏ vào
   `queue.Queue`, luồng UI lấy bằng `_tgwiz_poll`
   (`win.after(50, ...)`), cùng mẫu với wizard hiệu chỉnh
   camera. Lưu ý: luồng kiểm tra cập nhật v11 có lỗi cùng
   kiểu khi gọi `root.after` từ luồng nền — vô hại khi chạy
   thật (mainloop đang chạy), không phải do v21, để nguyên.
5. Smoke lần 1: nhãn hướng dẫn dài trong wizard bị CẮT CHỮ ở
   mép phải cửa sổ 560 px (thấy trên ảnh chụp). Sửa: thêm
   helper `_wrap` trong `_open_telegram_wizard`, đặt
   `wraplength=520` cho mọi nhãn hướng dẫn / lỗi / trạng thái
   của wizard (tiêu đề, bước 1–3, err1/err2, status2, summary,
   result3). Có test marker khóa lại.
6. Smoke lần 2: chạy mãi không xong — do `_tgwiz_save()` hiện
   `messagebox.showinfo` ("Đã kết nối Telegram!") và script
   smoke không có ai bấm OK nên kẹt ở hộp thoại modal. Lỗi
   của script smoke, KHÔNG phải lỗi app (chạy thật thì người
   dùng bấm OK là xong, cùng mẫu với `save_settings` /
   `test_telegram`). Sửa: smoke stub `messagebox.showinfo` /
   `showerror` thành no-op. Sau đó smoke chạy xong trong ~24
   giây, 21/21.
7. Ghi chú: số test bỏ qua headless tăng 15 → 16 vì lab đã
   cài CustomTkinter 5.2.2 để chạy smoke Xvfb, nên test
   `test_ui_kit_fallback_constants_when_no_ctk` giờ bỏ qua
   ("Máy này có customtkinter"). Không phải lỗi code.

## 5. Cần test trên Windows (lab không làm được)
Lab chỉ gọi Bot API GIẢ — chưa từng gọi Telegram thật. Trên
Windows, làm theo đúng thứ tự này:
1. `git pull` trong `D:\camera ai`, chạy `python app.py`,
   kiểm tra tiêu đề hiện v21.0.0.
2. Bấm nút "🔗 Kết nối Telegram" trong thẻ Telegram (Cài đặt):
   cửa sổ wizard mở ra, chữ hướng dẫn KHÔNG bị cắt ở mép
   phải.
3. Mở Telegram trên điện thoại, tìm @BotFather, gửi `/newbot`,
   đặt tên bot, chép token về, dán vào Bước 1, bấm Tiếp tục.
   Thử dán token sai (ví dụ thiếu phần sau dấu `:`) → phải
   báo lỗi và ở lại Bước 1.
4. Gửi `/start` cho bot vừa tạo, bấm "🔍 Lấy Chat ID tự động"
   ở Bước 2 → tên + Chat ID của bạn phải hiện trong danh sách.
   Chọn đúng dòng đó, bấm Tiếp tục.
5. Bấm "📤 Gửi tin thử" ở Bước 3 → ĐIỆN THOẠI PHẢI NHẬN ĐƯỢC
   tin "✅ Test từ Camera AI Windows: kết nối Telegram thành
   công!". Nếu camera đang chạy thì kèm 1 ảnh khung hình.
   Bấm "💾 Lưu và đóng" → nhãn đổi thành
   "Telegram: ● Đã kết nối (chat 5722…)".
6. Đóng app, mở lại: nhãn vẫn "Đã kết nối" (token đã lưu bền
   trong `config.json` trên máy).
7. Trước khi cấu hình Telegram (hoặc xóa `telegram_token` /
   `telegram_chat_id` khỏi `config.json` rồi mở lại app): bấm
   "Test cảnh báo" → phải hiện "Chưa cấu hình Telegram — mở
   Kết nối Telegram để cài đặt" VÀ vẫn có 1 dòng mới trong
   Lịch sử cảnh báo.
8. Cố tình làm hỏng `config.json` (ví dụ sửa `"fall_time":
   "3.0"` thành chuỗi, `"alarm_sound": ["yes"]` thành danh
   sách): mở app — app KHÔNG được crash, giá trị sai phải về
   mặc định.
9. Gửi ảnh chụp màn hình wizard (nhất là Bước 2 và Bước 3)
   để đối chiếu với lab.

## 6. Không đổi trong vòng này (theo yêu cầu)
Ngưỡng phát hiện té ngã / vùng an toàn / không cử động, hợp
đồng báo (3 lần / 5 phút / nút xác nhận, theo từng người),
watchdog v7, báo cáo ngày v8 / tuần v16, đa camera v10,
cập nhật v11, ONNX v12, khóa bản quyền v13, lọc thú cưng /
theo dõi nhiều người v14, âm thanh v17, khay hệ thống v18,
giờ yên lặng + dọn dữ liệu v19/v20 — tất cả giữ nguyên.
