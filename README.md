# Camera AI — Giám sát trẻ em và người già (bản Windows cho gia đình)

**Bản v5** — giao diện mới (CustomTkinter + fallback ttk), xem `TEST_REPORT_v5.md`.
(v4: `TEST_REPORT_v4.md`; v3: `TEST_REPORT_v3.md`.)

Phần mềm chạy trên laptop Windows, dùng camera (webcam hoặc camera USB) để
trông trẻ em và người già trong nhà. Video được xử lý **ngay trên máy**,
chỉ tin nhắn cảnh báo + ảnh chụp lúc cảnh báo mới gửi về điện thoại qua
Telegram. Không có video nào được gửi lên cloud.

> ⚠️ **Đây là phần mềm hỗ trợ, không phải thiết bị y tế, không thay thế
> người trông.** AI có thể báo nhầm và có thể bỏ sót. Luôn cần người lớn
> kiểm tra khi có cảnh báo. Xem thêm `DISCLAIMER.md`.

## Tính năng

| Tính năng | Điều kiện báo động |
|---|---|
| Phát hiện té ngã | Khung người nằm ngang (rộng/cao > 1.0) **+ tư thế nằm** (góc thân vai–hông > 60° qua MediaPipe Pose) liên tục 3 giây, có lọc phiếu 5 frame để bớt báo nhầm khi cúi xuống nhặt đồ |
| Ra khỏi vùng an toàn | Tâm người ra khỏi khung xanh liên tục 5 giây. Vẽ lại vùng bằng cách kéo chuột ngay trên video |
| Không cử động lâu | Tâm người di chuyển < 25 px, liên tục 30 giây khi test (đổi thành 300 giây = 5 phút khi dùng thật trong app) |

Mỗi cảnh báo:
- Gửi **ít nhất 3 lần**, mỗi lần cách nhau 10 giây, kèm ảnh lúc đó.
- **Quay clip video 10 giây** lúc cảnh báo (file `.mp4` trong `alerts/`), gửi kèm 1 lần qua Telegram.
- **Lịch sử cảnh báo** lưu trong `alerts/history.json`, xem lại ngay trong app (bảng Lịch sử).
- Nếu tình trạng nguy hiểm vẫn tiếp tục, **cứ 5 phút gửi tiếp 1 đợt 3 lần**.
- Mỗi tin Telegram có nút **“✅ Đã nhận - Dừng cảnh báo”**. Người nhận bấm nút
  này thì app dừng gửi loại cảnh báo đó, tới khi có nguy hiểm mới thì báo lại.

## Tính năng mới v5 — giao diện (xem UI_PLAN_v5.md, TEST_REPORT_v5.md)

Giao diện viết lại bằng **CustomTkinter** (MIT, `customtkinter==5.2.2`,
cài bằng `pip install -r requirements.txt`). **Chưa cài CustomTkinter
thì app vẫn chạy đầy đủ tính năng bằng giao diện ttk cũ** — chỉ kém đẹp
hơn, không mất tính năng nào.

