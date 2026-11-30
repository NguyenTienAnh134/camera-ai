# Kế hoạch giao diện v5 — Camera AI (Windows, cho gia đình)

> Ngày viết: 2026-12-01. Chỉ là **bản kế hoạch, không sửa code**.
> Đọc từ `app.py` hiện tại (1.274 dòng, v4): Tkinter + ttk, theme `clam`,
> cửa sổ 1240×780, tối thiểu 1000×650. Video trái (Canvas 640×480, tự co
> giãn), cột phải rộng 340 px gồm: Điều khiển → Cài đặt → Vùng an toàn →
> Âm thanh → Telegram → Bản quyền → Lịch sử; Nhật ký nằm dưới video.
> Font hiện tại: Segoe UI 9–11, tiêu đề 16 bold; nút Bắt đầu/Dừng là
> `tk.Button` nền xanh `#16A34A` / đỏ `#DC2626`, các nút còn lại là
> `ttk.Button` (trông phẳng, nhạt, khó phân biệt nút chính – nút phụ).
> Palette hiện tại (giữ lại ở v5): nền sáng `#F5F7FA`, thẻ trắng, chữ
> `#111827`, chữ mờ `#6B7280`; nền tối `#111827`, thẻ `#1F2937`, chữ
> `#F9FAFB`; vùng an toàn xanh `#22C55E`, vùng giường xanh dương
> `#3B82F6`, kéo chuột vàng `#FACC15`.

---

## 0. Câu hỏi thiết kế duy nhất

Người mở app chỉ cần trả lời trong **2 giây**: **“Người thân có an toàn
không?”**

Mọi quyết định dưới đây phục vụ câu đó: trạng thái phải là thứ to nhất,
nút Bắt đầu/Dừng phải bấm được ngay không cần tìm, còn Telegram, bản
quyền, nhật ký là tầng 2 — có thì tốt, không được tranh chỗ với trạng thái.

---

## 1. Chọn stack UI: CustomTkinter — và vì sao

### 1.1 Bảng so sánh (đã kiểm chứng bằng tìm kiếm web ngày 2026-12-01)

| Lựa chọn | Giấy phép (thương mại) | Cài đặt / nặng nhẹ | Đẹp / hiện đại | Rủi ro chính |
|---|---|---|---|---|
| **CustomTkinter ★ chọn** | **MIT** — an toàn bán app đóng | `pip install customtkinter`, ~2 MB; chạy trên Tk có sẵn trong Python | Rất tốt: nút bo tròn, sáng/tối, CTkFrame, CTkScrollableFrame, CTkSegmentedButton, CTkSwitch | Xem §1.3 (bảo trì, không có CTkCanvas/Listbox) |
| ttkbootstrap (phương án B) | MIT | `pip install ttkbootstrap`, nhẹ; vẫn là ttk | Tốt: 12+ theme kiểu Bootstrap, phẳng | Vẫn dùng `ttk.Style` nên nút không bo tròn thật, khó chỉnh từng widget; ít khác biệt so với hiện tại |
| sv-ttk / Sun Valley (Windows 11) | MIT | `pip install sv-ttk`, gói asset Tcl + ảnh PNG | Rất giống Windows 11, sáng/tối | Phải đóng gói cả thư mục asset vào `.exe`; chỉ đổi theme, không thêm widget mới |
| PySide6 | **LGPL v3** — bán app đóng được, không cần mua license | `pip install PySide6` ~250 MB; `.exe` 80–120 MB; RAM idle ~54 MB | Đẹp nhất, chuyên nghiệp nhất | **Viết lại toàn bộ UI** (signal/slot, Qt API khác hẳn Tk); nặng gấp ~5 lần, quá sức cho app 1 camera trên laptop i5 cũ |
| PyQt6 | **GPL v3** (hoặc mua license thương mại) | Nặng như PySide6 | Đẹp như PySide6 | **LOẠI:** bán app đóng mà dùng bản GPL thì phải mở toàn bộ mã nguồn, hoặc trả tiền license Riverbank |
| Flet (Flutter) | Apache-2.0 | Runtime Flutter ~100 MB; RAM idle ~238 MB, 2 tiến trình, khởi động ~0,85 s; `.exe` 30–70 MB | Đẹp nhất kiểu Material 3 | Quá nặng cho app giám sát chạy 24/7; kiến trúc web-first, desktop là thứ yếu |
| Kivy | MIT | ~50 MB | Trung bình, không giống Windows | Mobile-first, giao diện không “native” desktop, mật độ chữ thấp — không hợp bố/mẹ, ông/bà dùng chuột |
| Tkinter thuần + ttk (hiện tại) | PSF (tự do) | 0 MB, có sẵn | Kém: giống Windows 95, nút ttk phẳng nhạt | Đây chính là thứ v5 cần thoát ra |

