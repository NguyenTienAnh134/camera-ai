# TEST_REPORT_v14 — Camera AI v14: loc thu vat + theo doi nhieu nguoi + tang sang ban dem

Ngay: 2026-12-04 (lab). Trang thai: DA LAM + TEST XONG TRONG LAB, CHUA DAY LEN GITHUB.
Phien ban: 14.0.0 (version.py, VERSION.txt, installer/CameraAI.iss dong nhat).

## 1. Cai gi moi trong v14

### 1.1 Loc thu vat (fall_detection.py + onnx_detector.py + app.py)
- YOLO hay nhan nham cho/meo nam tren san thanh "nguoi nam" (hop rong,
  ti le rong/cao > 1.0) -> bao te nga nham. v14 xin them lop thu vat
  COCO (bird 14, cat 15, dog 16) tu detector: neu hop "nguoi" trung
  lap > 50% (IoU) voi hop cho/meo/chim thi bo hop do, khong tinh te
  nga / khong cu dong / ra khoi vung.
- Ham thuan tuy `is_animal_overlap(person_box, animal_boxes,
  iou_thresh=0.5)` + `box_iou()` trong `fall_detection.py`.
- Detector thong nhat them tham so `classes`: `detect(frame, imgsz,
  conf)` nhu cu tra 5-tuple person-only; `detect(..., classes=(0, 14,
  15, 16))` tra 6-tuple (..., cls). NMS chay RIENG tung lop (hop cho
  trung hop nguoi khong bi xoa nhau — can ca 2 hop de tinh IoU).
- Giai ma ONNX doi sang argmax lop (giong ultralytics) thay vi chi
  doc diem lop 0: hop co diem cho cao nhat khong con bi nhan nham
  thanh nguoi. bench.py / validate_dataset.py goi mac dinh nen
  khong doi hanh vi.
- Log khi loc thu vat, chong spam toi da 1 lan / 10 giay.
- `fall_detection.py` (truoc day la script demo) da duoc go toan bo
  code demo vao `main()` duoi `if __name__ == "__main__":` — import
  file nay khong con mo webcam / tai model nua. Chay truc tiep
  `python fall_detection.py` van nhu cu.

### 1.2 Theo doi nhieu nguoi (tracker.py moi + app.py)
- `PersonTracker`: moi nguoi 1 `DetectorState` rieng, ghe noi bang
  IoU > 0.3 (tham lam theo IoU giam dan), id on dinh qua cac frame,
  track mat hop van goi `update(None)` de chay logic "bien mat"
  (grace 15 frame + bao roi vung khi bien mat lau) roi xoa han sau
  30 frame mat lien tiep.
- Tin hieu MediaPipe Pose chi ap cho track co hop LON NHAT.
- Canh bao ghi ten track ("Nguoi 1", "Nguoi 2") khi co > 1 nguoi
  trong khung hinh; 1 nguoi thi text GIONG HET ban cu (khong ten).
  Chip dem nguoc lay track gap nhat. Ack chi xoa khi KHONG track
  nao con trong tinh trang do.
- Vung an toan / polygon / vung giuong day xuong moi track (ca track
  moi tao sau khi user ve lai vung).
- Neu thieu `tracker.py` thi app tu ve `DetectorState` don nhu cu
  (van chay, chi khong tach duoc 2 nguoi).
- Han che da biet: hop dong canh bao van theo loai (fall/zone/
  inactive, 3 lan / 5 phut / ack) chu khong theo tung nguoi — neu
  nguoi 1 vua te nga (dang trong 5 phut cooldown) thi nguoi 2 te
  nga ngay sau do se khong gui dot moi, chi hien tren man hinh.
  Ghi de user biet, khong phai loi.

### 1.3 Tang sang ban dem (camera_ai_core.py + app.py)
- Them config `night_enhance` (mac dinh True) + ham thuan tuy
  `should_enhance_dark(mean, is_night, night_enhance, threshold=60)`:
  chi tang sang (CLAHE) khi DONG THOI ban dem + frame toi (do sang
  trung binh < 60) + cau hinh bat.
- SUA LOI v4-v13: truoc day code ghi de ca `frame` hien thi bang ban
  tang sang (video hien thi bi doi mau, anh luu clip van la anh goc
  vi recorder ghi truoc). Gio chi tang sang BAN SAO `detect_frame`
  de detect, frame goc hien thi / luu clip / anh canh bao giu nguyen.
- The Trang thai hien "🌙 Tăng sáng ban đêm: Bật" khi frame vua roi
  that su duoc tang sang.

### 1.4 Khac
- Version 14.0.0 o ca 3 cho (version.py, VERSION.txt,
  installer/CameraAI.iss) theo quy tac v11.
- `settings_backup.py`: them `night_enhance` vao KNOWN_KEYS (test
  v13 bat neu quen — da sua).
- Test `test_polish_v13.py::test_version_13_everywhere` doi sang
  kiem tra dong nhat theo `version.VERSION` thay vi cung so "13.0.0"
  (tuong tu cach sua cua v12) de vong sau khong phai sua test.

## 2. Ket qua test trong lab