| Đổi mới | Cách hoạt động |
|---|---|
| **Trạng thái to, rõ** | Pill trạng thái 14 bold ngay dưới video (● BÌNH THƯỜNG / ▲ Sắp báo / ✖ TÉ NGÃ! / 🚨 KHẨN), luôn có cả màu + chữ + ký hiệu, không bao giờ chỉ dùng màu |
| **3 chip đếm ngược luôn hiện** | Dưới video: Té ngã —/3 s, Ra khỏi vùng —/5 s, Không cử động 12/30 s, kèm thanh tiến độ mỏng. Đang đếm thì vàng, vượt ngưỡng thì đỏ — nhìn chip là biết app có đang đếm không |
| **Nút to, hiện đại** | Bắt đầu (xanh) / Dừng (đỏ) cao 56 px, bo tròn 12 px, chữ 13 bold; các nút còn lại là nút viền/trong suốt, không tranh chỗ với nút chính |
| **Cột phải cuộn, gọn hơn** | Cửa sổ 1280×800 (tối thiểu 1100×700, vừa màn 1366×768). Cột phải 360 px cuộn dọc: Điều khiển + Trạng thái + Vùng an toàn luôn hiện; Cài đặt / Telegram / Bản quyền / Âm thanh mặc định **thu gọn**, bấm để mở |
| **Vẽ vùng bằng segmented** | 1 nút chọn 3 chế độ: Vẽ chữ nhật / Vẽ polygon / Vẽ vùng giường (thay 3 nút rời rạc). Âm báo / quay clip / chế độ test dùng **công tắc** to, dễ bấm hơn checkbox nhỏ |
| **Lịch sử dưới video** | Bảng 3 cột (Giờ · Loại · Kết quả) ngay dưới video; **bấm đúp 1 dòng để mở ảnh/clip** của cảnh báo đó |
| **Nhật ký ở cửa sổ riêng** | Nút “Xem nhật ký” mở cửa sổ riêng; log vẫn ghi đầy đủ kể cả khi chưa mở cửa sổ |

## Tính năng mới v6 — đo trước, tối ưu sau (xem NEXT_LOOP.md, TEST_REPORT_v6.md)

Vòng này không thêm tính năng giám sát mới — mà thêm **công cụ đo**,
vì tới nay app chưa từng được đo trên dataset chuẩn hay trên chính
laptop i5-6440HQ.

| Công cụ | Chạy thế nào | Dùng để làm gì |
|---|---|---|
| **Benchmark hiệu năng** `bench.py` | `python bench.py --frames 30 --image anh_co_nguoi.jpg` | Đo riêng từng khâu (resize, YOLO, Pose, DetectorState) trên ma trận imgsz 640/416/320 × frame_skip 1/3/5. Tiêu chí đạt: FPS hiển thị ≥ 15, FPS detect ≥ 5, CPU < 70%. Thiếu thư viện thì báo "bỏ qua", không crash |
| **Kiểm chứng dataset** `validate_dataset.py` | `python validate_dataset.py --synthetic 5` (không cần dataset) hoặc `python validate_dataset.py GMDCSA-24 --fps 30` | Chạy đúng pipeline app trên từng clip, quyết định **theo clip** (báo té 1 lần trong clip là tính báo), báo Sensitivity / Specificity / Precision / tỉ lệ báo nhầm. Mục tiêu: Sensitivity ≥ 90%, báo nhầm ≤ 10% |
| **Wizard hiệu chỉnh camera** | Mở app lần đầu tự hiện (bỏ qua được); mở lại bằng nút "🎯 Hiệu chỉnh camera" | 1 phút, 3 bước: đứng thẳng 10 giây → nằm lên giường 5 giây → app gợi ý vùng an toàn + vùng giường rồi lưu vào `config.json`. Mỗi nhà đặt camera khác nhau nên đo 1 lần này giảm báo nhầm nhiều nhất mà không cần đổi model |
| **Xuất ONNX** `export_onnx.py` | `python export_onnx.py` | Xuất `yolov8n.pt` → `yolov8n.onnx` để đo thử. **App vẫn dùng PyTorch như cũ** — chỉ chuyển sang ONNX sau khi đo thắng trên máy thật. Xuất ONNX **không** đổi giấy phép: file ONNX vẫn AGPL-3.0 (xem NEXT_LOOP.md §2.3) |

Cài đặt mới v6 (trong Cài đặt): **YOLO imgsz (320/416/640)** — 320
nhanh hơn 640 khoảng 4 lần trên CPU yếu, nên thử 320/416 nếu máy
chạy giật; **Ngưỡng tin cậy YOLO** (mặc định 0.25).

Tải dataset để kiểm chứng (không tải tự động trong script):
- **GMDCSA-24 v2.1** (~2 GB, 160 clip, CC BY 4.0 — ưu tiên 1):
  https://doi.org/10.5281/zenodo.13354453
