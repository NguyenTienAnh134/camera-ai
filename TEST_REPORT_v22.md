# BÁO CÁO TEST — Camera AI v22.0.0
# "Chất lượng camera" (camera setup quality)

Ngày làm: 2026-12-04. Lab Linux, không có webcam thật — mọi kiểm
tra chất lượng hình ảnh dùng khung hình giả lập (mảng numpy).
Ngày phát hành trên GitHub: chưa đẩy (parent xử lý sau khi kiểm
tra xong).

## 1. Tính năng mới

### 1.1. Kiểm tra chất lượng camera (mới: `camera_quality.py`)
- `blur_score(frame)`: độ mờ = phương sai Laplacian (kernel 3x3
  thuần numpy, chạy được cả khi máy chưa cài OpenCV). Khung
  bàn cờ nét: 39931; làm mờ 1 lần: 3657; làm mờ 5 lần: 368;
  khung trơn/gradient: 0.8. Ngưỡng: >= 100 "tốt", 50–99
  "hơi mờ", < 50 "mờ".
- `brightness_score(frame)`: độ sáng = độ sáng trung bình
  (luminance). < 40 "tối", 40–220 "tốt", > 220 "quá sáng".
- `person_size_guidance(box, frame_w, frame_h)`: hộp người
  < 8% chiều cao khung → "quá xa", > 80% → "quá gần", còn
  lại "tốt".
- `assess_frame` / `assess_frames`: gom 3 chỉ số thành báo cáo
  (điểm số, nhãn, danh sách vấn đề + lời khuyên 1 dòng):
  "Đặt camera xa hơn 2–3m", "Bật thêm đèn", "Lau ống kính",
  "Đặt camera gần hơn (cách 2-3m, thấy toàn thân)".
- Nút "📷 Kiểm tra chất lượng camera" trong thẻ Điều khiển
  (sau "🎯 Hiệu chỉnh camera"): chạy 3 giây trên luồng riêng
  (6 mẫu × 0.5s từ khung hình đang xem), không chặn giám sát,
  xong hiện hộp thoại báo cáo. Nút bị vô hiệu hóa trong lúc
  chạy rồi tự bật lại.
- Lưu ý: khung hình phẳng/tối hoàn toàn cho blur = 0 ("mờ") —
  không đo được độ nét khi tối đen. Chấp nhận được: báo cáo
  lúc đó vẫn khuyên "Bật thêm đèn" vì độ sáng đã "tối".

### 1.2. Tự điều chỉnh FPS (Adaptive FPS)
- Lớp `AdaptiveFps` mới trong `camera_ai_core.py`: đo FPS phát
  hiện thật theo cửa sổ trượt 30 mẫu. FPS dưới 5 liên tục 10
  giây → tự tăng `frame_skip` thêm 1 (tối đa 6), ghi log
  "Tự giảm tải: frame_skip N". FPS trên 12 liên tục 30 giây →
  giảm `frame_skip` về dần giá trị đã cấu hình (không bao giờ
  thấp hơn giá trị cấu hình).
- Thẻ Trạng thái hiện frame_skip hiệu lực: "FPS: 8 • YOLO
  moi 4 frame (tự động)" — chữ "(tự động)" chỉ hiện khi khác
  giá trị đã cấu hình.
- Cấu hình mới (mặc định): `adaptive_fps: true`,
  `fps_low_threshold: 5`, `fps_high_threshold: 12`. Có công
  tắc "⚡ Tự điều chỉnh YOLO mỗi N frame theo FPS" trong
  Cài đặt + ghi chú giải thích. Tắt công tắc → chạy đúng
  `frame_skip` đã cấu hình như các bản trước.
- `load_config` chuẩn hóa: low kẹp 1–30, high kẹp low+1…60;
  kiểu sai → mặc định 5/12.

### 1.3. Gợi ý đặt camera (placement hints)
- Trong lúc giám sát, hộp người lớn nhất giữ "quá xa" hoặc
  "quá gần" liên tục 60 giây → hiện 1 lần duy nhất trong
  phiên (mỗi hướng 1 lần) nhãn vàng dưới video: "⚠️ Người
  trong hình quá nhỏ — đặt camera gần hơn (cách 2-3m, thấy
  toàn thân) để bắt té ngã chính xác hơn." (hướng "quá gần"
  tương tự: "quá lớn — đặt camera xa hơn…").
- Gợi ý tự biến mất khi kích thước người về "tốt"; không có
  người trong hình thì đồng hồ 60 giây đặt lại từ đầu.
- `start()` đặt lại bộ theo dõi gợi ý + frame_skip hiệu lực
  mỗi lần bấm MỞ CAMERA (phiên mới).

