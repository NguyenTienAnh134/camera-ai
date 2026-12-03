# TEST_REPORT_v12 — Hiệu năng + độ chính xác (ONNX Runtime + đo dataset)

Ngày: 2026-12-03. Vòng cải tiến LỚN v12: app chạy nhanh hơn trên
laptop yếu (i5-6440HQ, CPU only) và đo được app chính xác tới đâu.
Không đổi ngưỡng phát hiện (fall aspect, góc Pose 60°, MOVE_THRESHOLD,
các mốc thời gian), logic cảnh báo (3 lần / 5 phút / nút ack),
watchdog v7, báo cáo ngày v8, đa camera v10, bộ cài đặt + updater v11.

## 1. Đã làm gì

### 1.1. Detector ONNX Runtime (mới: `onnx_detector.py`)
- `OnnxPersonDetector` — chạy `yolov8n.onnx` bằng onnxruntime
  (CPUExecutionProvider). Tiền xử lý letterbox giữ tỉ lệ như
  ultralytics export, giải mã output YOLOv8 `(1, 84, 8400)`,
  chỉ lấy class 0 (person), lọc conf, NMS (IoU 0.45).
- `TorchPersonDetector` — bọc ultralytics YOLO về **cùng hợp đồng
  đầu ra**: `detect(frame, imgsz, conf) -> [(x1, y1, x2, y2, conf)]`
  theo pixel của frame gốc. App, bench và validate dùng chung 1
  giao diện này, đổi backend không phải sửa 3 chỗ.
- `load_detector(backend)` — backend `"onnx"` mà thiếu onnxruntime,
  thiếu file `.onnx` hoặc file hỏng thì **tự về Torch + ghi chú
  vào log**, không bao giờ crash app. Backend `"torch"` mà thiếu
  ultralytics thì trả lỗi để app báo nhẹ rồi dừng như cũ.
- `load_onnx_detector()` chạy thử 1 lần bằng đúng kích thước input
  mà model khai báo (file xuất `dynamic=False` có shape cố định,
  ví dụ 1×3×640×640 — chạy dummy 64×64 sẽ bị từ chối dù file
  không hỏng) để phát hiện file hỏng ngay lúc nạp.
- `letterbox()` có đường dự phòng resize nearest-neighbour bằng
  numpy thuần khi thiếu cv2.
- Lưu ý giấy phép (như `export_onnx.py`): xuất sang ONNX **không**
  đổi giấy phép — YOLO Ultralytics vẫn AGPL-3.0 (xem NEXT_LOOP.md
  §2.3). Muốn bán app đóng thì mở source theo AGPL, hoặc mua
  Enterprise License, hoặc thay detector Apache-2.0/MIT.

### 1.2. Tích hợp vào `app.py`
- Config mới: `detector_backend` (`"torch"` mặc định | `"onnx"`),
  chuẩn hoá trong `load_config` (giá trị lạ → `"torch"`), có trong
  `config.example.json` và ô nhập ở mục Cài đặt (có hiệu lực từ lần
  bấm Mở camera kế tiếp).
- Thẻ Trạng thái hiện `Detector: Torch • yolov8n.pt • imgsz 640`
  (hoặc `ONNX • yolov8n.onnx • ...`, `○ Chưa chạy` khi chưa chạy).
- Nút mới **“📈 Đo hiệu năng”** ở thẻ Điều khiển: chỉ đo khi đang
  DỪNG (tránh nạp 2 model cùng lúc làm máy yếu quá tải), chạy luồng
  riêng (30 frame × 4 cấu hình: 640:3, 416:3, 320:3, 320:5), gợi ý
  imgsz/frame_skip tốt nhất rồi **lưu vào cài đặt** + hiện hộp thoại
  kết quả. Đang giám sát mà bấm thì app nhắc bấm Dừng trước.
- `_worker_loop` nạp detector qua `load_detector()` (thay cho
  `YOLO("yolov8n.pt")` trực tiếp) và gọi `detector.detect()`; hộp
  lớn nhất lấy bằng `_largest_box_from_list()` mới (logic lọc hộp
  như cũ). `start()` chỉ còn yêu cầu cv2 + Pillow (Torch hay ONNX
  đều được); `start()`/`stop()` xoá `person_detector`/`model`
  để **đổi backend giữa 2 lần chạy không dùng hộp cũ** của backend
  trước (sửa lỗi 3b). Worker dùng biến cục bộ `detector` nên
  `stop()` xoá giữa chừng không làm lỗi vòng lặp.
