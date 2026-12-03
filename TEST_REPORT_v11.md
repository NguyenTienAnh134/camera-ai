# TEST_REPORT_v11 — Bộ cài đặt Windows + tự kiểm tra bản mới

Ngày: 2026-12-03. Vòng cải tiến LỚN v11: biến app thành sản phẩm thật —
cài đặt như phần mềm bình thường + tự báo có bản mới + hiện phiên bản.
Không đổi ngưỡng phát hiện, logic cảnh báo (3 lần / 5 phút / nút ack),
watchdog v7, báo cáo ngày v8, đa camera v10.

## 1. Đã làm gì

### 1.1. Bộ cài đặt Windows (mới)
- `installer/CameraAI.iss` — script Inno Setup 6: cài vào
  `%ProgramFiles%\CameraAI` (đổi được lúc cài), shortcut Start Menu,
  tùy chọn shortcut Desktop + “Mở Camera AI cùng Windows” (mặc định
  TẮT), nút Run sau khi cài xong. **Gỡ cài đặt GIỮ LẠI** `config.json`
  (token Telegram + vùng an toàn) và thư mục `alerts/` (ảnh/video
  cảnh báo) — 2 thứ này do app tạo ra lúc chạy, không phải file cài
  đặt, nên không bị xóa. Muốn xóa sạch thì xóa tay thư mục sau khi gỡ.
- `CameraAI.spec` (gốc repo) — spec PyInstaller: `--onefile`,
  `console=False`, `collect-all` cho customtkinter / mediapipe /
  ultralytics, `excludes` TensorFlow (YAMNet là tùy chọn, mặc định
  TẮT, không đóng gói — nặng hàng trăm MB). Không có icon (repo chưa
  có file `.ico`; muốn có thì đặt `CameraAI.ico` ở gốc repo rồi bỏ
  ghi chú `icon=` trong spec). File `yolov8n.pt` KHÔNG gom vào `.exe`
  mà đi kèm cạnh `.exe` lúc cài đặt (script `.iss` copy nó); thiếu
  thì YOLO tự tải về lần đầu (cần mạng).
- `.gitignore`: thêm ngoại lệ `!CameraAI.spec` (quy tắc `*.spec` cũ
  sẽ chặn file spec này) và `installer/Output/` (không đẩy bộ cài
  đặt đã build lên GitHub).
- `BUILD_WINDOWS.md` mục 1 viết lại đầy đủ 3 bước: build `.exe`
  (`pyinstaller CameraAI.spec`) → build bộ cài đặt (ISCC
  `installer\CameraAI.iss`) → test trên máy sạch (xem mục 4).

### 1.2. Tự kiểm tra bản mới (mới)
- `version.py` — nguồn sự thật duy nhất: `VERSION = "11.0.0"`.
- `VERSION.txt` (gốc repo) — 1 dòng `11.0.0`, app đọc từ
  `https://raw.githubusercontent.com/NguyenTienAnh134/camera-ai/main/VERSION.txt`.
- `updater.py` — thuần túy, không Tkinter: `parse_version`,
  `compare_versions`, `check_for_update(current, fetch_text_fn)` trả
  `(available, latest, url)`. Lỗi mạng / file sai định dạng → trả
  “không có bản mới”, không bao giờ crash app. **Không tự tải, không
  tự cài**: có bản mới thì app chỉ hiện banner vàng “Có bản mới vX —
  bấm vào đây để xem trên GitHub”, user tự cài.
- `app.py`: hiện `v11.0.0` ở header cạnh pill dùng thử; tự kiểm tra
  1 lần/ngày sau khi mở app 5 giây (luồng riêng, không chặn UI, ghi
  `last_update_check_date` vào config); nút “🔄 Kiểm tra cập nhật”
  trong mục Bản quyền để kiểm tra bằng tay (báo bằng hộp thoại vì
  user tự bấm). Config mới: `update_check_enabled` (mặc định bật),
  `last_update_check_date`.

