# Báo cáo test — Camera AI v5 (giao diện mới)

Ngày: 2026-12-01. Làm theo `UI_PLAN_v5.md` đúng từng mục. **Không sửa
logic**: `camera_ai_core.py`, `main.py`, `telegram_alert.py`,
`license.py`, `audio_alert.py` giữ nguyên (chỉ `app.py`, `ui_kit.py`
mới, `tests/test_core.py`, `requirements.txt`, `BUILD_WINDOWS.md`,
`README.md` thay đổi). Không có token Telegram nào trong repo
(`config.json` / `telegram_config.py` không tồn tại ở đây; test
`test_no_real_token_in_repo_files` vẫn pass).

## 1. Đã làm gì

### `ui_kit.py` (mới, 334 dòng — dài hơn ~150 dòng trong plan vì gồm cả
lớp fallback Segmented/Progress/Textbox)
- `try: import customtkinter` → `HAS_CTK`; thiếu thì `ctk = None` và
  mọi hàm trả widget ttk/tk cũ. **`app.py` không import
  `customtkinter` trực tiếp** (test regex kiểm tra lệnh import thật).
- `make_root()` (CTk + `set_widget_scaling(1.0)` / `set_window_scaling(1.0)`,
  hoặc `tk.Tk()`), `make_card()` (bo tròn 12 px), `make_label()`
  (title 18 bold / section 12 bold / body 11 / muted 10),
  `make_button()` (primary xanh 56 px, danger đỏ 56 px, confirm xanh
  dương 44 px, secondary viền xám 44 px, destructive chữ đỏ 40 px —
  mỗi màn hình tối đa 2 nút màu đầy), `make_entry()` (cao 36 px,
  token vẫn `show="*"`), `make_switch()` (48×24 px), `make_segmented()`
  (ánh xạ nhãn hiển thị → giá trị, `.set(gia_tri)`), `make_scroll()`
  (`CTkScrollableFrame` 360 px / Frame thường khi fallback),
  `make_progress()` + `set_progress()` (thanh mỏng 4 px),
  `make_textbox()` / `append_text()` / `style_textbox()` (nhật ký),
  `make_toplevel()`, `apply_theme()`.
- Palette v5: giữ palette v4, thêm amber `#D97706` / nền `#FEF3C7`,
  indigo ban đêm `#4F46E5`.

### `app.py` (1350 → 1624 dòng) — chỉ đổi vỏ UI
- Chỉ viết lại `_style()` / `_apply_theme()` / `_toggle_theme()` /
  `_card()` / `_entry_row()` / `build_ui()` theo plan §5.2, cộng các
  helper mới `_collapsible()` / `_toggle_section()` / `_set_chip()` /
  `_update_chips()` / `_update_telegram_label()` / `_open_log_window()` /
  `_open_history_entry()`. Mọi hàm callback giữ nguyên tên; mọi widget
  `self.*` cũ giữ nguyên tên (`btn_start`, `btn_stop`, `status_pill`,
  `canvas`, `entry_fall/out/inactive/skip/token/chat/second_chat/
  license`, `alarm_var`, `record_var`, `test_var`, `audio_var`,
  `history_list`, `log_box`, `theme_btn`, `license_pill`, `zone_text`,
  `night_text`, `fps_text`, `timers_text`, `_last_timers`).
- Cửa sổ **1280×800**, tối thiểu **1100×700** (vừa màn 1366×768).
  Header: tên app + badge “🌙 Ban đêm” + pill dùng thử + nút theme
  dạng pill “🌙 Giao diện: Tối / ☀️ Giao diện: Sáng”.
- Video trái: **giữ nguyên `tk.Canvas`** (CustomTkinter không có
  CTkCanvas), mọi `bind` vẽ vùng giữ nguyên. Pill trạng thái to 14
  bold ngay dưới video; câu hướng dẫn tự ẩn khi đang giám sát.
- **3 chip đếm ngược luôn hiện** dưới video (Té ngã / Ra khỏi vùng /
  Không cử động), mỗi chip có thanh tiến độ mỏng 4 px: bình thường xám
  “● … — / N s”, đang đếm vàng “▲ … x / N s”, vượt ngưỡng đỏ
  “✖ …!”. Trạng thái luôn có cả màu + chữ + ký hiệu. `timers_text`
  (v4.1) vẫn được cập nhật để tương thích.