- **URFD** (~5 GB, 70 clip — ưu tiên 2):
  http://fenix.ur.edu.pl/~mkepski/ds/uf.html (nếu lỗi, thử
  `fenix.univ.rzeszow.pl` hoặc https://paperswithcode.com/dataset/urfd-dataset)
- Chỉ dùng ảnh RGB camera 0 của URFD (app chỉ có 1 webcam RGB).
  Khóa ngưỡng trước khi đo, không chỉnh ngưỡng để số đẹp trên cùng
  tập — xem NEXT_LOOP.md §1.3.

## Tính năng mới v7 — watchdog sức khỏe hệ thống (xem NEXT_LOOP.md §4.3, TEST_REPORT_v7.md)

Trước v7, mất camera / mất Telegram / hỏng mic đều **im lặng** — gia
đình tưởng app vẫn đang giám sát trong khi thật ra không. V7 sửa đúng
chỗ đó, không đổi ngưỡng phát hiện té ngã / vùng / không cử động nào.

| Tính năng | Cách hoạt động |
|---|---|
| **Báo mất camera** | Camera lỗi liên tục 60 giây → gửi Telegram "⚠️ CẢNH BÁO HỆ THỐNG: camera đã lỗi 60 giây", kêu bip, hiện banner đỏ trên video, ghi lịch sử. Lỗi kéo dài thì báo lại sau 30 phút. Camera sống lại → gửi tin "camera đã hoạt động lại", banner biến mất |
| **Báo mất camera không mở lại được** | App thử mở lại camera thất bại → gửi ngay tin "Mất camera, không mở lại được! App đã dừng giám sát" cho gia đình trước khi dừng (trước v7 chỉ hiện lỗi trên màn hình) |
| **Báo mất Telegram** | App kiểm tra `getMe` mỗi 30 giây; lỗi 60 giây liên tục thì báo hệ thống. 6 giờ không có tin nào gửi thành công thì gửi 1 tin ping "Camera AI vẫn đang giám sát" để chứng minh đường Telegram còn sống |
| **Báo hỏng mic** | Chỉ khi đã bật âm thanh: mic / YAMNet lỗi 60 giây thì báo như camera |
| **Nút "🩺 Kiểm tra hệ thống"** | Ở thẻ Điều khiển: kiểm tra ngay camera / Telegram / mic, báo kết quả bằng hộp thoại, không đợi 30 giây |

Cảnh báo hệ thống gửi **riêng 1 tin, không dùng nút xác nhận** (không
phải cảnh báo té ngã 3 lần / 5 phút). Cài đặt mới v7 (trong
`config.json`): `health_enabled` (bật/tắt watchdog, mặc định bật),
`health_camera_down_seconds` (60), `health_cooldown_minutes` (30),
`health_ping_hours` (6).

Test mất camera thật: đang giám sát thì rút webcam USB, đợi 60 giây,
kiểm tra điện thoại có tin "CẢNH BÁO HỆ THỐNG: camera" không, cắm lại
webcam, kiểm tra tin "đã hoạt động lại".

## Tính năng mới v4 (xem RESEARCH.md §8–§10)