### 1.3. Sửa lỗi hộp thoại modal khi mở camera lỗi (3a)
- Trước v11: lỗi từ luồng worker (load YOLO lỗi / mở camera lỗi lúc
  khởi động / mở lại thất bại) được đưa về `_poll_display` và hiện
  `messagebox.showerror` — hộp thoại chặn cả luồng UI, script tự
  động / khởi động lại tự động bị kẹt chờ bấm OK (phát hiện ở smoke
  v10). Sau v11: lỗi đó chỉ hiện **banner đỏ + trạng thái đỏ + log**,
  không chặn. Hộp thoại chỉ còn ở lỗi đồng bộ trong `start()` (thiếu
  thư viện / hết hạn dùng thử) khi user vừa bấm nút Mở camera.
- Lỗi phụ tìm thấy khi test 3a (đã sửa trong v11): text lỗi dài đưa
  vào pill trạng thái làm hàng trạng thái xin rộng hơn cột trái,
  packer bóp cột phải từ 376 xuống 233 px, nhãn vàng trong thẻ Điều
  khiển bị cắt trái (tái hiện ở `/tmp/diag_shrink.py`: sau khi xử lý
  mục lỗi, body từ `[824, 376]` thành `[967, 233]`). Sửa bằng
  `wraplength=300` ở pill trạng thái + `wraplength=420` ở câu hướng
  dẫn + cắt ngắn text hiển thị ở `_set_status` tối đa 80 ký tự
  (banner đỏ + log vẫn giữ bản đầy đủ). Có test hồi quy GUI
  `TestV11LongErrorKeepsRightColumn`.

## 2. Kết quả test

| Kiểm tra | Kết quả |
|---|---|
| `py_compile` tất cả `.py` + `CameraAI.spec` | OK |
| Headless: `test_core` + `test_ui_v71` + `test_digest` + `test_ui_v9` + `test_cameras_v10` + `test_updater_v11` | **188 test OK (skipped=14)** — 168 test cũ vẫn xanh + 20 test mới v11 (19 headless + 1 GUI; trong đó 2 test hồi quy cho lỗi bóp cột phải: 1 marker + 1 GUI, GUI test skip khi không có DISPLAY) |
| Xvfb + CustomTkinter 5.2.2, full suite | **188 test OK (skipped=3)** — cả test GUI v11 đều chạy và pass |
| Smoke Xvfb 1366×768 (`/tmp/smoke_v11.py`, 14 điểm kiểm tra) | **SMOKE_V11_OK** — nhãn `v11.0.0` hiện, banner cập nhật ẩn mặc định, kiểm tra bằng tay (giả có 11.0.1) hiện banner vàng + hộp thoại, không gọi lại trong ngày, lỗi camera KHÔNG modal, chỉ banner đỏ + trạng thái đỏ + log, cột phải giữ nguyên 376 px sau lỗi, nhãn vàng đủ 336 px |

Test mới `tests/test_updater_v11.py` (20 test): parse phiên bản
(`11.0.0` / `v11.0.0` / `11.0` / sai định dạng → None), so sánh
phiên bản, `check_for_update` (có bản mới / cùng bản / bản cũ hơn /
lỗi mạng / file sai định dạng / file rỗng / tiền tố `v`), `VERSION.txt`
khớp `version.py` (11.0.0), `#define MyAppVersion` trong `.iss` khớp,
marker tích hợp trong `app.py` (version/updater/banner/nút kiểm tra),
`_poll_display` không còn modal nhưng `start()` vẫn còn modal cho lỗi
bấm tay, `config.example.json` có 2 key mới, file đóng gói đầy đủ +
đúng nội dung.

Ảnh smoke: `smoke_v11.png` (chỉ để xem, KHÔNG đẩy GitHub) — header
hiện `v11.0.0`, banner đỏ lỗi camera, pill trạng thái gãy 2 dòng,
cột phải đủ rộng, nhãn vàng hiện đủ.

