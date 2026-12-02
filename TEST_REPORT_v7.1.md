# TEST_REPORT_v7.1 — Sửa lỗi cột phải trống, không thấy nút mở camera

Ngày: 2026-12-02. Trạng thái: **xong trong lab, CHƯA đẩy lên GitHub**
(v7 đang đẩy qua Chrome của user — không đẩy v7.1 chồng lên).

## 1. Lỗi user gặp (bản v6, có ảnh chụp màn hình)

Ảnh user gửi 2026-12-02 23:58: cửa sổ chính mở bình thường, video đen
("Camera chưa chạy"), lịch sử cảnh báo hiện đủ, nhưng **cột phải hoàn
toàn trống** — không có thẻ "Điều khiển", không có nút xanh
"▶ Bắt đầu giám sát", không có Cài đặt / Telegram / Bản quyền. User
không thể mở camera.

## 2. Nguyên nhân gốc (đã tái hiện trong lab)

`app.py` `build_ui()` làm:

```python
right = ui_kit.make_scroll(body, width=360)
right.pack(side="right", fill="y")
right.pack_propagate(False)          # <- lỗi
```

`ui_kit.make_scroll()` trả về `CTkScrollableFrame` khi có CustomTkinter.
Với CustomTkinter 5.2.2, `pack_propagate(False)` làm khung co lại
**1x1 px** và mọi con trong đó (`btn_start`, `btn_stop`, toàn bộ thẻ)
đều `mapped=0, viewable=0, 1x1`. Tái hiện ở `/tmp/repro_scroll2.py`
(chạy dưới Xvfb, CustomTkinter 5.2.2):

| Biến thể | Khung cuộn | Nút Start |
|---|---|---|
| A. như app.py v6/v7: `pack_propagate(False)` | 1x1 | 1x1, viewable=0 — **lỗi** |
| B. bỏ `pack_propagate` | 72x360 (theo nội dung) | 336x56, viewable=1 — đúng |
| C. `height=700` cố định | 72x360 | 336x56, viewable=1 — đúng |

Chế độ fallback ttk (không có CustomTkinter) không bị lỗi này vì
`make_scroll` trả về `ttk.Frame` thường — đó là lý do lỗi chỉ lộ trên
máy user (đã cài CustomTkinter) mà không lộ ở test headless cũ.

Hai lỗi phụ cùng góp phần che nút mở camera:

- **Cửa sổ 1280x800 cố định**, cao hơn màn hình laptop 1366x768 của
  user nên phần dưới bị cắt.
- **Wizard hiệu chỉnh tự mở** sau 0,6 giây (`root.after(600,
  self._maybe_show_wizard)`): cửa sổ 720x640 đè lên cửa sổ chính, chỉ
  có nút "Bắt đầu đo", không có nút mở camera.

## 3. Cách sửa (chỉ `app.py` + test, không đổi logic phát hiện/cảnh báo)

1. **Xóa `right.pack_propagate(False)`** (dòng cũ ~547-550). Không gọi
   `pack_propagate` trên `CTkScrollableFrame` nữa. Fallback ttk vẫn
   chạy tốt (`fill="y"` tự định cỡ).
2. **Cửa sổ vừa màn hình**: tính theo `winfo_screenwidth/height` —
   rộng `min(1280, màn-rộng − 40)`, cao `min(780, màn-cao − 80)`,
   `minsize` cũng kẹp theo màn hình. Ở 1366x768 → 1280x688; ở
   1920x1080 → 1280x780 như cũ.
3. **Không tự mở wizard nữa**: xóa `root.after(600, ...)` và xóa hẳn
   phương thức `_maybe_show_wizard`. Thay bằng **nhắc nhở màu vàng**
   ở đầu thẻ "Điều khiển" (chỉ hiện khi chưa hiệu chỉnh/chưa bỏ qua):
   "Chưa hiệu chỉnh camera — bấm “Hiệu chỉnh camera” để đo 1 phút
   (khuyến nghị), hoặc bấm MỞ CAMERA để dùng ngay." Nút "🎯 Hiệu
   chỉnh camera" vẫn ở đó, mở wizard bất cứ lúc nào khi đang dừng.
4. **Nút MỞ CAMERA thứ hai, to, ngay dưới video** (cột trái):
   "▶  MỞ CAMERA — Bắt đầu giám sát", cùng lệnh `self.start()`,
   giữ lại nút "Bắt đầu giám sát" ở thẻ Điều khiển. Hai nút chia sẻ
   trạng thái qua helper mới `_set_start_buttons(state)`, gọi trong
   `start()` (disabled khi đang chạy) và `stop()` (normal khi dừng) —
   không thể lệch nhau.
