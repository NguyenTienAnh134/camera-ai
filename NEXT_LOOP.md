# Kế hoạch vòng lặp tiếp theo — Camera AI (sau v5)

> Ngày viết: 2026-12-01 (nghiên cứu bổ sung, chỉ viết kế hoạch — **không sửa code**).
> Trạng thái app hiện tại: **v5 trên GitHub, commit `bb939c9`** — YOLOv8n + MediaPipe Pose phát hiện té ngã, vùng an toàn polygon, không cử động với EMA smoothing, Telegram 3 lần / 5 phút / nút ack / leo thang người thứ 2, báo KHẨN khi nằm lâu 90 giây sau té, âm thanh YAMNet (tùy chọn, mặc định tắt), giao diện CustomTkinter với fallback ttk (`ui_kit.py`), chạy trên laptop CPU Intel i5-6440HQ (không dựa vào GPU GeForce 940M).
> Tài liệu này **xây tiếp trên `RESEARCH.md`, không lặp lại nó**. `RESEARCH.md` đã có: so sánh phương pháp té ngã, bảng model pose, bảng giấy phép, bảng dataset, roadmap P0/P1/P2. Đọc `RESEARCH.md` trước khi đọc file này. Mọi con số độ chính xác / tốc độ dưới đây là **kết quả báo cáo của tác giả gốc trên phần cứng của họ — không phải số đo trên laptop i5-6440HQ của chúng ta**, và không được dùng để quảng cáo.

---

## Tóm tắt nhanh (đọc 2 phút)

1. **Việc quan trọng nhất của vòng tiếp theo không phải thêm tính năng, mà là đo.** Tới nay app chưa từng được đo trên một dataset chuẩn nào. Vòng này phải chạy `DetectorState` trên GMDCSA-24 (160 clip) rồi URFD (70 clip) và công bố 4 số: Sensitivity, Specificity, Precision, tỉ lệ báo nhầm theo clip. Mục tiêu thực tế: Sensitivity ≥ 90%, tỉ lệ báo nhầm ≤ 10%.
2. **Chuyển sang ONNX Runtime: GO (làm), nhưng phải đo trên máy thật.** Xuất `yolov8n.pt` sang ONNX là 1 lệnh, ONNX Runtime nhẹ hơn PyTorch và là bước bắt buộc nếu sau này muốn thay detector. **OpenVINO: NO-GO làm mặc định** — bằng chứng mâu thuẫn nhau (có nghiên cứu giảm 30–60% độ trễ trên i7-6700, có benchmark OpenVINO chậm nhất trên máy ảo 1 nhân, có test i5-10300H cho OpenVINO ≈ CPU thường). Chỉ bật OpenVINO sau khi đo thắng trên chính i5-6440HQ.
3. **Xuất ONNX không gỡ được giấy phép AGPL.** Ultralytics khẳng định (xem §2.3): code, model, kiến trúc, pipeline huấn luyện **và cả model tự train** đều AGPL-3.0; muốn bán đóng mã nguồn thì hoặc mở toàn bộ mã nguồn, hoặc mua Enterprise License. Đổi sang ONNX không "rửa" được license. Muốn bán đóng thì phải thay detector bằng model Apache-2.0/MIT — ứng viên số 1 để thử là **EfficientDet-Lite0** (đã có sẵn trong stack MediaPipe của app), số 2 là **RTMDet-tiny**.
4. **Hiệu năng trên i5-6440HQ là bài toán sống còn, không phải tối ưu phụ.** Số chính thức của Ultralytics (80,4 ms/ảnh cho YOLOv8n @640 trên CPU ONNX) chỉ cho ~12 ảnh/giây tối đa — mà đó là CPU benchmark của họ, không phải i5-6440HQ đời 2015. Với `frame_skip=3` và camera 30 fps, app cần ~10 lần detect/giây mới kịp; trên máy này khả năng chỉ được 5–10. Đòn bẩy lớn nhất theo thứ tự: giảm `imgsz` xuống 320–416, giữ `frame_skip=3`, chỉ chạy Pose trên crop người, bỏ qua frame không có chuyển động.
5. **5 tính năng tiếp theo (xếp hạng ở §4):** (1) wizard hiệu chỉnh camera 1 phút, (2) camera IP RTSP / nhiều camera, (3) cảnh báo sức khỏe hệ thống (mất camera/mic/Telegram), (4) báo cáo hành vi theo ngày, (5) trình cài đặt + cập nhật tự động + license server. Giao diện tiếp tục cải tiến theo vòng lặp riêng (§5).

---

## 1. Kiểm chứng té ngã trên GMDCSA-24 và URFD — làm thế nào cho đúng

### 1.1 Tải dataset ở đâu (link đã xác minh ngày 2026-12-01)

| Dataset | Tải ở đâu | Kích thước / nội dung | Giấy phép |
|---|---|---|---|
| **GMDCSA-24 (ưu tiên 1)** | DOI Zenodo v2.1: https://doi.org/10.5281/zenodo.13354453 — repo GitHub: https://github.com/ekramalam/GMDCSA24-A-Dataset-for-Human-Fall-Detection-in-Videos — bài mô tả: https://pmc.ncbi.nlm.nih.gov/articles/PMC11416611/ | ~1,95 GB; **160 clip (81 té + 79 sinh hoạt)**, 4 người, webcam laptop HP 348 G5 (Core i5 thế hệ 8, 720p, 30 fps) — **rất giống phần cứng mục tiêu của chúng ta** | CC BY 4.0 |
| **URFD (ưu tiên 2)** | Trang gốc: http://fenix.ur.edu.pl/~mkepski/ds/uf.html (một số bài trích dạng `http://fenix.univ.rzeszow.pl/mkepski/ds/uf.html` — nếu link này lỗi thì thử link còn lại; **kiểm tra lại trước khi tải**, không tự đoán URL khác) | ~5,38 GB; **70 clip (30 té + 40 sinh hoạt)**, 5 người, 2 camera Kinect (RGB + Depth + IMU), clip dài 2,11–13,57 giây | Nghiên cứu, cần trích dẫn bài gốc (Kwolek & Kepski 2014) |
| Dự phòng | Le2i FDD qua Kaggle (17,44 GB, 222 clip) — chỉ khi cần thêm dữ liệu; UP-Fall (~850 GB) và NTU RGB+D (10–77 GB) **không tải** — quá nặng, NTU lại cấm dùng thương mại | — | Xem `RESEARCH.md` §7 |

Lưu ý về phiên bản GMDCSA-24: v2.0 có DOI https://doi.org/10.5281/zenodo.12921216, v2.1 có DOI https://doi.org/10.5281/zenodo.13354453. **Tải v2.1** (mới nhất). Một bài báo 2026 còn trích Zenodo record `https://zenodo.org/records/12921216` — đó là v2.0, dùng được nhưng cũ hơn.

### 1.2 Cấu trúc file (để viết harness cho đúng)

**GMDCSA-24** (theo bài mô tả trên PMC):
```
GMDCSA-24/
  Subject 1/  Subject 2/  Subject 3/  Subject 4/
    ADL/   Fall/
    ADL.csv  Fall.csv        # tên file, loại hoạt động, độ dài clip, subject, khung giờ
```
- Mỗi thư mục `ADL/` và `Fall/` chứa clip `.mp4`. Subject 1 có 16 + 16 clip; tổng 160 clip.
- Điểm mạnh của tập này: các clip sinh hoạt **cố tình dễ nhầm với té ngã** — ngủ, nhặt đồ dưới đất, chống đẩy. Đây chính là phép thử cho tỉ lệ báo nhầm của chúng ta.
- Clip quay bằng webcam laptop 720p, 30 fps, không nén thêm — gần với video webcam thật của người dùng hơn các tập quay bằng Kinect.

