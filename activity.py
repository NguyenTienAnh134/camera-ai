# activity.py — Theo doi hoat dong hang ngay + giac ngu (v16).
#
# Bien app tu "bao khi co su co" thanh "buc tranh hang ngay cua
# nguoi duoc cham soc": hom nay van dong / ngoi yen / vang mat bao
# lau, dem qua ngu may gio, tuan nay te nga may lan.
#
# Thiet ke (re, khong anh huong vong lap camera):
# - Ghi theo PHUT, khong theo frame: moi phut giam sat chi ghi 1
#   lan vao file JSON nho (alerts/activity.json — thu muc du lieu
#   cua user, KHONG phai repo). Ghi kieu "active" / "inactive" /
#   "absent" tuy trang thai nguoi trong khung hinh luc chuyen phut.
# - So lan canh bao (te nga / ra khoi vung / khong cu dong) dem
#   luc dot canh bao THAT SU duoc gui (app.py _trigger_alert),
#   khong dem bao test, khong dem bao KHAN (chi la tiep noi cua
#   vu te nga) hay bao tieng khoc.
# - Gi ngu: nguoi nam yen trong vung giuong vao ban dem (22h-05h)
#   thi tinh la dang ngu; ghi phien ngu theo phien (bat dau - ket
#   thuc), thuoc ve NGAY KET THUC (sang hom sau) de the "Hom nay"
#   hien "Ngu dem qua". Chi la uoc luong (nam yen tren giuong),
#   KHONG phai do y te / do giac ngu chuyen sau.
#
# Ham thuan tuy + ActivityStore (doc/ghi JSON) -> test duoc headless,
# khong can Tkinter / camera / mang. app.py goi tu worker loop
# (ghi phut) va _poll_display (cap nhat the "Hom nay" 1 lan / phut);
# digest.py dung week_summary de xay bao cao tuan (v16).
import json
import os
import threading
from datetime import date, datetime, timedelta

from camera_ai_core import is_lying

# File du lieu: cung thu muc alerts/ voi history.json (du lieu user,
# .gitignore da co alerts/ — khong bao gio day len GitHub).
ACTIVITY_FILE = "alerts/activity.json"
# v20: chi giu du lieu 30 ngay gan nhat (mac dinh, xem
# activity_keep_days trong config) — file JSON khong phi to
# mai theo thoi gian.
ACTIVITY_KEEP_DAYS_DEFAULT = 30

# Trang thai 1 phut giam sat.
ACTIVITY_STATES = ("active", "inactive", "absent")
# Phut "khong cu dong" = nguoi co mat nhung khong cu dong tu 60 giay
# tro len (dung dong ho EMA cua DetectorState, khong phai nguong bao
# 300 giay — day chi la phan loai phut, khong phai canh bao).
MOVED_RECENTLY_SECONDS = 60.0
# Loai canh bao duoc dem vao hoat dong ngay (kind -> khoa trong store).
ALERT_KINDS = {
    "fall": "falls",
    "zone": "zone_exits",
    "inactive": "inactivity_alerts",
}
# Phien ngu ngan hon 1 phut thi bo (nhieu / nam xuong roi day ngay),
# khong tinh la ngu.
MIN_SLEEP_MINUTES = 1


