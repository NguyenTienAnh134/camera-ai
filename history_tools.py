# history_tools.py — Loc + xuat CSV lich su canh bao (v13).
#
# Ham thuan tuy -> test duoc headless, khong can Tkinter.
# app.py dung 3 ham nay cho chip loc o the Lich su va nut "Xuat CSV".
import csv
import re

# Nhan hien thi cho tung loai canh bao (khop digest.py KIND_LABELS).
KIND_LABELS = {
    "fall": "Té ngã",
    "urgent": "Té ngã — nằm lâu (khẩn cấp)",
    "zone": "Ra khỏi vùng",
    "outside": "Ra khỏi vùng",
    "inactive": "Không cử động",
    "cry": "Tiếng khóc em bé",
    "help": "Tiếng kêu cứu",
    "audio": "Tiếng khóc / kêu cứu",
    "system": "Hệ thống",
    "health": "Hệ thống",
}

# Chip loc o the Lich su -> cac kind duoc hien.
# v17: "Am thanh" co chip rieng (cry/help/audio) — am thanh gio la
# canh bao chinh thuc chu khong con la tinh nang an nhu v4.
HISTORY_FILTERS = {
    "all": None,                       # hien tat ca
    "fall": ("fall", "urgent"),        # te nga + nam lau sau te
    "zone": ("zone", "outside"),       # ra khoi vung an toan
    "inactive": ("inactive",),         # khong cu dong
    "audio": ("cry", "audio", "help"),  # tieng khoc / keu cuu (v17)
    "system": ("system", "health"),    # loi he thong / watchdog
}

FILTER_LABELS = [
    ("Tất cả", "all"),
    ("Té ngã", "fall"),
    ("Ra khỏi vùng", "zone"),
    ("Không cử động", "inactive"),
    ("Âm thanh", "audio"),
    ("Hệ thống", "system"),
]

# Text canh bao tu v10 co tien to "[Ten camera] " khi co nhieu camera.
_CAMERA_PREFIX_RE = re.compile(r"^\[([^\]]+)\]\s*")

CSV_HEADER = ["Thời gian", "Camera", "Loại", "Ghi chú"]


def history_matches_filter(entry, filter_key):
    """True neu muc lich su thuoc chip loc dang chon.
    Chip la / khong biet -> hien tat ca (khong bao gio an mat muc)."""
    kinds = HISTORY_FILTERS.get(filter_key)
    if kinds is None:
        return True
    return str((entry or {}).get("kind") or "") in kinds


def filter_history(entries, filter_key):
    """Loc danh sach muc lich su theo chip dang chon."""
    return [e for e in (entries or [])
            if history_matches_filter(e, filter_key)]


def kind_label(kind):
    """Nhan tieng Viet cho loai canh bao; loai la -> tra chinh no."""
    return KIND_LABELS.get(str(kind or ""), str(kind or "khác"))


def parse_camera_from_text(text):
    """Tach tien to '[Ten camera] ' o dau text (v10) thanh
    (ten_camera, ghi_chu). Khong co tien to -> ('', text)."""
    text = str(text or "")
    m = _CAMERA_PREFIX_RE.match(text)
    if not m:
        return "", text
    return m.group(1), text[m.end():]


def history_to_csv_rows(entries):
    """Danh sach muc lich su -> cac dong CSV (khong gom header).
    Moi dong: [thoi_gian, camera, loai, ghi_chu]."""
    rows = []
    for e in (entries or []):
        camera, note = parse_camera_from_text(e.get("text", ""))
        rows.append([
            str(e.get("time", "")),
            camera,
            kind_label(e.get("kind", "")),
            note,
        ])
    return rows


def export_history_csv(entries, path):
    """Ghi lich su ra file CSV (utf-8-sig de Excel tren Windows mo
    dung tieng Viet). Tra ve so dong du lieu da ghi. Loi ghi -> raise
    (app se bao loi cho user, khong im lang)."""
    rows = history_to_csv_rows(entries)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        w.writerows(rows)
    return len(rows)
