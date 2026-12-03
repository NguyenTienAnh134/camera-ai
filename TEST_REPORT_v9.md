# TEST_REPORT_v9.md — Camera AI v9: sửa lỗi thẻ Lịch sử bị co lại

## 1. Lỗi (đã có từ v5, phát hiện khi kiểm tra v8)

Trên cửa sổ **không phóng to** (1280x780, và laptop 1366x768 của user)
thẻ "Lịch sử cảnh báo" bị co lại, các nút trong thẻ không bấm được.
Trên cửa sổ phóng to 1920x1080 thì hiển thị đầy đủ. Nút "Gửi báo cáo
hôm nay" của v8 đã được nhân đôi sang thẻ Điều khiển để tạm tránh lỗi
này, nhưng bản thân thẻ Lịch sử vẫn hỏng.

### Tái hiện (trước khi sửa, Xvfb 1366x768, CustomTkinter 5.2.2)

Script `/tmp/repro_v9.py` (CameraApp thật, cửa sổ 1280x688):

| Widget | Trước khi sửa | Sau khi sửa |
|---|---|---|
| Canvas video | 840x480 | 840x203 |
| Thẻ Lịch sử | **1x1, viewable=0** | **864x156, viewable=1** |
| Listbox lịch sử | 1x1 | 840x50 (2 dòng) |
| Nút "Làm mới" | 1x1, không bấm được | 270x44, viewable=1 |
| Nút "Mở thư mục alerts" | 1x1 | 271x44, viewable=1 |
| Nút "Gửi báo cáo hôm nay" (trong Lịch sử) | 1x1 | 291x44, viewable=1 |
| Nút MỞ CAMERA | 864x56, ok | 864x56, ok |

Hóa ra không chỉ thẻ Lịch sử bị nạn: hàng trạng thái bị cắt còn
20 px, 3 chip đếm ngược còn 1 px, nút "Xem nhật ký" còn 1 px.
Nguyên nhân: cột trái xin tổng cộng **993 px** chiều cao (video
504 + nút MỞ CAMERA 56 + trạng thái 49 + chip 42 + Lịch sử 248 +
Nhật ký 44 + các pady) trong khi cột trái chỉ có **~610 px**.
Tk packer cắt bớt các widget pack sau cùng, theo thứ tự ngược.

## 2. Cách sửa (chỉ `app.py`, không đổi logic phát hiện/cảnh báo)

Chọn **video cao tự co giãn** (không làm cột trái cuộn được, vì
video là thứ user cần nhìn liên tục khi giám sát).

- Mới: `CameraApp._fit_video_height()` — đo chiều cao thật của cột
  trái (`left.winfo_height()`), trừ đi chiều cao cố định của các
  widget khác (đo bằng `winfo_reqheight()` lúc chạy, không hard-code
  số px), phần còn lại chia cho video + thẻ Lịch sử:
  - Video: `clamp(budget - lịch_sử_đầy_đủ, 200, 480)` px.
  - Nếu vẫn chật: giảm số dòng Listbox lịch sử từ 6 xuống tối thiểu
    **2 dòng** (thẻ Lịch sử vẫn >= ~120 px, nút vẫn bấm được).
  - Chỉ gọi `canvas.configure(height=...)` khi chiều cao đổi, nên
    không gây vòng lặp Configure.
- Gọi lại khi: cửa sổ resize (bind `<Configure>` trên root, gom qua
  `after_idle` để kéo cửa sổ không tính lại liên tục), mở/ẩn banner
  đỏ sức khỏe hệ thống, ẩn/hiện câu hướng dẫn trong hàng trạng thái.
- `build_ui` lưu thêm ref cần đo: `_left_frame`, `_status_row`,
  `_chips_row`, `_hist_card`, `_btn_log`. Giảm nhẹ vài pady dọc
  (trạng thái 10→8, nút MỞ CAMERA 10→8, Lịch sử/Nhật ký 8→6,
  canvas trong thẻ 12→10) để có thêm ~14 px biên an toàn.
- **Vẽ vùng an toàn không bị lệch:** tọa độ vùng là tọa độ chuẩn hóa
  (`event.x / canvas_w`, `event.y / canvas_h`), `canvas_w/h` được
  cập nhật từ sự kiện `<Configure>` của canvas (`_on_canvas_resize`),
  nên đổi chiều cao canvas thì vùng đã vẽ vẫn khớp với ảnh
  (`_draw_frame` co ảnh theo đúng `canvas_w/h`).