Nguồn: so sánh thư viện GUI Python — https://pythondeck.com/comparison.html ;
PyQt6 vs PySide6, giấy phép — https://www.pythonguis.com/faq/pyqt6-vs-pyside6/ ,
https://www.pythonguis.com/faq/not-an-open-source-application-which-one-to-use-pyqt5-or-pyside2/ ;
đo RAM/kích thước 5 framework — https://reposquare.com/python-electron-alternative/ ;
CustomTkinter — https://pypi.org/project/customtkinter/ , https://customtkinter.tomschimansky.com/documentation/widgets/button/ .

### 1.2 Vì sao CustomTkinter thắng cho app này

1. **Nhẹ nhất trong nhóm “đẹp”:** chỉ ~2 MB, không thêm runtime, RAM idle
   vẫn quanh mức Tk (~20 MB, so với Flet ~238 MB, PySide6 ~54 MB).
   Laptop i5-6440HQ chạy YOLO + MediaPipe đã nặng, UI không được ăn thêm RAM.
2. **Đổi ít code nhất:** vẫn dùng vòng lặp sự kiện Tk, vẫn `tk.Canvas`
   (xem §1.4), vẫn thread camera/YOLO như cũ. Chỉ thay lớp vỏ widget.
3. **MIT — an toàn thương mại:** không có nghĩa vụ mở mã nguồn, không phí
   license. (Lưu ý: YOLO/Ultralytics AGPL-3.0 vẫn là rủi ro riêng, xem
   `RESEARCH.md` — không liên quan tới chọn UI.)
4. **Sáng/tối có sẵn:** `ctk.set_appearance_mode("Light"/"Dark")`, màu
   truyền theo tuple `(màu sáng, màu tối)` — đúng thứ app đang tự làm
   thủ công bằng dict `THEMES` trong `app.py`.
5. **Widget đúng thứ app thiếu:** `CTkScrollableFrame` (cột phải dài, cuộn
   được thay vì tràn màn 1366×768), `CTkSegmentedButton` (chọn chế độ vẽ:
   Chữ nhật / Polygon / Giường — thay 3 nút rời rạc), `CTkSwitch`
   (bật/tắt âm báo, quay clip, âm thanh — thay checkbox nhỏ khó bấm),
   `CTkProgressBar` (đếm ngược té ngã / không cử động, xem §3.4).

### 1.3 Rủi ro đã biết của CustomTkinter — và cách xử lý

- **Bảo trì / fork:** tác giả gốc đã giảm phát triển; cộng đồng có fork
  `custom2kinter` (tiếp nối đánh số 5.3.0, import vẫn là `customtkinter`).
  PyPI đã có bản 6.0.0 (06/2026). → **Ghim `customtkinter==5.2.2`** trong
  `requirements.txt` (bản ổn định cuối của tác giả gốc, đã được nhiều
  project dùng). Chỉ nâng lên 6.x sau khi test riêng trên Windows 11 +
  Python 3.11, không nâng theo quán tính.
- **Không có CTkCanvas, CTkListbox, CTkTreeview:** xem §1.4 — giữ widget
  Tk gốc cho những chỗ này, chỉ bọc trong `CTkFrame`.
- **PyInstaller:** CustomTkinter cần file theme JSON + asset đi kèm.
  Build `.exe` phải thêm `--collect-all customtkinter` (hoặc
  `--add-data "<site-packages>\customtkinter;customtkinter/"` trên
  Windows) — nếu thiếu, app chạy từ source vẫn đẹp nhưng `.exe` sẽ lỗi
  hoặc về giao diện xấu. Ghi rõ vào `BUILD_WINDOWS.md`, test `.exe` trên
  máy không có Python.
- **Scaling HiDPI:** gọi `ctk.set_widget_scaling(1.0)` và
  `ctk.set_window_scaling(1.0)` ngay đầu app; test trên màn 125%/150%
  scaling của Windows (laptop 1366×768 hay bật 125%).
- **Nút bấm từ 6.0:** `command` chỉ chạy khi **nhả** chuột trên nút
  (như nút native), không phải lúc nhấn xuống — hành vi này đúng chuẩn,
  nhưng test lại nút Bắt đầu/Dừng sau khi nâng phiên bản.

### 1.4 Nguyên tắc fallback (bắt buộc)

App **phải chạy được khi chưa cài CustomTkinter** (máy khách chỉ
`git pull` rồi chạy, hoặc `.exe` build lỗi thiếu data). Cách làm:

```python
try:
    import customtkinter as ctk
    HAS_CTK = True
except ImportError:
    ctk = None
    HAS_CTK = False
```

- Toàn bộ widget mới nằm trong module riêng `ui_kit.py` (xem §4): hàm
  `make_button()`, `make_card()`, `make_entry()`, `make_switch()`…
  trả về widget CTk khi có, widget ttk/tk khi không có.
- `app.py` **không được** `import customtkinter` trực tiếp ở top-level
  ngoài `ui_kit.py`.
- `requirements.txt`: ghi `customtkinter==5.2.2  # giao dien dep; thieu thi app van chay bang ttk`.

---

## 2. Nguyên tắc thiết kế cho người dùng không chuyên (bố/mẹ, ông/bà)