- Ghi log backend + imgsz + conf + frame_skip **mỗi lần mở app**
  (`__init__`) và mỗi lần bấm Bắt đầu — báo cáo test trên Windows
  không còn nhầm Torch hay ONNX, imgsz bao nhiêu.
- `requirements.txt`: mục ONNX viết lại cho v12 (bỏ dấu `#` ở dòng
  `onnxruntime` rồi `pip install -r requirements.txt` là dùng được;
  vẫn là tuỳ chọn — app chạy bình thường khi thiếu).

### 1.3. `bench.py` — đo cả 2 backend + gợi ý cấu hình
- `run_config()` nhận thêm detector có `.detect()` (v12) mà vẫn
  chạy được model YOLO cũ và `None` (test cũ không vỡ).
- `load_detector_for_bench(imports, backend, ...)` — nạp detector
  theo backend để đo (ONNX lỗi thì về Torch, ghi rõ).
- `suggest_config(rows)` — chọn imgsz **lớn nhất** trong số cấu hình
  ĐẠT (FPS detect ≥ 5, FPS hiển thị ≥ 15 nếu đo được), frame_skip
  nhỏ nhất; không cấu hình nào đạt thì chọn nhanh nhất (320:5);
  khâu chưa đo được thì ghi “chưa đo”, không ghi 0.0 gây hiểu lầm.
- CLI mới: `--backend torch|onnx`, `--onnx yolov8n.onnx`; cuối
  bảng in dòng “Đề xuất: …” và ghi `backend`/`backend_actual`/
  `suggestion` vào JSON.

### 1.4. `validate_dataset.py` — đo cả 2 backend, có ms/frame
- CLI mới: `--backend torch|onnx`, `--onnx`, `--imgsz`, `--conf`.
- Đọc clip qua `_detect_boxes()` chung (nhận cả detector v12 lẫn
  model YOLO cũ); **không tự về backend khi đo** — ONNX lỗi thì
  dừng lại báo lỗi (so sánh phải rõ backend nào, về lén thì số đo
  vô nghĩa).
- Mỗi clip ghi `detect_ms_per_frame` (thời gian detect trung bình
  mỗi frame detect); cuối báo cáo in tốc độ detect trung bình
  (ms/frame) theo backend; JSON ghi `backend` + `detect_ms_per_frame_avg`.
- `--synthetic` vẫn chạy như cũ (không cần model/dataset).

## 2. Kiểm tra trong lab

| Kiểm tra | Kết quả |
|---|---|
| `py_compile` tất cả file `.py` (app, bench, validate, onnx_detector, export_onnx, tests) | OK |
| Suite đầy đủ, headless (system python) | **215 test OK (skipped=14)** — trước v12 là 188, thêm 27 test mới |
| Suite đầy đủ, Xvfb + CustomTkinter 5.2.2 | **215 test OK (skipped=2)** |
| Test mới `tests/test_onnx_v12.py` (27 test) | OK: hợp đồng ONNX với session giả (hộp ra đúng ±2 px, input đúng (1,3,640,640) float32), không có người → [], session hỏng → [] không raise, NMS, letterbox, fallback ONNX→Torch, cả 2 lỗi, `normalize_backend`, Torch cùng hợp đồng, `suggest_config` (ưa imgsz lớn / nhanh nhất khi không đạt / khâu chưa đo không tính rớt), `run_config` với detector thống nhất, CLI bench `--backend onnx`, CLI validate `--backend` (synthetic + JSON, backend lạ bị từ chối), `_detect_boxes` 2 loại model, marker app/config/requirements |
| Smoke Xvfb 1366×768 (CustomTkinter, không webcam thật) | **SMOKE_V12_OK**: nút “Đo hiệu năng” hiện 336×44, `detector_text` ban đầu “○ Chưa chạy”, sau khi nạp detector giả đổi thành “Detector: ONNX • yolov8n.onnx • imgsz 640”, `_bench_done` áp imgsz 320 / frame_skip 5 vào config |
| `validate_dataset.py --synthetic 2` | Chạy OK, JSON có `backend=torch` (kết quả synthetic như cũ: Sensitivity 100%, 2 báo nhầm đều là ca `adl_sleep` cố ý không có bed zone) |
| `bench.py --frames 2 --configs 640:3,320:3` | Chạy OK, in dòng “Đề xuất: …” |
| `export_onnx.py --check yolov8n.onnx` | `KHONG THAY` (đúng — lab không có file; phải xuất trên Windows) |