## 2. File thay đổi (để đẩy lên GitHub)
- Gốc: `app.py`, `camera_quality.py` (mới), `camera_ai_core.py`,
  `settings_backup.py`, `config.example.json`, `version.py`,
  `VERSION.txt`, `BUILD_WINDOWS.md`, `TEST_REPORT_v22.md`.
- `installer/CameraAI.iss` (chỉ tăng số phiên bản 21.0.0 →
  22.0.0, cả `#define MyAppVersion` lẫn chú thích tên file
  cài đặt).
- `tests/test_quality_v22.py` (mới, 37 test).
- `tests/test_telegram_setup_v21.py`, `tests/test_updater_v11.py`
  (chỉ sửa test cũ cứng số phiên bản 21.0.0 — xem §4).
- KHÔNG đẩy: `smoke_v22.png`, `config.json`,
  `telegram_config.py`, `yolov8n.pt`, `app.log`.

## 3. Kết quả test trong lab
- `py_compile` tất cả file `.py`: OK.
- Headless full suite: **554 test OK (skipped=16)** — trước
  v22 là 517, +37 test mới trong
  `tests/test_quality_v22.py`.
- Xvfb + CustomTkinter 5.2.2 full suite: **554 test OK
  (skipped=3)**.
- Smoke Xvfb 1366x768 (`/tmp/smoke_v22.py`, 16 kiểm tra):
  **SMOKE_V22_OK (16/16)** — app mở lên hiện v22.0.0, video
  203 px, nút "Kiểm tra chất lượng camera" nhìn thấy được,
  công tắc adaptive bật mặc định, FPS ban đầu "--", kiểm tra
  chất lượng trên khung bàn cờ giả lập báo "Độ mờ: 39931
  (tốt) / Độ sáng: 128 (tốt) / Kích thước người: tốt" + "✅
  Chất lượng camera tốt", nút tự bật lại sau khi chạy, gợi ý
  "quá nhỏ" hiện đúng, video vẫn 160 px (sàn v9) + Lịch sử
  vẫn 2 dòng khi gợi ý hiện, gợi ý đổi sang "quá lớn" rồi
  ẩn khi "tốt", FPS text hiện "FPS: 7 • YOLO moi 4 frame
  (tự động)", AdaptiveFps tăng 3→4 sau 10 giây FPS thấp,
  0 lỗi callback Tk. Ảnh: `smoke_v22.png` (KHÔNG đẩy) chụp
  gợi ý vàng dưới video, FPS text có "(tự động)", nút kiểm
  tra chất lượng trong thẻ Điều khiển.

### Test mới bao gồm
- Blur: khung nét > khung mờ (thứ tự đúng), nhãn tốt/hơi
  mờ/mờ, khung tối phẳng cho blur 0.
- Độ sáng: tối (15) / bình thường (128) / quá sáng (240)
  + nhãn đúng.
- Kích thước người: ngưỡng đúng ở đúng 8% (xa) và 80%
  (gần), 50% là "tốt", hộp rỗng/không có → "không thấy".
- `assess_frame`/`assess_frames`: báo cáo có đủ 3 chỉ số,
  vấn đề + lời khuyên, tóm tắt đúng.
- AdaptiveFps: tăng sau 10 giây FPS thấp, giảm sau 30 giây
  FPS cao (chạy qua API công khai: tăng trước rồi giảm),
  không bao giờ dưới base_skip, không bao giờ trên 6, FPS
  giữa ngưỡng đặt lại đồng hồ, FPS không hợp lệ bị bỏ qua,
  trung bình/reset.
- PlacementHintTracker: hiện sau 60 giây, biến mất khi
  "tốt", 1 lần/phiên mỗi hướng, không có người đặt lại đồng
  hồ, `reset()` cho phiên mới.
- Config: mặc định `adaptive_fps=True`, `fps_low=5`,
  `fps_high=12`; chuẩn hóa (low 0→1, high 1→low+1=2, kiểu
  sai → mặc định); backup giữ đủ 3 khóa mới;
  `config.example.json` có đủ 3 khóa.
- Marker: đủ phương thức/hàm v22 trong `app.py`,
  `camera_ai_core.py`, `camera_quality.py`; phiên bản 22.0.0
  ở 3 chỗ (version.py, VERSION.txt, CameraAI.iss).