Nguồn: hướng dẫn thiết kế cho người cao tuổi — https://www.netguru.com/blog/accessible-design-senior-users ,
https://www.toptal.com/designers/ui/ui-design-for-older-adults ,
https://cyces.co/blog/ux-design-for-elderly-designing-digital-experiences-for-a-growing-demographic ;
nguyên tắc dashboard giám sát — https://www.wandr.studio/blog/dashboard-ui-design ,
https://madebyshape.co.uk/web-design-blog/building-the-dashboard-designing-web-interfaces-for-smart-device-data/ ,
https://developex.com/blog/smart-home-dashboard-ux-design/ .

1. **Một đáp án lớn mỗi màn hình:** trạng thái (BÌNH THƯỜNG / TÉ NGÃ /
   RA KHỎI VÙNG / KHÔNG CỬ ĐỘNG / KHẨN) là chữ to nhất trên màn hình,
   kèm màu + chữ + ký hiệu (● / ▲ / ✖). **Không bao giờ chỉ dùng màu**
   để báo nguy hiểm — người lớn tuổi phân biệt xanh dương/xanh lá kém,
   và người mù màu sẽ không thấy đỏ-xanh.
2. **Chữ đủ lớn, tương phản đủ mạnh:** chuẩn WCAG AA — chữ thường tương
   phản ≥ 4,5:1 với nền, chữ lớn ≥ 3:1. Chữ nội dung tối thiểu 11 pt
   (≈ 15 px), nút tối thiểu 12 pt đậm; chữ 9 pt hiện tại (nhật ký, chữ
   mờ) phải lên 10–11 pt. Font **Segoe UI** (font hệ thống Windows,
   không cần đóng gói font).
3. **Nút bấm to, khoảng cách rộng:** nút quan trọng cao tối thiểu 44 px
   (khuyến nghị 48–56 px cho Bắt đầu/Dừng); nút phụ cao 40 px; khoảng
   cách giữa các nút ≥ 8 px. Không dùng nút nhỏ 24–28 px, không dùng
   menu ẩn, không dùng thao tác phức tạp (kéo-thả 2 ngón, hover mới
   hiện nút).
4. **Nhãn nói rõ việc, không dùng icon trơ trọi:** “▶ Bắt đầu giám sát”,
   “■ Dừng”, “Test cảnh báo” — icon chỉ là phụ, lúc nào cũng có chữ
   kèm. Nút nguy hiểm (Dừng, Xóa vùng) phải khác màu rõ ràng với nút
   thường.
5. **Ít thông tin cùng lúc (progressive disclosure):** màn hình chính
   chỉ có: video + trạng thái + 2 nút lớn + 3 chip đếm ngược. Telegram,
   bản quyền, nhật ký, cài đặt nâng cao nằm trong tab / thẻ cuộn bên
   phải, hoặc thu gọn (collapsible). Người dùng không được thấy 7 thẻ
   dài dằng dặc cùng lúc như hiện tại.
6. **Trạng thái lỗi phải nói được “làm gì tiếp”:** mất camera → “Không
   thấy camera — kiểm tra dây webcam rồi bấm Bắt đầu lại” (đã có trong
   code, giữ lại); hết dùng thử → nút “Nhập mã bản quyền” nằm ngay đó,
   không bắt người dùng tự tìm.
7. **Không có thông báo tự biến mất:** cảnh báo phải ở lại trên màn hình
   (và trong Lịch sử) cho tới khi người dùng bấm “Đã xem / Đã xử lý”
   hoặc trạng thái trở lại bình thường. Không dùng toast 3 giây rồi mất.
8. **Nhất quán:** một màu = một ý nghĩa trong toàn app (xem §3.1); một
   kiểu nút cho một loại hành động (§3.2); khoảng cách theo lưới 8 px.

### Ví dụ tham khảo (layout, không copy code)

- **Dashboard thiết bị / smart-home:** 1 đáp án lớn trên cùng, kích
  thước chữ = mức quan trọng, nhóm các số liệu đi cùng nhau, dữ liệu
  thứ yếu cho vào tầng sâu hơn (xem Wandr, MadeByShape ở trên).
- **CCTV dashboard:** mỗi ô camera có timestamp + badge trạng thái góc
  trên-trái, chấm REC góc trên-phải, toolbar chỉ hiện khi rê chuột —
  **không áp dụng hover-toolbar cho app này** (người già không khám phá
  bằng hover), thay bằng nút luôn hiện dưới video.
- **Baby-monitor:** màn hình chính chỉ có video + 1 trạng thái lớn +
  1 nút nói/chụp; mọi cài đặt nằm sau 1 nút “Cài đặt”.

---

## 3. Bảng màu, nút bấm, chữ

### 3.1 Palette (kế thừa palette v4, chỉ bổ sung màu cảnh báo)

