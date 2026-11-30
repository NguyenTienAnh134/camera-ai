# Đóng gói và thương mại hoá — Camera AI (Windows)

## 1. Đóng gói thành file .exe (PyInstaller)

Trên máy Windows đã cài Python 3.11 và chạy được `python app.py`:

```cmd
venv\Scripts\activate
pip install pyinstaller
pyinstaller --onefile --windowed --name "CameraAI" app.py
```

**v5 — build kèm CustomTkinter (giao diện mới):**

```cmd
pyinstaller --onefile --windowed --name "CameraAI" --collect-all customtkinter app.py
```

CustomTkinter cần file theme JSON + asset đi kèm trong `.exe`. Nếu thiếu
`--collect-all customtkinter`, app chạy từ source vẫn đẹp nhưng `.exe`
sẽ lỗi hoặc tự về giao diện ttk cũ. Kiểm tra `.exe` trên **máy không có
Python và không có CustomTkinter**: giao diện CustomTkinter phải hiện
đúng (không về ttk, không lỗi thiếu file). Nếu máy đó không cài được
CustomTkinter thì app vẫn chạy bằng fallback ttk — tính năng không đổi,
chỉ kém đẹp hơn. Xem `TEST_REPORT_v5.md` mục “cần test trên Windows”.

Giải thích các cờ:
- `--onefile`: gom thành 1 file `.exe` duy nhất, dễ gửi cho khách.
- `--windowed`: không hiện cửa sổ đen (console) khi chạy app.
- `--name "CameraAI"`: tên file exe.

Kết quả: `dist\CameraAI.exe` (vài trăm MB vì kèm Python + Torch + YOLO,
đây là bình thường với app AI Python).

**Lưu ý quan trọng khi đóng gói:**
- File `yolov8n.pt` (~6 MB) phải đi kèm, hoặc app sẽ tự tải lần đầu chạy
  (cần mạng). Nên để file `.pt` cùng thư mục với `.exe`, hoặc dùng
  `--add-data "yolov8n.pt;."` khi build.
- File `camera_ai_core.py`, `telegram_alert.py`, `license.py` phải nằm cùng
  thư mục với `app.py` khi build (PyInstaller tự gom vì `app.py` import chúng).
- **v3, thêm `--hidden-import` nếu PyInstaller báo thiếu:** `mediapipe`
  khá nặng, lần đầu build có thể cần
  `pyinstaller --onefile --windowed --name "CameraAI" --collect-all mediapipe app.py`.
  Nếu file `.exe` quá nặng / build lỗi vì mediapipe, có thể gỡ `mediapipe`
  khỏi `requirements.txt` — app vẫn chạy bằng box-only (chỉ báo nhầm nhiều hơn).
- Khi build, **không** để `config.json` / `telegram_config.py` của máy bạn
  lọt vào gói (2 file này đã có trong `.gitignore`; kiểm tra thư mục build
  trước khi gửi cho khách).
- Test file `.exe` trên **một máy Windows khác chưa cài Python** trước khi
  gửi cho khách. Nếu máy đó báo thiếu `VCRUNTIME140.dll` / `c10.dll`,
  khách cần cài Microsoft Visual C++ Redistributable x64 trước.
- Ký số (code signing) cho `.exe` nếu muốn Windows SmartScreen không cảnh
  báo — cần chứng chỉ ký số, có phí hàng năm, làm sau khi bán được.

## 2. Trước khi bán — checklist

- [x] Thêm màn hình kích hoạt: dùng thử 7 ngày, sau đó nhập mã bản quyền
      (**đã có trong v3**, `license.py` — nhưng chỉ kiểm tra *định dạng*
      key demo `CAMERA-AI-...`. Trước khi bán thật, thay bằng key riêng
      cho từng khách + kiểm tra trên server của bạn, vì key demo ai biết
      dạng cũng nhập được.)
- [x] Vẽ vùng an toàn bằng chuột ngay trên video (đã có trong v3),
      xem lại lịch sử cảnh báo + ảnh/video trong app (đã có trong v3).
- [ ] Đổi tên thương hiệu, logo, tiêu đề cửa sổ app (hiện là “Camera AI”).
- [ ] Thêm trang “Giới thiệu / Điều khoản” trong app, dẫn tới DISCLAIMER.md:
      phần mềm hỗ trợ, không phải thiết bị y tế, không thay thế người trông.
- [ ] Đặt giá: tham khảo thị trường Việt Nam — ví dụ 99.000đ/tháng hoặc
      990.000đ/năm cho 1 camera; gói gia đình 2–3 camera giá cao hơn.
      Bán 1 lần trọn đời cũng được, nhưng thuê bao giúp bạn có thu nhập
      duy trì và hỗ trợ khách.
- [ ] Kênh bán: landing page đơn giản (giới thiệu + video demo + nút mua),
      thanh toán qua chuyển khoản / MoMo / Stripe, gửi key qua email.
- [ ] Hỗ trợ khách: video hướng dẫn cài đặt 2 phút, Zalo / Telegram hỗ trợ,
      FAQ cho các lỗi thường gặp (không mở được camera, lỗi C++ Redistributable,
      Telegram không nhận tin).
- [ ] Bảo mật: **không bao giờ** thu thập video của khách lên server của bạn
      nếu chưa có sự đồng ý rõ ràng. Video xử lý local, chỉ ảnh cảnh báo
      gửi qua Telegram của chính khách.
- [ ] Pháp lý Việt Nam: tuân thủ Luật Bảo vệ dữ liệu cá nhân (PDPD) —
      video trẻ em / người già là dữ liệu nhạy cảm, cần sự đồng ý của
      người giám hộ, không chia sẻ, không bán dữ liệu.

## 3. Lộ trình sau MVP

1. **App Windows v1 (hiện tại):** 1 camera, Telegram, dùng thử 7 ngày.
2. **v3 — đã xong:** té ngã 2 tín hiệu (box + tư thế Pose), YOLO mỗi 3 frame,
   clip video 10 giây, lịch sử cảnh báo, vẽ vùng bằng chuột, sáng/tối,
   dùng thử 7 ngày + mã bản quyền demo, mất camera tự mở lại.
3. **v2 — Mobile + Cloud:** app điện thoại xem trực tiếp, push notification
   thay Telegram, tài khoản + đăng ký gói trên server, kiểm tra key thật
   trên server.
4. **v3 — B2B:** viện dưỡng lão / nhà trẻ: nhiều camera, nhiều phòng,
   dashboard quản lý, báo cáo theo ca.
