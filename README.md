# Camera AI — Giám sát trẻ em và người già (bản Windows cho gia đình)

**Bản v3** — xem `TEST_REPORT_v3.md` để biết những gì đã đổi và đã test.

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
| Cúi nhặt đồ (chống báo nhầm) | Cúi xuống nhặt đồ rồi đứng lên ngay | Không báo té ngã (tư thế vẫn đứng, phiếu chưa đủ) |
| Ra khỏi vùng | Bước ra khỏi khung xanh, giữ 5 giây | “ROI VUNG AN TOAN!” |
| Vẽ vùng mới | Kéo chuột thành hình chữ nhật trên video | Vùng xanh đổi theo hình vừa vẽ, lưu lại khi mở app lần sau |
| Không cử động | Ngồi im hoàn toàn 30 giây | “KHONG CU DONG LAU!” |
| Nút xác nhận | Bấm nút “✅ Đã nhận” dưới tin Telegram | Bot trả lời đã xác nhận, app dừng gửi đợt đó |
| Lặp lại 5 phút | Vẫn nằm im sau 5 phút | Nhận tiếp 1 đợt 3 tin |
| Lịch sử | Mở app, xem bảng Lịch sử | Có dòng cảnh báo vừa xảy ra, bấm “Mở thư mục alerts” thấy cả ảnh + video |
| Test cảnh báo | Bấm nút “Test cảnh báo” trong app | Gửi 1 đợt cảnh báo té ngã giả để kiểm tra Telegram |

Lưu ý: người đang ngủ cũng bị tính là “không cử động”, nên chỉ bật tính
năng này ở phòng khách ban ngày, không bật ở phòng ngủ ban đêm.

## Đóng gói thành file .exe để bán / gửi cho khách

Xem `BUILD_WINDOWS.md`. Tóm tắt:
```cmd
pip install pyinstaller
pyinstaller --onefile --windowed --name "CameraAI" app.py
```
File `.exe` nằm trong `dist/`.

## Cấu trúc project

```
app.py                    App Windows v3 (Tkinter, Canvas 640x480, thread rieng, Pose, clip video, lich su, ban quyen)
main.py                   Ban headless v3, khong giao dien (frame_skip, clip video, lich su)
camera_ai_core.py         Logic chung: phat hien + gui canh bao 3 lan / 5 phut + Pose + lich su + clip
telegram_alert.py         Gui Telegram + nut xac nhan (ack) + polling getUpdates + gui video
license.py                Dung thu 7 ngay + kiem tra ma ban quyen (demo)
telegram_config.example.py Mau cau hinh Telegram (chi placeholder)
config.example.json       Mau config.json cho app.py (gom ca khoa moi v3)
requirements.txt          Thu vien Python (them mediapipe)
BUILD_WINDOWS.md          Huong dan dong goi .exe va ban hang
DISCLAIMER.md             Mien tru trach nhiem / bao mat
TEST_REPORT.md            Ket qua test headless ban v2
TEST_REPORT_v3.md         Ket qua test headless ban v3
tests/test_core.py         Test logic khong can webcam (36 test)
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