**URFD** (theo các bài dùng tập này):
```
URFD/
  fall-01/ ... fall-30/     # 30 clip té (2 camera: camera 0 ngang tầm, camera 1 trên trần)
  adl-01/  ... adl-40/      # 40 clip sinh hoạt, chỉ camera 0
  # mỗi clip là chuỗi ảnh RGB + ảnh depth + dữ liệu gia tốc (CSV)
```
- **Chỉ dùng Camera 0, chỉ dùng ảnh RGB** — vì app của chúng ta chỉ có 1 webcam RGB, không có depth, không có cảm biến đeo. Dùng depth/IMU sẽ cho số đẹp nhưng không phản ánh app thật.
- Các loại té: té từ tư thế đứng, té từ ghế ngồi. Các sinh hoạt: đi bộ, ngồi xuống ghế, nhặt đồ, cúi người, nằm trên giường.
- Hạn chế đã biết: diễn viên đều là người trẻ khỏe **giả vờ ngã** lên đệm; người già thật ngã khác hẳn. Kết quả trên URFD là **trần trên** (upper bound), không phải số thực tế ngoài đời.

### 1.3 Thiết kế harness kiểm chứng (chỉ kế hoạch — chưa viết code)

Tạo script mới `evaluate.py` (đặt ngoài `app.py` / `main.py`, chỉ chạy khi cần test), làm đúng 5 bước:

**Bước 1 — Đọc clip.** Dùng `cv2.VideoCapture(clip_path)`, lấy `fps` thật của clip (GMDCSA-24: 30 fps; URFD: 30 fps). Resize mỗi frame về 640×480 như app thật. **Không dùng `frame_skip` khác với app** — harness phải chạy đúng cấu hình app đang bán (`frame_skip=3` mặc định).

**Bước 2 — Chạy đúng pipeline của app, không chạy shortcut.** Mỗi frame detect:
- YOLO (hoặc ONNX, xem §2) lấy box người lớn nhất → `DetectorState.update(box, 640, 480, now, pose_lying=...)`, với `now = frame_index / fps` (thời gian trong clip, không phải `time.time()`).
- Pose: chạy MediaPipe trên crop quanh box người (như app v3+), lấy góc thân vai–hông → `pose_lying`.
- Ghi lại: thời điểm đầu tiên `st["lying"]` thành True (nếu có), và thời điểm đầu tiên `st["outside"]` / `st["inactive"]` (chỉ để tham khảo, không tính vào điểm té ngã).

**Bước 3 — Quyết định theo clip (clip-level, không phải frame-level).** Đây là điểm quan trọng nhất, vì nhiều người đo sai ở đây:
- Một clip được tính là **dương tính (app báo té)** nếu `DetectorState` báo té **bất kỳ lúc nào** trong clip.
- Một clip té thật mà app không báo lần nào = **miss (false negative)**.
- Một clip sinh hoạt mà app báo té = **false alarm (false positive)**.
- **Không đo theo frame** (ví dụ "trong 900 frame có 800 frame đúng"): đo theo frame làm specificity phình lên gần 100% một cách giả tạo, vì phần lớn frame trong clip là đứng/yên bình thường. Bài học này có bằng chứng: một nghiên cứu validation báo cáo specificity 99,9984% (735.840/735.852 lát cắt 1 phút đúng) nhưng **43% số cảnh báo gửi đi là báo nhầm** (12/28 cảnh báo) — xem nguồn §6.1. Vì vậy phải báo cáo cả 2 loại số, và số theo clip mới là số quyết định.

**Bước 4 — Tính 4 số + 2 số phụ, ghi vào `TEST_REPORT_eval.md`:**
| Chỉ số | Công thức | Mục tiêu v6 |
|---|---|---|
| Sensitivity (Recall) | TP / (TP + FN) — bắt được bao nhiêu % té thật | ≥ 90% |
| Specificity | TN / (TN + FP) — đúng bao nhiêu % sinh hoạt thường | ≥ 90% |
| Precision | TP / (TP + FP) — trong số cảnh báo gửi đi, bao nhiêu % là té thật | ≥ 80% (repo MIT tốt nhất tìm được chỉ đạt 80% — xem `RESEARCH.md` §1.2) |
| **Tỉ lệ báo nhầm (theo clip)** | FP / (TN + FP) = 1 − Specificity, tính theo clip | **≤ 10%** |
| False alarms / giờ | số báo nhầm / tổng giờ video sinh hoạt | ghi để tham khảo, càng thấp càng tốt |
| Độ trễ báo té (giây) | thời gian từ lúc người chạm đất (xem CSV/annotation) tới lúc app báo | ≤ 5 giây (3 giây giữ tư thế + ~1–2 giây xử lý) |

- **Không bao giờ chỉ báo cáo accuracy tổng.** Vì té ít, sinh hoạt nhiều — accuracy 95% vẫn có thể là bỏ sót hết té thật.
- Chia kết quả theo từng subject (leave-one-subject-out): chạy 4 lần, mỗi lần loại 1 subject ra khỏi phần "hiệu chỉnh ngưỡng" rồi đo trên subject đó — để biết app có khái quát được sang người mới không, hay chỉ nhớ mặt 4 diễn viên trong tập.
- Ghi kèm danh sách **mọi clip báo nhầm** (tên file + loại sinh hoạt: ngủ / nhặt đồ / chống đẩy...) — danh sách này là đầu vào trực tiếp để sửa ngưỡng ở vòng sau, quý hơn mọi con số tổng.

**Bước 5 — Quy tắc chống tự lừa mình (lock trước khi đo):**
1. Khóa ngưỡng (`fall_time=3,0`, góc Pose 60°, bỏ phiếu 3/5, `MOVE_THRESHOLD`, vận tốc rơi 120 px/s) **trước khi chạy**; ghi hash commit vào báo cáo.
2. Không được chỉnh ngưỡng rồi chạy lại trên cùng tập test cho tới khi số đẹp — đó là overfitting vào tập test. Muốn chỉnh thì chia GMDCSA-24 thành 2 nửa: nửa A để chỉnh, nửa B để đo lần cuối (hoặc chỉnh trên GMDCSA-24, đo chốt trên URFD).
3. Chạy cả 2 dataset, báo cáo riêng từng tập — không gộp số. GMDCSA-24 đo báo nhầm (vì có ca khó), URFD đo sensitivity (vì té đa dạng hơn).

**Ước tính công sức:** tải dataset ~30 phút (GMDCSA-24 ~2 GB); viết harness ~0,5–1 ngày; chạy 160 clip: mỗi clip ~5–10 giây video, detect mỗi 3 frame → khoảng 1–2 giờ chạy trên i5-6440HQ (chạy nền, không cần ngồi canh); phân tích + báo cáo ~0,5 ngày. **Tổng: 2–3 ngày làm việc cho lần đo đầu tiên**, các lần sau chỉ còn ~2 giờ chạy lại.

### 1.4 Các cạm bẫy đã biết trước (đừng để mất thời gian)