Lưu ý lab (không phải lỗi v12, đã xử lý như các vòng trước):
- Lab **không có** onnxruntime / ultralytics / cv2 / `yolov8n.onnx`
  nên không chạy được inference thật — mọi test ONNX/Torch đều dùng
  mock (fake session / fake model). Venv Xvfb thiếu numpy (chỉ có
  customtkinter) làm 1 test lỗi import lúc đầu — đã cài `numpy==1.26.4`
  vào venv, giống cách các vòng trước cài `requests`.
- Smoke đầu tiên kẹt ở hộp thoại `messagebox` trong `_bench_done`
  (không ai bấm OK dưới Xvfb) — đã stub messagebox trong script
  smoke; trên Windows thật user bấm OK là xong (hành vi có sẵn của
  các nút bấm tay khác).

## 3. Cái gì CHƯA kiểm chứng trong lab — bắt buộc đo trên Windows

Lab không có model thật nên **không có con số hiệu năng/độ chính
xác thật nào** trong vòng này. Các số sau chỉ có trên máy Windows
của user (i5-6440HQ), và phải đo rồi mới kết luận ONNX có nhanh hơn
Torch không:

1. **Xuất ONNX** (1 lần, trong `D:\camera ai`, venv đã kích hoạt):
   ```
   pip install -r requirements.txt
   python export_onnx.py
   python export_onnx.py --check yolov8n.onnx
   ```
   Phải thấy `Trang thai: ok` + `Kiem tra ONNX Runtime: chay duoc`.
   Nếu lỗi thì gửi lại dòng lỗi cho Muse.
2. **Đo tốc độ 2 backend** (mỗi lệnh chạy ~1–2 phút):
   ```
   python bench.py --backend torch --frames 30 --image <anh-co-nguoi-that>.jpg --json bench_torch.json
   python bench.py --backend onnx --frames 30 --image <anh-co-nguoi-that>.jpg --json bench_onnx.json
   ```
   Gửi lại 2 bảng + 2 file JSON. So: `yolo_ms` (ms/frame detect)
   và `detect_fps` của ONNX vs Torch ở cùng imgsz.
3. **Đo nhanh trong app**: mở app, bấm Dừng (nếu đang chạy), bấm
   **“📈 Đo hiệu năng”**, chờ ~1 phút, ghi lại dòng đề xuất
   (imgsz + frame_skip). Nút này đã lưu cấu hình mới vào config.
4. **Đổi backend trong app**: mục Cài đặt → Detector: gõ `onnx` →
   Lưu cài đặt → bấm Mở camera. Thẻ Trạng thái phải hiện
   `Detector: ONNX • yolov8n.onnx`. Đi lại trước camera 1 phút,
   xem cảnh báo vẫn chạy như Torch không. Muốn về Torch thì gõ
   lại `torch`.
5. **Đo độ chính xác** (lâu, chạy nền 1–2 giờ, chỉ làm khi rảnh):
   tải GMDCSA-24 v2.1 (~2 GB, DOI 10.5281/zenodo.13354453) rồi chạy
   2 lần, 1 lần mỗi backend, so sensitivity / báo nhầm / ms/frame:
   ```
   python validate_dataset.py GMDCSA-24 --fps 30 --backend torch --json val_torch.json
   python validate_dataset.py GMDCSA-24 --fps 30 --backend onnx --json val_onnx.json
   ```
   Mục tiêu: Sensitivity ≥ 90%, báo nham theo clip ≤ 10%.
   **Không chỉnh ngưỡng để số đẹp trên cùng tập đo** (xem
   NEXT_LOOP.md §1.4).
6. **Kiểm tra fallback**: đổi tên tạm `yolov8n.onnx` thành
   `yolov8n.onnx.bak`, để backend `onnx`, bấm Mở camera — app phải
   vẫn chạy bằng Torch và ghi log “ONNX loi … tam dung Torch thay”.
   Đổi tên lại sau khi test.

## 4. File để đẩy lên GitHub (không đẩy ảnh smoke — không có)

- `app.py` — tích hợp v12 (nhãn Detector, nút Đo hiệu năng, worker
  dùng detector thống nhất, ghi log backend lúc khởi động).
- `onnx_detector.py` — **mới** (ONNX + Torch chung hợp đồng).
- `bench.py` — đo 2 backend + `suggest_config`.
- `validate_dataset.py` — `--backend` + ms/frame từng clip.
- `config.example.json` — thêm `detector_backend: "torch"`.
- `requirements.txt` — mục ONNX viết lại cho v12.
- `tests/test_onnx_v12.py` — **mới** (27 test).
- `TEST_REPORT_v12.md` — báo cáo này.

Không chạm secret; không tạo `config.json` trong workspace.
