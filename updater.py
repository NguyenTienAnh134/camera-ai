# updater.py — Kiem tra ban moi Camera AI (v11).
#
# Thuan tuy, khong can Tkinter / camera / Telegram: app chi goi
# check_for_update() va hien ket qua. Khong tai ve, khong tu
# cai dat — khi co ban moi, app chi hien banner "Co ban moi"
# dan toi trang GitHub, user tu cai (an toan hon tu dong chay
# file tai ve). Moi loi mang / file VERSION.txt sai dinh dang
# deu tra "khong co ban moi", khong bao gio lam crash app.
import re
import urllib.request

try:
    from version import VERSION
except Exception:
    VERSION = "0.0.0"

# File VERSION.txt tren nhanh main (1 dong: "11.0.0").
VERSION_URL = ("https://raw.githubusercontent.com/"
               "NguyenTienAnh134/camera-ai/main/VERSION.txt")
# Trang user mo khi co ban moi (xem lich su commit / tai ban moi).
REPO_URL = "https://github.com/NguyenTienAnh134/camera-ai"

_VERSION_RE = re.compile(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?$")


def current_version():
    """Phien ban app dang chay (tu version.py)."""
    return VERSION


def parse_version(text):
    """Doi "11.0.0" / "v11.0" / " 11.0.0 " thanh (11, 0, 0).
    Tra None neu sai dinh dang (chu, thieu so, thua phan...)."""
    if text is None:
        return None
    m = _VERSION_RE.match(str(text).strip())
    if not m:
        return None
    parts = [int(p) if p is not None else 0 for p in m.groups()]
    return tuple(parts)


def compare_versions(a, b):
    """So 2 phien ban dang chuoi: -1 neu a < b, 0 neu bang, 1 neu
    a > b. Phien ban sai dinh dang duoc coi nhu (0, 0, 0)."""
    pa = parse_version(a) or (0, 0, 0)
    pb = parse_version(b) or (0, 0, 0)
    n = max(len(pa), len(pb))
    pa = pa + (0,) * (n - len(pa))
    pb = pb + (0,) * (n - len(pb))
    if pa < pb:
        return -1
    if pa > pb:
        return 1
    return 0


def fetch_version_text(timeout=10):
    """Tai noi dung VERSION.txt tu GitHub (tra chuoi da strip).
    Raise bat ky loi mang / HTTP nao — nguoi goi tu quyet dinh
    (check_for_update bat het va tra 'khong co ban moi')."""
    with urllib.request.urlopen(VERSION_URL, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace").strip()


def check_for_update(current, fetch_text_fn=None):
    """Kiem tra co ban moi khong.

    current: phien ban dang chay ("11.0.0").
    fetch_text_fn: ham lay noi dung VERSION.txt (mac dinh tai tu
      GitHub; test truyen ham gia de khong can mang).
    Tra (available, latest, url):
      - (True, "11.0.1", REPO_URL) neu co ban moi hon.
      - (False, latest_hien_co, None) neu dang la ban moi nhat
        (latest = phien ban doc duoc, neu doc duoc).
      - (False, None, None) neu loi mang / file sai dinh dang.
    Khong bao gio raise.
    """
    try:
        fetch = fetch_text_fn or fetch_version_text
        latest = parse_version(fetch())
    except Exception:
        return (False, None, None)
    if latest is None:
        return (False, None, None)
    latest_str = ".".join(str(x) for x in latest)
    if compare_versions(latest_str, current) > 0:
        return (True, latest_str, REPO_URL)
    return (False, latest_str, None)
