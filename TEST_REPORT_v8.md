# TEST_REPORT_v8.md — Camera AI v8: Bao cao hanh vi hang ngay qua Telegram

Ngay: 2026-12-03. Lab: Linux, Python 3.11, CustomTkinter 5.2.2 (venv
rieng) + Xvfb. Chua day GitHub (parent day sau khi kiem tra).

## 1. Tinh nang

Moi ngay app gui 1 tin Telegram tom tat de gia dinh biet trong ngay
da xay ra gi ma khong can mo app. Chi 1 tin / ngay, khong dung co
che 3 lan / 5 phut / nut ack cua canh bao te nga, khong gui cho
nguoi thu 2.

Vi du tin (ngay co 4 canh bao):

```
📊 Báo cáo ngày 03/12/2026 — Camera AI
Tổng: 4 cảnh báo
• Té ngã: 1
• Ra khỏi vùng: 1
• Không cử động: 1
• Khẩn cấp (nằm lâu sau té ngã): 1
⏰ Đầu tiên: 08:00  •  Cuối cùng: 14:00
⚠️ Nằm lâu nhất sau té ngã: 1 phút 35 giây
```

Ngay khong co canh bao:

```
📊 Báo cáo ngày 03/12/2026 — Camera AI
Không có cảnh báo nào trong ngày. Mọi thứ bình thường. ✅
```

## 2. File thay doi

| File | Thay doi |
|---|---|
| `digest.py` (moi) | `build_daily_digest(history_entries, day)` — ham thuan tuy, khong mang, khong Telegram. Dem theo loai (te nga / ra khoi vung / khong cu dong / khan cap / he thong / am thanh), gio dau/cuoi, nam lau nhat sau te nga (doc tu muc `urgent`: "nam yen N giay"). Text gioi han ~800 ky tu. `should_send_digest(now, last_digest_date, hour, enabled)` — logic gui 1 lan/ngay, chi khi da qua gio gui. |
| `app.py` | Config moi: `digest_enabled=true`, `digest_hour=21`, `last_digest_date=""` (co chuan hoa trong `load_config`: gio kep 0-23). `_maybe_send_digest()` kiem tra toi da 1 lan/60 giay tu `_poll_display` (vong lap chay moi 30 ms, khong kiem tra moi lan). Gui o thread rieng, ghi `last_digest_date` + `save_config` chi khi gui thanh cong. Nut thu cong "📊 Gửi báo cáo hôm nay" o the Lich su (canh "Làm mới" / "Mở thư mục alerts") + nut thu 2 o the Dieu khien (xem muc 5). Ca 2 nut bi khoa trong luc dang gui, mo lai sau khi xong; ghi log ngan khi thanh cong/that bai. |
| `config.example.json` | Them 3 khoa moi. |
| `tests/test_digest.py` (moi) | 12 test headless (xem muc 4). |

Khong doi: nguong phat hien (te nga / vung / khong cu dong),
co che canh bao 3 lan / 5 phut / ack, watchdog v7, giao dien v7.1.

## 3. Cau hinh

- `digest_enabled` (mac dinh `true`): tat thi khong bao gio gui tu dong
  (nut thu cong van gui duoc).
- `digest_hour` (mac dinh `21`): gio gui bao cao hang ngay (0-23).
- `last_digest_date`: ngay `YYYY-MM-DD` da gui gan nhat, app tu ghi,
  khong can sua tay. Xoa gia tri nay (de `""`) de app gui lai ngay hom
  do neu can.

## 4. Ket qua test

```
python3 -m py_compile app.py digest.py ... (tat ca .py): OK
python3 -m unittest tests.test_core tests.test_ui_v71 tests.test_digest
Ran 138 tests in 0.293s — OK (skipped=5)
```

126 test cu van xanh + 12 test moi trong `tests/test_digest.py`:
lich su trong, lich su chi co muc ngay khac, dem dung cac loai hon
hop (te nga 2 / vung 1 / khong cu dong 1 / he thong 1, gio dau/cuoi),
dong "nam lau nhat" lay so giay lon nhat (150s -> "2 phút 30 giây"),
muc urgent khong co so giay van duoc ghi nhan, ngay dang `date` /
`datetime` / chuoi, muc thieu `time`/`kind` khong crash, text bi
cat o 800 ky tu, guard "da gui hom nay" / "chua toi gio" / "tat"
va gio tuy chinh.

Smoke test Xvfb (CustomTkinter 5.2.2, cua so 1280x780, Telegram
duoc mock de khong goi mang that): nut "Gửi báo cáo hôm nay" o the
Dieu khien hien ro (336 px, viewable=1); bam nut -> gui dung 1 tin
co noi dung dung (2 canh bao, nam lau nhat 1 phut 35 giay);
`last_digest_date` ghi dung ngay; kiem tra tu dong luc 22h khong
gui lai (van 1 tin). Ket luan: **SMOKE_V8_OK**.

## 5. Han che da biet (phat hien khi test): the Lich su bi co lai

Tren cua so khong phong to (1280x780 tro xuong, ke ca man hinh
1366x768 cua user), the Lich su co lai chi con cao ~9 px: the video
640x480 + nut MO CAMERA + trang thai + chip dem nguoc + the Lich su
+ nut Nhat ky vuot qua chieu cao cua so, va bo cuc `pack` cua Tk
se co cac the pack sau cung (Lich su, Nhat ky) ve 1 px. Loi nay co
tu truoc v8 (khong phai do nut moi — 2 nut "Làm mới" / "Mở thư
mục alerts" cu cung bi co nhu vay trong cung dieu kien), va tren
cua so phong to 1920x1080 thi the Lich su hien day du nhu anh
chup that cua user ngay 02/12. Vi vay v8 them nut thu 2 "📊 Gửi
báo cáo hôm nay" o the Dieu khien (cot phai, luon hien, da kiem
tra viewable o ca 1366x768 va 1920x1080) de tinh nang nay chac chan
bam duoc. Sua triet de (cot trai cuon duoc / video co gian theo
cua so) de cho vong sau vi doi bo cuc lon.

## 6. Huong dan test tren Windows (user)

1. `git pull`, chay `python app.py` (khong can cai them thu vien).
2. Nut "📊 Gửi báo cáo hôm nay" o the Dieu khien (cot phai) — bam
   1 lan, dien thoai se nhan 1 tin bao cao cua ngay hom nay.
   Neu hom nay chua co canh bao nao thi tin se la "Không có cảnh
   báo nào trong ngày".
3. De test gui tu dong: mo `config.json`, doi `"digest_hour": 21`
   thanh gio sap toi (vi du bay gio 20:50 thi doi thanh 21),
   luu file, khoi dong lai app, cho qua gio do — dien thoai nhan
   dung 1 tin, khong nhan them lan 2. Sau do doi `digest_hour`
   lai 21.
4. Kiem tra `config.json` co `"last_digest_date": "2026-12-03"`
   (ngay hom do) sau khi gui thanh cong.
