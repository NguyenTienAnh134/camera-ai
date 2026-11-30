# Báo cáo test — Camera AI v6

> Ngày: 2026-12-01. Theo `NEXT_LOOP.md` §1 (kiểm chứng dataset), §2
> (ONNX), §3 (hiệu năng), §4 mục 1 (wizard hiệu chỉnh).
> App v5 trên GitHub commit `bb939c9`; v6 chưa đẩy lên GitHub.

## 1. V6 làm gì

| # | Việc (NEXT_LOOP.md) | File |
|---|---|---|
| 1 | Benchmark pipeline: đo riêng từng khâu (resize, YOLO, Pose, DetectorState) trên ma trận imgsz 640/416/320 × frame_skip 1/3/5, tiêu chí FPS hiển thị ≥ 15, FPS detect ≥ 5, CPU < 70% | `bench.py` (mới) |
| 2 | Harness kiểm chứng theo clip (không đo theo frame): Sensitivity / Specificity / Precision / tỉ lệ báo nhầm theo clip, hỗ trợ GMDCSA-24, URFD (thư mục ảnh), labels.csv, và `--synthetic` để test harness không cần tải dataset | `validate_dataset.py` (mới) |
| 3 | Wizard hiệu chỉnh camera 1 phút, lần đầu tự mở, bỏ qua được, mở lại bất kỳ lúc nào bằng nút "Hiệu chỉnh camera" | `calibration.py` (mới, logic thuần) + `app.py` |
| 4 | Helper xuất YOLO sang ONNX (không đổi detector mặc định — app vẫn dùng PyTorch cho tới khi đo xong) | `export_onnx.py` (mới) |
| 5 | Thêm `imgsz` + `conf` vào config (app.py + main.py + config.example.json), `onnxruntime` là dòng tùy chọn (comment) trong requirements.txt | `app.py`, `main.py`, `config.example.json`, `requirements.txt` |

## 2. Kết quả test headless (lab Linux, Python 3.12, chỉ có numpy + Pillow)

Lab **không có** cv2 / torch / ultralytics / mediapipe / onnxruntime —
đúng môi trường mà v6 phải xử lý gracefully (không crash, báo "bỏ qua").

```
python3 -m py_compile app.py main.py calibration.py bench.py \
    validate_dataset.py export_onnx.py camera_ai_core.py   -> OK
python3 -m unittest tests.test_core
    Ran 102 tests in 0.425s — OK (skipped=3)
    (v5: 78 test; v6 thêm 24 test mới, gồm 8 calibration, 6 validate,
     4 bench, 1 export_onnx, 5 marker v6)
```

3 test bị bỏ qua là các test cần màn hình thật / cv2 (ghi mp4 thật,
widget UI) — giống các vòng trước, không phải lỗi mới.

### 2.1 bench.py — chạy được, YOLO bỏ qua đúng như thiết kế

```
$ python3 bench.py --frames 10 --configs "640:3,320:3"
Thu vien thieu: cv2, ultralytics, mediapipe, onnxruntime, psutil
YOLO: BO QUA (thieu ultralytics) — chi do resize + DetectorState
KET QUA (trung vi):
imgsz skip | resize | YOLO | Pose | detect | frame | FPS hien | FPS det | CPU%
  640    3 | bo qua | bo qua | bo qua | 0.0 | 0.0 | 51737.1 | bo qua | n/a | DAT
  320    3 | bo qua | bo qua | bo qua | 0.0 | 0.0 | 89035.3 | bo qua | n/a | DAT
```

**Số FPS trên KHÔNG có giá trị hiệu năng** — nó chỉ đo vòng lặp
DetectorState rỗng (không có YOLO/Pose/resize thật). Ghi rõ ở đây để
không ai dùng số này quảng cáo: số đo thật phải chạy trên Windows
đã cài `requirements.txt`, kèm `--image` có người thật (xem §5).
Cái lab chứng minh được: bench không crash khi thiếu thư viện, bảng
in đúng định dạng, `--configs` và `--json` hoạt động, `verdict()`
đánh đúng ngưỡng (test bao phủ cả 4 trường hợp DAT/KHÔNG DAT).

### 2.2 validate_dataset.py --synthetic — harness chạy đúng, số thật

```
$ python3 validate_dataset.py --synthetic 5
Clip: 20  (TP=5 FN=0 FP=5 TN=10)
Sensitivity:            100.0%  (mục >= 90%)
Specificity:             66.7%  (mục >= 90%)
Precision:               50.0%  (mục >= 80%)
Tỉ lệ báo nhầm theo clip: 33.3%  (mục <= 10%)
Báo nham / giờ:         200.0
Clip báo nhầm: synthetic/adl_sleep-0..4 (cả 5 clip ngủ)
Clip bỏ sót té: không có
KẾT LUẬN: CHƯA ĐẠT mục tiêu
```

Đọc số này cho đúng:
- Harness **chạy đúng**: té thật bắt được 5/5, đi bộ và cúi nhặt đồ
  không báo nhầm (10/10 đúng). Đây là bằng chứng harness + DetectorState
  hoạt động, không phải bằng chứng app đạt chuẩn.
- 5 báo nhầm đều là **adl_sleep — ca khó cố ý**: nằm yên từ đầu
  (không có bed_zone trong test tổng hợp). Đây chính là lý do wizard
  bước 2 phải đo vùng giường: nằm trong vùng giường thì không báo té.
  Trên dataset thật, tỉ lệ clip "ngủ" trong ADL thấp hơn nhiều so với
  1/3 như trong bộ tổng hợp này, nên **số 33,3% này KHÔNG so sánh được
  với mục tiêu ≤ 10% trên GMDCSA-24** — nó chỉ cho thấy ca ngủ là
  nguồn báo nhầm lớn nhất, đúng như NEXT_LOOP.md §1 đã dự báo.