| Tính năng | Cách hoạt động |
|---|---|
| **Nằm lâu sau té = báo KHẨN** | Té ngã rồi nằm yên liên tục 90 giây (chỉnh được `long_lying_time`, 60–120 giây) → gửi 1 tin **🚨 KHẨN** riêng (3 lần như cảnh báo thường) + gửi ngay cho **người thứ 2** nếu có `second_chat_id`. Chỉ gửi 1 lần / 1 lần té; người đứng dậy thì reset |
| **Tiếng khóc / kêu cứu (YAMNet)** | Tùy chọn, **mặc định TẮT**. Bật ô “🎤 Nghe tiếng khóc / kêu cứu” trong app → mic laptop đọc 16 kHz, YAMNet (Apache-2.0, chạy CPU) chấm điểm khóc (lớp 19+20) / kêu cứu (lớp 6, 9, 10, 11, 22). **v17:** báo khi điểm vượt ngưỡng **3 cửa sổ 1 giây liên tiếp**, ngưỡng riêng khóc/kêu cứu (mặc định 0,5 — mức bảo thủ, nếu không bao giờ kích hoạt thì hạ xuống 0,1–0,2), gửi cảnh báo như các loại khác (3 lần / 5 phút / nút ack) kèm **clip âm thanh 2–3 giây dạng voice**; lọc lịch sử có chip “Âm thanh”; thẻ Trạng thái có đồng hồ mức ồn. Cần bật mic trong **Cài đặt > Quyền riêng tư > Micro** trên Windows. YAMNet cần `tensorflow-hub` (tải model lần đầu cần mạng) — **KHÔNG đóng gói trong file .exe**. Thiếu `tensorflow-hub`/`sounddevice`/mic thì app vẫn chạy, chỉ báo “Âm thanh: tắt” |
| **Vùng an toàn polygon + ban đêm** | Bấm nút “Vẽ polygon” rồi bấm từng điểm trên video theo mép cũi/giường/cửa, bấm “Xong polygon” để lưu (vẫn vẽ chữ nhật như v3 nếu muốn). **Ban đêm** (mặc định 22h–05h, chỉnh được `night_start`/`night_end`): ra khỏi vùng chỉ cần 2 giây (`night_out_time`) là báo, và app tự tăng sáng frame tối bằng CLAHE trước khi detect |
| **Leo thang 2 người Telegram** | Nhập thêm **Chat ID người 2** trong app (hoặc `SECOND_CHAT_ID` trong `telegram_config.py`). Nếu sau 5 phút (`escalation_minutes`) không ai bấm “Đã nhận” thì app gửi lại cảnh báo đó cho người 2 **1 lần**, kèm dòng “đã 5 phút mà chưa ai xác nhận”. Ack từ người nào cũng dừng cảnh báo (cùng 1 bot, cùng nút `ack_<kind>`) |
| **Vận tốc rơi + vùng giường** | Tâm người tụt nhanh > 120 px/giây trong 0,5 giây rồi nằm yên = té thật (phân biệt với nằm xuống từ từ). Vẽ **vùng giường** (nút “Vẽ vùng giường”, kéo chuột): người nằm **trong vùng giường** thì **không báo té ngã**, chỉ theo dõi không cử động — giảm báo nhầm khi ngủ trưa / nằm xem TV |

Cài YAMNet (chỉ khi muốn bật âm thanh):
```cmd
pip install tensorflow-hub sounddevice
```
Lần đầu chạy, model YAMNet tải về từ TensorFlow Hub (cần mạng). Không cài
2 thư viện này thì app vẫn chạy bình thường, âm thanh tắt. **Chú ý:**
tensorflow-hub **không** đóng gói trong file .exe (quá nặng) — máy nào
muốn bật âm thanh thì cài thêm 2 thư viện trên, và bật mic trong
**Cài đặt > Quyền riêng tư > Micro** trên Windows (nếu không mic sẽ
im lặng dù đã bật trong app).

Hiệu năng (v3): YOLO chỉ chạy **mỗi 3 frame** (chỉnh được trong Cài đặt),
giữ lại hộp ở frame giữa; camera + YOLO chạy ở thread riêng nên giao diện
không giật trên laptop cũ (Core i5-6440HQ). Giao diện hiện FPS, đổi được
sáng/tối, cửa sổ đổi kích thước được, video tự co giãn theo cửa sổ.

Dùng thử / bản quyền (v3): lần đầu chạy app sẽ bắt đầu **dùng thử 7 ngày**
(ngày chạy đầu lưu trong `config.json`). Hết 7 ngày thì app không cho bấm
Bắt đầu nữa, phải nhập mã bản quyền (dạng `CAMERA-AI-...`) rồi bấm Kích hoạt.
Đây là kiểm tra định dạng demo — xem `BUILD_WINDOWS.md` trước khi bán thật.