## 4. Lỗi gặp trong lúc làm (đã sửa)
1. Full suite fail 2 test do test cũ cứng số "21.0.0" (mẫu
   đã gặp ở v12/v15/v18):
   - `tests/test_telegram_setup_v21.py:481`
     `test_version_21_everywhere` assert
     `version.VERSION == "21.0.0"`. Sửa: bỏ assert cứng
     (chú thích của chính test đã nói "không cứng số cố
     định"), chỉ giữ kiểm tra 3 chỗ đồng nhất + 3 phần số.
   - `tests/test_updater_v11.py:184`
     `test_packaging_files_exist_and_mention_spec` assert
     `CameraAI-Setup-{version.VERSION}.exe` trong
     `BUILD_WINDOWS.md`, nhưng tài liệu vẫn ghi 21.0.0 ở 2
     chỗ. Sửa: cập nhật `BUILD_WINDOWS.md` lên 22.0.0 (tên
     file cài đặt + bước test) và 2 chú thích trong
     `installer/CameraAI.iss` cũng lên 22.0.0.
2. Test step-down đầu tiên của AdaptiveFps sai thiết kế:
   dùng `AdaptiveFps(base_skip=4)` rồi mong giảm xuống 3 —
   nhưng base_skip là sàn nên không bao giờ giảm dưới 4.
   Sửa: chạy qua API công khai (tăng lên trước rồi giảm về).
3. Smoke lần 1 (11/16): 2 luồng nền (`_quality_check_thread`
   của v22 và `_check_update_async` của v11) gọi `root.after`
   bị `RuntimeError: main thread is not in main loop` — vì
   script smoke lái UI bằng vòng `root.update()` thay vì
   `mainloop()`. Đây là lỗi của harness smoke, KHÔNG phải
   lỗi app (app thật chạy `mainloop()`, và mọi luồng nền
   trong app — bench, worker, updater — đều dùng `root.after`
   theo đúng mẫu này). Sửa: viết lại smoke chạy bằng
   `mainloop()` + `root.after` theo từng bước. Đồng thời
   phát hiện video còn 160 px khi gợi ý hiện (xem §5.4) —
   chấp nhận vì đó là sàn v9 khi không gian chật, Lịch sử
   vẫn giữ 2 dòng, mọi nút vẫn nhìn thấy được.

## 5. Cần test trên Windows (lab không làm được)
1. **Ống kính mờ / bẩn:** bấm "📷 Kiểm tra chất lượng
   camera" khi ống kính bị mờ tay/bụi — phải báo "mờ" + lời
   khuyên "Lau ống kính". Lau sạch rồi kiểm tra lại → "tốt".
2. **Phòng tối:** tắt đèn, kiểm tra → phải báo "tối" + "Bật
   thêm đèn". Bật đèn → "tốt".
3. **Người quá xa / quá gần:** đứng xa > 4m (chỉ thấy người
   nhỏ) rồi đứng 60 giây → gợi ý vàng "quá nhỏ" hiện 1 lần.
   Đứng sát camera (chỉ thấy nửa người) 60 giây → gợi ý
   "quá lớn". Đứng đúng 2–3m thấy toàn thân → gợi ý biến mất.
4. **Máy yếu (FPS thấp):** trên laptop i5-6440HQ, nếu FPS
   phát hiện tụt dưới 5 liên tục 10 giây → log phải có dòng
   "Tự giảm tải: frame_skip N" và FPS text hiện "(tự động)".
   Khi FPS hồi trên 12 trong 30 giây → frame_skip giảm dần
   về giá trị cấu hình. (Lab không đo được FPS thật vì không
   có webcam/YOLO chạy thật.)
5. **Công tắc tắt adaptive:** tắt "⚡ Tự điều chỉnh…" trong
   Cài đặt, FPS thấp → frame_skip KHÔNG tự đổi, FPS text
   không có "(tự động)".
6. Hồi quy nhanh: MỞ CAMERA, test cảnh báo, chuyển camera
   (v10), "Kiểm tra cập nhật" (v11), "Đo hiệu năng" (v12),
   sao lưu/khôi phục (v13), 2 người (v14/v15), dashboard
   "Hôm nay" (v16), âm thanh (v17), khay hệ thống (v18),
   giờ yên lặng (v19/v20), wizard Telegram (v21) — tất cả
   vẫn như cũ.

## 6. Không đổi trong vòng này (theo yêu cầu)
- Ngưỡng phát hiện té ngã / vùng an toàn / không cử động,
  hợp đồng cảnh báo (3 lần / 5 phút / nút ack, theo từng
  người), watchdog v7, digest v8/v16, đa camera v10, updater
  v11, ONNX v12, polish v13, âm thanh v17, khay hệ thống
  v18, giờ yên lặng + dọn dữ liệu v19/v20 — không sửa.
- Không đụng bí mật (token Telegram, `telegram_config.py`,
  `config.json`); không tạo `config.json` trong workspace
  (test dùng thư mục tạm).
- Giấy phép thương mại: YOLO vẫn AGPL-3.0 — nhắc lại, app
  đóng muốn bán vẫn cần Enterprise License hoặc đổi detector
  (xem RESEARCH.md).