| Vai trò | Sáng | Tối | Ghi chú |
|---|---|---|---|
| Nền app | `#F5F7FA` | `#111827` | Giữ như v4 |
| Thẻ (card) | `#FFFFFF` | `#1F2937` | Bo tròn 12 px, viền mờ |
| Chữ chính | `#111827` | `#F9FAFB` | Tương phản ≥ 4,5:1 |
| Chữ mờ | `#6B7280` | `#9CA3AF` | Chỉ dùng cho ghi chú, không dùng cho thông tin quan trọng |
| OK / an toàn | `#16A34A`, nền `#DCFCE7` | `#22C55E`, nền `#14532D` | Nút Bắt đầu + pill BÌNH THƯỜNG |
| Cảnh báo (amber) | `#D97706`, nền `#FEF3C7` | `#F59E0B`, nền `#78350F` | Sắp tới ngưỡng: ví dụ không cử động 20/30 s |
| Nguy hiểm | `#DC2626`, nền `#FEE2E2` | `#EF4444`, nền `#7F1D1D` | Nút Dừng + pill TÉ NGÃ / KHẨN |
| Thông tin | `#2563EB`, nền `#DBEAFE` | `#3B82F6`, nền `#1E3A8A` | Vùng giường, link, FPS |
| Ban đêm | `#4F46E5` (chàm) | `#818CF8` | Badge “🌙 Ban đêm” |
| Vùng an toàn (trên video) | `#22C55E` | như sáng | Giữ như v4 |
| Vùng giường (trên video) | `#3B82F6` | như sáng | Giữ như v4 |
| Kéo chuột / điểm polygon | `#FACC15` | như sáng | Giữ như v4 |

### 3.2 Nút bấm

| Nút | Kích thước | Bo tròn | Màu | Chữ |
|---|---|---|---|---|
| **Bắt đầu giám sát** (chính) | Cao 56 px, rộng full cột phải | 12 px | Xanh `#16A34A`, hover `#15803D` | Segoe UI 13 bold, trắng, “▶  Bắt đầu giám sát” |
| **Dừng** (nguy hiểm) | Cao 56 px, rộng full cột phải | 12 px | Đỏ `#DC2626`, hover `#B91C1C`; khi disabled xám `#9CA3AF` | Segoe UI 13 bold, trắng, “■  Dừng” |
| **Test cảnh báo** (phụ) | Cao 44 px, full width | 10 px | Nền thẻ, viền xám `#D1D5DB`, chữ `#111827` | 12 pt, “🧪  Test cảnh báo” |
| **Lưu cài đặt** (xác nhận) | Cao 44 px | 10 px | Xanh dương `#2563EB`, trắng | 12 pt bold |
| **Test Telegram** (phụ) | Cao 44 px | 10 px | Nền thẻ, viền xám | 12 pt |
| **Kích hoạt mã** (xác nhận) | Cao 44 px | 10 px | Xanh dương `#2563EB`, trắng | 12 pt bold |
| Chế độ vẽ (segmented) | Cao 40 px, 3 ô chia đều | 10 px (cả nhóm) | Ô đang chọn xanh dương, ô còn lại nền thẻ | 11 pt, “▭ Chữ nhật · ⬠ Polygon · 🛏 Giường” |
| Xóa / Đặt lại (hủy) | Cao 40 px | 10 px | Chữ đỏ `#DC2626`, nền trong suốt, viền đỏ nhạt | 11 pt — luôn có xác nhận trước khi xóa vùng |
| Sáng/Tối (header) | Cao 36 px | 18 px (pill) | Nền thẻ, viền xám | 11 pt, “🌙 Tối” / “☀️ Sáng” |

Quy tắc: **mỗi màn hình chỉ có tối đa 2 nút màu đầy** (Bắt đầu + Dừng,
hoặc Lưu + Test). Các nút còn lại đều là nút viền/trong suốt — mắt người
dùng sẽ tìm đúng nút quan trọng trong 1 giây.

### 3.3 Typography

| Vai trò | Font | Ghi chú |
|---|---|---|
| Tiêu đề app “Camera AI” | Segoe UI 18 bold | Header, kèm phụ đề 11 pt |
| Trạng thái (pill) | Segoe UI 14 bold | To nhất trong vùng video; khi báo động lên 16 bold + nền đỏ |
| Tiêu đề thẻ (Section) | Segoe UI 12 bold | “Điều khiển”, “Vùng an toàn”, “Lịch sử cảnh báo”… |
| Nội dung / nhãn | Segoe UI 11 | Nhãn ô nhập, dòng lịch sử, ghi chú quan trọng |
| Chữ mờ / ghi chú | Segoe UI 10 | Chỉ ghi chú phụ; không dùng cho số liệu |
| Số đếm ngược (chip) | Segoe UI 11 bold, tabular | “Không cử động 12/30 s” — số phải thẳng hàng, không nhảy |
| Nhật ký | Segoe UI 10, `Consolas` cho giờ | Giờ dạng `14:32:05` |

### 3.4 Chip đếm ngược (mới, v4.1 đang làm — v5 trình bày lại)

