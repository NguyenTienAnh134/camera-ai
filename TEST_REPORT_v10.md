# TEST_REPORT_v10 — Camera AI v10: Nhieu camera (USB + RTSP) + UI + sua loi

Ngay: 2026-12-03. Trang thai: xong trong lab, **chua day len GitHub**
(parent day sau khi kiem tra).

## 1. Yeu cau (vong lon dau tien)

User doi: moi vong cai tien phai la 1 buoc tien LON (nhieu tinh nang
+ giao dien dep hon + sua nhieu loi cung luc), khong lam vong nho le
tung cai nua. v10 = tinh nang lon nhat con thieu (nhieu camera) +
thanh chuyen camera + 2 loi nho gom trong cung 1 vong.

## 2. Tinh nang moi: nhieu camera

### File moi: cameras.py (thuan tuy, khong Tkinter)
- `parse_camera(entry, index)`: chuan hoa 1 muc camera — ten (mac
  dinh "Camera N"), loai USB ("usb"/"webcam") hoac RTSP ("rtsp"/
  "rtmp"/"ip"), nguon (USB: int >= 0, chap nhan "0"/"1"; RTSP:
  chuoi bat dau `rtsp://` hoac `rtmp://`), bat/tat, vung an toan /
  polygon / vung giuong rieng. Muc loi tra `None`.
- `normalize_cameras(raw, legacy)`: toi da 4 camera; muc loi bo qua
  + ghi log (khong crash app); khong co danh sach thi chuyen tu cau
  hinh 1 camera cu; tat ca loi thi ve 1 camera USB mac dinh.
- `alert_prefix(camera, multi)`: `"[Ten] "` — camera 1 mac dinh duy
  nhat thi `""` (giu nguyen text canh bao cu).
- `open_capture(camera)`: USB mo `VideoCapture(index)` 640x480;
  RTSP mo `VideoCapture(url)` + giam bo dem xuong 1 (do tre). Loi /
  thieu cv2 tra `None`, khong raise.
- `test_connection(camera)`: mo + doc 1 frame roi dong — dung cho nut
  "Kiem tra ket noi" o hop thoai them camera.
- `CameraSource`: lop vo mo/doc/mo lai/dong; loi chi tra `False`,
  khong bao gio raise — camera IP chet khong duoc phep crash app.
  Vong lap `_worker_loop` cua app.py la frame-grabber thread cua
  camera dang chon; cac camera khac khong mo capture (che do cho).

### app.py
- Config moi: `"cameras": [...]` (xem config.example.json). Mac dinh
  1 camera USB nhu cu — user cu khong thay doi gi. `load_config()`
  tu chuyen cau hinh cu (khoa `safe_zone` toan cuc -> camera 1).
- Thanh chuyen camera tren video: 1 nut / camera (nut dang chon mau
  xanh) + nut "＋ Thêm camera". Bam nut = chuyen camera; bam doi =
  mo hop thoai sua/xoa camera do.
- Hop thoai them/sua camera: ten, loai (USB / RTSP), nguon (chi so
  hoac URL), nut "Kiểm tra kết nối" (chay o thread rieng, khong dong
  UI), nut Luu / Xoa. Toi da 4 camera, toi thieu 1 camera.
- Moi camera co vung an toan / polygon / vung giuong RIENG va
  DetectorState + AlertManager + dong ho dem nguoc RIENG. Ve vung,
  hieu chinh wizard, ve khung (`_annotate`, `_draw_frame`) deu dung
  vung cua camera dang chon. Khoa toan cuc `safe_zone`... chi con la
  ban sao cua camera 1 (de main.py chay nhu cu).
- Canh bao Telegram + lich su duoc gan ten camera, vd:
  `"[Phòng ngủ] CANH BAO: Phat hien te nga!"`. Camera 1 duy nhat thi
  khong gan (text giong het cu).
- Wizard hieu chinh: mo dung camera USB dang chon (truoc day cung
  `VideoCapture(0)`); camera RTSP thi chan + huong dan ve vung bang
  chuot.

### main.py (headless)
- Chi giam sat camera DAU TIEN dang bat trong danh sach `cameras`;
  vung an toan lay theo camera do. Muon doi camera thi dung app.py.

### Quyet dinh hieu nang (quan trong)
CPU user (i5-6440HQ) khong chay noi 4 YOLO song song, nen app chi
giam sat TRUC TIEP camera dang chon; cac camera khac o che do cho
(khong mo capture, khong ton CPU). Chuyen camera khi dang giam sat
thi dung roi mo lai camera moi (dung lai trang thai rieng cua no).
Ghi trong bao cao nay de user khong tuong 4 camera chay cung luc.