Không đổi: ngưỡng phát hiện té ngã / ra khỏi vùng / không cử động,
cơ chế cảnh báo 3 lần / 5 phút / ack, watchdog v7, báo cáo ngày v8,
cột phải, giao diện sáng/tối. Nút "Gửi báo cáo hôm nay" ở thẻ Điều
khiển vẫn giữ nguyên (tiện tay khi Lịch sử ở xa).

## 3. Kiểm tra

### Test mới: `tests/test_ui_v9.py` (6 test)

- Headless (không cần GUI): `_fit_video_height` tồn tại, canvas và
  Listbox được chỉnh chiều cao theo cửa sổ, đủ ref đo, đủ hook
  tính lại khi resize/banner/hướng dẫn đổi.
- Xvfb + CustomTkinter 5.2.2, màn 1366x768: CameraApp thật, thẻ Lịch
  sử >= 100 px, 3 nút trong thẻ đều viewable và cao >= 30 px,
  canvas > 200 px, nút MỞ CAMERA viewable.
- Vẽ vùng sau khi co: bấm 1 điểm polygon ở (0.25, 0.5) cho đúng
  tọa độ chuẩn hóa; kéo chữ nhật từ (0.2, 0.2) tới (0.6, 0.6) cho
  đúng vùng `(0.2, 0.2, 0.6, 0.6)` (sai số 0.02).
- Màn hình cao >= 1000 px: phóng to cửa sổ thì video cao trở lại
  (>= 400 px) và Lịch sử đủ 6 dòng; thu nhỏ lại thì Lịch sử vẫn
  hiện đủ (test này tự skip ở màn 1366x768).

### Kết quả

| Môi trường | Kết quả |
|---|---|
| `python3 -m py_compile` tất cả file `.py` | OK |
| Headless: `tests.test_core + test_ui_v71 + test_digest + test_ui_v9` | **144 test OK, skipped=8** (test GUI skip vì không có DISPLAY) |
| Xvfb 1366x768 + CustomTkinter 5.2.2, toàn bộ suite | **144 test OK, skipped=4** (test phóng to skip vì màn thấp) |
| Xvfb 1920x1080, `test_ui_v9 + test_ui_v71` | **11 test OK, skipped=0** |
| Smoke 12 giây, Xvfb 1366x768, không phóng to | Ổn định ở 1s/6s/11s: cửa sổ 1280x688, canvas 840x203, Lịch sử 864x156 (2 dòng), nút báo cáo viewable, không tự mở wizard. Ảnh `smoke_v9.png` (không đẩy GitHub) |

### Kiểm tra tay thêm (Xvfb, script `/tmp/repro_v9_max2.py`)

- Phóng to 1920x1040: canvas 1480x467, Lịch sử 1504x248 đủ 6 dòng.
- Thu nhỏ lại 1280x700: canvas 840x215, Lịch sử 864x156 (2 dòng),
  nút báo cáo vẫn viewable — co giãn 2 chiều đều đúng.

## 4. File thay đổi (v9)

- `app.py` — `_fit_video_height`, ref cột trái, hook resize/banner/
  hướng dẫn, giảm nhẹ vài pady dọc. Không đổi logic phát hiện.
- `tests/test_ui_v9.py` — mới, 6 test hồi quy.
- `TEST_REPORT_v9.md` — file này.
- `smoke_v9.png` — ảnh bằng chứng chạy thử (không đẩy GitHub).

## 5. Các bước cho user trên Windows

1. `git pull` trong `D:/camera ai`, chạy `python app.py`
   (không cần `pip install` thêm).
2. **Không phóng to cửa sổ**, kiểm tra: thẻ "Lịch sử cảnh báo" hiện
   đủ, 3 nút "Làm mới" / "Mở thư mục alerts" / "Gửi báo cáo hôm nay"
   đều bấm được; video nhỏ hơn trước một chút nhưng vẫn xem được.
3. Phóng to cửa sổ: video to trở lại, Lịch sử hiện đủ 6 dòng.
4. Kéo chuột trên video để vẽ lại vùng an toàn, kiểm tra vùng vẽ
   khớp với vị trí kéo (không bị lệch lên/xuống).