Dưới video, 3 chip luôn hiện (không chờ tới lúc báo mới hiện):

```
[🟢 Té ngã: — / 3 s]  [🟢 Ra khỏi vùng: — / 5 s]  [🟢 Không cử động: 12 / 30 s]
```

- Bình thường: nền xám nhạt, chữ mờ. Đang đếm (người nằm / ra khỏi
  vùng / đứng yên): nền vàng nhạt `#FEF3C7`, chữ `#92400E`, kèm
  `CTkProgressBar` mỏng (cao 4 px) chạy theo tiến độ.
- Vượt ngưỡng: chip đỏ, chữ trắng, đồng thời pill trạng thái đổi theo.
- Người dùng nhìn chip là biết “app có đang đếm không” — đây là cách
  chữa triệt để lỗi v3 “không biết tính năng có chạy không”.

---

## 4. Layout mới — mockup bằng chữ

### 4.1 Khung tổng thể

```
┌──────────────────────────────────────────────────────────────────┐
│ HEADER (cao 56)                                                  │
│ 🏠 Camera AI  •  Giám sát trẻ em và người già      [☀️ Sáng] [Dùng thử: còn 5 ngày] │
├───────────────────────────────────────┬──────────────────────────┤
│ VIDEO (trái, co giãn)                 │ CỘT PHẢI (360 px, cuộn) │
│ ┌───────────────────────────────────┐ │ ┌─ ĐIỀU KHIỂN ─────────┐ │
│ │                                   │ │ │ ▶ BẮT ĐẦU GIÁM SÁT  │ │
│ │   video 16:9, khung xanh vùng     │ │ │ ■ DỪNG             │ │
│ │   an toàn, khung người, badge     │ │ │ 🧪 Test cảnh báo   │ │
│ │   🌙 Ban đêm / 🔴 REC góc trên    │ │ │ [●] Âm báo  [●] Quay clip │
│ │                                   │ │ └──────────────────────┘ │
│ └───────────────────────────────────┘ │ ┌─ TRẠNG THÁI ─────────┐ │
│ ● BÌNH THƯỜNG  (pill to, 14 bold)     │ │ 3 chip đếm ngược +   │ │
│ [Té ngã —/3s] [Ra vùng —/5s]          │ │ thanh tiến độ        │ │
│ [Không cử động 12/30s]    FPS: 18     │ │ FPS • Camera • Tele  │ │
│ ┌─ LỊCH SỬ (dưới video, cao ~180) ──┐ │ └──────────────────────┘ │
│ │ 14:32  TÉ NGÃ — đã gửi 3 lần ✓     │ │ ┌─ VÙNG AN TOÀN ─────┐ │
│ │ 14:10  Ra khỏi vùng — đã xác nhận  │ │ │ [▭ Chữ nhật | ⬠    │ │
│ └───────────────────────────────────┘ │ │  Polygon | 🛏 Giường]│ │
├───────────────────────────────────────┤ │ │ Vùng hiện tại: …   │ │
│ STATUS BAR (cao 28): ● Camera OK •   │ │ │ [Xóa polygon] [Đặt │ │
│ Telegram: đã kết nối • Âm thanh: tắt │ │ │  lại vùng]          │ │
│ • 14:32:05 • v5                      │ │ └──────────────────────┘ │
│                                       │ │ ┌─ CÀI ĐẶT (thu gọn) ┐ │
│                                       │ │ │ Té ngã sau [3] s   │ │
│                                       │ │ │ Ra khỏi vùng [5] s │ │
│                                       │ │ │ Không cử động [30] │ │
│                                       │ │ │ ☑ Chế độ test      │ │
│                                       │ │ └──────────────────────┘ │
│                                       │ │ ┌─ TELEGRAM (thu gọn)┐ │
│                                       │ │ │ Token [••••] Chat   │ │
│                                       │ │ │ ID [..] Người 2 [..]│ │
│                                       │ │ │ [Lưu cài đặt] [Test]│ │
│                                       │ │ └──────────────────────┘ │
│                                       │ │ ┌─ BẢN QUYỀN ───────┐ │
│                                       │ │ │ Mã [____] [Kích hoạt]│ │
│                                       │ │ └──────────────────────┘ │
│                                       │ │ ┌─ ÂM THANH (thu gọn)┐ │
│                                       │ │ │ [●] Bật khóc/kêu cứu│ │
│                                       │ │ │ Âm thanh: tắt      │ │
│                                       │ │ └──────────────────────┘ │
└───────────────────────────────────────┴──────────────────────────┘
```

Kích thước: cửa sổ mặc định **1280×800**, tối thiểu **1100×700** (vừa
màn 1366×768 trừ taskbar). Video giữ tỉ lệ 16:9, co giãn theo cửa sổ;
cột phải cố định 360 px, cuộn dọc bằng `CTkScrollableFrame`.

### 4.2 Thay đổi so với v4 (điểm nào dời đi đâu)

