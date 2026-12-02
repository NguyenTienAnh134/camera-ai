# Báo cáo test — Camera AI v7 (watchdog sức khỏe hệ thống)

> Ngày: 2026-12-02. Theo `NEXT_LOOP.md` §4.3 (tính năng số 3 trong 5
> tính năng tiếp theo, hạng P1). V6 vẫn đang chờ người dùng test trên
> Windows (bench / wizard / dataset) — v7 KHÔNG đổi ngưỡng phát hiện
> té ngã / vùng / không cử động nào, nên không làm mất hiệu lực của
> phép đo v6; nó chỉ thêm giám sát hệ thống, tách riêng khỏi logic
> phát hiện.
>
> App v6 trên GitHub commit `66ab3db`; v7 chưa đẩy lên GitHub.

## 1. Vấn đề v7 sửa

Trước v7, mất camera / mất Telegram / hỏng mic đều **im lặng**:

| Tình huống | Trước v7 | Sau v7 |
|---|---|---|
| Camera bị rút / chết khi đang giám sát | `app.py` thử mở lại, mở không được thì dừng app, chỉ hiện lỗi trên màn hình | Gửi Telegram "⚠️ CẢNH BÁO HỆ THỐNG: Mất camera…" cho gia đình **trước khi dừng**, kèm bip + banner đỏ + lịch sử |
| Camera chập chờn, mất frame > 60 giây | Chỉ ghi `app.log`, không ai ở xa biết | Watchdog báo sau 60 giây lỗi liên tục, báo lại sau 30 phút nếu lỗi vẫn tiếp tục, báo "đã hoạt động lại" khi camera sống lại |
| Telegram chết (token sai / mất mạng) | Tin té ngã gửi lỗi chỉ in log | Watchdog kiểm tra `getMe` mỗi 30 giây; lỗi 60 giây liên tục thì báo hệ thống; 6 giờ không có tin nào gửi thành công thì gửi 1 tin ping để chứng minh đường Telegram còn sống |
| Mic / YAMNet hỏng (khi đã bật âm thanh) | Chỉ hiện "Âm thanh: tắt (…)" | Watchdog báo sau 60 giây, như camera / Telegram |
| Người dùng muốn kiểm tra ngay | Không có cách nào ngoài chờ lỗi | Nút "🩺 Kiểm tra hệ thống" trong thẻ Điều khiển: báo camera / Telegram / mic ngay bằng hộp thoại |

## 2. V7 làm gì

| # | Việc (NEXT_LOOP.md §4.3) | File |
|---|---|---|
| 1 | Logic watchdog thuần túy, test được headless: ngưỡng 60 giây, cooldown 30 phút/loại lỗi, báo khôi phục, ping Telegram 6 giờ | `system_health.py` (mới) |
| 2 | `telegram_ok()` (kiểm tra bằng `getMe`, không gửi tin) + `telegram_configured()` (chưa cấu hình ≠ lỗi) | `telegram_alert.py` |
| 3 | Tích hợp app Windows: banner đỏ trên video, dòng "Sức khỏe hệ thống" ở thẻ Trạng thái, nút "Kiểm tra hệ thống", kiểm tra định kỳ 30 giây, cảnh báo hệ thống gửi riêng 1 tin (không dùng AlertManager 3 lần / nút ack của cảnh báo té ngã) | `app.py` |
| 4 | Tích hợp bản headless: watchdog camera + gửi cảnh báo hệ thống trước khi dừng khi mở lại camera thất bại | `main.py` |
| 5 | Config mới: `health_enabled`, `health_camera_down_seconds` (60), `health_cooldown_minutes` (30), `health_ping_hours` (6) | `config.example.json`, `app.py`, `main.py` |
| 6 | 19 test mới (13 watchdog + 6 marker) | `tests/test_core.py` |

## 3. Kết quả test headless (lab Linux, Python 3.12)

Lab không có cv2 / torch / ultralytics / mediapipe — như các vòng
trước, test chỉ chứng minh logic thuần túy, không chứng minh UI /
webcam thật.