- Cột phải 360 px cuộn dọc: **Điều khiển + Trạng thái + Vùng an toàn
  luôn hiện**; Cài đặt / Telegram / Bản quyền / Âm thanh mặc định
  **thu gọn** (bấm tiêu đề để mở). Vẽ vùng bằng 1 segmented 3 chế độ
  (“Vẽ chữ nhật / Vẽ polygon / Vẽ vùng giường”); âm báo / quay clip /
  chế độ test / âm thanh dùng **switch** thay checkbox.
- Lịch sử thành bảng 3 cột (Giờ · Loại · Kết quả) ngay dưới video;
  **bấm đúp 1 dòng để mở ảnh/clip** của cảnh báo đó (mới — v4 chỉ có
  nút “Mở thư mục alerts”). Nhật ký chuyển sang **cửa sổ riêng**
  (nút “📋 Xem nhật ký”); log vẫn ghi vào bộ đệm 500 dòng kể cả khi
  chưa mở cửa sổ.
- Thay đổi nhỏ ngoài `build_ui()` (đều là UI): `_last_timers` thêm
  `fall_seconds` / `fall_target` cho chip té ngã; `_poll_display()`
  gọi `_update_chips()` thay cho khối cập nhật `timers_text` cũ;
  `_set_status()` ẩn/hiện câu hướng dẫn; `_set_draw_mode()` đồng bộ
  segmented; `log()` ghi bộ đệm + cửa sổ nhật ký nếu đang mở;
  `save_settings()` cập nhật nhãn trạng thái Telegram; `__main__`
  dùng `ui_kit.make_root()`.

### Khác
- `requirements.txt`: thêm `customtkinter==5.2.2` (ghim đúng plan §1.3).
- `BUILD_WINDOWS.md`: lệnh build v5
  `pyinstaller --onefile --windowed --name "CameraAI" --collect-all customtkinter app.py`
  + lưu ý test `.exe` trên máy sạch.
- `README.md`: thêm mục “Tính năng mới v5”.
- Test: thêm lớp `TestUIv5` (8 test). 1 assertion cũ đổi theo nhãn mới
  có chủ đích: nút Test giờ là “Test cảnh báo” (tiếng Việt có dấu theo
  plan) thay cho “Test canh bao” ASCII của v4.

## 2. Kết quả test (lab Linux, không có webcam/YOLO/Telegram thật)

| Môi trường | Lệnh | Kết quả |
|---|---|---|
| Headless, system Python (không có customtkinter) | `python3 -m py_compile app.py ui_kit.py ...` + `python -m unittest tests.test_core` | `py_compile` OK. **78 test OK (skipped=3)**: 1 clip mp4 (thiếu cv2 trong lab), 2 test widget (thiếu DISPLAY) |
| Xvfb, system Python (fallback ttk) | `xvfb-run -a python3 -m unittest tests.test_core` | **OK (skipped=1)** — test widget fallback chạy thật và pass |
| Xvfb, venv Python + customtkinter 5.2.2 | `xvfb-run -a venv/bin/python -m unittest tests.test_core` | **OK (skipped=4)** — TestUIv5 8/8 OK (skipped=1, đúng vì test fallback-constants chỉ chạy khi không có CTk) |
| Smoke test mở app thật (`/tmp/smoke_v5.py`, Xvfb) | cả 2 đường (fallback + CTk 5.2.2) | **SMOKE V5 OK** cả 2: mở app 1280×800, đổi sáng/tối, mở/thu thẻ Cài đặt, đổi chế độ vẽ, chip đếm (vàng 12/30 s, đỏ 6/5 s), lịch sử + bấm đúp, mở/đóng cửa sổ nhật ký, lưu cài đặt |

Test v5 mới kiểm tra: `ui_kit` import được khi không có CTk
(`HAS_CTK=False`, `ctk=None`); `app.py` không import customtkinter
trực tiếp (regex lệnh import); marker bố cục v5 (1280×800, chip,
segmented, collapsible, log window, double-click); palette
(amber/indigo); `requirements.txt` ghim 5.2.2; widget fallback thật
dưới Xvfb (nút primary disable/enable, entry, switch, segmented
ánh xạ nhãn→giá trị, progress, textbox).

## 3. Lỗi tìm được khi test (đã sửa)

1. **CTk không có `.config()`** — chỉ có `.configure()`. Smoke test
   đường CTk crash ở `stop()` (`btn_start.config(...)`). Đã đổi cả 4
   chỗ `.config(state=...)` trong `start()`/`stop()` thành
   `.configure(...)`; rà toàn repo không còn `.config(` nào trong
   `app.py`/`ui_kit.py`. (Fallback tk.Button vẫn dùng được
   `.configure()` nên 1 code chạy cả 2 đường.)