| V4 hiện tại | V5 | Vì sao |
|---|---|---|
| Nhật ký (`ScrolledText`) chiếm cả dải dưới video | Thu gọn thành 1 dòng trạng thái + nút “Xem nhật ký” mở cửa sổ riêng; Lịch sử lên ngay dưới video | Nhật ký là thứ đọc sau sự cố, không phải thứ nhìn trong lúc giám sát; Lịch sử mới là thứ cần thấy ngay |
| Cột phải: 7 thẻ dài xếp chồng, phải cuộn rất nhiều | Cột phải: Điều khiển + Trạng thái + Vùng an toàn luôn hiện; Cài đặt / Telegram / Bản quyền / Âm thanh mặc định **thu gọn** (bấm để mở) | Người dùng mở app 100 lần thì 99 lần chỉ cần Bắt đầu/Dừng + xem trạng thái |
| Nút vẽ: 3 nút + 4 nút xóa/lưu rời rạc | 1 `CTkSegmentedButton` 3 chế độ + 1 hàng nút phụ (“Xong polygon”, “Xóa”) | Giảm 7 nút → 4, chế độ đang chọn nhìn là biết |
| Checkbox nhỏ (âm báo, quay clip) | `CTkSwitch` to, nhãn rõ | Người lớn tuổi bấm switch dễ hơn checkbox 13 px |
| Ô nhập Telegram + nút Lưu/Test nằm chung thẻ dài | Thẻ Telegram thu gọn, có dòng trạng thái “● Đã kết nối / ○ Chưa cấu hình” ngay đầu thẻ | Biết ngay Telegram có hoạt động không mà không cần mở thẻ |
| Pill trạng thái nhỏ, lẫn với FPS và câu hướng dẫn | Pill to 14 bold ngay dưới video + 3 chip đếm ngược; câu hướng dẫn (“Đặt camera cách 2–3 m…”) chỉ hiện khi chưa chạy, sau đó ẩn | Trạng thái là thứ quan trọng nhất, không được chia chỗ với chữ hướng dẫn |
| Lịch sử là `Listbox` nhỏ trong cột phải | Lịch sử thành bảng 3 cột (Giờ · Loại · Kết quả) dưới video, bấm 1 dòng → mở ảnh/clip | Người dùng kiểm tra “vừa báo cái gì” nhanh hơn; `Listbox` 1 dòng chữ khó đọc |

### 4.3 Trạng thái (state) của giao diện

| Trạng thái app | Pill | Video | Nút |
|---|---|---|---|
| Chưa chạy | Xám “⏸ Chưa giám sát” | Chữ hướng dẫn giữa màn hình đen | Bắt đầu xanh sáng, Dừng xám (disabled) |
| Đang giám sát, bình thường | Xanh “● BÌNH THƯỜNG” | Khung người xanh lá, vùng xanh | Bắt đầu xám (disabled), Dừng đỏ sáng |
| Đang đếm (sắp báo) | Vàng “▲ Sắp báo: Không cử động 25/30 s” | Khung người vàng | Như trên |
| Báo động | Đỏ “✖ TÉ NGÃ!” (+ nhấp nháy nhẹ, đổi màu nền pill, không nhấp nháy toàn màn hình) | Khung người đỏ, viền video đỏ 3 px | Dừng đỏ; thêm nút “Đã xem” để tắt nhấp nháy (không tắt cảnh báo Telegram — ack vẫn qua Telegram) |
| KHẨN (nằm lâu sau té) | Đỏ đậm “🚨 KHẨN: NẰM LÂU SAU TÉ” | Như trên + banner đỏ trên video | Như trên |
| Mất camera | Xám đậm “⚠ Mất camera — đang mở lại…” | Chữ lỗi giữa màn hình | Bắt đầu lại hiện rõ |
| Ban đêm | Thêm badge chàm “🌙 Ban đêm” góc video | Tăng sáng (đã có ở v4) | Không đổi |
| Hết dùng thử | Pill vàng “Hết dùng thử — nhập mã để tiếp tục” | Video vẫn hiện, Bắt đầu bị khóa | Bắt đầu disabled + nút “Nhập mã bản quyền” nổi bật |

---

## 5. Thay đổi code cụ thể trong `app.py` (cho người implement v5)

**Không đổi logic:** worker thread camera/YOLO, `DetectorState`,
`AlertManager`, `telegram_alert`, `license.py`, `audio_alert.py`,
`config.json` — chỉ đổi lớp vỏ UI. Mọi hàm callback giữ nguyên tên để
test cũ không vỡ.

### 5.1 File mới `ui_kit.py` (~150 dòng, bắt buộc)

```python
try:
    import customtkinter as ctk
    HAS_CTK = True
except ImportError:
    ctk = None
    HAS_CTK = False

def make_root():            # ctk.CTk() nếu có, tk.Tk() nếu không
def make_card(parent):      # CTkFrame(corner_radius=12) / ttk.Frame Card
def make_button(parent, text, kind):  # kind: primary/danger/secondary/confirm
def make_entry(parent, ...):          # CTkEntry / ttk.Entry (show="*" giữ nguyên)
def make_switch(parent, text, var):   # CTkSwitch / ttk.Checkbutton
def make_segmented(parent, values):   # CTkSegmentedButton / 3 ttk.Button
def make_scroll(parent):    # CTkScrollableFrame / ttk.Frame + Scrollbar
def apply_theme(name):      # ctk.set_appearance_mode + đổi THEMES dict cũ
```

