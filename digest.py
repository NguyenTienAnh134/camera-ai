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
from datetime import date, datetime, timedelta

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


def _fmt_day_short(day_str):
    """'2026-12-03' -> '03/12' (gon cho dong 1 ngay trong bao cao
    tuan). Sai dinh dang thi tra nguyen."""
    try:
        return datetime.strptime(day_str, "%Y-%m-%d").strftime("%d/%m")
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


# ---------- v16: bao cao tuan ----------
MAX_WEEKLY_DIGEST_CHARS = 1500


def should_send_weekly_digest(now, last_weekly_digest_date,
                              digest_hour=21, digest_enabled=True):
    """Co nen gui bao cao tuan bay gio khong (logic thuan tuy).
    Chi gui vao CHU NHAT, 1 lan / tuan, sau digest_hour.
    last_weekly_digest_date: ngay Chu nhat da gui gan nhat (luu
    chinh ngay Chu nhat do — chi gui Chu nhat nen du de chong lap).
    """
    if not digest_enabled:
        return False
    try:
        hour = int(digest_hour)
    except Exception:
        hour = 21
    hour = max(0, min(23, hour))
    if not isinstance(now, datetime):
        return False
    if now.weekday() != 6:  # 6 = Chu nhat
        return False
    today = now.strftime("%Y-%m-%d")
    if str(last_weekly_digest_date or "") == today:
        return False
    return now.hour >= hour


def _fmt_min_short(total_min):
    """So phut -> '5h20' / '45p' (gon cho dong 1 ngay trong bao cao
    tuan)."""
    try:
        total_min = int(total_min)
    except Exception:
        total_min = 0
    total_min = max(0, total_min)
    if total_min >= 60:
        h, m = divmod(total_min, 60)
        return f"{h}h{m:02d}" if m else f"{h}h"
    return f"{total_min}p"


def build_weekly_digest(activity_store, end_day=None):
    """Xay dung noi dung bao cao tuan (7 ngay ket thuc end_day,
    mac dinh hom nay). activity_store: ActivityStore (co
    week_summary). Tra ve text tieng Viet, toi da ~1500 ky tu.
    Khong co du lieu hoat dong ca tuan thi bao thang (khong gia
    vo co so lieu)."""
    if end_day is None:
        end_day = date.today()
    end_str = _day_str(end_day)
    try:
        end_date = datetime.strptime(end_str, "%Y-%m-%d").date()
    except Exception:
        end_date = date.today()
        end_str = end_date.isoformat()
    start_str = (end_date - timedelta(days=6)).strftime("%d/%m")
    title = (f"📊 Báo cáo tuần {start_str} – "
             f"{end_date.strftime('%d/%m/%Y')} — Camera AI")
    if activity_store is None:
        return (title + "\nChưa có dữ liệu hoạt động tuần này "
                "(app chưa ghi được phút giám sát nào).")
    try:
        days, totals = activity_store.week_summary(end_str)
    except Exception:
        return (title + "\nKhông đọc được dữ liệu hoạt động tuần này.")
    monitored = totals.get("uptime_min", 0)
    if monitored <= 0 and totals.get("falls", 0) == 0 \
            and totals.get("zone_exits", 0) == 0 \
            and totals.get("inactivity_alerts", 0) == 0:
        return (title + "\nTuần này app chưa giám sát phút nào "
                "(chưa bấm Bắt đầu giám sát) nên không có số liệu.")
    lines = [title]
    lines.append(
        f"Tổng 7 ngày: Té ngã {totals.get('falls', 0)} • "
        f"Ra khỏi vùng {totals.get('zone_exits', 0)} • "
        f"Không cử động {totals.get('inactivity_alerts', 0)}")
    lines.append(
        f"🚶 Vận động TB: {_fmt_min_short(totals.get('active_min', 0) // 7)}/ngày"
        f" • 🛋️ Ngồi yên: {_fmt_min_short(totals.get('inactive_min', 0) // 7)}"
        f" • 🚪 Vắng: {_fmt_min_short(totals.get('absent_min', 0) // 7)}")
    if totals.get("sleep_nights", 0):
        lines.append(
            f"😴 Ngủ TB: {_fmt_min_short(totals.get('sleep_avg_min', 0))}/đêm "
            f"({totals.get('sleep_nights', 0)}/7 đêm có dữ liệu)")
    worst = totals.get("worst_day", "")
    if worst:
        ws = dict(days).get(worst, {})
        lines.append(
            f"⚠️ Ngày tệ nhất: {_fmt_day_short(worst)} "
            f"({ws.get('falls', 0)} té ngã, "
            f"{ws.get('zone_exits', 0)} ra khỏi vùng, "
            f"{ws.get('inactivity_alerts', 0)} không cử động)")
    else:
        lines.append("✅ Cả tuần không có cảnh báo nào. Mọi thứ bình thường.")
    for day_str, s in days:
        lines.append(
            f"• {_fmt_day_short(day_str)}: 🚶{_fmt_min_short(s['active_min'])}"
            f" 😴{_fmt_min_short(s['sleep_minutes'])}"
            f" ⚠️{s['falls'] + s['zone_exits'] + s['inactivity_alerts']}")
    text = "\n".join(lines)
    if len(text) > MAX_WEEKLY_DIGEST_CHARS:
        text = text[:MAX_WEEKLY_DIGEST_CHARS - 1] + "…"
    return text
