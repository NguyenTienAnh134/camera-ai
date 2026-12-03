# digest.py — Bao cao hanh vi hang ngay qua Telegram (v8).
#
# Chi xay dung NOI DUNG bao cao, khong gui tin, khong doc mang.
# Dau vao: danh sach lich su canh bao (alerts/history.json):
#   [{"time": "2026-12-03 08:15:02", "kind": "fall", "text": "...",
#     "photo": "", "video": ""}, ...]
# Dau ra: text tieng Viet ngan gon (<= ~800 ky tu), gui 1 tin duy nhat
# moi ngay qua Telegram (xem app.py: _maybe_send_digest).
# Ham thuan tuy -> test duoc headless, khong can Telegram / camera.

import re
from datetime import date, datetime

MAX_DIGEST_CHARS = 800

# Thu tu hien thi trong bao cao (khong phai thu tu uu tien bao dong).
KIND_LABELS = {
    "fall": "Té ngã",
    "zone": "Ra khỏi vùng",
    "inactive": "Không cử động",
    "urgent": "Khẩn cấp (nằm lâu sau té ngã)",
    "health": "Hệ thống",
    "system": "Hệ thống",
    "audio": "Âm thanh",
}

# Canh bao KHAN ghi "nam yen N giay" (app.py _trigger_urgent) hoac
# "nam Ns" (log). Lay N lon nhat trong ngay lam "nam lau nhat".
_LYING_PATTERNS = (
    re.compile(r"nằm yên\s+(\d+)\s*giây"),
    re.compile(r"nằm\s+(\d+)\s*s\b"),
    re.compile(r"(\d+)\s*giây"),
)


def _day_str(day):
    """Chuan hoa ngay ve chuoi 'YYYY-MM-DD'. Chap nhan str, date,
    datetime; sai dinh dang thi tra '' (khong bao gio raise)."""
    if isinstance(day, datetime):
        return day.strftime("%Y-%m-%d")
    if isinstance(day, date):
        return day.isoformat()
    if isinstance(day, str):
        day = day.strip()
        if len(day) >= 10 and day[4] == "-" and day[7] == "-":
            return day[:10]
        return day
    return ""


def _fmt_day_vn(day_str):
    """'2026-12-03' -> '03/12/2026'. Sai dinh dang thi tra nguyen."""
    try:
        return datetime.strptime(day_str, "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return day_str or ""


def _fmt_duration(seconds):
    """So giay -> '2 phút 30 giây' / '45 giây'."""
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds} giây"
    minutes, sec = divmod(seconds, 60)
    if sec:
        return f"{minutes} phút {sec} giây"
    return f"{minutes} phút"


def _longest_lying_seconds(entries):
    """So giay nam lau nhat sau te nga trong ngay, lay tu cac muc
    kind='urgent' (text ghi 'nam yen N giay'). Khong co thi None."""
    longest = None
    for e in entries:
        if not isinstance(e, dict):
            continue
        if e.get("kind") not in ("urgent",):
            continue
        text = str(e.get("text") or "")
        for pat in _LYING_PATTERNS:
            m = pat.search(text)
            if m:
                try:
                    val = int(m.group(1))
                except Exception:
                    continue
                if longest is None or val > longest:
                    longest = val
                break
    return longest


def _entries_for_day(history_entries, day_str):
    """Chi giu cac muc co time bat dau bang ngay YYYY-MM-DD.
    Muc thieu time / khong phai dict thi bo qua."""
    out = []
    for e in history_entries or []:
        if not isinstance(e, dict):
            continue
        t = str(e.get("time") or "")
        if t.startswith(day_str):
            out.append(e)
    return out


def build_daily_digest(history_entries, day):
    """Xay dung noi dung bao cao ngay.

    history_entries: list dict lich su (co the chua ca cac ngay khac,
    chi ngay `day` duoc tinh). day: 'YYYY-MM-DD' | date | datetime.
    Tra ve text tieng Viet, toi da ~800 ky tu."""
    day_str = _day_str(day)
    title = f"📊 Báo cáo ngày {_fmt_day_vn(day_str)} — Camera AI"
    entries = _entries_for_day(history_entries, day_str) if day_str else []
    if not entries:
        text = (title + "\n"
                "Không có cảnh báo nào trong ngày. Mọi thứ bình thường. ✅")
        return text[:MAX_DIGEST_CHARS]

    counts = {}
    order = []
    for e in entries:
        kind = str(e.get("kind") or "khác")
        if kind not in counts:
            counts[kind] = 0
            order.append(kind)
        counts[kind] += 1

    # Sap xep: cac loai co trong KIND_LABELS truoc (theo thu tu dinh
    # san), loai la ve sau.
    known = [k for k in KIND_LABELS if k in counts]
    unknown = [k for k in order if k not in KIND_LABELS]
    lines = [title, f"Tổng: {len(entries)} cảnh báo"]
    for kind in known + unknown:
        label = KIND_LABELS.get(kind, kind)
        lines.append(f"• {label}: {counts[kind]}")

    times = sorted(str(e.get("time") or "") for e in entries
                   if str(e.get("time") or ""))
    if times:
        first = times[0].split()[-1][:5]
        last = times[-1].split()[-1][:5]
        lines.append(f"⏰ Đầu tiên: {first}  •  Cuối cùng: {last}")

    longest = _longest_lying_seconds(entries)
    if longest is not None:
        lines.append(f"⚠️ Nằm lâu nhất sau té ngã: {_fmt_duration(longest)}")
    elif counts.get("urgent"):
        lines.append("⚠️ Có cảnh báo khẩn cấp (nằm lâu sau té ngã)")

    text = "\n".join(lines)
    if len(text) > MAX_DIGEST_CHARS:
        text = text[:MAX_DIGEST_CHARS - 1] + "…"
    return text


def should_send_digest(now, last_digest_date, digest_hour=21,
                       digest_enabled=True):
    """Co nen gui bao cao ngay bay gio khong (logic thuan tuy).

    now: datetime. last_digest_date: 'YYYY-MM-DD' da gui gan nhat
    ('' neu chua gui bao gio). Gui 1 lan / ngay, chi khi da qua
    digest_hour (mac dinh 21h)."""
    if not digest_enabled:
        return False
    try:
        hour = int(digest_hour)
    except Exception:
        hour = 21
    hour = max(0, min(23, hour))
    if not isinstance(now, datetime):
        return False
    today = now.strftime("%Y-%m-%d")
    if str(last_digest_date or "") == today:
        return False
    return now.hour >= hour