## 3. Cai tien giao dien (gom trong vong)
- Thanh chuyen camera tren video (nut gon 32 px, nut dang chon mau
  xanh) + hop thoai them/sua camera dung chung ui_kit nhu phan con
  lai cua app.

## 4. Loi nho sua cung vong
- (a) `config.json` co muc camera loi thi bo qua muc do + ghi log,
  app van chay (truoc day co the crash khi doc config hong).
- (b) Doi camera thi chip dem nguoc hien theo camera moi (dong ho
  rieng tung camera), khong hien dong ho cua camera cu nua.
- Phu: thanh camera moi lam video co xuong 160 px o man 1366x768
  (v9 test doi > 200 px) — da siet gon padding cot trai (nut camera
  32 px, nut Lich su 36 px, pady canvas 6 px...) de video ve lai
  207 px, the Lich su 136 px (xem muc 6).

## 5. Khong doi
Nguong phat hien, logic canh bao 3 lan / 5 phut / ack, watchdog v7,
bao cao ngay v8, theme, cot phai — giu nguyen. Chi them tien to ten
camera vao text canh bao.

## 6. Kiem tra (lab)

- `py_compile` tat ca file `.py`: OK.
- Headless: **168 test OK (skipped=13)** — 144 test cu van xanh +
  24 test moi trong `tests/test_cameras_v10.py` (parse USB/RTSP,
  muc loi, gioi han 4, bo muc loi, chuyen cau hinh cu, fallback,
  tien to canh bao, doc lap detector theo vung + theo te nga,
  CameraSource loi khong raise, `load_config` chuyen doi).
- Xvfb + CustomTkinter 5.2.2, man 1366x768: **168 test OK
  (skipped=4)** — ca 5 test GUI v10 deu chay va pass (thanh chuyen
  hien du, doi camera reset chip, giu dong ho runtime, mac dinh
  1 camera, tien to canh bao theo camera).
- Smoke 12 giay (Xvfb, 1366x768, 2 camera USB 0/1, `/tmp/smoke_v10d.py`,
  xem `smoke_v10.png`): thanh chuyen hien `['Phòng khách',
  'Phòng ngủ', '＋ Thêm camera']`, nut "Phòng khách" mau xanh;
  doi sang camera 2 ok (timers=None), mo camera 2 tra `False` nhe
  nhang + hop thoai loi dung ten camera ("Khong mo duoc camera
  'Phòng ngủ'!..."), doi ve camera 1 ok; canvas 840x207, the Lich su
  136 px, `wiz=None`; app thu 2 mac dinh 1 camera, tien to canh bao
  `''`. SMOKE_V10_OK (3,3 giay).
- Luu y khi test smoke: `_open_camera()` that bai thi `_poll_display`
  hien hop thoai loi modal — tren Windows that user bam OK la xong
  (hanh vi co san tu truoc, khong phai loi v10); o lab phai chan
  `messagebox.showerror` thi smoke moi khong ket cho bam OK.
- Khong co `config.json` hay `alerts/` roi lai trong workspace sau
  khi test (test chay trong thu muc tam).

## 7. File day len GitHub
`app.py`, `cameras.py` (moi), `main.py`, `config.example.json`,
`tests/test_cameras_v10.py` (moi), `TEST_REPORT_v10.md`.
Khong day `smoke_v10.png`.

## 8. Cac buoc cho user tren Windows
1. `git pull` trong `D:/camera ai`, chay `python app.py`
   (khong can cai them goi nao).
2. Tren video co thanh moi: nut "Camera 1" (xanh) + "＋ Thêm camera".
   Bam "＋ Thêm camera" -> chon "Camera IP (RTSP)", nhap ten
   (vd "Phòng ngủ") + URL RTSP (vd
   `rtsp://admin:matkhau@192.168.1.64:554/stream1`), bam
   "Kiểm tra kết nối" xem bao OK roi bam "Lưu camera".
3. Bam nut ten camera de chuyen qua lai; moi camera ve vung an toan
   rieng bang chuot tren video.
4. Gay te nga / ra khoi vung o camera 2 roi kiem tra tin Telegram co
   tien to "[Phòng ngủ]" khong.
5. Rut camera IP (tat camera hoac rut mang) roi xem app co hien
   "Mất kết nối" / bao he thong ma khong crash khong.