```
python3 -m py_compile app.py main.py system_health.py telegram_alert.py
    -> OK
python3 -m unittest tests.test_core
    Ran 121 tests in 0.3s — OK (skipped=3)
    (v6: 102 test; v7 thêm 19 test mới)

Khói UI: `timeout 12 xvfb-run -a python3 app.py` chạy 12 giây không
crash, không traceback (lab không có webcam / YOLO thật nên wizard
tự mở báo lỗi camera như thiết kế, app vẫn mở được). Chưa kiểm chứng
được banner đỏ / nút "Kiểm tra hệ thống" bằng mắt trên Windows thật
— phải test ở §4.
```

3 test bị bỏ qua là các test cần màn hình thật / cv2 — giống các
vòng trước, không phải lỗi mới.

### 3.1 Watchdog — các trường hợp đã khóa bằng test

- Không báo trước 60 giây lỗi; báo đúng 1 lần khi lỗi qua 60 giây.
- Lỗi kéo dài 10 phút nữa không báo lại; qua 30 phút cooldown mới báo lại 1 lần.
- Lỗi 30 giây rồi khỏi phục (chưa đủ ngưỡng báo): không có sự kiện nào — đúng, vì chưa báo lỗi thì không cần báo khỏi phục.
- Lỗi qua ngưỡng rồi khỏi phục: báo "đã hoạt động lại".
- Telegram: 1 lần gửi lỗi chưa báo; lỗi 61 giây mới báo; gửi thành công xóa trạng thái lỗi.
- Ping: chưa bao giờ gửi thành công → cần ping ngay; vừa gửi thành công → không ping; qua 6 giờ → cần ping; đã gửi ping → không ping lại trong 6 giờ.
- Ping không bao giờ kích hoạt khi Telegram chưa cấu hình.
- Mic: lỗi 60 giây thì báo, khỏi phục thì báo lại.

## 4. Chưa làm / cần người dùng làm trên Windows

- [ ] `git pull`, chạy `python app.py`, bấm "🩺 Kiểm tra hệ thống" — phải thấy hộp thoại "Camera: ● Bình thường / Telegram: ● Bình thường".
- [ ] Test mất camera thật: đang giám sát thì rút webcam USB, đợi 60 giây — phải nhận được tin Telegram "CẢNH BÁO HỆ THỐNG: camera đã lỗi 60 giây", trong app phải thấy banner đỏ trên video; cắm lại webcam — phải nhận tin "camera đã hoạt động lại" và banner biến mất.
- [ ] Test mất camera không mở lại được: rút webcam rồi đợi app thử mở lại thất bại — phải nhận tin "Mất camera, không mở lại được! App đã dừng giám sát".
- [ ] Test Telegram chết: đổi token sai trong cài đặt, đợi 60 giây — phải thấy banner đỏ (tin không gửi được vì chính Telegram chết, nhưng bip + banner + lịch sử vẫn có).
- [ ] Test ở cả 2 theme sáng/tối, màn 1366×768 (banner không che nút Bắt đầu / Dừng).
- [ ] Vẫn chờ từ v6 (chưa làm): bench trên i5-6440HQ, wizard hiệu chỉnh, tải GMDCSA-24, `git rm --cached yolov8n.pt`, hỏi báo giá Enterprise License.

## 5. Hướng dẫn chạy trên Windows (cho người dùng)

```cmd
:: 1. Lay v7 ve (sau khi day len GitHub)
git pull

:: 2. Chay test logic (khong can webcam)
python -m unittest tests.test_core

:: 3. Mo app - nut "Kiem tra he thong" o the Dieu khien
python app.py

:: 4. Test mat camera: rut webcam khi dang giam sat, doi 60 giay,
::    kiem tra dien thoai co tin "CANH BAO HE THONG: camera" khong,
::    cam lai webcam, kiem tra tin "da hoat dong lai".
```

> Mọi số đo trong báo cáo này là số đo trên lab Linux không có YOLO
> thật, **không phải** số đo trên laptop i5-6440HQ và **không được
> dùng để quảng cáo độ chính xác / tốc độ của app**. Ngưỡng 60 giây /
> 30 phút / 6 giờ là lựa chọn thiết kế theo `NEXT_LOOP.md` §4.3, chưa
> phải số đo thực tế.