## 3. File để đẩy lên GitHub (8 file, KHÔNG đẩy `smoke_v11.png`)
- `app.py`, `version.py` (mới), `updater.py` (mới), `VERSION.txt` (mới),
  `CameraAI.spec` (mới), `config.example.json`, `TEST_REPORT_v11.md` (mới),
  `BUILD_WINDOWS.md` — commit 1 (gốc repo).
- `installer/CameraAI.iss` (mới) — commit cùng đợt (thư mục `installer/`).
- `tests/test_updater_v11.py` (mới) — commit 2 (thư mục `tests/`).

Kiểm tra sau khi đẩy (qua GitHub API): raw `app.py` chứa
`_show_update_banner` + `Kiểm tra cập nhật`; `VERSION.txt` chứa
`11.0.0`; `updater.py`, `version.py`, `CameraAI.spec`,
`installer/CameraAI.iss` tồn tại.

## 4. Cần test trên Windows (chỉ user làm được — lab Linux không làm được)
1. `git pull`, chạy `python app.py`: header hiện `v11.0.0`; mở mục
   Bản quyền, bấm “Kiểm tra cập nhật” → báo “đang dùng bản mới nhất
   (v11.0.0)” (vì `VERSION.txt` trên main cũng là 11.0.0).
2. Tắt mạng rồi bấm “Kiểm tra cập nhật” lại → app không crash, chỉ
   báo đang dùng bản mới nhất (lỗi mạng được nuốt êm).
3. **Build `.exe`:** `venv\Scripts\activate`, `pip install pyinstaller`,
   `pyinstaller CameraAI.spec` → kiểm tra `dist\CameraAI.exe` chạy
   được, giao diện CustomTkinter hiện đúng (không về ttk).
4. **Build bộ cài đặt:** cài Inno Setup 6, biên dịch
   `installer\CameraAI.iss` → chạy file `CameraAI-Setup-11.0.0.exe`
   trên máy chưa cài Python → mở app từ Start Menu, test MỞ CAMERA,
   vẽ vùng an toàn, cảnh báo Telegram; khởi động lại máy để kiểm tra
   tùy chọn mở cùng Windows (nếu đã tích chọn); gỡ cài đặt rồi kiểm
   tra `config.json` và thư mục `alerts/` vẫn còn.

## 5. Cái KHÔNG kiểm chứng được trong lab (nói rõ)
- **File `.exe` thật chưa được build:** lab là Linux, không có
  PyInstaller + Torch + Windows. `CameraAI.spec` chỉ đúng theo
  cấu trúc (đã `py_compile` + kiểm tra nội dung), chưa từng chạy
  build thật — lỗi chỉ lộ khi build trên Windows (thiếu hidden
  import / file data). Nếu build báo thiếu module, thêm tên module
  vào `hiddenimports` trong spec rồi build lại.
- **Script `.iss` chưa được biên dịch:** không có Inno Setup trên
  Linux. Cú pháp đã kiểm tra bằng mắt (đủ 7 section: Setup /
  Languages / Tasks / Files / Icons / Run / UninstallDelete); lỗi
  chỉ lộ khi chạy ISCC trên Windows.
- **Không có icon `.ico`:** repo chưa có file icon nên `.exe` và bộ
  cài đặt dùng icon mặc định của Windows/PyInstaller. Muốn có logo
  riêng thì thêm file `CameraAI.ico` rồi bỏ ghi chú `icon=` trong spec.
- **Chưa có chữ ký số (code signing):** Windows SmartScreen sẽ cảnh
  báo khi chạy file `.exe` / bộ cài đặt chưa ký — cần chứng chỉ ký
  số, có phí hàng năm (xem `BUILD_WINDOWS.md`).
- **Kiểm tra cập nhật thật qua mạng chưa chạy:** lab không gọi
  `raw.githubusercontent.com` trong test (dùng hàm fetch giả);
  bước 1 ở mục 4 sẽ kiểm tra đường mạng thật trên Windows.
