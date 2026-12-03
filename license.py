# license.py
# Ban quyen dung thu cho Camera AI (ban demo, khong phai he thong
# cap phep may chu).
#
# Quy tac:
# - Lan dau chay app, ngay hom do duoc luu vao config.json
#   ("first_run_date", dang YYYY-MM-DD). Tu ngay do, nguoi dung co
#   TRIAL_DAYS = 7 ngay dung thu mien phi. Ngay dung thu CUOI CUNG
#   (first_run_date + 6 ngay) luu o "trial_end_date" — tinh 1 lan
#   luc chay dau (ensure_first_run), hien chinh xac trong muc
#   Ban quyen thay vi uoc luong "con ~N ngay".
# - Sau 7 ngay, app bao "Het han dung thu" va khong cho bam Bat dau
#   nua, tru khi nhap ma ban quyen hop le vao o "Ma ban quyen".
# - Ma ban quyen co 2 dang (validate_license_key):
#   + MOI (v13, co checksum): "CAMERA-AI-AAAA-BBBB-CCCC-DDDD"
#     (4 nhom, moi nhom 4 ky tu chu/so). DDDD la checksum cua 3
#     nhom truoc — sua 1 ky tu bat ky thi key hong ngay. Nguoi ban
#     cap key bang make_license_key() (chay tren may cua minh).
#   + CU (demo, tuong thich nguoc): bat dau bang "CAMERA-AI-" va co
#     it nhat 8 ky tu sau tien to (chu/so/gach ngang), vi du
#     CAMERA-AI-DEMO-2026-XXXX. Key cu da cap truoc v13 van dung duoc.
#   Ban thuong mai that phai cap key rieng cho tung khach va kiem tra
#   tren server cua minh (xem BUILD_WINDOWS.md). Khong bao gio ghi key
#   that cua khach vao code hay day len GitHub - key chi luu trong
#   config.json tren may khach (file nay da co trong .gitignore).
"""Trial (7 days from first run) + license-key check (v13 checksum).
Pure stdlib."""
import re
import secrets
from datetime import date, datetime, timedelta

TRIAL_DAYS = 7
LICENSE_PREFIX = "CAMERA-AI-"
_KEY_RE = re.compile(r"^CAMERA-AI-[A-Za-z0-9][A-Za-z0-9-]{7,}$")
# Dang moi v13: dung 4 nhom, moi nhom 4 ky tu (nhom cuoi = checksum).
_NEW_KEY_RE = re.compile(
    r"^CAMERA-AI-([A-Z0-9]{4})-([A-Z0-9]{4})-([A-Z0-9]{4})-([A-Z0-9]{4})$")
_CHECKSUM_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _checksum(payload):
    """Checksum 4 ky tu base36 cua payload (vd 'AAAA-BBBB-CCCC').
    Ham bam lan don gian, xac dinh, khong can mang — du de phat
    hien key bi sua tay / doan mo (khong phai ma hoa bao mat)."""
    h = 0
    for ch in payload:
        h = (h * 31 + ord(ch)) % (36 ** 4)
    out = []
    for _ in range(4):
        out.append(_CHECKSUM_ALPHABET[h % 36])
        h //= 36
    return "".join(reversed(out))