- **URFD link gốc hay chết / đổi domain** (`fenix.ur.edu.pl` ↔ `fenix.univ.rzeszow.pl`). Nếu cả 2 đều lỗi, tìm mirror qua Papers With Code: https://paperswithcode.com/dataset/urfd-dataset (link này đã xác minh qua kết quả tìm kiếm).
- **GMDCSA-24 CSV có thể thiếu timestamp té chính xác** — nếu không có annotation từng frame, độ trễ báo té chỉ đo được gần đúng (lấy thời điểm giữa clip làm mốc). Chấp nhận được cho vòng đầu.
- **Clip URFD là chuỗi ảnh, không phải 1 file mp4** — harness phải hỗ trợ đọc thư mục ảnh theo thứ tự tên file, không chỉ `VideoCapture(mp4)`.
- **Người trong clip nhỏ / xa** — box < 50×40 px sẽ bị `is_valid_person_box` loại (đúng theo thiết kế v3). Nếu nhiều clip té bị loại vì lý do này, đó là phát hiện quan trọng: ngưỡng kích thước box cần hạ khi camera đặt xa — ghi vào báo cáo, đừng âm thầm hạ ngưỡng để số đẹp.

---

## 2. ONNX Runtime / OpenVINO — có nên chuyển không?

### 2.1 Cách xuất và chạy (kỹ thuật)

Xuất từ model hiện tại (1 lệnh, làm trên máy dev, không cần sửa app trước):
```python
from ultralytics import YOLO
model = YOLO("yolov8n.pt")
model.export(format="onnx")          # ra yolov8n.onnx
# Tùy chọn: model.export(format="openvino")  # ra thư mục yolov8n_openvino_model/
```
Chạy bằng ONNX Runtime (thay cho `ultralytics` khi inference):
```python
import onnxruntime as ort
sess = ort.InferenceSession("yolov8n.onnx", providers=["CPUExecutionProvider"])
# Lưu ý: output ONNX thô là [1, 84, 8400] — phải tự viết NMS + lọc class person (cls 0)
# Ultralytics có sẵn YOLO("yolov8n.onnx") để dùng API cũ, nhưng như vậy vẫn phụ thuộc
# package ultralytics (AGPL) — xem §2.3. Muốn gỡ hẳn ultralytics thì phải tự viết
# tiền xử lý + hậu xử lý (letterbox, NMS), khoảng 100–150 dòng, đã có nhiều ví dụ
# mẫu công khai (kiểm tra license từng ví dụ trước khi copy).
```

### 2.2 Tốc độ: số liệu đã xác minh — và vì sao không được tin mù

| Nguồn | YOLOv8n @640 | Ghi chú |
|---|---|---|
| Ultralytics chính thức (docs, bảng CPU ONNX) | **80,4 ms/ảnh ≈ 12,4 ảnh/giây**; YOLO11n **56,1 ms**, YOLO26n **38,9 ms** (cùng bảng) | CPU benchmark của hãng, không ghi rõ CPU nào; YOLO11n mAP 39,5 (hơn v8n 37,3), YOLO26n mAP 40,6 |
| Nghiên cứu độc lập (Research Square, 2026, đo trên 3 CPU thật, thử nghiệm ngẫu nhiên xen kẽ) | v8n → v11n chỉ nhanh hơn **1–12%**, v11n → v26n nhanh hơn **14–22%** — **chỉ bằng ~1/3 mức cải thiện mà bảng chính thức gợi ý (~30%)** | Kết luận của họ: "mức tăng theo từng phiên bản là giả thuyết cần kiểm chứng trên dữ liệu và CPU mục tiêu" — **đừng nâng cấp model chỉ vì bảng quảng cáo** |
| Benchmark độc lập Hauss (30 lần chạy/engine, máy ảo 1 nhân/2 luồng) | TFLite **160,7 ms (6,22 FPS)** thắng; ONNX **199,7 ms (5,01 FPS)**; PyTorch **221,4 ms (4,52 FPS)**; OpenVINO **264,0 ms (3,79 FPS)** chậm nhất | Máy ảo + ít nhân làm OpenVINO thiệt; tác giả cảnh báo "chỉ dùng OpenVINO khi có phần cứng Intel thật, đủ tài nguyên" |
| Nghiên cứu công nghiệp (arXiv 2026, i7-6700 4 nhân/8 luồng + Xeon) | **OpenVINO nhanh nhất trên CPU Intel**, giảm độ trễ YOLOv8 **30–60%** so với baseline; trên ARM thì ONNX Runtime thắng | Đo trên máy bàn thật, không phải máy ảo — đáng tin hơn cho trường hợp của chúng ta |
| Test i5-10300H (Medium, YOLOX-nano, ONNX Runtime) | OpenVINO **67–73 FPS**, CPU EP thường **66–71 FPS** — gần như bằng nhau; OpenVINO chỉ mượt hơn ở độ trễ đỉnh (tmax 17 ms so với 20 ms) | CPU đời Comet Lake, gần với i5-6440HQ hơn các benchmark trên; cho thấy trên CPU Intel tầm trung, OpenVINO có thể **không nhanh hơn đáng kể** |

**Kết luận về tốc độ:**
- ONNX Runtime so với PyTorch hiện tại: kỳ vọng thực tế **nhanh hơn ~10–30%** (199 ms so với 221 ms trong benchmark Hauss; bảng chính thức không có số PyTorch để so trực tiếp). Không phải "nhanh gấp đôi" như nhiều bài blog quảng cáo.
- OpenVINO so với ONNX Runtime CPU: **không chắc chắn** — từ chậm hơn (máy ảo) tới nhanh hơn 30–60% (máy bàn i7). Chỉ có một cách biết: **đo trên chính i5-6440HQ**.
- Đổi YOLOv8n → YOLO11n: kỳ vọng thực tế chỉ **nhanh hơn 1–12%** và chính xác hơn ~2 điểm mAP trên COCO (chưa chắc đã hơn trên video té ngã). Không đáng để đổi chỉ vì tốc độ; chỉ đổi nếu cần mAP cao hơn và đã đo thử.
- YOLO26n: nhanh hơn đáng kể trên lý thuyết (38,9 ms) nhưng là model mới nhất (tháng 1/2026 theo docs Ultralytics), hệ sinh thái / ví dụ ONNX còn ít, và **vẫn AGPL-3.0** — không giải quyết được vấn đề giấy phép (§2.3). Hoãn tới khi đã có ONNX pipeline ổn định.

### 2.3 Giấy phép — phần quan trọng nhất của §2 (đọc kỹ, không phải tư vấn pháp lý)

**Xuất sang ONNX không thay đổi giấy phép.** Ultralytics viết rõ trên trang license của họ (đã xác minh ngày 2026-12-01):
- YOLOv5 / v8 / v11 / v26 đều **AGPL-3.0**. Phạm vi bao phủ không chỉ package Python mà cả **"code, models, architectures, training pipelines, or trained or fine-tuned models"** — tức là cả model đã train / fine-tune.
- **Kể cả khi tự train từ đầu, không dùng weight có sẵn, chỉ dùng nội bộ / R&D, hoặc chạy sau API/SaaS**, vẫn phải hoặc (a) mở toàn bộ mã nguồn project theo AGPL-3.0, hoặc (b) mua **Ultralytics Enterprise License** (giá không công khai, phải liên hệ báo giá).
- Tuân thủ AGPL nghĩa là công khai toàn bộ source tương ứng của toàn bộ chương trình phái sinh, gồm app lớn hơn, script, file cấu hình và, khi áp dụng, cả model weights.
- Nguồn: https://www.ultralytics.com/license và https://www.ultralytics.com/blog/is-yolo-free-for-commercial-use (bài giải thích chính thức của Ultralytics).

