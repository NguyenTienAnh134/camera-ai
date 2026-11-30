# license.py
# Ban quyen dung thu don gian cho Camera AI (ban demo, khong phai he thong
# cap phep may chu).
#
# Quy tac:
# - Lan dau chay app, ngay hom do duoc luu vao config.json
#   ("first_run_date", dang YYYY-MM-DD). Tu ngay do, nguoi dung co
#   TRIAL_DAYS = 7 ngay dung thu mien phi.
# - Sau 7 ngay, app bao "Het han dung thu" va khong cho bam Bat dau nua,
#   tru khi nhap ma ban quyen hop le vao o "Ma ban quyen" trong app.
# - Ma ban quyen demo: bat dau bang "CAMERA-AI-" va co it nhat 8 ky tu
#   sau tien to (chu/so/gach ngang). Vi du: CAMERA-AI-DEMO-2026-XXXX.
#   Day chi la kiem tra dinh dang de demo quy trinh ban hang; ban thuong
#   mai that phai cap key rieng cho tung khach va kiem tra tren server
#   cua minh (xem BUILD_WINDOWS.md). Khong bao gio ghi key that cua
#   khach vao code hay day len GitHub - key chi luu trong config.json
#   tren may khach (file nay da co trong .gitignore).
"""Trial (7 days from first run) + demo license-key check. Pure stdlib."""
import re
from datetime import date, datetime

TRIAL_DAYS = 7
LICENSE_PREFIX = "CAMERA-AI-"
_KEY_RE = re.compile(r"^CAMERA-AI-[A-Za-z0-9][A-Za-z0-9-]{7,}$")


def validate_license_key(key):
    """True neu key dung dinh dang demo. Khong goi mang, khong luu gi."""
    if not key or not isinstance(key, str):
        return False
    return bool(_KEY_RE.match(key.strip().upper()))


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


def trial_days_left(first_run_date, today=None, trial_days=TRIAL_DAYS):
    """So ngay dung thu con lai. Chua co ngay chay dau -> du trial_days.
    Het han -> 0 (khong am)."""
    first = parse_date(first_run_date)
    if first is None:
        return trial_days
    used = (_today(today) - first).days
    return max(0, trial_days - used)


def license_status(config, today=None):
    """Tra ve dict: status, days_left, first_run_date (ISO hoac '').
    status: 'licensed' (co key hop le), 'trial' (con han dung thu),
    'expired' (het 7 ngay, chua co key)."""
    cfg = config or {}
    key = str(cfg.get("license_key") or "").strip()
    if validate_license_key(key):
        return {"status": "licensed", "days_left": None,
                "first_run_date": str(cfg.get("first_run_date") or "")}
    days_left = trial_days_left(cfg.get("first_run_date"), today=today)
    if days_left > 0:
        return {"status": "trial", "days_left": days_left,
                "first_run_date": str(cfg.get("first_run_date") or "")}
    return {"status": "expired", "days_left": 0,
            "first_run_date": str(cfg.get("first_run_date") or "")}


def ensure_first_run(config):
    """Neu config chua co first_run_date hop le thi dien ngay hom nay.
    Tra ve (config, da_thay_doi). Khong tu dong ghi file - app tu save."""
    cfg = config or {}
    if parse_date(cfg.get("first_run_date")) is None:
        cfg["first_run_date"] = date.today().isoformat()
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