### 5.2 Hàm cần sửa trong `app.py`

| Hàm hiện tại (dòng) | Đổi thành | Ghi chú |
|---|---|---|
| `THEMES` (~dòng 112) | Giữ dict, thêm màu amber/info/night + `chip_*`; `ui_kit` đọc dict này để set màu CTk theo tuple `(sáng, tối)` | Không đổi key cũ — `config.json` cũ vẫn đọc được |
| `_style()` (~246) + `_apply_theme()` (~253) | Gọi `ui_kit.apply_theme()`; bỏ `style.theme_use("clam")` khi có CTk; giữ nhánh ttk fallback | `ttk.Style` chỉ dùng trong fallback |
| `_toggle_theme()` (~283) | Đổi `ctk.set_appearance_mode()` + lưu `config["theme"]` như cũ | Nút header đổi text “🌙 Tối / ☀️ Sáng” |
| `_card()` (~295) | Gọi `ui_kit.make_card()` | Mọi thẻ trong `build_ui` tự đổi theo |
| `_entry_row()` (~298) | Gọi `ui_kit.make_entry()`; nhãn 11 pt, ô nhập cao 36 px | Token vẫn `show="*"` |
| `build_ui()` (~307) | **Viết lại bố cục theo §4.1**, giữ nguyên mọi widget `self.*` (tên biến, `StringVar`, callback) | Đây là hàm sửa nhiều nhất (~180 dòng). Cột phải bọc trong `CTkScrollableFrame`; Lịch sử dời xuống dưới video; Nhật ký thành nút mở cửa sổ riêng (`CTkToplevel` / `tk.Toplevel`) |
| `btn_start` / `btn_stop` (~362) | `ui_kit.make_button(kind="primary"/"danger")`, cao 56 px | `state="disabled"` khi chạy/dừng giữ nguyên logic `start()`/`stop()` |
| Nút vẽ vùng (~398–423) | 1 `CTkSegmentedButton` + hàng nút phụ; `_set_draw_mode()` giữ nguyên | `command` của segmented gọi `_set_draw_mode(value)` |
| Checkbox âm báo / quay clip (~373) | `CTkSwitch` qua `ui_kit.make_switch()` | `BooleanVar` giữ nguyên (`alarm_var`, `record_var`) |
| Lịch sử `Listbox` (~470) | Bảng 3 cột: giữ `tk.Listbox` đã style lại **hoặc** `CTkTextbox` chỉ đọc — **không** dùng `CTkScrollableFrame` chứa 100 label (nặng) | `refresh_history()` giữ nguyên, chỉ đổi cách hiển thị |
| `log_box` `ScrolledText` (~485) | `CTkTextbox` (khi có CTk) / `ScrolledText` (fallback), chuyển vào cửa sổ “Nhật ký” | `self.log()` giữ nguyên |
| `status_pill` (~346) + `_refresh_status_pill()` (~615) | Pill to hơn (font 14 bold, pady 10); thêm 3 chip đếm ngược + `CTkProgressBar` mỏng | Chip cập nhật trong `_poll_display()` (30 ms) từ `st["inactive_seconds"]`, `st["outside_seconds"]`, `st["fall_seconds"]` — số liệu đã có sẵn từ `DetectorState`, chỉ cần hiện ra (v4.1 đang bổ sung test-mode/countdown ở core) |
| `canvas` (~333) | **GIỮ NGUYÊN `tk.Canvas`** — CustomTkinter không có CTkCanvas; đặt Canvas làm con của `CTkFrame` (được, vì CTkFrame là Frame Tk) | Mọi `bind` (`<ButtonPress-1>`, `<B1-Motion>`, `<ButtonRelease-1>`, `<Configure>`) giữ nguyên; `_draw_frame()` và `_annotate()` không đổi |
| `__main__` (~1272) | `root = ui_kit.make_root()` thay cho `tk.Tk()` | Kèm `ctk.set_widget_scaling(1.0)` khi có CTk |

### 5.3 `requirements.txt` + `BUILD_WINDOWS.md`

```text
customtkinter==5.2.2  # giao dien v5; thieu thi app van chay bang ttk (fallback)
```

- `BUILD_WINDOWS.md`: thêm lệnh build v5 —
  `pyinstaller --onefile --windowed --name "CameraAI" --collect-all customtkinter app.py`
  (hoặc `--add-data` như §1.3), và mục “kiểm tra `.exe` trên máy không
  có Python + không có CustomTkinter”.
- Không thêm dependency nào khác. Không đổi `main.py` (bản headless
  không có UI).

---

## 6. Rủi ro và checklist test v5