## Cài đặt trên Windows

### 1. Cài Python 3.11 (64-bit)

Tải tại https://www.python.org/downloads/ — chọn **Windows installer (64-bit)**
của Python **3.11.9** (bản 3.11 cuối cùng có installer Windows).
Khi cài, **tích chọn “Add Python to PATH”**. Cài xong kiểm tra:

```cmd
python --version
pip --version
```

Phải hiện `Python 3.11.9`. Nếu máy bạn đã có Python khác, vẫn dùng được
miễn là 3.11 trở lên, nhưng 3.11 là bản đã kiểm chứng với thư viện AI này.

### 2. Tải code và cài thư viện

```cmd
git clone https://github.com/<ten-ban>/camera-ai.git
cd camera-ai
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Lần đầu chạy, YOLOv8n (`yolov8n.pt`, ~6 MB) sẽ tự tải về. Laptop cũ
(VD: Core i5-6440HQ, 16 GB RAM, GeForce 940M) dùng bản **CPU** là đủ,
không cần CUDA.

Nếu gặp lỗi `c10.dll` / `WinError 126` khi chạy YOLO, cài
**Microsoft Visual C++ Redistributable x64** rồi khởi động lại máy:
https://aka.ms/vs/17/release/vc_redist.x64.exe

### 3. Cấu hình Telegram (để nhận cảnh báo về điện thoại)

1. Telegram → tìm `@BotFather` → `/newbot` → đặt tên bot → lấy **token**.
   Token là mật khẩu của bot — **không gửi cho ai, không đẩy lên GitHub**.
2. Tìm bot vừa tạo, bấm **Start**, gửi `hi`.
3. Mở trình duyệt:
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
   (bỏ dấu `<` `>` đi, thay `<TOKEN>` bằng token thật) — tìm
   `"chat":{"id": ...}`. Đó là **Chat ID**.
4. Có 2 cách nhập vào app, chọn 1:
   - **Cách A (khuyên dùng, app Windows):** mở app, nhập Token + Chat ID
     vào ô Telegram bên phải, bấm **Lưu cài đặt**.
   - **Cách B (main.py):** copy `telegram_config.example.py` thành
     `telegram_config.py` rồi điền token/chat ID vào đó.

File `telegram_config.py` và `config.json` đã có trong `.gitignore`,
không bao giờ được đẩy lên GitHub.

### 4. Chạy app

**App có giao diện (khuyên dùng):**
```cmd
venv\Scripts\activate
python app.py
```
Bấm **▶ Bắt đầu giám sát**. Muốn dừng thì bấm **■ Dừng**.
Trong app có thể chỉnh thời gian té ngã / ra khỏi vùng / không cử động,
bấm **Test Telegram** để kiểm tra.

**Bản không giao diện:**
```cmd
python main.py
```
Bấm vào cửa sổ camera rồi bấm phím `q` để thoát.

Ảnh và clip cảnh báo lưu trong thư mục `alerts/` (ảnh `.jpg`, clip `.mp4`
10 giây, lịch sử `history.json`). Lỗi chạy app ghi vào `app.log`.

## Cách test nhanh

| Test | Cách làm | Kết quả đúng |
|---|---|---|
| Té ngã | Nằm xuống sàn, giữ 3 giây | Màn hình đỏ “TE NGA!”, kêu bíp, Telegram nhận 3 tin kèm ảnh + clip video 10 giây |
| Nằm lâu sau té (v4) | Nằm yên 90 giây sau khi té | Nhận thêm 1 tin **🚨 KHẨN** riêng; nếu có người 2 thì người 2 cũng nhận ngay |
| Nằm trên giường (v4) | Vẽ vùng giường quanh giường, rồi nằm lên giường | **Không** báo té ngã (chỉ theo dõi không cử động) |
| Vẽ polygon (v4) | Bấm “Vẽ polygon”, bấm 4 điểm quanh cũi, bấm “Xong polygon” | Vùng xanh đổi thành polygon, lưu lại khi mở app lần sau |
| Ban đêm (v4) | Đổi giờ máy sang 23h, bước ra khỏi vùng | Báo sau ~2 giây thay vì 5 giây, màn hình có chữ “BAN DEM” |
| Leo thang (v4) | Nhập Chat ID người 2, gây cảnh báo, **không** bấm “Đã nhận” | Sau 5 phút người 2 nhận được tin leo thang 1 lần |
| Tiếng khóc (v17, tùy chọn) | Bật âm thanh, cho trẻ khóc / hét to “cứu” liên tục 3 giây | Nhận cảnh báo “Tiếng khóc em bé” / “Tiếng kêu cứu” kèm voice 2–3 giây, lịch sử có chip “Âm thanh” (cần cài tensorflow-hub + sounddevice trước, bật mic trong Quyền riêng tư > Micro) |
| Cúi nhặt đồ (chống báo nhầm) | Cúi xuống nhặt đồ rồi đứng lên ngay | Không báo té ngã (tư thế vẫn đứng, phiếu chưa đủ) |
| Ra khỏi vùng | Bước ra khỏi khung xanh, giữ 5 giây | “ROI VUNG AN TOAN!” |
| Ra khỏi khung hình (v4.1) | Đang ở trong vùng rồi bước ra khỏi khung hình camera (đi ra khỏi phòng), giữ 10 giây | Sau 10 giây không thấy người: “KHONG THAY NGUOI - ROI VUNG!” + Telegram |
| Vẽ vùng mới | Kéo chuột thành hình chữ nhật trên video | Vùng xanh đổi theo hình vừa vẽ, lưu lại khi mở app lần sau |
| Không cử động | Ngồi im hoàn toàn 30 giây | “KHONG CU DONG LAU!” |
| Không cử động — chế độ test (v4.1) | **Bật “Chế độ test” trong Cài đặt, bấm Lưu, bấm Bắt đầu**, ngồi im 30 giây | Đồng hồ dưới video chạy “Không cử động: …s / 30s”, đủ 30 giây thì báo. **Nhớ tắt chế độ test khi dùng thật** (mặc định thật là 300 giây = 5 phút) |
| Nút xác nhận | Bấm nút “✅ Đã nhận” dưới tin Telegram | Bot trả lời đã xác nhận, app dừng gửi đợt đó |
| Lặp lại 5 phút | Vẫn nằm im sau 5 phút | Nhận tiếp 1 đợt 3 tin |
| Lịch sử | Mở app, xem bảng Lịch sử | Có dòng cảnh báo vừa xảy ra, bấm “Mở thư mục alerts” thấy cả ảnh + video |
| Test cảnh báo | Bấm nút “Test cảnh báo” trong app | Gửi 1 đợt cảnh báo té ngã giả để kiểm tra Telegram |

Lưu ý: người đang ngủ cũng bị tính là “không cử động”, nên chỉ bật tính
năng này ở phòng khách ban ngày, không bật ở phòng ngủ ban đêm.

**v4.1 — sửa 2 lỗi người dùng báo ngày 2026-12-01:** “không cử động” và
“ra khỏi vùng an toàn” không hoạt động. Nguyên nhân và cách sửa:
- Tam YOLO thật lac +-30 px mỗi frame, code cũ reset đồng hồ không cử
  động chỉ vì 1 frame lac quá 25 px → không bao giờ đủ 30 giây. Nay tam
  được làm mịn bằng EMA (alpha 0.05, làm ấm 30 frame, mốc trôi chậm) và
  chỉ reset khi tam đã làm mịn dịch chuyển quá 25 px liên tục 6 lần cập
  nhật. Ngồi im (kể cả khi khung YOLO rung) vẫn báo sau 30 giây; đổi chỗ
  thật (nhảy 100 px và ở yên) thì reset sau ~1,2 giây.
- Người đi khỏi khung hình (không còn hộp người) thì code cũ reset đồng
  hồ vùng sau 15 frame và im luôn. Nay: đang ở ngoài vùng mà biến mất
  thì giữ đồng hồ vùng và vẫn báo; đang trong vùng mà biến mất quá 10
  giây thì coi là đã rời khỏi phòng và báo “KHONG THAY NGUOI - ROI VUNG!”.
  Phòng trống từ đầu thì không báo nhầm.
- Mặc định thật vẫn là không cử động 300 giây (5 phút) nên test 1–2 phút
  sẽ thấy “không có gì xảy ra”. Bật **Chế độ test** trong app để rút về
  30 giây / 5 giây, và nhìn đồng hồ đếm ngược ngay dưới video
  (“Không cử động: …s / 30s • Ngoài vùng: …s / 5s”) để biết tính năng
  đang chạy. Xem `TEST_REPORT_v4.md` mục “v4.1” để biết số liệu tái hiện
  trước/sau.

## Đóng gói thành file .exe để bán / gửi cho khách

Xem `BUILD_WINDOWS.md`. Tóm tắt:
```cmd
pip install pyinstaller
pyinstaller --onefile --windowed --name "CameraAI" app.py
```
File `.exe` nằm trong `dist/`.

## Cấu trúc project

```
app.py                    App Windows v4 (Tkinter, Canvas 640x480, thread rieng, Pose, clip video, lich su, ban quyen, bao KHAN, polygon, ban dem, am thanh)
main.py                   Ban headless v4, khong giao dien (frame_skip, clip video, lich su, bao KHAN, leo thang, polygon, ban dem)
camera_ai_core.py         Logic chung: phat hien + gui canh bao 3 lan / 5 phut + Pose + lich su + clip + nam lau/KHAN + van toc roi + polygon + ban dem + vung giuong + leo thang
telegram_alert.py         Gui Telegram + nut xac nhan (ack) + polling getUpdates + gui video + gui nguoi thu 2 (second_chat_id)
audio_alert.py            Phat hien tieng khoc / keu cuu bang YAMNet - TUY CHON, tat mac dinh, thieu model/mic van chay (v4)
license.py                Dung thu 7 ngay + kiem tra ma ban quyen (demo)
telegram_config.example.py Mau cau hinh Telegram (chi placeholder, them SECOND_CHAT_ID v4)
config.example.json       Mau config.json cho app.py (gom ca khoa moi v3 + v4)
requirements.txt          Thu vien Python (them mediapipe; YAMNet tuy chon, dang comment)
BUILD_WINDOWS.md          Huong dan dong goi .exe va ban hang
DISCLAIMER.md             Mien tru trach nhiem / bao mat
TEST_REPORT.md            Ket qua test headless ban v2
TEST_REPORT_v3.md         Ket qua test headless ban v3
TEST_REPORT_v4.md         Ket qua test headless ban v4
tests/test_core.py         Test logic khong can webcam (60 test)
```

## Bản quyền / bán hàng

**Đã có trong v3:** màn hình dùng thử 7 ngày + nhập mã bản quyền trong app
(`license.py`, kiểm tra định dạng demo `CAMERA-AI-...`). Lỗi ghi `app.log`,
mất camera tự mở lại.

**Chưa có, làm trước khi bán thật:** hệ thống cấp key riêng cho từng khách
và kiểm tra key trên server của bạn (key demo hiện tại chỉ kiểm tra định
dạng, ai biết dạng key cũng nhập được); tên thương hiệu, logo; file `.exe`
(xem `BUILD_WINDOWS.md`); trang bán hàng; điều khoản sử dụng. Code hiện tại
là bản MVP kỹ thuật, chưa có hệ thống cấp phép máy chủ.