5. **Test hồi quy mới `tests/test_ui_v71.py`** (5 test):
   - Headless: source không còn `.pack_propagate(False)`,
     không còn `after(600`/`_maybe_show_wizard`, có `btn_start_big`
     + "MỞ CAMERA" + `_set_start_buttons`.
   - Xvfb + CustomTkinter: dựng đúng bố cục như app.py (make_scroll
     + card + nút primary, không pack_propagate) → nút viewable,
     336x56; khởi tạo `CameraApp` thật → cả 2 nút mở camera đều
     viewable, khung cuộn phải cao > 400 px, cửa sổ cao ≤ màn hình,
     `_wiz is None` (không wizard tự mở).
   - Test `CameraApp` chạy trong thư mục tạm để `config.json` do
     app sinh ra không làm bẩn repo (tránh fail test
     `test_no_real_token_in_repo_files`).
6. **Cập nhật 2 test marker cũ trong `tests/test_core.py`** — chúng
   khẳng định hành vi cũ (lỗi): `test_app_v5_layout_markers` đòi
   `geometry("1280x800")` cố định → nay đòi `winfo_screenwidth/
   height` + `min(1280`/`min(780`; `test_app_v6_wizard_markers`
   đòi `_maybe_show_wizard` còn tồn tại → nay đòi nó **không** còn
   và `open_calibration_wizard` vẫn còn.

Không đổi: ngưỡng té ngã / ra khỏi vùng / không cử động, Telegram 3
lần / 5 phút / ack, watchdog v7, YOLO/MediaPipe, license.

## 4. Kết quả kiểm tra

- `python3 -m py_compile` tất cả file `.py`: **OK**.
- `python3 -m unittest tests.test_core tests.test_ui_v71` (headless):
  **126 test, OK, skipped=5** (3 skip cũ + 2 test GUI skip vì không
  có DISPLAY).
- `xvfb-run /tmp/ctk-test-venv/bin/python -m unittest
  tests.test_ui_v71 tests.test_core` (CustomTkinter 5.2.2, có DISPLAY):
  **126 test, OK, skipped=3** — cả 2 test GUI v7.1 đều chạy và pass.
  (Venv lab đã cài thêm `requests` + `pillow` + `python-xlib` chỉ để
  test/chụp màn hình; app trên Windows không đổi gì.)
- **Smoke run 12 giây** dưới Xvfb ở đúng cỡ màn hình user 1366x768
  (`/tmp/smoke_v71.py`): cửa sổ **1280x688**, `btn_start` 336x56
  viewable=1, `btn_start_big` 864x56 viewable=1, `wiz=None`,
  ổn định ở 1s / 6s / 11s. Probe ở màn 1280x1024: cửa sổ 1240x780,
  `btn_start` rooty=202 viewable=1, nhắc hiệu chỉnh viewable=1.
- **Ảnh chụp màn hình** `smoke_v71.png` (trong thư mục này, chỉ làm
  bằng chứng, không đẩy lên GitHub): cột phải hiện đầy đủ — thẻ Điều
  khiển + nhắc vàng + nút xanh "Bắt đầu giám sát" + nút đỏ "Dừng" +
  Test cảnh báo / Kiểm tra hệ thống / Hiệu chỉnh camera + Trạng thái;
  nút xanh lá "▶ MỞ CAMERA — Bắt đầu giám sát" to, ngay dưới video.
- Không có file secret nào được tạo/chạm: `config.json` do test sinh
  ra đã dọn sạch sau mỗi lần chạy; `telegram_config.py`/`config.json`
  không có trong workspace.

## 5. File thay đổi

- `app.py` — 4 sửa ở mục 3 (geometry, bỏ pack_propagate, bỏ wizard
  tự mở + nhắc vàng, nút MỞ CAMERA + `_set_start_buttons`).
- `tests/test_ui_v71.py` — mới, 5 test hồi quy.
- `tests/test_core.py` — cập nhật 2 test marker cũ (mục 3.6).
- `TEST_REPORT_v7.1.md` — file này.
- `smoke_v71.png` — ảnh bằng chứng (không đẩy GitHub).

## 6. Các bước cho user trên Windows (sau khi v7.1 lên GitHub)

1. `git pull` trong `D:/camera ai`, rồi `python app.py`.
2. Kiểm tra: nút xanh lá to **"▶ MỞ CAMERA — Bắt đầu giám sát"**
   nằm ngay dưới khung video, và cột phải hiện thẻ "Điều khiển" với
   nút "▶ Bắt đầu giám sát" — không còn cột phải trống.
3. Bấm **MỞ CAMERA**, đứng cách camera 2-3 m, thấy toàn thân.
4. Nhắc vàng ở thẻ Điều khiển: bấm "🎯 Hiệu chỉnh camera" khi rảnh
   (đo 1 phút), hoặc cứ dùng ngay bằng vùng mặc định.
5. Cửa sổ giờ vừa màn hình 1366x768, không còn bị cắt phần dưới.