- Test unit khóa hành vi này lại (`test_adl_sleep_is_known_hard_case`).

### 2.3 export_onnx.py — bỏ qua đúng khi thiếu ultralytics

```
$ python3 export_onnx.py
Trang thai: skipped
Ghi chu: thieu ultralytics — chay: pip install ultralytics ...
```

Trên Windows đã cài ultralytics, lệnh sẽ xuất `yolov8n.onnx` và kiểm
tra bằng ONNX Runtime nếu có. **Xuất ONNX không đổi giấy phép**:
file ONNX vẫn là weights Ultralytics, vẫn AGPL-3.0 (NEXT_LOOP.md §2.3).

### 2.4 Wizard hiệu chỉnh — logic đã test, UI chưa test trên Windows thật

- `calibration.py`: median box (cần ≥ 3 mẫu), standing baseline
  (tâm/chiều cao), `suggest_safe_zone` (khung bao + biên 0,15, tối
  thiểu 0,50 × 0,60, luôn chứa tâm người), `suggest_bed_zone`
  (hộp nằm + biên 0,05), `apply_calibration` (ghi đè safe_zone/
  bed_zone, lưu block `calibration`, đặt `calibration_done=True`).
  Tất cả có test unit (8 test).
- `app.py`: lần đầu chạy tự mở wizard sau 0,6 giây; nút "🎯 Hiệu
  chỉnh camera" trong thẻ Điều khiển mở lại bất kỳ lúc nào; wizard
  có 3 bước (đứng 10 giây → nằm 5 giây → xem vùng gợi ý và lưu),
  nút "Bỏ qua" ở mọi bước (ghi `calibration_skipped=True` để lần
  sau không tự mở lại); đo bằng YOLO ở thread riêng, preview vẽ
  hộp người; không đo được người thì báo rõ và cho đo lại.
- **Chưa test được ở lab (không có màn hình / webcam / YOLO):**
  wizard UI thật, đo thật bằng webcam, lưu config thật — phải test
  trên Windows (xem §5). Test marker trong test_core chỉ kiểm tra
  "code có tồn tại", không kiểm tra "nhìn có đẹp không".

## 3. Lỗi tìm được và đã sửa khi test

| # | Lỗi | Sửa |
|---|---|---|
| 1 | `bench.run_config()` không trả `verdict` → test `KeyError` | `run_config()` tự tính `row["verdict"]` trước khi trả |
| 2 | `validate_dataset.py` — `score_clip` dùng `now = 1000 + i/fps` (00:16 đêm) nên ban đêm `out_time` hiệu dụng là 2 giây, không phải 5 giây | Không ảnh hưởng điểm té ngã (chỉ ảnh hưởng vùng); ghi chú ở đây, không đổi code đo — harness đo té ngã, không đo vùng |
| 3 | `app.py` wizard: so sánh `item[0] == "error"` khi item là `(frame_ndarray, box)` sẽ lỗi truth-value của numpy array | Kiểm tra `isinstance(item, tuple) and item[0] == "error"` trước |

## 4. Chưa làm / cần người dùng làm trên Windows

- [ ] `python bench.py --frames 30 --image anh_co_nguoi.jpg` trên
      i5-6440HQ, ghi bảng vào `TEST_REPORT_perf.md` (ma trận §3.3).
      Nếu imgsz 640 không đạt thì đổi mặc định app sang 320/416.
- [ ] Tải GMDCSA-24 v2.1 (~2 GB, DOI 10.5281/zenodo.13354453) rồi
      `python validate_dataset.py GMDCSA-24 --fps 30` (~1–2 giờ chạy
      nền); sau đó URFD. **Khóa ngưỡng trước khi đo, không chỉnh
      ngưỡng để số đẹp trên cùng tập** (NEXT_LOOP.md §1.3 bước 5).
- [ ] `python export_onnx.py` trên Windows, rồi bench lại file ONNX
      (so PyTorch vs ONNX Runtime trên cùng máy).
- [ ] Mở app lần đầu → wizard tự mở → đo đứng 10 giây, nằm 5 giây,
      lưu vùng gợi ý → kiểm tra `config.json` có block `calibration`.
- [ ] Test wizard ở cả 2 theme sáng/tối, màn 1366×768 (không che nút).
- [ ] Chưa làm (theo NEXT_LOOP.md, để vòng sau): chuyển hẳn sang
      ONNX Runtime, pilot EfficientDet-Lite0, hỏi báo giá Enterprise
      License, `git rm --cached yolov8n.pt`.

## 5. Hướng dẫn chạy trên Windows (cho người dùng)

```cmd
:: 1. Do hieu nang (can anh co nguoi that, vi du chup man hinh app)
python bench.py --frames 30 --image anh_co_nguoi.jpg --json bench_result.json

:: 2. Kiem chung khong can dataset (test harness)
python validate_dataset.py --synthetic 5

:: 3. Kiem chung tren dataset that (sau khi tai, xem README muc v6)
python validate_dataset.py GMDCSA-24 --fps 30 --json eval_gmdcsa.json

:: 4. Xuat ONNX (can mang lan dau de co yolov8n.pt)
python export_onnx.py
python export_onnx.py --check yolov8n.onnx

:: 5. Mo app — wizard hieu chinh tu mo lan dau
python app.py
```

> Mọi số đo trong báo cáo này là số đo trên lab Linux không có YOLO
> thật, **không phải** số đo trên laptop i5-6440HQ và **không được
> dùng để quảng cáo độ chính xác / tốc độ của app**.