2. **Test cũ vỡ vì nhãn mới**: `"Giao diện"` (nút theme giờ là
   “🌙 Giao diện: Tối / ☀️ Giao diện: Sáng” — đã giữ chữ “Giao diện”),
   `"Vẽ polygon"` / `"Vẽ vùng giường"` (segmented giờ dùng đúng 3 nhãn
   này), `"Test canh bao"` (đổi assertion thành “Test cảnh báo”).
3. **Test `test_app_does_not_import_customtkinter_directly` bắt nhầm
   dòng comment** trong `app.py` (“không import customtkinter trực
   tiếp”) — đã đổi sang regex chỉ bắt lệnh import thật ở đầu dòng.
4. Cửa sổ Nhật ký bị hủy không qua nút X thì `log_box` còn trỏ widget
   chết — đã reset `log_box`/`_log_window` trong `_open_log_window()`
   trước khi tạo cửa sổ mới (append log đã có try/except nên không
   crash ngay cả khi gặp trường hợp này).

## 4. Chưa test được ở lab — cần test trên Windows thật (checklist
theo UI_PLAN_v5.md §6.2)

- [ ] Màn **1366×768** (laptop user): không tràn, không cần cuộn ngang;
  cột phải cuộn dọc được tới thẻ Bản quyền.
- [ ] Màn 1920×1080: video to, không rỗng; resize cửa sổ, video co
  giãn theo, không méo.
- [ ] Sáng → Tối → Sáng: mọi thẻ, nút, chip, lịch sử đổi màu đúng; chữ
  không bị chìm (đặc biệt chữ mờ trên nền tối).
- [ ] **Chưa cài CustomTkinter** (`pip uninstall customtkinter`): app
  vẫn mở, giao diện về ttk cũ, Bắt đầu/Dừng/vẽ vùng/lịch sử vẫn chạy.
- [ ] **Đã cài CustomTkinter 5.2.2**: nút bo tròn, switch, segmented
  hiện đúng; Bắt đầu cao 56 px, bấm được bằng chuột và Tab+Enter.
- [ ] Vẽ vùng: kéo chữ nhật, bấm polygon từng điểm, vẽ vùng giường —
  vẫn lưu vào `config.json`, mở lại app vẫn thấy vùng cũ.
- [ ] Trạng thái: đứng yên → chip “Không cử động” đếm 0→30 s (chế độ
  test), chuyển vàng rồi đỏ khi báo; ra khỏi vùng → chip đếm; té ngã
  → pill đỏ.
- [ ] Lịch sử: gây 1 cảnh báo, dòng mới hiện ngay dưới video, **bấm
  đúp mở được ảnh/clip**.
- [ ] Hết dùng thử (sửa `first_run_date` về 8 ngày trước): pill vàng
  hiện, Bắt đầu bị khóa, nhập mã `CAMERA-AI-...` mở lại được.
- [ ] `.exe` PyInstaller trên máy không có Python: mở được, giao diện
  CustomTkinter hiện đúng (không về ttk, không lỗi thiếu file).
- [ ] **FPS không tụt so với v4** (so sánh cùng 1 camera, cùng
  `frame_skip=3`).
- [ ] **HiDPI 125%/150%** (plan §1.3: `set_widget_scaling(1.0)` đã gọi
  trong `make_root()`, cần kiểm tra chữ/nút không quá to/nhỏ).
- [ ] Emoji trên nút (▶ ■ 🌙 ☀️ 📋 ● ▲ ✖): Windows 10/11 thường hiện
  đúng qua Segoe UI Symbol/Emoji; nếu thấy ô vuông thì vẫn còn chữ
  kèm nên không mất nghĩa — báo lại để đổi ký hiệu.

## 5. Lưu ý cho người dùng Windows (sau khi parent đẩy lên GitHub)

```cmd
git pull
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

- `pip install -r requirements.txt` để có CustomTkinter 5.2.2 (giao
  diện đẹp). **Quên bước này thì app vẫn chạy** bằng giao diện ttk cũ
  — tính năng không đổi.
- File mới phải lên GitHub cùng app.py: **`ui_kit.py`** (bắt buộc — thiếu
  file này thì `python app.py` lỗi ImportError), `tests/test_core.py`,
  `requirements.txt`, `BUILD_WINDOWS.md`, `README.md`,
  `TEST_REPORT_v5.md`, `UI_PLAN_v5.md`.
- Không thêm dependency nào khác. `main.py` (bản headless) không đổi.