Hệ quả thực tế cho chúng ta:
1. **Dùng `yolov8n.onnx` (xuất từ `yolov8n.pt` của Ultralytics) trong app đóng vẫn là AGPL** — vì weights vẫn là weights của Ultralytics. Không có cách "rửa" license bằng cách đổi định dạng file.
2. **Dùng ONNX model YOLO từ nguồn khác cũng không an toàn tự động** — phải kiểm tra license của từng checkpoint: nhiều model "YOLO" trên mạng thực chất là weights train bằng code Ultralytics → vẫn AGPL theo cách hiểu của Ultralytics.
3. **Ba hướng hợp pháp để bán đóng mã nguồn** (theo thứ tự nên làm):
   - **(A) Mua Enterprise License** — giữ nguyên YOLO, không đổi code. Cần liên hệ Ultralytics báo giá trước khi cam kết ngày bán. Nhược: chi phí chưa biết, phụ thuộc nhà cung cấp.
   - **(B) Thay detector bằng model Apache-2.0/MIT** — xem §2.4. Tốn công nhất nhưng gỡ được rủi ro vĩnh viễn, và là hướng `RESEARCH.md` §5.2 đã khuyến nghị.
   - **(C) Mở mã nguồn toàn bộ app theo AGPL-3.0** — bán dịch vụ / hỗ trợ / phần cứng kèm theo thay vì bán license phần mềm. Chỉ chọn nếu chấp nhận mô hình kinh doanh mở.
4. **Không phải tư vấn pháp lý.** Trước khi bán chính thức, nhờ luật sư sở hữu trí tuệ đọc lại license theo đúng kiến trúc lúc đó (on-device vs SaaS, cách phân phối). Mọi quyết định ở đây là tạm thời, theo thông tin công khai tới 2026-12-01.

### 2.4 Các detector thay thế được phép dùng cho app đóng (đã xác minh license)

| Ứng viên | Giấy phép (đã xác minh) | Ưu điểm | Nhược điểm / rủi ro | Thứ tự thử |
|---|---|---|---|---|
| **EfficientDet-Lite0** (MediaPipe Object Detector) | **Apache-2.0** — model `.tflite` chính thức của Google, 13,8 MB, input 320×320; Lite2 23,1 MB, input 448×448 | Đã nằm trong stack MediaPipe của app (cùng framework với Pose + YAMNet); chạy TFLite/LiteRT, nhẹ, không cần PyTorch; có sẵn trong `mediapipe` Python | mAP thấp hơn YOLOv8n trên COCO (chỉ đo được trên tập chung, chưa đo trên video té ngã); chỉ detect, không có pose — vẫn cần MediaPipe Pose riêng (đã có) | **Thử đầu tiên** |
| **RTMDet-tiny** (OpenMMLab, đi kèm RTMPose) | Code **Apache-2.0** (MMDetection); weights theo tuyên bố của các mirror là Apache-2.0 — **phải kiểm tra lại file LICENSE trong repo gốc trước khi ship** | Nhẹ, thiết kế cho real-time; đi cặp tự nhiên với RTMPose (cũng Apache-2.0, xem dưới) | Hệ sinh thái Python nặng (mmcv/mmengine) nếu dùng nguyên stack; nên dùng bản ONNX export thay vì cài MMPose đầy đủ | Thử thứ hai |
| **RTMPose-tiny/s** (thay MediaPipe Pose, không phải thay detector) | **Apache-2.0** (MMPose); RTMPose-m: 75,8 AP trên COCO, 90+ FPS trên CPU i7-11700 (số của tác giả); RTMPose-t: 68,5 AP | Chính xác hơn MediaPipe Pose trên COCO (so sánh trong `RESEARCH.md` §4: RTMPose AP 0,912 so với MediaPipe 0,861); 17 keypoint COCO, đủ cho góc thân | Top-down: cần box người trước (vẫn cần detector); cài đặt phức tạp hơn MediaPipe | Thử sau khi đã có detector permissive |
| **RF-DETR-Nano** (Roboflow) | **Apache-2.0** — cả code và weights COCO đều Apache-2.0, được Roboflow xác nhận "dùng thương mại, không cần mở source, không mất phí" | mAP cao nhất trong nhóm permissive: COCO mAP50 67,6, mAP50:95 48,4 (Nano); có cả bản keypoint/pose | Là transformer — **chưa có số CPU nào trên i5 yếu** (số latency 2,32 ms là trên GPU T4); trên i5-6440HQ có thể chậm hơn YOLOv8n rất nhiều; cần đo trước khi tin | Thử thứ ba, chỉ sau khi đo CPU |
| **YOLOX** | **Apache-2.0** | Nhẹ, đã được kiểm chứng nhiều; có bản nano | Cũ hơn, mAP thấp hơn các ứng viên trên; cộng đồng ít cập nhật | Dự phòng |
| EfficientDet-Lite2 | Apache-2.0 (như Lite0) | Chính xác hơn Lite0 | Input 448, chậm hơn Lite0 ~1,5–2× | Chỉ thử nếu Lite0 thiếu chính xác |

**Kế hoạch thay detector (nếu chọn hướng B):**
1. Viết `detector.py` trừu tượng: interface chung `detect(frame) -> list[box]` — để YOLO, EfficientDet-Lite0, RTMDet, RF-DETR đều cắm được vào cùng một chỗ, app không biết đang dùng model nào.
2. Thử EfficientDet-Lite0 trước (1–2 ngày): chạy qua MediaPipe Tasks Vision Python, đo FPS + đo lại trên 20 clip GMDCSA-24 (mẫu nhỏ) so với YOLOv8n.
3. Chỉ thay hẳn khi detector mới đạt **Sensitivity ≥ 85% trên mẫu test** (chấp nhận thấp hơn YOLO một chút để đổi lấy license sạch) và **FPS không thấp hơn YOLO quá 20%**.
4. Giữ YOLO làm tùy chọn trong config (`detector=yolo|efficientdet`) cho tới khi bản permissive đã được đo đầy đủ — đừng xóa YOLO ngay.

### 2.5 GO / NO-GO cho vòng này

| Quyết định | Kết luận | Lý do ngắn |
|---|---|---|
| Chuyển inference YOLO sang **ONNX Runtime** | **GO — làm trong vòng này** | Nhẹ hơn PyTorch, gỡ được dependency torch nặng (~200 MB khi đóng gói .exe), là nền tảng bắt buộc cho mọi detector khác; rủi ro thấp vì có fallback về PyTorch |
| Bật **OpenVINO** làm mặc định | **NO-GO — chỉ thử nghiệm** | Bằng chứng mâu thuẫn; chỉ bật sau khi đo thắng trên chính i5-6440HQ; giữ làm provider tùy chọn trong config |
| Đổi YOLOv8n → YOLO11n / YOLO26n chỉ vì tốc độ | **NO-GO** | Tăng tốc thực tế chỉ 1–12% (v11n), chưa đo trên dữ liệu của mình; vẫn AGPL, không giải quyết gì về license |
| Thay detector bằng **EfficientDet-Lite0** (pilot) | **GO — pilot, chưa ship** | License sạch, đã có trong stack MediaPipe, công sức thấp; quyết định ship chỉ sau khi đo (§2.4) |
| Mua **Enterprise License** | **GO — hỏi báo giá ngay, song song** | Cần biết giá trước khi chốt mô hình kinh doanh; hỏi giá không tốn tiền và không ràng buộc |
| Mở mã nguồn toàn bộ app (AGPL) | **Chưa quyết — để dành** | Chỉ chọn nếu (A) quá đắt và (B) thất bại; là quyết định kinh doanh, không phải kỹ thuật |