### 6.1 Rủi ro

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| CustomTkinter 6.x khác API / đổi hành vi nút (nhả chuột mới chạy) | Trung bình | Ghim 5.2.2; test nâng cấp riêng, không nâng kèm v5 |
| Thiếu data theme khi build `.exe` → app xấu/lỗi | Cao | `--collect-all customtkinter`; test `.exe` trên máy sạch |
| `CTkScrollableFrame` + Canvas video nặng, FPS tụt trên i5 | Thấp | Video vẫn vẽ bằng `tk.Canvas` + `ImageTk` như cũ; chỉ scroll cột phải, không scroll video |
| Người dùng cũ `git pull` mà chưa `pip install -r requirements.txt` | Cao | Fallback ttk bắt buộc (§1.4); README ghi rõ “chưa cài CustomTkinter thì giao diện về bản cũ, tính năng không đổi” |
| Chữ tiếng Việt có dấu bị lỗi font | Thấp | Segoe UI có đủ dấu tiếng Việt; test chuỗi “Bắt đầu giám sát • Không cử động • Đã nhận” ở cả 2 theme |
| Màn 1366×768: cột phải + video không vừa | Trung bình | Cột phải cuộn được; video co giãn; test ở §6.2 |

### 6.2 Checklist test (chạy trên Windows thật, không test headless được)

- [ ] Màn 1366×768 (laptop user): không tràn, không cần cuộn ngang; cột
      phải cuộn dọc được tới thẻ Bản quyền.
- [ ] Màn 1920×1080: video to, không bị rỗng; resize cửa sổ kéo to/nhỏ,
      video co giãn theo, không méo.
- [ ] Sáng → Tối → Sáng: mọi thẻ, nút, chip, lịch sử đổi màu đúng; chữ
      không bị chìm (đặc biệt chữ mờ trên nền tối).
- [ ] Chưa cài CustomTkinter (`pip uninstall customtkinter`): app vẫn
      mở, giao diện về ttk cũ, Bắt đầu/Dừng/vẽ vùng/lịch sử vẫn chạy.
- [ ] Đã cài CustomTkinter 5.2.2: nút bo tròn, switch, segmented hiện
      đúng; Bắt đầu cao 56 px, bấm được bằng chuột và bằng Tab+Enter.
- [ ] Vẽ vùng: kéo chữ nhật, bấm polygon từng điểm, vẽ vùng giường —
      vẫn lưu vào `config.json`, mở lại app vẫn thấy vùng cũ.
- [ ] Trạng thái: đứng yên → chip “Không cử động” đếm 0→30 s, chuyển
      vàng rồi đỏ khi báo; ra khỏi vùng → chip đếm; té ngã → pill đỏ.
- [ ] Lịch sử: gây 1 cảnh báo, dòng mới hiện ngay dưới video, bấm vào
      mở được ảnh/clip.
- [ ] Hết dùng thử (sửa `first_run_date` về 8 ngày trước): pill vàng
      hiện, Bắt đầu bị khóa, nhập mã `CAMERA-AI-...` mở lại được.
- [ ] `.exe` PyInstaller trên máy không có Python: mở được, giao diện
      CustomTkinter hiện đúng (không về ttk, không lỗi thiếu file).
- [ ] FPS không tụt so với v4 (so sánh cùng 1 camera, cùng `frame_skip=3`).

---

## 7. Nguồn tham khảo

- So sánh GUI Python: https://pythondeck.com/comparison.html
- PyQt6 vs PySide6 (giấy phép): https://www.pythonguis.com/faq/pyqt6-vs-pyside6/
- PySide6 cho app thương mại: https://www.pythonguis.com/faq/not-an-open-source-application-which-one-to-use-pyqt5-or-pyside2/
- Đo RAM/kích thước 5 framework: https://reposquare.com/python-electron-alternative/
- CustomTkinter PyPI: https://pypi.org/project/customtkinter/
- CustomTkinter CTkButton: https://customtkinter.tomschimansky.com/documentation/widgets/button/
- CustomTkinter fork custom2kinter: https://pypi.org/project/custom2kinter/
- ttkbootstrap / Sun Valley: https://pypi.org/project/TKinterModernThemes/1.5.6/ ,
  https://www.cosmiclearn.com/tkinter/custom-ttk-themes.php
- Thiết kế cho người cao tuổi: https://www.netguru.com/blog/accessible-design-senior-users ,
  https://www.toptal.com/designers/ui/ui-design-for-older-adults ,
  https://cyces.co/blog/ux-design-for-elderly-designing-digital-experiences-for-a-growing-demographic
- Dashboard giám sát: https://www.wandr.studio/blog/dashboard-ui-design ,
  https://madebyshape.co.uk/web-design-blog/building-the-dashboard-designing-web-interfaces-for-smart-device-data/ ,
  https://developex.com/blog/smart-home-dashboard-ux-design/
- PyInstaller + CustomTkinter: https://copyprogramming.com/howto/pyinstaller-cannot-use-tkinter