| Kiem tra | Ket qua |
|---|---|
| `py_compile` tat ca `.py` (app, tracker, fall_detection, camera_ai_core, onnx_detector, settings_backup, main, bench, validate_dataset) | OK |
| Suite headless | **274 test OK (skipped=16)** — truoc v14 la 246, +28 test moi trong `tests/test_tracking_v14.py` |
| Suite duoi Xvfb + CustomTkinter 5.2.2 (1366x768) | **274 test OK (skipped=4)** |
| Smoke Xvfb `/tmp/smoke_v14.py` (14 kiem tra) | **SMOKE_V14_OK** — cua so vua man hinh, v14.0.0, video 203 px, tracker 2 nguoi, canh bao "CANH BAO: Người 1 Phat hien te nga!", 1 nguoi text nhu cu, cho nam san bi loc, nhan tang sang ban dem hien, 0 loi callback Tk. Anh: `smoke_v14.png` (KHONG day len GitHub) |
| Test moi (28 test, 1 skip do thieu cv2 trong lab) | IoU, is_animal_overlap (True/False/nguong), import an toan fall_detection, tracker (giu id, 2 nguoi, di cham, xoa sau 30 frame mat, id moi, phieu te nga doc lap, pose chi cho track lon, update_zone, reset, person_label), should_enhance_dark, detect(classes=...) Torch + ONNX, NMS rieng tung lop, ONNX mac dinh bo cho, marker app v14, version 14.0.0, config.example.json |

## 3. File thay doi (de day len GitHub)

- Goc repo: `app.py`, `fall_detection.py`, `camera_ai_core.py`,
  `onnx_detector.py`, `tracker.py` (MOI, bat buoc — app.py import),
  `settings_backup.py`, `version.py`, `VERSION.txt`,
  `config.example.json`, `TEST_REPORT_v14.md`, `installer/CameraAI.iss`
  (chi doi version 13.0.0 -> 14.0.0).
- Test: `tests/test_tracking_v14.py` (MOI), `tests/test_polish_v13.py`
  (doi test version thanh dong nhat).
- KHONG day: `smoke_v14.png`, `config.json`, `telegram_config.py`,
  `yolov8n.pt`, `app.log`. Khong co secret trong file moi.

## 4. Nhung gi KHONG kiem chung duoc trong lab (can test tren Windows)

Lab khong co webcam, cv2, ultralytics, onnxruntime, onnxruntime that,
cho/meo that, phong toi that. Cac buoc sau chi user moi lam duoc
tren may Windows (sau `git pull`, `venv\Scripts\activate`):

1. **Cho/meo nam san:** de cho nam truoc camera, mo app, bam
   MỞ CAMERA. Cho nam yen khong duoc bao te nga; log (Xem nhật ký)
   co dong "Bo qua ... hop giong thu vat" (toi da 1 lan / 10 giay).
   Nguoi nam that van bao te nga nhu cu.
2. **2 nguoi trong phong:** 1 nguoi nam xuong san, 1 nguoi dung di
   lai. Chi nguoi nam bi bao te nga, tin nhan ghi "Người 1/2";
   nguoi dung di lai khong lam mat dong ho te nga cua nguoi nam.
   Tren video 2 hop co nhan N1/N2. Sau do doi vai: nguoi kia nam,
   nguoi nay dung — van bao dung nguoi.
3. **Phong toi ban dem:** tat den phong (hoac test luc 22h-05h),
   mo camera. Anh hien thi tren app KHONG bi doi mau (sang len
   bat thuong) so voi truoc v14; the Trang thai hien
   "🌙 Tăng sáng ban đêm: Bật"; nguoi trong phong toi van duoc
   nhan dien (hop xanh hien ra). Tat `night_enhance` trong
   config.json (false) thi nhan bien mat.
4. **1 nguoi (hoi quy):** tat ca nhu cu — te nga / ra khoi vung /
   khong cu dong / bao khan / ack / digest / nhieu camera / cap
   nhat deu khong doi. Dac biet kiem tra: nguoi dung 1 minh di
   khoi khung hinh 10 giay van bao roi vung (logic "ma" v4.1).
5. **Chay test tren Windows (tuy chon):** `python -m unittest
   discover -s tests` — du kien 274 test OK (so skipped thap hon
   vi Windows co du cv2/numpy).

## 5. Ghi chu cho vong sau (khong lam trong v14)

- `main.py` (ban chay khong giao dien) van dung DetectorState don
  (hop lon nhat) + tang sang ghi de frame goc — chua co tracker /
  loc thu vat / night_enhance. Nen dong bo o vong sau neu user
  con dung main.py.
- `safe_zone.py` / `inactivity_detection.py` van la script demo
  doc lap nhu `fall_detection.py` truoc day (chua go vao main(),
  khong duoc import). Chi `fall_detection.py` duoc go trong v14 vi
  v14 can ham trong do; 2 file kia de vong sau neu can.
- Neu muon giam bao nham hon nua: giam `iou_thresh` loc thu vat
  xuong 0.4 (hien 0.5) — nhung phai do lai tren clip co cho that
  truoc, tranh loc nham nguoi om cho.