---

## 3. Hiệu năng trên CPU yếu (i5-6440HQ) — đo rồi mới tối ưu

### 3.1 Bài toán số học (tính trước, khỏi đoán)

- YOLOv8n @640, ONNX, CPU benchmark của hãng: 80,4 ms/ảnh → tối đa **12,4 lần detect/giây**.
- i5-6440HQ (4 nhân, 2015, xung 2,6 GHz) **yếu hơn CPU benchmark của hãng** (không ghi rõ model, nhưng các bảng thường dùng CPU desktop đời mới). Kỳ vọng thực tế trên máy này: **100–200 ms/ảnh → 5–10 lần detect/giây**.
- App cần: camera 30 fps, `frame_skip=3` → cần **10 lần detect/giây** mới kịp. Nghĩa là **ngay cả trong trường hợp tốt, app cũng chỉ vừa đủ; trường hợp xấu sẽ tụt xuống 5–7 detect/giây** và box sẽ trễ ~0,5 giây so với thực tế. Với fall_time=3 giây thì trễ 0,5 giây vẫn chấp nhận được; với vận tốc rơi (cửa sổ 0,5 giây) thì trễ này đã là vấn đề — cần đo riêng.
- MediaPipe Pose chỉ chạy trên crop người (không chạy toàn khung) nên chi phí thêm vào là nhỏ so với YOLO, nhưng vẫn phải đo: nếu Pose tốn > 30 ms/người thì phải giảm tần suất Pose xuống mỗi 2 lần detect.

### 3.2 Các đòn bẩy, xếp theo tác động (đã có bằng chứng)

| # | Đòn bẩy | Tác động kỳ vọng | Bằng chứng | Trạng thái hiện tại |
|---|---|---|---|---|
| 1 | **Giảm `imgsz` 640 → 320 (hoặc 416)** | Nhanh hơn **~4×** (320) / **~2,5×** (416) vì khối lượng tính toán tỉ lệ với diện tích ảnh | Hướng dẫn tối ưu YOLO trên laptop yếu: "Dropping to 320 cuts the work per frame roughly by 4x and is the single biggest FPS gain"; trên Mac M2 CPU, YOLOv8n: 320 cho 27,4 FPS so với 640 cho 22,2 FPS (ít hơn vì đã bị nghẽn ở khâu khác, nhưng vẫn nhanh hơn) | App đang detect ở 640 (resize frame 640×480 rồi đưa vào YOLO mặc định). **Chưa có tùy chọn imgsz trong config — cần thêm** |
| 2 | **Giữ `frame_skip=3`, đừng giảm xuống 1** | Detect ít hơn 3×, UI vẫn mượt vì thread riêng | Đã có trong app từ v3; tài liệu tối ưu: "Detecting on every 3rd frame triples your effective smoothness" | Đã làm. Chỉ giảm xuống 2 nếu đo thấy FPS detect còn dư |
| 3 | **Motion-first: bỏ qua frame không có chuyển động** | Tiết kiệm lớn khi người ngồi yên / phòng trống (phần lớn thời gian) | Kiến trúc Frigate (MIT): chỉ đưa vùng có chuyển động cho AI; xem `RESEARCH.md` §5.3 | **Chưa làm.** Làm bằng trừ nền đơn giản (frame differencing), ngưỡng thấp, chỉ để quyết định "có chạy YOLO frame này không" |
| 4 | **Chuyển sang ONNX Runtime** | Nhanh hơn PyTorch ~10–30% + gỡ torch nặng | §2.2 (Hauss: ONNX 199,7 ms so với PyTorch 221,4 ms) | Chưa làm — §2.5 GO |
| 5 | **Giảm tần suất Pose** (mỗi 2 lần detect) | Giảm tải Pose ~50% | Chưa có số đo riêng; cần đo thời gian Pose/người trên máy thật | Chưa làm — chỉ làm nếu đo thấy Pose là nút cổ chai |
| 6 | **Thu nhỏ frame camera về 640×480 ngay từ `VideoCapture`** | Đỡ tốn resize + bộ nhớ | Hướng dẫn tối ưu: nhiều webcam mặc định 1080p, resize trong model tốn CPU | App đã `cap.set(640, 480)` từ v2 — kiểm tra lại xem camera có tôn trọng không |
| 7 | **`verbose=False`, `conf` cao hơn, `max_det=1`** | Giảm log + NMS | Tài liệu tối ưu: tăng conf 0,2 → 0,4 giảm false positive và nhanh hơn 1,2–1,5× | `verbose=False` đã có; `conf`/`max_det` chưa có trong config — thêm vào |
| 8 | **Cắm sạc, tắt app nặng** | Tránh CPU bị bóp xung khi chạy pin | Hướng dẫn tối ưu laptop yếu | Ghi vào README / hướng dẫn sử dụng, không phải code |

**Cái không nên làm:** tăng `frame_skip` lên quá 5 để "cho nhẹ" — box sẽ trễ > 1 giây, vận tốc rơi và bỏ phiếu 3/5 sẽ sai. **Cái không nên tin:** mọi con số FPS trên mạng đo bằng GPU hoặc CPU đời mới — chỉ số đo trên i5-6440HQ mới có giá trị cho app này.

### 3.3 Cách đo trên Windows (đo 1 buổi, dùng mãi)

1. **Script benchmark `bench.py` (mới, chỉ dùng nội bộ):** chạy YOLO/ONNX trên 100 frame mẫu (quay sẵn 1 clip 640×480 có người), đo riêng từng khâu bằng `time.perf_counter()`: đọc frame, resize, YOLO detect, Pose trên crop, `DetectorState.update`, vẽ UI. In ra bảng ms/khâu + FPS detect + FPS hiển thị. Chạy 3 lần, lấy trung vị.
2. **Đo trong app thật:** `fps_text` đã có từ v3 (FPS hiển thị). Thêm vào log (không cần hiện UI): FPS detect trung bình mỗi 10 giây, thời gian YOLO trung bình, % CPU (dùng `psutil` nếu cài được, nếu không thì hướng dẫn xem Task Manager).
3. **Ma trận đo (mỗi ô chạy 60 giây, ghi vào `TEST_REPORT_perf.md`):**

| Cấu hình | imgsz | frame_skip | Runtime | Đo FPS detect | Đo FPS hiển thị | % CPU |
|---|---|---|---|---|---|---|
| Baseline v5 | 640 | 3 | PyTorch | ? | ? | ? |
| ONNX | 640 | 3 | ONNX Runtime | ? | ? | ? |
| ONNX + imgsz 320 | 320 | 3 | ONNX Runtime | ? | ? | ? |
| ONNX + imgsz 416 | 416 | 3 | ONNX Runtime | ? | ? | ? |
| OpenVINO (thử) | 640 | 3 | OpenVINO | ? | ? | ? |
| ONNX + imgsz 320 + motion-first | 320 | 3 | ONNX Runtime | ? | ? | ? |

4. **Tiêu chí đạt:** FPS hiển thị ≥ 15 (video không giật), FPS detect ≥ 5 (đủ cho fall_time=3 giây và bỏ phiếu 3/5), % CPU trung bình < 70% (để máy còn chạy được việc khác và không nóng máy). Nếu không đạt với imgsz 640 thì **mặc định mới của app phải là imgsz 320 hoặc 416**, không phải 640.

---

## 4. 5 tính năng tiếp theo, xếp theo tác động (sau v5, chưa có trong roadmap của RESEARCH.md hoặc chưa được thiết kế cụ thể)