def _day_str(day):
    """Chuan hoa ngay ve 'YYYY-MM-DD'. Chap nhan str / date /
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
    """'2026-12-03' -> '03/12'. Sai dinh dang thi tra nguyen."""
    try:
        return datetime.strptime(day_str, "%Y-%m-%d").strftime("%d/%m")
    except Exception:
        return day_str or ""


def format_minutes(total_min):
    """So phut -> '7h45' / '45 phút' / '0 phút' (hien tren the
    Hom nay + bao cao tuan)."""
    try:
        total_min = int(total_min)
    except Exception:
        total_min = 0
    total_min = max(0, total_min)
    if total_min >= 60:
        h, m = divmod(total_min, 60)
        return f"{h}h{m:02d}" if m else f"{h}h"
    return f"{total_min} phút"


def format_sleep(start_str, end_str, minutes):
    """'2026-12-03 22:30' + '2026-12-04 06:15' + 465 ->
    '22:30 – 06:15 (7h45)'. Thieu gio thi chi hien so phut."""
    try:
        s = str(start_str or "")[11:16]
        e = str(end_str or "")[11:16]
    except Exception:
        s, e = "", ""
    if s and e:
        return f"{s} – {e} ({format_minutes(minutes)})"
    return format_minutes(minutes)


def classify_minute(person_found, inactive_seconds):
    """Phan loai 1 phut giam sat:
    - khong thay nguoi -> 'absent' (vang mat)
    - thay nguoi, cu dong trong 60 giay gan nhat -> 'active'
    - thay nguoi, khong cu dong >= 60 giay -> 'inactive'
    inactive_seconds: dong ho EMA cua DetectorState (giay)."""
    if not person_found:
        return "absent"
    try:
        inactive = float(inactive_seconds or 0.0)
    except Exception:
        inactive = 0.0
    return "inactive" if inactive >= MOVED_RECENTLY_SECONDS else "active"


def is_sleeping(state, box=None):
    """Nguoi nay co dang ngu khong (uoc luong, khong phai y te)?
    Dieu kien: thay nguoi + ban dem + tam trong vung giuong +
    khong cu dong >= 60 giay + (neu co hop) hop nam ngang.
    state: dict DetectorState.update (co in_bed / is_night /
    inactive_seconds / person_found). box: (x1, y1, x2, y2) tuy chon
    — khong co hop thi bo qua dieu kien nam ngang."""
    if not isinstance(state, dict):
        return False
    if not state.get("person_found"):
        return False
    if not state.get("is_night"):
        return False
    if not state.get("in_bed"):
        return False
    try:
        inactive = float(state.get("inactive_seconds") or 0.0)
    except Exception:
        return False
    if inactive < MOVED_RECENTLY_SECONDS:
        return False
    if box is not None:
        try:
            if not is_lying(float(box[0]), float(box[1]),
                            float(box[2]), float(box[3])):
                return False
        except Exception:
            return False
    return True


def _empty_day():
    return {
        "minutes": {"active": 0, "inactive": 0, "absent": 0},
        "cameras": {},
        "alerts": {"fall": 0, "zone": 0, "inactive": 0},
        "sleep": [],
        "uptime_min": 0,
    }


def _empty_summary():
    return {
        "active_min": 0, "inactive_min": 0, "absent_min": 0,
        "falls": 0, "zone_exits": 0, "inactivity_alerts": 0,
        "sleep_minutes": 0, "sleep_start": "", "sleep_end": "",
        "uptime_min": 0,
    }


class ActivityStore:
    """Kho hoat dong theo ngay, luu JSON (alerts/activity.json).

    Cau truc file:
      {"version": 1,
       "days": {"YYYY-MM-DD": {
           "minutes": {"active": N, "inactive": N, "absent": N},
           "cameras": {"Phong khach": {"minutes": {...}}},
           "alerts": {"fall": N, "zone": N, "inactive": N},
           "sleep": [{"start": "YYYY-MM-DD HH:MM",
                      "end": "YYYY-MM-DD HH:MM", "minutes": N}],
           "uptime_min": N}},
       "sleep_open": "YYYY-MM-DD HH:MM" | None}
    Phien ngu thuoc ve NGAY KET THUC (sang hom sau).
    Doc file hong / thieu thi dung du lieu trong (khong crash app).
    Ghi kieu atomic (file tam + os.replace) de mat dien giua chung
    khong lam hong file. Thread-safe (khoa) vi worker loop ghi tu
    luong camera, UI doc tu luong chinh.
    """

    def __init__(self, path=ACTIVITY_FILE):
        self.path = path
        self._lock = threading.Lock()
        self._data = {"version": 1, "days": {}, "sleep_open": None}
        self._load()

    # ---------- doc / ghi file ----------
    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._data.setdefault("version", 1)
                days = data.get("days")
                if isinstance(days, dict):
                    self._data["days"] = days
                if data.get("sleep_open") is None or isinstance(
                        data.get("sleep_open"), str):
                    self._data["sleep_open"] = data.get("sleep_open")
        except Exception:
            # File chua co / hong -> dung du lieu trong, khong crash.
            pass

    def _save(self):
        try:
            parent = os.path.dirname(os.path.abspath(self.path))
            if parent:
                os.makedirs(parent, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except Exception:
            pass

    def _day(self, day_str):
        day = self._data["days"].get(day_str)
        if not isinstance(day, dict):
            day = _empty_day()
            self._data["days"][day_str] = day
        day.setdefault("minutes", {"active": 0, "inactive": 0,
                                   "absent": 0})
        day.setdefault("cameras", {})
        day.setdefault("alerts", {"fall": 0, "zone": 0, "inactive": 0})
        day.setdefault("sleep", [])
        day.setdefault("uptime_min", 0)
        return day

    # ---------- ghi du lieu ----------
    def record_minute(self, day, camera, state):
        """Ghi 1 phut giam sat vao ngay `day` (camera: ten camera
        dang chon; state: 'active' / 'inactive' / 'absent').
        Moi phut giam sat cung la 1 phut uptime (thoi gian app chay).
        state la thi bo qua, khong raise."""
        day_str = _day_str(day)
        if not day_str or state not in ACTIVITY_STATES:
            return
        with self._lock:
            d = self._day(day_str)
            d["minutes"][state] += 1
            d["uptime_min"] += 1
            cam = str(camera or "Camera 1")
            entry = d["cameras"].get(cam)
            if not isinstance(entry, dict):
                entry = {"minutes": {"active": 0, "inactive": 0,
                                     "absent": 0}}
                d["cameras"][cam] = entry
            entry.setdefault("minutes", {"active": 0, "inactive": 0,
                                         "absent": 0})
            entry["minutes"][state] += 1
            self._save()

    def record_alert(self, kind, day=None, camera=None):
        """Dem 1 su kien canh bao that su duoc gui (fall / zone /
        inactive). Loai khac (urgent / cry / health...) khong dem —
        urgent la tiep noi cua vu te nga, khong phai su kien moi."""
        kind = str(kind or "")
        if kind not in ALERT_KINDS:
            return
        day_str = _day_str(day) if day is not None else _day_str(
            datetime.now())
        if not day_str:
            return
        with self._lock:
            d = self._day(day_str)
            d["alerts"][kind] = int(d["alerts"].get(kind, 0)) + 1
            self._save()

    def tick_sleep(self, now, sleeping):
        """Cap nhat phien ngu theo trang thai hien tai (goi 1 lan /
        phut tu worker loop). now: datetime. sleeping: co nguoi
        dang ngu khong (xem is_sleeping).
        - False -> True: mo phien moi (ghi gio bat dau).
        - True -> False: dong phien, tinh so phut, luu vao NGAY
          KET THUC; phien < 1 phut thi bo.
        - Khong doi: giu nguyen phien dang mo (chua luu gi ca)."""
        if not isinstance(now, datetime):
            return
        now_str = now.strftime("%Y-%m-%d %H:%M")
        with self._lock:
            opened = self._data.get("sleep_open")
            if sleeping and not opened:
                self._data["sleep_open"] = now_str
                self._save()
                return
            if not sleeping and opened:
                try:
                    start = datetime.strptime(opened, "%Y-%m-%d %H:%M")
                except Exception:
                    self._data["sleep_open"] = None
                    self._save()
                    return
                minutes = int((now - start).total_seconds() // 60)
                self._data["sleep_open"] = None
                if minutes >= MIN_SLEEP_MINUTES and now >= start:
                    d = self._day(now.strftime("%Y-%m-%d"))
                    d["sleep"].append({"start": opened, "end": now_str,
                                      "minutes": minutes})
                self._save()

    # ---------- doc du lieu ----------
    def day_count(self):
        """v20: so ngay dang luu trong store (de hien ghi chu Cai
        dat + test cat tia)."""
        with self._lock:
            return len(self._data["days"])

    def prune(self, keep_days=ACTIVITY_KEEP_DAYS_DEFAULT, today=None):
        """v20: xoa cac ngay cu hon `keep_days` ngay gan nhat (chi
        giu ngay hom nay + keep_days-1 ngay truoc do). Tra ve so
        ngay da xoa (0 neu khong co gi de xoa). Khoa ngay sai
        dinh dang thi GIU LAI (khong xoa du lieu khong hieu).
        today: date / datetime / 'YYYY-MM-DD' (de test); mac
        dinh hom nay. Luu file chi khi co xoa that."""
        try:
            keep = int(keep_days)
        except Exception:
            keep = ACTIVITY_KEEP_DAYS_DEFAULT
        keep = max(1, keep)
        if today is None:
            today_date = date.today()
        elif isinstance(today, datetime):
            today_date = today.date()
        elif isinstance(today, date):
            today_date = today
        else:
            try:
                today_date = datetime.strptime(
                    _day_str(today), "%Y-%m-%d").date()
            except Exception:
                today_date = date.today()
        cutoff = today_date - timedelta(days=keep - 1)
        cutoff_str = cutoff.isoformat()
        removed = 0
        with self._lock:
            for day_str in list(self._data["days"]):
                try:
                    datetime.strptime(day_str, "%Y-%m-%d")
                except Exception:
                    continue  # khoa la — giu lai, khong xoa
                if day_str < cutoff_str:
                    del self._data["days"][day_str]
                    removed += 1
            if removed:
                self._save()
        return removed

    def day_summary(self, day, camera=None):
        """Tom tat 1 ngay. camera=None: cong tat ca camera; neu chi
        dinh 1 camera thi chi lay so cua camera do (sleep + alerts
        van lay toan ngay vi khong gan camera cu the)."""
        day_str = _day_str(day)
        out = _empty_summary()
        if not day_str:
            return out
        with self._lock:
            day_data = self._data["days"].get(day_str)
            if not isinstance(day_data, dict):
                return out
            if camera is None:
                mins = day_data.get("minutes") or {}
                alerts = day_data.get("alerts") or {}
                out["uptime_min"] = int(day_data.get("uptime_min", 0))
            else:
                cams = day_data.get("cameras") or {}
                entry = cams.get(str(camera))
                mins = (entry or {}).get("minutes") or {} \
                    if isinstance(entry, dict) else {}
                alerts = day_data.get("alerts") or {}
                # Uptime cua 1 camera = so phut da giam sat camera do.
                out["uptime_min"] = (int(mins.get("active", 0))
                                     + int(mins.get("inactive", 0))
                                     + int(mins.get("absent", 0)))
            out["active_min"] = int(mins.get("active", 0))
            out["inactive_min"] = int(mins.get("inactive", 0))
            out["absent_min"] = int(mins.get("absent", 0))
            out["falls"] = int(alerts.get("fall", 0))
            out["zone_exits"] = int(alerts.get("zone", 0))
            out["inactivity_alerts"] = int(alerts.get("inactive", 0))
            sleeps = [s for s in (day_data.get("sleep") or [])
                      if isinstance(s, dict)]
            if sleeps:
                out["sleep_minutes"] = sum(
                    int(s.get("minutes", 0)) for s in sleeps)
                last = sleeps[-1]
                out["sleep_start"] = str(last.get("start", ""))
                out["sleep_end"] = str(last.get("end", ""))
        return out

    def last_sleep(self):
        """Phien ngu gan nhat: (start, end, minutes, is_open).
        Uu tien phien DANG MO (nguoi dang ngu) roi moi den phien
        da dong gan nhat. Khong co thi None."""
        with self._lock:
            opened = self._data.get("sleep_open")
            if opened:
                return (opened, "", 0, True)
            best = None
            for day_str in sorted(self._data["days"]):
                day_data = self._data["days"][day_str]
                if not isinstance(day_data, dict):
                    continue
                for s in (day_data.get("sleep") or []):
                    if isinstance(s, dict) and s.get("end"):
                        if best is None or str(s["end"]) > str(best[1]):
                            best = (str(s.get("start", "")),
                                    str(s["end"]),
                                    int(s.get("minutes", 0)), False)
            return best

    def week_summary(self, end_day):
        """7 ngay ket thuc vao end_day (tinh ca end_day). Tra ve
        (days, totals): days = list [(day_str, summary)] tu cu den
        moi; totals = dict tong + ngu TB + ngay te nhat.
        Ngay te nhat: nhieu te nga nhat, hoa thi nhieu canh bao
        nhat; ca tuan 0 canh bao thi worst_day = ''."""
        end_str = _day_str(end_day)
        try:
            end = datetime.strptime(end_str, "%Y-%m-%d").date()
        except Exception:
            end = date.today()
        days = []
        for i in range(6, -1, -1):
            d = end - timedelta(days=i)
            days.append((d.isoformat(), self.day_summary(d.isoformat())))
        totals = {
            "falls": sum(s["falls"] for _, s in days),
            "zone_exits": sum(s["zone_exits"] for _, s in days),
            "inactivity_alerts": sum(
                s["inactivity_alerts"] for _, s in days),
            "active_min": sum(s["active_min"] for _, s in days),
            "inactive_min": sum(s["inactive_min"] for _, s in days),
            "absent_min": sum(s["absent_min"] for _, s in days),
            "sleep_minutes": sum(s["sleep_minutes"] for _, s in days),
            "sleep_nights": sum(
                1 for _, s in days if s["sleep_minutes"] > 0),
            "uptime_min": sum(s["uptime_min"] for _, s in days),
        }
        totals["sleep_avg_min"] = (
            totals["sleep_minutes"] // totals["sleep_nights"]
            if totals["sleep_nights"] else 0)
        worst_day = ""
        worst_key = None
        for day_str, s in days:
            alerts = (s["falls"] + s["zone_exits"]
                      + s["inactivity_alerts"])
            key = (s["falls"], alerts)
            if alerts > 0 and (worst_key is None or key > worst_key):
                worst_key = key
                worst_day = day_str
        totals["worst_day"] = worst_day
        return days, totals