def make_license_key():
    """Tao 1 key moi hop le dang v13 (cho nguoi ban cap cho khach).
    Dung secrets (ngau nhien that), khong goi mang, khong luu gi."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # bo I/O/0/1 de doc
    groups = ["".join(secrets.choice(alphabet) for _ in range(4))
              for _ in range(3)]
    payload = "-".join(groups)
    return LICENSE_PREFIX + payload + "-" + _checksum(payload)


def validate_license_key(key):
    """True neu key hop le. Thu tu: dang moi (kiem tra checksum)
    truoc, dang cu (chi kiem tra dinh dang) sau."""
    if not key or not isinstance(key, str):
        return False
    key = key.strip().upper()
    m = _NEW_KEY_RE.match(key)
    if m:
        payload = "-".join(m.groups()[:3])
        return m.group(4) == _checksum(payload)
    return bool(_KEY_RE.match(key))


def parse_date(value):
    """'YYYY-MM-DD' -> date, sai dinh dang -> None. Chap nhan ca date."""
    if isinstance(value, date):
        return value
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except Exception:
        return None


def _today(value):
    if value is None:
        return date.today()
    return parse_date(value) or date.today()


def trial_end_date_for(config):
    """Ngay dung thu CUOI CUNG (dang 'YYYY-MM-DD') cua config.
    Uu tien gia tri da luu 'trial_end_date'; chua co thi tinh tu
    first_run_date (first + TRIAL_DAYS - 1); khong co ca 2 -> ''."""
    cfg = config or {}
    stored = parse_date(cfg.get("trial_end_date"))
    if stored is not None:
        return stored.isoformat()
    first = parse_date(cfg.get("first_run_date"))
    if first is None:
        return ""
    return (first + timedelta(days=TRIAL_DAYS - 1)).isoformat()


def trial_days_left(first_run_date, today=None, trial_days=TRIAL_DAYS,
                    trial_end_date=None):
    """So ngay dung thu con lai. Co trial_end_date thi tinh tu ngay
    ket thuc ((end - today).days + 1, toi thieu 0); khong co thi dung
    cong thuc cu (trial_days - so ngay da dung). Chua co ngay chay
    dau -> du trial_days. Het han -> 0 (khong am)."""
    end = parse_date(trial_end_date)
    if end is not None:
        return max(0, (end - _today(today)).days + 1)
    first = parse_date(first_run_date)
    if first is None:
        return trial_days
    used = (_today(today) - first).days
    return max(0, trial_days - used)


def license_status(config, today=None):
    """Tra ve dict: status, days_left, first_run_date (ISO hoac ''),
    trial_end_date (ISO hoac '').
    status: 'licensed' (co key hop le), 'trial' (con han dung thu),
    'expired' (het 7 ngay, chua co key)."""
    cfg = config or {}
    key = str(cfg.get("license_key") or "").strip()
    end = trial_end_date_for(cfg)
    base = {"first_run_date": str(cfg.get("first_run_date") or ""),
            "trial_end_date": end}
    if validate_license_key(key):
        return {"status": "licensed", "days_left": None, **base}
    days_left = trial_days_left(cfg.get("first_run_date"), today=today,
                                trial_end_date=end or None)
    if days_left > 0:
        return {"status": "trial", "days_left": days_left, **base}
    return {"status": "expired", "days_left": 0, **base}


def ensure_first_run(config):
    """Neu config chua co first_run_date hop le thi dien ngay hom nay
    + ngay ket thuc dung thu (first + 6 ngay). Tra ve
    (config, da_thay_doi). Khong tu dong ghi file - app tu save.
    Neu first_run_date da co thi khong doi gi (ke ca trial_end_date
    chua co — config cu tu v12 van tinh duoc ngay ket thuc tu
    first_run_date qua trial_end_date_for)."""
    cfg = config or {}
    if parse_date(cfg.get("first_run_date")) is None:
        first = date.today()
        cfg["first_run_date"] = first.isoformat()
        cfg["trial_end_date"] = (
            first + timedelta(days=TRIAL_DAYS - 1)).isoformat()
        return cfg, True
    return cfg, False


def license_label(config, today=None):
    """Chu hien thi tren giao dien, tieng Viet."""
    st = license_status(config, today=today)
    if st["status"] == "licensed":
        return "Đã kích hoạt bản quyền"
    if st["status"] == "trial":
        return f"Dùng thử: còn {st['days_left']} ngày"
    return "Hết hạn dùng thử — nhập mã bản quyền"


def trial_end_label(config):
    """Chu hien thi ngay ket thuc dung thu trong muc Ban quyen.
    Da co key -> '' (khong can hien). Chua co ngay chay dau -> ''."""
    st = license_status(config)
    if st["status"] == "licensed":
        return ""
    end = parse_date(st.get("trial_end_date"))
    if end is None:
        return ""
    return ("Dùng thử đến hết ngày "
            f"{end.day:02d}/{end.month:02d}/{end.year}")


# --- v19: nhac nho dung thu sap het (banner mau vang) ---
# Hien banner khi dung thu con <= 3 ngay (de user kip nhap key),
# hoac khi da het han (nhac nhap key de tiep tuc giam sat).
# Da co key hop le -> khong hien gi.
TRIAL_REMINDER_DAYS = 3


def trial_reminder_state(config, today=None):
    """Trang thai nhac nho dung thu cho banner (ham thuan tuy).
    Tra ve dict: show (co hien banner khong), expired (da het
    han chua), days_left, end_label ('DD/MM/YYYY' hoac '').
    - licensed -> show=False.
    - trial, days_left > 3 -> show=False (con nhieu ngay, chua
      can nhac).
    - trial, days_left <= 3 -> show=True, expired=False.
    - het han (days_left == 0) -> show=True, expired=True."""
    st = license_status(config, today=today)
    end = parse_date(st.get("trial_end_date"))
    end_label = (f"{end.day:02d}/{end.month:02d}/{end.year}"
                 if end is not None else "")
    if st["status"] == "licensed":
        return {"show": False, "expired": False,
                "days_left": None, "end_label": end_label}
    days_left = st.get("days_left") or 0
    if st["status"] == "expired" or days_left <= 0:
        return {"show": True, "expired": True,
                "days_left": 0, "end_label": end_label}
    return {"show": days_left <= TRIAL_REMINDER_DAYS,
            "expired": False, "days_left": days_left,
            "end_label": end_label}