> `RESEARCH.md` §8–§9 đã có: long-lying, YAMNet, polygon + ban đêm, leo thang 2 người, vận tốc rơi, vùng giường, hiệu chỉnh camera, kiểm chứng dataset, ONNX. Tất cả những thứ đó **đã làm xong ở v4/v5 hoặc đang làm ở §1–§3 của file này** — nên 5 tính năng dưới đây là những thứ **mới**, không trùng.

| # | Tính năng | Vì sao tác động lớn | Độ khó / ước tính | Rủi ro chính |
|---|---|---|---|---|
| **1** | **Wizard hiệu chỉnh camera 1 phút (lắp đặt lần đầu)** | `RESEARCH.md` §9.3 và §10.7 đã nêu vấn đề (góc camera cao làm méo góc thân, mỗi nhà khác nhau) nhưng chưa thiết kế. Wizard: bước 1 — người dùng đứng thẳng trước camera 10 giây, app tự đo góc thân "đứng" + chiều cao box làm chuẩn; bước 2 — người dùng nằm xuống giường/ghế 5 giây, app ghi lại "tư thế nằm bình thường" để khỏi báo nhầm; bước 3 — app tự gợi ý vùng an toàn (khung chứa người trong 10 giây qua) và hỏi "giữ vùng này không?". Kết quả lưu vào `config.json` (`calibration` block). Đây là tính năng **giảm báo nhầm nhiều nhất mà không cần đổi model** | Trung bình — 3–5 ngày (UI wizard 3 bước + lưu calibration + dùng calibration trong `DetectorState`) | Người dùng bỏ qua wizard → phải cho "Bỏ qua" và vẫn chạy được với mặc định; calibration sai còn tệ hơn không có — phải có nút "Đặt lại hiệu chỉnh" |
| **2** | **Camera IP RTSP + nhiều camera (2 camera)** | 1 webcam chỉ nhìn được 1 phòng; té ngã hay xảy ra ở phòng tắm / cầu thang / phòng ngủ — nơi không có laptop. Camera IP rẻ (~300–600k VNĐ) + RTSP là cách mở rộng thị trường thật sự: phòng khách (webcam) + phòng ngủ (IP cam). Kỹ thuật: `cv2.VideoCapture("rtsp://user:pass@192.168.1.100:554/stream")`, mỗi camera 1 thread đọc riêng, `CAP_PROP_BUFFERSIZE=1` để giảm trễ, tự reconnect khi mất mạng; mỗi camera có `DetectorState` + vùng an toàn riêng; UI thêm tab/chuyển đổi giữa camera | Trung bình–khó — 1–2 tuần (threading đã có sẵn từ v3, nhưng UI 2 camera + config 2 vùng + reconnect RTSP là việc mới) | Mật khẩu RTSP nằm trong config → phải mã hóa/giấu như token Telegram, **không bao giờ đẩy lên GitHub**; camera IP rẻ hay rớt mạng → reconnect phải chắc chắn, và **mất camera phải báo** (xem tính năng 3) |
| **3** | **Giám sát sức khỏe hệ thống (watchdog): mất camera / mic / Telegram thì báo ngay** | `RESEARCH.md` §10.6 đã nêu ("mất camera mà im lặng còn nguy hiểm hơn báo nhầm") nhưng chưa làm thành tính năng. Thiết kế: mỗi 30 giây kiểm tra — camera còn đọc được frame không, mic còn sống không (nếu bật âm thanh), Telegram còn gửi được không (gửi tin "ping" mỗi 6 giờ, hoặc kiểm tra lần gửi gần nhất có lỗi không); nếu lỗi thì: kêu bíp + hiện banner đỏ trong app + gửi Telegram "CẢNH BÁO HỆ THỐNG: mất camera lúc HH:MM" (qua kênh riêng, không dùng chung ack với cảnh báo té ngã); ghi vào `app.log` + lịch sử. Thêm nút "Kiểm tra hệ thống" trong UI để test thủ công | Dễ–trung bình — 2–3 ngày (phần lớn là tận dụng code reconnect + `AlertManager` đã có) | Báo lỗi hệ thống quá nhiều sẽ làm người dùng tắt luôn tính năng → chỉ báo khi lỗi kéo dài > 60 giây, và có cooldown 30 phút cho mỗi loại lỗi |
| **4** | **Báo cáo hành vi theo ngày (nhật ký tóm tắt, gửi Telegram mỗi tối)** | `RESEARCH.md` §3.1 (P2) nêu ý "hành vi bất thường theo ngày" nhưng chưa thiết kế. Phiên bản vừa sức: mỗi ngày app ghi lại (local, file JSON): mấy giờ người dậy, mấy lần ra khỏi vùng, tổng thời gian không cử động, số cảnh báo; 21h gửi 1 tin Telegram tóm tắt: "Hôm nay: dậy 6:30, ra khỏi vùng 2 lần, không cử động lâu 0 lần, 0 cảnh báo". Nếu hôm nay **khác hẳn hôm qua** (ví dụ: không thấy người cả ngày, hoặc không vào bếp cả ngày — cần định nghĩa "phòng" bằng vùng) thì thêm dòng "⚠️ Hôm nay khác thường". Không cần AI học thói quen phức tạp — chỉ cần so sánh với trung bình 7 ngày trước | Trung bình — 1 tuần (lưu lịch sử ngày + tính toán đơn giản + gửi tin định kỳ; cần chạy nền 24/7 mới có dữ liệu) | Chỉ có giá trị khi app chạy liên tục nhiều ngày; người dùng tắt máy ban đêm thì dữ liệu thiếu → phải ghi rõ "dữ liệu thiếu" thay vì báo "bình thường" |
| **5** | **Trình cài đặt + cập nhật tự động + license server (đóng gói thương mại)** | Tới nay "bán" vẫn nghĩa là đưa file `.exe` thủ công. Muốn bán thật cần: installer (Inno Setup — miễn phí, tạo `.exe` cài đặt có shortcut, gỡ cài đặt); kiểm tra phiên bản mới khi mở app (so với file `version.json` trên GitHub Releases, hỏi người dùng trước khi tải); license server đơn giản (key `CAMERA-AI-...` hiện chỉ kiểm tra định dạng — cần server kiểm tra key có thật, hết hạn chưa, dùng trên mấy máy). Đây là việc **quyết định có bán được hay không**, không phải việc kỹ thuật thuần túy | Khó — 2–4 tuần (Inno Setup 2–3 ngày; cập nhật tự động 1 tuần; license server cần backend + thanh toán — có thể thuê dịch vụ có sẵn thay vì tự viết) | License server tự viết dễ sai về bảo mật (key giả, replay) — **nên dùng dịch vụ license có sẵn** (ví dụ LemonSqueezy / Gumroad + key check) thay vì tự viết server từ đầu; cập nhật tự động tải file từ mạng là rủi ro bảo mật — phải ký số file cập nhật |

**Không làm trong vòng này (ghi rõ để khỏi quên):** theo dõi hơi thở / SIDS cho trẻ sơ sinh (đã cấm trong `RESEARCH.md` §10.2); nhận diện khuôn mặt / định danh người (rủi ro riêng tư, không cần cho bài toán này); camera trong phòng tắm (riêng tư — thay bằng nút bấm khẩn, xem `RESEARCH.md` §3.1).

---

## 5. Vòng lặp giao diện (UI) — cải tiến liên tục, không chỉ 1 lần

> Chỉ thị của người dùng (2026-12-01): luôn cải tiến giao diện đẹp hơn, sắp xếp khoa học hơn, nút bấm hiện đại và dễ nhìn hơn. Vòng này tách UI thành vòng lặp riêng, song song với vòng lặp logic.

### 5.1 Nguyên tắc (ghi lại để mọi vòng sau đều theo)

1. **Mỗi màn hình tối đa 2 nút màu đầy** (quy tắc đã có từ v5) — nút chính xanh lá, nút nguy hiểm đỏ; còn lại dùng nút viền / chữ.
2. **Trạng thái luôn có cả màu + chữ + ký hiệu** (không chỉ đổi màu) — để người mù màu / màn hình tối vẫn đọc được.
3. **Chữ tiếng Việt có dấu đầy đủ** trong UI (v5 đã sửa); số đếm ngược và đơn vị luôn đi kèm (ví dụ "12 / 30 giây", không viết "12").
4. **Vừa màn hình 1366×768** (máy khách phổ biến nhất): cửa sổ mặc định 1280×800, tối thiểu 1100×700; cột phải cuộn được, không để nút bị che.
5. **Test UI bằng mắt trên Windows thật, không chỉ test unit.** Unit test chỉ kiểm tra được "widget có tồn tại không", không kiểm tra được "nhìn có đẹp không". Mỗi vòng UI phải có **ảnh chụp màn hình** đính kèm trong báo cáo test.

### 5.2 Việc cần làm ở vòng UI tiếp theo (sau v5)

| # | Việc | Vì sao |
|---|---|---|
| 1 | **Wizard lắp đặt 3 bước** (gắn với tính năng §4.1): màn hình chào lần đầu chạy app — chọn camera → đứng hiệu chỉnh → vẽ vùng an toàn → nhập Telegram → xong. Hiện tại người dùng mới mở app là thấy ngay màn hình đầy nút, không biết bắt đầu từ đâu | Giảm tỉ lệ bỏ app ngay lần đầu dùng |
| 2 | **Màn hình "đang giám sát" tối giản hơn nữa:** khi đang chạy, chỉ hiện video + 3 chip đếm ngược + nút Dừng to; mọi cài đặt thu gọn hết. Hiện tại cột phải vẫn hiện nhiều mục khi đang chạy | Người già / người giúp việc là người nhìn màn hình này cả ngày — càng ít chữ càng tốt |
| 3 | **Chế độ "xem lại cảnh báo" tốt hơn:** bấm vào 1 dòng lịch sử thì hiện ảnh + clip + nút "Đã xử lý" / "Báo nhầm" — nút "Báo nhầm" là dữ liệu vàng để hiệu chỉnh ngưỡng (§1.3 bước 4 cần danh sách clip báo nhầm; nút này thu thập nó ngay trong quá trình dùng thật) | Biến mỗi lần báo nhầm thành dữ liệu cải tiến, không chỉ là phiền toái |
| 4 | **Thông báo trong app khi mất camera/mic** (gắn với tính năng §4.3): banner đỏ cố định trên đầu video, không phải chỉ 1 dòng log nhỏ | Lỗi hệ thống phải đập vào mắt, không được giấu trong log |
| 5 | **Cài đặt theo "hồ sơ" (profile): Trẻ em / Người già / Cả hai** — chọn 1 hồ sơ là app tự đặt sẵn ngưỡng phù hợp (trẻ em: vùng an toàn chặt, âm thanh khóc bật; người già: không cử động 5 phút, báo KHẨN nằm lâu bật). Hiện tại mọi ngưỡng đều phải chỉnh tay, người dùng không biết số nào là hợp lý | Giảm rào cản cấu hình; mỗi hồ sơ vẫn cho chỉnh tay sau đó |

### 5.3 Checklist kiểm tra UI mỗi vòng (chụp màn hình và đối chiếu)

- [ ] 1366×768: không có nút / chữ nào bị che, không phải cuộn ngang.
- [ ] Sáng + tối: chữ đọc được trên cả 2 theme, không có chữ đen trên nền đen.
- [ ] Nút Bắt đầu / Dừng: nhìn thấy ngay trong 3 giây đầu mở app.
- [ ] Chip đếm ngược: đang đếm thì hiện số + thanh tiến độ, không chỉ đổi màu.
- [ ] Mọi thông báo lỗi đều bằng tiếng Việt, nói rõ "làm gì tiếp theo" (ví dụ "Không mở được camera — kiểm tra webcam rồi bấm Bắt đầu lại", không viết "Error 0x...").
- [ ] Fallback ttk (không có CustomTkinter): app vẫn mở được, mọi nút vẫn bấm được (test bằng cách gỡ `customtkinter` tạm thời).

---

## 6. Kế hoạch ưu tiên tổng (P0 / P1 / P2) — vòng tiếp theo

### P0 — Làm ngay (1–2 tuần, quyết định app có đáng tin không)

| # | Việc | Mục |
|---|---|---|
| P0-1 | Tải GMDCSA-24, viết `evaluate.py`, chạy đo lần đầu, công bố 4 số vào `TEST_REPORT_eval.md` | §1 |
| P0-2 | Chuyển YOLO sang ONNX Runtime (giữ fallback PyTorch), thêm `imgsz` + `conf` vào config, đo ma trận hiệu năng §3.3 | §2.5, §3 |
| P0-3 | Hỏi báo giá Ultralytics Enterprise License (song song, không chờ code) | §2.3 |
| P0-4 | Sửa các lỗi tìm được khi đo (§1.4): ngưỡng box quá nhỏ, trễ vận tốc rơi, v.v. — chỉ sửa sau khi có số đo, không sửa theo cảm tính | §1 |
| P0-5 | `git rm --cached yolov8n.pt` — gỡ model khỏi repo GitHub (đã nêu trong `RESEARCH.md` §11 P0, tới nay chưa làm) | `RESEARCH.md` §5.2 |

### P1 — Làm tiếp theo (2–4 tuần, mở rộng và dọn đường bán hàng)

| # | Việc | Mục |
|---|---|---|
| P1-1 | Pilot EfficientDet-Lite0 (detector trừu tượng + đo trên mẫu 20 clip) | §2.4 |
| P1-2 | Wizard hiệu chỉnh camera 1 phút + hồ sơ Trẻ em / Người già | §4.1, §5.2.5 |
| P1-3 | Watchdog sức khỏe hệ thống (mất camera/mic/Telegram) + banner đỏ | §4.3 |
| P1-4 | Camera IP RTSP (1 camera trước, rồi 2 camera) | §4.2 |
| P1-5 | Màn hình "đang giám sát" tối giản + xem lại cảnh báo có nút "Báo nhầm" | §5.2.2, §5.2.3 |

### P2 — Dài hạn (1–3 tháng, trước khi bán rộng)

| # | Việc | Mục |
|---|---|---|
| P2-1 | Báo cáo hành vi theo ngày + cảnh báo "hôm nay khác thường" | §4.4 |
| P2-2 | Thử RTMPose thay MediaPipe Pose (nếu cần chính xác hơn) + đo lại trên dataset | §2.4 |
| P2-3 | Trình cài đặt Inno Setup + cập nhật tự động (có ký số) + license qua dịch vụ có sẵn | §4.5 |
| P2-4 | Chạy đo lại đầy đủ trên URFD sau mọi thay đổi lớn, cập nhật `TEST_REPORT_eval.md` | §1 |
| P2-5 | Quyết định cuối về license: Enterprise vs detector permissive vs mở mã nguồn — dựa trên báo giá (P0-3) + kết quả pilot (P1-1) | §2.3 |

### Quy tắc vòng lặp (ghi lại để không quên)

1. **Nghiên cứu → làm → test → cải tiến → lại nghiên cứu.** Mỗi vòng bắt đầu bằng 1 file nghiên cứu/kế hoạch như file này, kết thúc bằng 1 file `TEST_REPORT_vX.md` có số đo thật.
2. **Không thêm tính năng mới khi chưa đo tính năng cũ.** Số đo trên dataset (§1) là cổng kiểm soát: nếu Sensitivity < 90% hoặc báo nhầm > 10%, vòng sau ưu tiên sửa độ chính xác, không ưu tiên thêm tính năng.
3. **Mỗi thay đổi lớn phải có số đo trước/sau** (FPS, Sensitivity, tỉ lệ báo nhầm) — không chấp nhận "cảm thấy nhanh hơn".
4. **Giao diện có vòng lặp riêng (§5)** — mỗi vòng logic đều kèm 1–2 mục UI, và mỗi vòng đều có ảnh chụp màn hình Windows thật.

---

## 7. Bảng nguồn (chỉ link đã xác minh qua tìm kiếm ngày 2026-12-01)

| # | Nguồn | Dùng cho |
|---|---|---|
| 1 | https://pmc.ncbi.nlm.nih.gov/articles/PMC11416611/ | GMDCSA-24: 160 clip, 81 té + 79 ADL, 1,95 GB, webcam HP i5, CC BY 4.0 |
| 2 | https://doi.org/10.5281/zenodo.13354453 | GMDCSA-24 v2.1, Zenodo DOI chính thức |
| 3 | https://github.com/ekramalam/GMDCSA24-A-Dataset-for-Human-Fall-Detection-in-Videos | GMDCSA-24 repo GitHub |
| 4 | http://fenix.ur.edu.pl/~mkepski/ds/uf.html | URFD trang gốc (kiểm tra lại trước khi tải; dạng khác: `fenix.univ.rzeszow.pl/mkepski/ds/uf.html`) |
| 5 | https://paperswithcode.com/dataset/urfd-dataset | URFD mirror / trang tổng hợp (dự phòng khi link gốc lỗi) |
| 6 | https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0325253 | URFD: 70 clip, 30 té + 40 ADL, 5 người, 2 camera Kinect |
| 7 | https://aengram.ai/articles/the-arithmetic-of-a-false-alarm | Vì sao specificity 99,998% vẫn có 43% cảnh báo là báo nhầm; định nghĩa false alert theo clip / theo giờ |
| 8 | https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0180318 | Validation thực tế: sensitivity trung bình 57% trên té thật, 3–85 báo nhầm/ngày; false positive rate tính theo giờ |
| 9 | https://docs.ultralytics.com/compare/yolov8-vs-yolo11 | YOLOv8n CPU ONNX 80,4 ms, YOLO11n 56,1 ms, mAP 37,3 → 39,5 |
| 10 | https://yolov8.org/yolov8-inference-speed-benchmarks-performance-across-models-and-hardware/ | Bảng benchmark YOLOv8 chính thức; cách export ONNX |
| 11 | https://www.researchsquare.com/article/rs-11226885/v1 | Đo độc lập: v8n→v11n chỉ nhanh hơn 1–12%, v11n→v26n nhanh hơn 14–22% (ít hơn nhiều so với bảng hãng) |
| 12 | https://www.hauss-vision.com/benchmark/ | Benchmark 4 engine trên máy ảo: TFLite 160,7 ms thắng, ONNX 199,7 ms, PyTorch 221,4 ms, OpenVINO 264,0 ms |
| 13 | https://arxiv.org/html/2607.11356 | Nghiên cứu công nghiệp: OpenVINO nhanh nhất trên CPU Intel (i7-6700), giảm 30–60% độ trễ YOLOv8 |
| 14 | https://medium.com/@olesha-ai/bypassing-the-avx2-tax-part-5-intels-reality-check-directml-redemption-and-the-openvino-5cbbb92732c8 | i5-10300H: OpenVINO ≈ CPU thường (67–73 vs 66–71 FPS) |
| 15 | https://aiwithghost.com/news/news-fixing-yolov8-camera-lag-on-low-end-laptops-for-live-fyp-demos/ | Giảm imgsz 640→320 nhanh hơn ~4×; frame_skip=3; capture 640×480 |
| 16 | https://huggingface.co/sriramk-edge-ai/edge-ai-yolov8n-demo | YOLOv8n theo resolution: 320 cho 27,4 FPS, 640 cho 22,2 FPS (CPU Mac M2) |
| 17 | https://www.ultralytics.com/license | Ultralytics license: AGPL-3.0 bao phủ code/model/train, Enterprise License cho app đóng |
| 18 | https://www.ultralytics.com/blog/is-yolo-free-for-commercial-use | Giải thích chính thức: tự train cũng vẫn AGPL; mở toàn bộ source hoặc mua Enterprise |
| 19 | https://www.gradientinsight.com/guides/yolo-license | Bảng license từng phiên bản YOLO (v8/v11/v26 AGPL, YOLOX/RT-DETR/RF-DETR Apache-2.0) |
| 20 | https://developers.google.com/edge/mediapipe/solutions/vision/object_detector?authuser=2 | MediaPipe Object Detector (EfficientDet-Lite0/Lite2) |
| 21 | https://pub.dev/packages/object_detection | EfficientDet-Lite0 13,8 MB / Lite2 23,1 MB, cả hai đều Apache-2.0 |
| 22 | https://www.robolabs.ai/ar/resources/blog/prototype-to-production-deploying-cv-models | Bảng license model: RF-DETR / RT-DETR / DETR Apache-2.0, YOLO AGPL-3.0 |
| 23 | https://roboflow.com/blog/rf-detr | RF-DETR Apache-2.0, Nano COCO mAP50 67,6 / mAP50:95 48,4 |
| 24 | https://pypi.org/project/rfdetr/1.0.5/ | RF-DETR: code + weights COCO đều Apache-2.0 |
| 25 | https://aifitnessapi.com/motion/rtmpose-models | RTMPose Apache-2.0, RTMPose-m 75,8 AP, 90+ FPS trên i7-11700 |
| 26 | https://www.forasoft.com/learn/ai-for-video-engineering/articles-ai/openpose-mediapipe-rtmpose-pose-tracking | So sánh RTMPose / MediaPipe / OpenPose 2026, license từng model |
| 27 | https://huggingface.co/CondadosAI/rtmpose_t_coco | RTMPose-tiny + RTMDet-tiny, Apache-2.0 |
| 28 | https://copyprogramming.com/howto/access-ip-camera-using-python | RTSP: `CAP_PROP_BUFFERSIZE=1`, URL theo hãng (Hikvision/Dahua/Reolink), UDP vs TCP |
| 29 | https://copyprogramming.com/howto/streaming-audio-and-video-with-python | Threaded VideoCapture, nhiều camera, RTSP |
| 30 | https://github.com/nabyendu-the-noob/real-time-fall-detection/blob/HEAD/README.md | Repo MIT tham chiếu (đã có trong `RESEARCH.md` §1.2): URFD 93,33% sensitivity, báo nhầm 23,33% |

> Lưu ý về link: chỉ các URL trong bảng trên là đã xác minh qua kết quả tìm kiếm ngày 2026-12-01. Link gốc của URFD có 2 dạng domain (`fenix.ur.edu.pl` và `fenix.univ.rzeszow.pl`) — kiểm tra lại trước khi tải. Không tự đoán URL. Mọi nội dung về giấy phép trong file này là thông tin công khai, **không phải tư vấn pháp lý**.
