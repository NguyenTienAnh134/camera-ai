# camera_ai_core.py
# Logic thuan tuy cho Camera AI - khong phu thuoc webcam, YOLO hay Tkinter.
# Ca main.py (chay khong giao dien) va app.py (app Windows) deu dung chung
# module nay, nen hanh vi canh bao giong nhau 100%.
# Co the test headless bang frame gia / hop gia, khong can webcam that.
"""Core logic: fall / safe-zone / inactivity detection + alert repeat/ack.

Quy tac da thong nhat voi nguoi dung:
- Te nga: ti le rong/cao cua hop nguoi > 1.0, lien tuc >= FALL_TIME (mac dinh 3 giay)
- Ra khoi vung an toan: tam nguoi nam ngoai vung (mac dinh 0.15, 0.20, 0.85, 0.95),
  lien tuc >= OUT_TIME (mac dinh 5 giay)
- Khong cu dong: tam nguoi di chuyen < 25 pixel, lien tuc >= INACTIVITY_TIME
  (mac dinh 30 giay khi test, 300 giay = 5 phut khi dung that)
- Moi canh bao gui it nhat 3 lan, cach nhau 10 giay.
- Neu tinh trang nguy hiem van tiep tuc, cu 5 phut (300 giay) gui tiep 1 dot 3 lan.
- Nguoi nhan bam nut "Da nhan - Dung canh bao" tren Telegram thi dung gui
  loai canh bao do, cho toi khi co su kien nguy hiem moi.
"""
import json
import math
import os
import threading
import time
from collections import deque
from datetime import datetime

SAFE_ZONE = (0.15, 0.20, 0.85, 0.95)
FALL_ASPECT = 1.0
FALL_TIME = 3.0
OUT_TIME = 5.0
INACTIVITY_TIME = 30.0
MOVE_THRESHOLD = 25
ALERT_REPEAT = 3
ALERT_INTERVAL = 10.0
ALERT_COOLDOWN = 300.0  # 5 phut

# --- v3: chong bao nham te nga bang tu the (MediaPipe Pose) ---
# Goc than (duong vai-hong) so voi phuong thang dung: 0 do = dung thang,
# ~90 do = nam ngang. Nguoi nam that thi goc lon.
POSE_LYING_ANGLE = 60.0
# So frame lien tiep phai "dong y" moi tinh la nam (loc nhieu 1-2 frame).
FALL_VOTE_WINDOW = 5
FALL_VOTE_NEEDED = 3
# So frame mat dau nguoi thi van giu dong ho (nguoi bi che khuat nhe).
# Qua so frame nay moi reset nhu khong thay nguoi.
TRACK_MISSED_GRACE = 15
# Khoang cach tam toi da de coi la cung 1 nguoi (doi nguoi -> reset dong ho).
TRACK_MAX_JUMP = 150
# Hop nguoi qua nho thi khong du tin de ket luan (qua xa / chi thay 1 phan).
MIN_PERSON_W = 50
MIN_PERSON_H = 40
# YOLO chi chay moi FRAME_SKIP frame (mac dinh 3) de nhe CPU.
FRAME_SKIP = 3
# Video clip canh bao: 10 giay truoc luc bao (150 frame @ ~15 fps).
CLIP_SECONDS = 10
CLIP_FPS = 15

# --- v4: nam lau sau te, van toc roi, vung polygon, ban dem, vung giuong ---
# Nam yen lien tuc bao lau sau khi te thi bao KHAN (giay, 60-120, mac dinh 90).
LONG_LYING_TIME = 90.0
# Van toc roi: tam nguoi tut xuong nhanh hon bao nhieu px/giay trong cua
# so 0,5 giay thi coi la "roi dot ngot" (phan biet te voi nam xuong tu tu).
FALL_VELOCITY_THRESHOLD = 120.0
FALL_VELOCITY_WINDOW = 0.5
# Ban dem: mac dinh 22h-05h. Ra khoi vung ban dem bao nhanh hon (2 giay).
NIGHT_START = 22
NIGHT_END = 5
NIGHT_OUT_TIME = 2.0
# Leo thang: neu sau bao nhieu phut khong ai xac nhan thi nhan nguoi thu 2.
ESCALATION_MINUTES = 5.0
# --- v4.1: chong nhieu YOLO cho khong cu dong + di khoi khung hinh ---
# Tam YOLO that lac +-30 px moi frame (nhieu), tam that di chuyen thi
# lac theo 1 huong va o yen vi tri moi. EMA lam min tam truoc khi so
# sanh, va chi reset dong ho khi tam da min di chuyen > nguong lien
# tuc MOVE_CONFIRM_FRAMES lan cap nhat (nhieu 1 frame khong reset).
# Alpha 0.05: do lech chuan cua EMA voi nhieu +-30 px chi ~5 px/truc,
# nen tam lac qua lai gan nhu khong bao gio vuot nguong 25 px; cu dong
# that 100 px van duoc phat hien sau ~12 frame (~1,2 giay o toc do that).
MOVE_EMA_ALPHA = 0.05
MOVE_CONFIRM_FRAMES = 6
# So frame dau de EMA "am" ve tam that truoc khi chot moc tham chieu:
# moc ma chot ngay o mau nhieu dau tien (1 goc lac cuc doan) thi EMA
# troi ve tam that cung bi tinh la cu dong. Can ~20 frame am (EMA
# alpha 0.05 co hang so thoi gian 20 frame): sau 30 frame EMA chi con
# cach tam that ~6 px, duoi nguong 25 px. O toc do that (~10 frame
# detect/giay) chi mat 3 giay am, dong ho van tinh tu frame dau.
# Warmup 20 frame chua du: 20 mau nhieu dau tien co the lech 1 phia
# (vi du 16/20 mau cung dau +30) lam moc lech ~18 px roi EMA troi ve
# tam that lai vuot nguong (seed 0). Warmup 30 frame thi ca 10 seed
# nhieu ngau nhien deu qua. Khong dung luat "chot moc som khi EMA
# duoi kip tam tho": nhieu ngau nhien co the lap lai 1 goc 3 frame
# lien tiep, moc se chot nham vao goc lac do.
MOVE_WARMUP_FRAMES = 30
# Moc tham chieu khong dung yen: no tu "troi" rat cham theo tam lam
# min (alpha 0.005, hang so ~200 frame). Tam that dung yen + nhieu:
# moc troi ve dung tam that that (sai so chi ~1,5 px), nen khoang cach
# tam min - moc gan nhu khong bao gio vuot 25 px. Nguoi di chuyen that:
# moc khong duoi kip (troi 0,5%/frame trong khi tam dich chuyen hang
# px/frame) nen van phat hien duoc. Khi xac nhan cu dong thi chot lai
# moc = tam lam min hien tai (xem ben duoi).
MOVE_REF_FOLLOW_ALPHA = 0.005
MISSING_ZONE_TIME = 10.0
# Khong thay nguoi bao lau thi coi la "roi khoi vung" (di khoi khung
# hinh): mac dinh 10 giay. Nguoi di khoi khung hinh cung la roi khoi
# vung an toan, khong duoc im lang reset dong ho nhu truoc.


def point_in_polygon(x, y, polygon):
    """True neu diem (x, y) nam trong polygon (danh sach (x, y)).
    Ray casting, dung ca cho toa do pixel lan toa do tuong doi 0-1."""
    if not polygon or len(polygon) < 3:
        return False
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > y) != (yj > y)) and (
                x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def normalize_polygon(polygon, frame_w, frame_h):
    """Polygon luu trong config dang toa do tuong doi 0-1 -> pixel.
    Tra [] neu polygon khong hop le (< 3 diem)."""
    if not polygon:
        return []
    pts = []
    try:
        for p in polygon:
            px, py = float(p[0]), float(p[1])
            pts.append((px * frame_w, py * frame_h))
    except Exception:
        return []
    return pts if len(pts) >= 3 else []


def is_inside_safe(cx, cy, frame_w, frame_h, zone=SAFE_ZONE, polygon=None):
    """Trong vung an toan? Co polygon (>=3 diem tuong doi) thi dung
    polygon, khong thi dung hinh chu nhat cu (tuong thich v3)."""
    pts = normalize_polygon(polygon, frame_w, frame_h)
    if pts:
        return point_in_polygon(cx, cy, pts)
    return is_inside_zone(cx, cy, frame_w, frame_h, zone)


def parse_bed_zone(bed_zone):
    """Phan tich vung giuong tu config.
    - [] / None -> None (khong co vung giuong).
    - [x1, y1, x2, y2] (4 so) -> ("rect", (x1, y1, x2, y2)) toa do tuong doi.
    - [[x, y], ...] (>= 3 diem) -> ("polygon", [(x, y), ...]) toa do tuong doi.
    Tra None neu khong hieu dinh dang."""
    if not bed_zone:
        return None
    try:
        if len(bed_zone) == 4 and all(
                isinstance(v, (int, float)) for v in bed_zone):
            return ("rect", tuple(float(v) for v in bed_zone))
        pts = [(float(p[0]), float(p[1])) for p in bed_zone]
        if len(pts) >= 3:
            return ("polygon", pts)
    except Exception:
        pass
    return None


def is_inside_bed(cx, cy, frame_w, frame_h, bed_zone=None):
    """True neu tam nguoi nam trong vung giuong (nam tren giuong la
    binh thuong, khong bao te nga). Khong co vung giuong -> False."""
    parsed = parse_bed_zone(bed_zone)
    if parsed is None:
        return False
    kind, data = parsed
    if kind == "rect":
        return is_inside_zone(cx, cy, frame_w, frame_h, data)
    return point_in_polygon(cx, cy, normalize_polygon(data, frame_w, frame_h))


def is_night_time(now, night_start=NIGHT_START, night_end=NIGHT_END):
    """True neu gio hien tai nam trong khung gio dem (xu ly qua nua dem,
    vi du 22h-05h). now la timestamp (time.time())."""
    try:
        hour = time.localtime(now).tm_hour
    except Exception:
        return False
    start = int(night_start)
    end = int(night_end)
    if start == end:
        return False
    if start > end:  # qua nua dem, vd 22 -> 5
        return hour >= start or hour < end
    return start <= hour < end


def enhance_dark_frame(frame):
    """Tang sang frame toi (che do ban dem) bang CLAHE tren kenh L.
    Khong co OpenCV / loi thi tra lai frame goc, khong bao gio crash.
    Chi dung cho detect, khong thay doi anh goc luu tru."""
    try:
        import cv2
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        lab = cv2.merge((clahe.apply(l), a, b))
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    except Exception:
        return frame


# --- v14: khi nao thi tang sang ban dem ---
# Chi tang sang khi DONG THOI: dang la ban dem, nguoi dung bat
# night_enhance (mac dinh True), va frame that su toi (do sang
# trung binh < 60). Frame sang thi khong tang — CLAHE tren frame
# sang chi them nhieu, khong giup detect. Ham thuan tuy de test.
DARK_FRAME_MEAN = 60.0


# --- v19: gio yen lang (khong gui Telegram ban dem) ---
# Quy tac AN TOAN (khong bao gio duoc pha): te nga / keu cuu /
# bao KHAN KHONG BAO GIO bi tat tieng, ke ca trong gio yen lang.
# Chi cac loai it khan hon (ra khoi vung / khong cu dong / tieng
# khoc) moi duoc tat tieng, va van ghi lai vao Lich su + hoat
# dong ngay de sang hom sau xem lai (khong mat dau vet).
QUIET_NEVER_MUTE = frozenset({"fall", "help", "urgent"})
QUIET_DEFAULT_MUTE = ("zone", "inactive", "cry")
# Tat ca loai canh bao AlertManager biet (de loc danh sach tat tieng).
QUIET_KNOWN_KINDS = frozenset(
    {"fall", "zone", "inactive", "urgent", "cry", "help"})


def parse_quiet_time(value):
    """'HH:MM' (hoac 'HH') -> (gio, phut); sai dinh dang / None ->
    None (nguoi goi tu dung gio mac dinh cua minh)."""
    try:
        if value is None:
            return None
        parts = str(value).strip().split(":")
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return None
        return (hour, minute)
    except Exception:
        return None


def _quiet_minutes(value, default_hour):
    """'HH:MM' -> so phut tu 0h; sai dinh dang -> gio mac dinh."""
    parsed = parse_quiet_time(value)
    if parsed is None:
        return int(default_hour) * 60
    return parsed[0] * 60 + parsed[1]


def is_quiet_hour(now, quiet_start="22:00", quiet_end="07:00"):
    """True neu thoi diem hien tai nam trong khung gio yen lang.
    now: datetime hoac timestamp (time.time()). Xu ly qua nua dem
    (22:00-07:00) va ca khung trong ngay (09:00-12:00). start ==
    end -> khong co gio yen lang (False). Gio ket thuc la doc
    quyen (07:00 thi 07:00 da het yen lang)."""
    try:
        if isinstance(now, datetime):
            minutes = now.hour * 60 + now.minute
        else:
            t = time.localtime(now)
            minutes = t.tm_hour * 60 + t.tm_min
    except Exception:
        return False
    start = _quiet_minutes(quiet_start, 22)
    end = _quiet_minutes(quiet_end, 7)
    if start == end:
        return False
    if start > end:  # qua nua dem, vd 22:00 -> 07:00
        return minutes >= start or minutes < end
    return start <= minutes < end


def normalize_quiet_mute_kinds(value):
    """Chuan hoa danh sach loai bi tat tieng: chi giu loai da biet,
    LOAI BO fall/help/urgent (khong bao gio tat duoc), bo trung
    (giu thu tu), sai dinh dang / rong -> mac dinh."""
    try:
        raw = list(value) if value is not None else []
    except Exception:
        raw = []
    out = []
    for kind in raw:
        try:
            k = str(kind).strip().lower()
        except Exception:
            continue
        if k in QUIET_KNOWN_KINDS and k not in QUIET_NEVER_MUTE \
                and k not in out:
            out.append(k)
    return out if out else list(QUIET_DEFAULT_MUTE)


def is_alert_muted(kind, now=None, quiet_enabled=False,
                   quiet_start="22:00", quiet_end="07:00",
                   quiet_mute_kinds=None):
    """True neu loai canh bao nay bi tat tieng luc nay: gio yen
    lang dang bat, dang trong khung gio, kind nam trong danh sach
    tat tieng, va kind KHONG thuoc loai khong bao gio tat
    (fall/help/urgent). now=None -> thoi diem hien tai."""
    try:
        k = str(kind).strip().lower()
    except Exception:
        return False
    if not quiet_enabled:
        return False
    if k in QUIET_NEVER_MUTE:
        return False
    if k not in normalize_quiet_mute_kinds(quiet_mute_kinds):
        return False
    if now is None:
        now = time.time()
    return is_quiet_hour(now, quiet_start, quiet_end)


# v20: don dep anh / clip canh bao cu (theo khuyen nghi bao mat
# trong RESEARCH.md: tu xoa media canh bao sau 7-30 ngay).
# Chi xoa file media (anh .jpg/.png, clip .mp4, ghi am .wav) nam
# TRUC TIEP trong thu muc alerts/, cu hon keep_days ngay. KHONG
# bao gio xoa: file cua NGAY HOM NAY, file .json (history.json /
# activity.json), file khong phai media, thu muc con.
ALERT_MEDIA_EXTENSIONS = frozenset(
    {".jpg", ".jpeg", ".png", ".mp4", ".wav"})
ALERT_MEDIA_KEEP_DAYS_DEFAULT = 30


def cleanup_old_alert_media(alerts_dir="alerts", keep_days=30, now=None):
    """Xoa file media canh bao cu hon keep_days ngay trong
    alerts_dir. Tra ve so file da xoa (0 neu thu muc khong ton
    tai / khong co file cu). now: datetime hoac timestamp (de
    test); mac dinh thoi diem hien tai. Khong bao gio raise."""
    try:
        keep = int(keep_days)
    except Exception:
        keep = ALERT_MEDIA_KEEP_DAYS_DEFAULT
    keep = max(1, keep)
    try:
        if isinstance(now, datetime):
            now_ts = now.timestamp()
            today_str = now.strftime("%Y-%m-%d")
        elif now is not None:
            now_ts = float(now)
            today_str = time.strftime(
                "%Y-%m-%d", time.localtime(now_ts))
        else:
            now_ts = time.time()
            today_str = time.strftime("%Y-%m-%d", time.localtime(now_ts))
    except Exception:
        return 0
    cutoff_ts = now_ts - keep * 86400.0
    removed = 0
    try:
        entries = os.listdir(alerts_dir)
    except Exception:
        return 0
    for name in entries:
        path = os.path.join(alerts_dir, name)
        try:
            if not os.path.isfile(path):
                continue  # thu muc con — khong dong vao
            _, ext = os.path.splitext(name)
            if ext.lower() not in ALERT_MEDIA_EXTENSIONS:
                continue  # history.json / activity.json / .log / .txt
            mtime = os.path.getmtime(path)
            # Khong bao gio xoa file cua ngay hom nay (du cu may
            # gio di nua — bao hom nay phai xem lai duoc).
            if time.strftime("%Y-%m-%d",
                             time.localtime(mtime)) == today_str:
                continue
            if mtime < cutoff_ts:
                os.remove(path)
                removed += 1
        except Exception:
            continue
    return removed


def should_enhance_dark(mean_brightness, is_night, night_enhance=True,
                        dark_threshold=DARK_FRAME_MEAN):
    """True neu frame nen duoc tang sang truoc khi detect.
    mean_brightness: do sang trung binh cua frame (0-255).
    is_night: co dang trong khung gio dem khong.
    night_enhance: cau hinh cua nguoi dung (tat thi khong bao gio tang)."""
    try:
        if not night_enhance:
            return False
        if not is_night:
            return False
        return float(mean_brightness) < float(dark_threshold)
    except Exception:
        return False


def box_aspect(x1, y1, x2, y2):
    """Ti le rong/cao cua hop. Nguoi dung: cao > rong. Nguoi nam: rong > cao."""
    w = x2 - x1
    h = y2 - y1
    if h <= 0:
        return 0.0
    return w / h


def is_lying(x1, y1, x2, y2, threshold=FALL_ASPECT):
    return box_aspect(x1, y1, x2, y2) > threshold


def centre(x1, y1, x2, y2):
    return ((x1 + x2) // 2, (y1 + y2) // 2)


def is_valid_person_box(x1, y1, x2, y2, min_w=MIN_PERSON_W, min_h=MIN_PERSON_H):
    """Hop du lon de ket luan. Loai hop ti hon (qua xa / chi thay 1 goc).
    Chu y: nguoi nam that co chieu cao hop nho (~100 px) nhung rong lon,
    nen chi loc theo chieu nho nhat, khong loc rieng theo chieu cao."""
    return (x2 - x1) >= min_w and (y2 - y1) >= min_h


def should_run_detection(frame_index, frame_skip=FRAME_SKIP):
    """True neu frame nay den luot chay YOLO. Frame dem tu 0."""
    return frame_index % max(1, int(frame_skip)) == 0


# --- v22: FPS thich ung (tu giam tai khi may yeu) ---
# May yeu (i5-6440HQ) khong theo kip thi vong lap camera cham
# dan — FPS khung hinh (so frame doc duoc / giay) tut xuong.
# AdaptiveFps theo doi FPS trung binh cua 30 mau gan nhat:
# - FPS < nguong thap lien tuc 10 giay -> tang frame_skip 1 nac
#   (toi da 6) de nhe CPU; FPS hoi phuc thi ha dan ve gia tri
#   cau hinh (khong bao gio thap hon gia tri da nhap).
# - FPS o giua 2 nguong thi giu nguyen, reset dong ho dem.
# Ham thuan tuy de test headless (app dua self.fps vao moi frame).
ADAPTIVE_FPS_MAX_SKIP = 6
ADAPTIVE_FPS_LOW_SECONDS = 10.0
ADAPTIVE_FPS_HIGH_SECONDS = 30.0
ADAPTIVE_FPS_WINDOW = 30


class AdaptiveFps:
    """Dieu chinh frame_skip theo FPS khung hinh thuc te.

    update(fps, now) -> frame_skip hieu luc (co the doi). fps:
    so frame doc duoc / giay (app tinh san o vong lap camera).
    now: timestamp (time.time()). reset() bat dau phien moi."""

    def __init__(self, base_skip=3, max_skip=ADAPTIVE_FPS_MAX_SKIP,
                 low_threshold=5.0, high_threshold=12.0,
                 low_seconds=ADAPTIVE_FPS_LOW_SECONDS,
                 high_seconds=ADAPTIVE_FPS_HIGH_SECONDS,
                 window=ADAPTIVE_FPS_WINDOW):
        try:
            self.base_skip = max(1, int(base_skip))
        except Exception:
            self.base_skip = 3
        try:
            self.max_skip = max(self.base_skip, int(max_skip))
        except Exception:
            self.max_skip = ADAPTIVE_FPS_MAX_SKIP
        try:
            self.low_threshold = float(low_threshold)
        except Exception:
            self.low_threshold = 5.0
        try:
            self.high_threshold = float(high_threshold)
        except Exception:
            self.high_threshold = 12.0
        if self.high_threshold <= self.low_threshold:
            self.high_threshold = self.low_threshold + 1.0
        try:
            self.low_seconds = float(low_seconds)
        except Exception:
            self.low_seconds = ADAPTIVE_FPS_LOW_SECONDS
        try:
            self.high_seconds = float(high_seconds)
        except Exception:
            self.high_seconds = ADAPTIVE_FPS_HIGH_SECONDS
        try:
            self._window = max(1, int(window))
        except Exception:
            self._window = ADAPTIVE_FPS_WINDOW
        self._samples = deque(maxlen=self._window)
        self._skip = self.base_skip
        self._low_since = None
        self._high_since = None

    @property
    def effective_skip(self):
        """frame_skip hieu luc hien tai."""
        return self._skip

    @property
    def average_fps(self):
        """FPS trung binh cua cac mau trong cua so (None neu chua
        co mau nao)."""
        if not self._samples:
            return None
        return sum(f for _, f in self._samples) / len(self._samples)

    def update(self, fps, now):
        """Dua FPS vua do vao; tra ve frame_skip hieu luc."""
        try:
            fps = float(fps)
        except Exception:
            return self._skip
        if fps <= 0:
            return self._skip
        try:
            now = float(now)
        except Exception:
            return self._skip
        self._samples.append((now, fps))
        avg = self.average_fps
        if avg is None:
            return self._skip
        if avg < self.low_threshold:
            self._high_since = None
            if self._low_since is None:
                self._low_since = now
            elif (now - self._low_since >= self.low_seconds
                    and self._skip < self.max_skip):
                self._skip += 1
                self._low_since = None
        elif avg > self.high_threshold:
            self._low_since = None
            if self._high_since is None:
                self._high_since = now
            elif (now - self._high_since >= self.high_seconds
                    and self._skip > self.base_skip):
                self._skip -= 1
                self._high_since = None
        else:
            self._low_since = None
            self._high_since = None
        return self._skip

    def reset(self, base_skip=None):
        """Phien moi: xoa mau cu, ve frame_skip cau hinh."""
        if base_skip is not None:
            try:
                self.base_skip = max(1, int(base_skip))
            except Exception:
                pass
        self._samples.clear()
        self._skip = self.base_skip
        self._low_since = None
        self._high_since = None


def torso_angle_deg(shoulder, hip):
    """Goc cua duong vai-hong so voi phuong thang dung (do).
    shoulder, hip: (x, y) anh (y tang xuong duoi). 0 = dung thang,
    90 = nam ngang. Tra 0.0 neu 2 diem trung nhau."""
    vx = shoulder[0] - hip[0]
    vy = shoulder[1] - hip[1]  # vai o tren hong -> vy am khi dung
    length = math.hypot(vx, vy)
    if length == 0:
        return 0.0
    # cos(goc) = tich vo huong voi vector thang dung len (0, -1) = -vy / do dai
    cos_a = max(-1.0, min(1.0, -vy / length))
    return math.degrees(math.acos(cos_a))


def pose_is_lying(shoulder, hip, angle_threshold=POSE_LYING_ANGLE):
    """True neu tu the nam (than ngang). Tra None neu khong du diem."""
    if shoulder is None or hip is None:
        return None
    return torso_angle_deg(shoulder, hip) > angle_threshold


def fall_score(box_lying, pose_lying, pose_available):
    """Diem tin cay te nga: 0.0 / 0.5 / 1.0.
    - Co du lieu tu the (pose_available): can CA 2 tin hieu dong y (box
      nam + tu the nam) moi duoc 1.0. Chi 1 tin hieu thi 0.5 (nghi ngo).
    - Khong co tu the (MediaPipe loi / khong thay khop): dung box-only
      nhu ban cu, box nam -> 1.0."""
    if pose_available:
        if box_lying and pose_lying:
            return 1.0
        if box_lying or pose_lying:
            return 0.5
        return 0.0
    return 1.0 if box_lying else 0.0


def fall_candidate(box_lying, pose_lying=None):
    """Frame nay co phai ung vien te nga khong.
    pose_lying=None nghia la khong co du lieu tu the -> dung box-only."""
    return fall_score(box_lying, pose_lying, pose_lying is not None) >= 1.0


def is_inside_zone(cx, cy, frame_w, frame_h, zone=SAFE_ZONE):
    zx1 = int(frame_w * zone[0])
    zy1 = int(frame_h * zone[1])
    zx2 = int(frame_w * zone[2])
    zy2 = int(frame_h * zone[3])
    return zx1 <= cx <= zx2 and zy1 <= cy <= zy2


def distance(p1, p2):
    return math.sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2)


class DetectorState:
    """Theo doi 1 nguoi (hop YOLO lon nhat) qua cac frame. v3:
    - Chong bao nham: te nga can box nam + tu the nam (neu co MediaPipe),
      va can du so phieu trong cua so 5 frame (loc nhieu 1-2 frame).
    - Theo doi nguoi (tracking): tam nhay qua xa (>150 px) thi coi la
      nguoi khac -> reset dong ho; mat dau vai frame (<=15) thi GIU dong
      ho thay vi reset ngay (nguoi bi che khuat nhe / YOLO sot 1 frame).
    - Hop qua nho (khong du tin) thi bo qua frame do, khong reset.

    update(box, frame_w, frame_h, now, pose_lying=None) -> dict:
      box: (x1, y1, x2, y2) hoac None neu khong thay nguoi
      pose_lying: True/False neu co du lieu tu the, None neu khong co
      tra ve them: fall_score, smoothed_lying, valid_box, track_id,
              missed_frames (so voi ban cu).
    Khi khong thay nguoi qua TRACK_MISSED_GRACE frame lien tiep thi
    moi dong ho reset ve None / 0 (thay doi so voi v2: v2 reset ngay).
    """

    def __init__(self, fall_time=FALL_TIME, out_time=OUT_TIME,
                 inactivity_time=INACTIVITY_TIME,
                 move_threshold=MOVE_THRESHOLD,
                 vote_window=FALL_VOTE_WINDOW, vote_needed=FALL_VOTE_NEEDED,
                 missed_grace=TRACK_MISSED_GRACE,
                 long_lying_time=LONG_LYING_TIME, bed_zone=None,
                 safe_polygon=None, night_start=NIGHT_START,
                 night_end=NIGHT_END, night_out_time=NIGHT_OUT_TIME,
                 velocity_threshold=FALL_VELOCITY_THRESHOLD,
                 safe_zone=SAFE_ZONE, missing_zone_time=MISSING_ZONE_TIME):
        self.fall_time = fall_time
        self.out_time = out_time
        self.inactivity_time = inactivity_time
        self.move_threshold = move_threshold
        self.vote_window = vote_window
        self.vote_needed = vote_needed
        self.missed_grace = missed_grace
        self.missing_zone_time = missing_zone_time
        # --- v4.1: tam lam min (EMA) + xac nhan cu dong nhieu lan ---
        self._smooth_center = None   # tam sau EMA (float)
        self._move_ref = None        # tam lam min luc cu dong lan cuoi
        self._move_streak = 0        # so lan lien tiep tam min vuot nguong
        self._move_warmup = 0        # so frame EMA da am (chua chot moc)
        # --- v4.1: theo doi nguoi bien mat khoi khung hinh ---
        self._missing_since = None   # thoi diem bat dau khong thay nguoi
        self._last_seen_outside = False  # lan thay cuoi: nguoi o ngoai vung?
        self._last_seen_time = None
        self._ever_seen = False      # da tung thay nguoi lan nao chua
        # --- v4 ---
        self.long_lying_time = long_lying_time
        self.bed_zone = bed_zone
        self.safe_zone = tuple(safe_zone) if safe_zone else SAFE_ZONE
        self.safe_polygon = safe_polygon
        self.night_start = night_start
        self.night_end = night_end
        self.night_out_time = night_out_time
        self.velocity_threshold = velocity_threshold
        self._centre_history = deque(maxlen=64)  # (now, cy) de tinh van toc roi
        self._urgent_sent = False
        self.lying_start = None
        self.outside_start = None
        self.last_center = None
        self.last_move_time = None
        self._lying_votes = deque(maxlen=vote_window)
        self._missed = 0
        self.track_id = 0

    def mark_urgent_sent(self):
        """Danh dau da gui bao KHAN cho su kien te nga hien tai (chi gui
        1 lan / su kien). Tu reset khi nguoi dung day / su kien ket thuc."""
        self._urgent_sent = True

    def _fall_velocity(self, now, cy):
        """Van toc roi (px/giay, duong = tam tut xuong) trong cua so
        FALL_VELOCITY_WINDOW giay. Tra 0.0 neu chua du du lieu."""
        if len(self._centre_history) < 2:
            return 0.0
        target = now - FALL_VELOCITY_WINDOW
        old = None
        for t, y in self._centre_history:
            if t <= target:
                old = (t, y)
            else:
                break
        if old is None:
            old = self._centre_history[0]
        dt = now - old[0]
        if dt < 0.3:
            return 0.0
        return (cy - old[1]) / dt

    def reset(self):
        self.lying_start = None
        self.outside_start = None
        self.last_center = None
        self.last_move_time = None
        self._lying_votes.clear()
        self._missed = 0
        self._centre_history.clear()
        self._urgent_sent = False
        # v4.1
        self._smooth_center = None
        self._move_ref = None
        self._move_streak = 0
        self._move_warmup = 0
        self._missing_since = None
        self._last_seen_outside = False
        self._last_seen_time = None
        self._ever_seen = False

    def _no_person_state(self):
        return {
            "person_found": False, "lying": False, "outside": False,
            "inactive": False, "inactive_seconds": 0.0,
            "fall_seconds": 0.0, "outside_seconds": 0.0,
            "fall_score": 0.0, "smoothed_lying": False,
            "valid_box": False, "track_id": self.track_id,
            "missed_frames": self._missed,
            # v4
            "in_bed": False, "is_night": False,
            "out_time_effective": self.out_time,
            "fall_velocity": 0.0, "fast_fall": False,
            "long_lying": False, "long_lying_seconds": 0.0,
            "urgent_due": False,
            # v4.1: nguoi bien mat khoi khung hinh
            "missing_seconds": 0.0, "person_missing": False,
            "missing_outside": False, "missing_status": "",
        }

    def _missing_state(self, now, outside_seconds, inactive_seconds,
                       fall_seconds, is_night, out_time_eff):
        """Trang thai khi khong thay nguoi (box None): giu dong ho vung
        (neu dang o ngoai) hoac bat dau tinh roi vung (neu bien mat lau),
        khong reset im lang nhu v3/v4."""
        missing_seconds = (
            now - self._missing_since if self._missing_since is not None
            else 0.0)
        outside = bool(
            self.outside_start is not None
            and outside_seconds >= out_time_eff)
        st = self._no_person_state()
        st.update({
            "fall_seconds": fall_seconds,
            "outside_seconds": outside_seconds,
            "outside": outside,
            "inactive_seconds": inactive_seconds,
            "is_night": is_night,
            "out_time_effective": out_time_eff,
            "missing_seconds": missing_seconds,
            "person_missing": missing_seconds > 0,
            "missing_outside": bool(self._last_seen_outside),
            "missing_status": (
                "KHONG THAY NGUOI" if missing_seconds >= 2.0 else ""),
        })
        return st

    def update(self, box, frame_w, frame_h, now, pose_lying=None):
        if box is None:
            self._missed += 1
            if self._missing_since is None:
                self._missing_since = now
            missing_seconds = now - self._missing_since
            is_night = is_night_time(now, self.night_start, self.night_end)
            out_time_eff = self.night_out_time if is_night else self.out_time
            # v4.1: nguoi dang trong vung ma bien mat khoi khung hinh
            # qua MISSING_ZONE_TIME giay thi coi la da roi khoi vung
            # (di ra khoi phong). Chi ap dung khi da tung thay nguoi -
            # phong trong tu dau thi khong bao.
            if (self._ever_seen and not self._last_seen_outside
                    and self.outside_start is None
                    and missing_seconds >= self.missing_zone_time):
                self.outside_start = self._missing_since
            outside_seconds = (
                now - self.outside_start
                if self.outside_start is not None else 0.0)
            # v4.1 (sua loi falsy-zero): last_move_time == 0.0 van la
            # gia tri hop le, phai dung `is not None`.
            inactive_seconds = (
                now - self.last_move_time
                if self.last_move_time is not None else 0.0)
            fall_seconds = (
                now - self.lying_start
                if self.lying_start is not None else 0.0)
            if self._missed > self.missed_grace:
                if (self._ever_seen and
                        (self._last_seen_outside
                         or missing_seconds >= self.missing_zone_time)):
                    # "Che do ma" (ghost): nguoi da roi vung roi bien
                    # mat, hoac bien mat lau. GIU dong ho vung (de bao
                    # roi vung), chi xoa dong ho te nga / khong cu dong
                    # (khong thay nguoi thi khong ket luan 2 cai do).
                    # Khong tang track_id moi frame - chi 1 su kien.
                    self.lying_start = None
                    self.last_move_time = None
                    self._lying_votes.clear()
                    self._centre_history.clear()
                    self._urgent_sent = False
                    self._smooth_center = None
                    self._move_ref = None
                    self._move_streak = 0
                    self._move_warmup = 0
                    self.last_center = None
                    return self._missing_state(
                        now, outside_seconds, 0.0, 0.0,
                        is_night, out_time_eff)
                # Het grace ma chua du dieu kien bao roi vung: reset
                # nhu cu, NHUNG giu lai "dong ho bien mat" de lan sau
                # van tinh duoc du 10 giay bien mat (khong mat dau).
                saved_missing = self._missing_since
                saved_ever = self._ever_seen
                saved_outside_flag = self._last_seen_outside
                self.reset()
                self.track_id += 1
                self._missing_since = saved_missing
                self._ever_seen = saved_ever
                self._last_seen_outside = saved_outside_flag
                return self._missing_state(
                    now, 0.0, 0.0, 0.0, is_night, out_time_eff)
            # Trong thoi gian grace: giu nguyen dong ho, chi bao mat dau.
            return self._missing_state(
                now, outside_seconds, inactive_seconds, fall_seconds,
                is_night, out_time_eff)
        self._missed = 0
        self._missing_since = None
        self._ever_seen = True

        x1, y1, x2, y2 = box
        valid = is_valid_person_box(x1, y1, x2, y2)
        cx, cy = centre(x1, y1, x2, y2)

        # Doi nguoi (tam nhay qua xa) -> reset dong ho nhu gap nguoi moi.
        if self.last_center is not None and distance(
                (cx, cy), self.last_center) > TRACK_MAX_JUMP:
            self.lying_start = None
            self.outside_start = None
            self._lying_votes.clear()
            self.track_id += 1
            self.last_center = (cx, cy)
            self.last_move_time = now
            self._smooth_center = (float(cx), float(cy))
            self._move_ref = None  # am lai EMA roi moi chot moc (v4.1)
            self._move_streak = 0
            self._move_warmup = 1

        # --- v4.1: chong nhieu YOLO cho khong cu dong ---
        # Lam min tam bang EMA (alpha 0.1): nhieu +-30 px qua lai se
        # trung binh ve gan tam that (do lech EMA chi ~5 px), khong
        # reset dong ho. Chi khi tam DA LAM MIN di chuyen > nguong
        # lien tuc MOVE_CONFIRM_FRAMES lan cap nhat moi tinh la cu
        # dong that. Cu dong that 100 px: EMA tien toi vi tri moi sau
        # ~6 frame, xac nhan sau them 6 frame (~1,2 giay o toc do that).
        # Khong dung duong tat "nhay 1 frame > 75 px reset ngay": tam
        # tho lac xen ke +-30 px cung nhay toi 85 px giua 2 frame lien
        # tiep, duong tat do se bao nham. Moc tham chieu chi chot SAU
        # 20 frame am EMA va sau do
        # van troi rat cham theo tam lam min de luon o dung tam that.
        raw = (float(cx), float(cy))
        if self._smooth_center is None:
            self._smooth_center = raw
            self._move_ref = None
            if self.last_move_time is None:
                self.last_move_time = now
            self._move_streak = 0
            self._move_warmup = 1
        else:
            a = MOVE_EMA_ALPHA
            self._smooth_center = (
                self._smooth_center[0] + a * (raw[0] - self._smooth_center[0]),
                self._smooth_center[1] + a * (raw[1] - self._smooth_center[1]))
            if self._move_ref is None:
                # Dang am EMA: chua chot moc thi chua ket luan cu dong.
                self._move_warmup += 1
                if self._move_warmup >= MOVE_WARMUP_FRAMES:
                    self._move_ref = self._smooth_center
            else:
                # v4.1: moc troi rat cham theo tam lam min (xem hang so
                # MOVE_REF_FOLLOW_ALPHA) de moc luon o dung tam that.
                r = MOVE_REF_FOLLOW_ALPHA
                self._move_ref = (
                    self._move_ref[0] + r * (self._smooth_center[0] - self._move_ref[0]),
                    self._move_ref[1] + r * (self._smooth_center[1] - self._move_ref[1]))
                if distance(self._smooth_center, self._move_ref) > self.move_threshold:
                    self._move_streak += 1
                    if self._move_streak >= MOVE_CONFIRM_FRAMES:
                        self.last_move_time = now
                        self._move_ref = self._smooth_center
                        self._move_streak = 0
                else:
                    self._move_streak = 0
        self.last_center = (cx, cy)

        # v4.1 (sua loi falsy-zero): xem ghi chu o nhanh box None.
        inactive_seconds = (
            now - self.last_move_time
            if self.last_move_time is not None else 0.0)

        # --- v4: lich su tam de tinh van toc roi ---
        self._centre_history.append((now, cy))

        if not valid:
            # Hop khong du tin: khong cap nhat dong ho te nga / vung.
            return {
                "person_found": True,
                "lying": False, "outside": False,
                "inactive": inactive_seconds >= self.inactivity_time,
                "inactive_seconds": inactive_seconds,
                "fall_seconds": 0.0, "outside_seconds": 0.0,
                "fall_score": 0.0, "smoothed_lying": False,
                "valid_box": False, "track_id": self.track_id,
                "missed_frames": 0,
                "in_bed": False,
                "is_night": is_night_time(now, self.night_start, self.night_end),
                "out_time_effective": self.out_time,
                "fall_velocity": 0.0, "fast_fall": False,
                "long_lying": False, "long_lying_seconds": 0.0,
                "urgent_due": False,
                "missing_seconds": 0.0, "person_missing": False,
                "missing_outside": False, "missing_status": "",
            }

        # --- v4: vung giuong + ban dem ---
        in_bed = is_inside_bed(cx, cy, frame_w, frame_h, self.bed_zone)
        is_night = is_night_time(now, self.night_start, self.night_end)
        out_time_eff = self.night_out_time if is_night else self.out_time
        velocity = self._fall_velocity(now, cy)
        fast_fall = velocity > self.velocity_threshold

        # --- Te nga v3+v4: box + tu the, loc phieu; v4 them van toc roi ---
        # Ung vien neu: (box nam + tu the nam) theo v3, hoac box-only
        # khi khong co pose, hoac roi dot ngot (van toc lon) + box/tu the nam.
        # Khi chua du du lieu van toc (2 diem < 0,3 giay) thi van toc = 0
        # nen logic v3 van la fallback nhu cu.
        box_lying = is_lying(x1, y1, x2, y2)
        score = fall_score(box_lying, pose_lying, pose_lying is not None)
        candidate = score >= 1.0
        if fast_fall and (box_lying or pose_lying is True):
            candidate = True
        if in_bed:
            # Nam tren giuong la binh thuong -> khong tinh la te nga.
            candidate = False
            score = 0.0
        self._lying_votes.append(candidate)
        votes = list(self._lying_votes)
        if len(votes) < self.vote_needed:
            smoothed = all(votes) and len(votes) > 0
        else:
            smoothed = sum(votes) >= self.vote_needed

        if smoothed:
            if self.lying_start is None:
                self.lying_start = now
        else:
            self.lying_start = None
            self._urgent_sent = False  # het su kien te nga -> reset bao KHAN
        fall_seconds = now - self.lying_start if self.lying_start is not None else 0.0
        is_fall = smoothed and fall_seconds >= self.fall_time
        # --- v4: nam lau sau te = bao KHAN (1 lan / su kien) ---
        long_lying = bool(is_fall and fall_seconds >= self.long_lying_time)
        urgent_due = bool(long_lying and not self._urgent_sent)

        inside = is_inside_safe(cx, cy, frame_w, frame_h,
                                zone=self.safe_zone, polygon=self.safe_polygon)
        # v4.1: nho lan thay cuoi (trong / ngoai vung) de xu ly khi
        # nguoi bien mat khoi khung hinh o nhanh box None.
        self._last_seen_outside = not inside
        self._last_seen_time = now
        if not inside:
            if self.outside_start is None:
                self.outside_start = now
        else:
            self.outside_start = None
        outside_seconds = now - self.outside_start if self.outside_start is not None else 0.0

        return {
            "person_found": True,
            "lying": is_fall,
            "outside": (not inside) and outside_seconds >= out_time_eff,
            "inactive": inactive_seconds >= self.inactivity_time,
            "inactive_seconds": inactive_seconds,
            "fall_seconds": fall_seconds,
            "outside_seconds": outside_seconds,
            "fall_score": score,
            "smoothed_lying": smoothed,
            "valid_box": True,
            "track_id": self.track_id,
            "missed_frames": 0,
            # v4
            "in_bed": in_bed,
            "is_night": is_night,
            "out_time_effective": out_time_eff,
            "fall_velocity": velocity,
            "fast_fall": fast_fall,
            "long_lying": long_lying,
            "long_lying_seconds": fall_seconds if long_lying else 0.0,
            "urgent_due": urgent_due,
            # v4.1
            "missing_seconds": 0.0, "person_missing": False,
            "missing_outside": False, "missing_status": "",
        }


class AlertManager:
    """Quan ly gui canh bao: 3 lan / dot, cach 10 giay, lap lai sau 5 phut,
    dung khi nguoi nhan da xac nhan (ack).

    sender(text, photo_path, kind, track_id=None): ham gui that
        (Telegram). Neu None thi chi in ra log, khong gui di dau -
        dung cho test va khi chua cau hinh Telegram. Sender cu chi
        nhan 3 doi so van chay duoc (goi thu 4 doi so, neu TypeError
        thi goi lai 3 doi so).
    ack_check(kind, track_id=None) -> bool: tra True neu loai canh
        bao nay (cua nguoi nay) da duoc xac nhan. Ham cu chi nhan
        1 doi so van chay duoc (tuong tu).
    saver(frame, filename): luu anh. Neu None va frame la numpy array thi dung
        cv2.imwrite, neu khong co cv2 thi bo qua viec luu anh.
    beeper(): keu bip. Neu None thi bo qua (tranh loi tren Linux/Mac).
    clock / sleeper: cho phep test gia lap thoi gian ma khong phai cho that.
    async_repeat: True (mac dinh, app that) thi gui lap lai o thread rieng,
        khong chan vong lap camera. False thi gui dong bo, dung cho test.

    v15: trang thai gui / ack / leo thang theo (kind, track_id).
    Nguoi 2 te nga trong luc Nguoi 1 dang trong 5 phut cooldown
    van duoc gui dot rieng (3 lan, ack rieng, leo thang rieng).
    track_id=None la canh bao khong gan nguoi cu the (1 nguoi /
    che do cu) — hanh vi giong het v14.
    """

    def __init__(self, repeat=ALERT_REPEAT, interval=ALERT_INTERVAL,
                 cooldown=ALERT_COOLDOWN, sender=None, ack_check=None,
                 saver=None, beeper=None, clock=None, sleeper=None,
                 async_repeat=True, alerts_dir="alerts",
                 escalation_sender=None, escalation_minutes=ESCALATION_MINUTES):
        self.repeat = repeat
        self.interval = interval
        self.cooldown = cooldown
        self.sender = sender
        self.ack_check = ack_check
        self.saver = saver
        self.beeper = beeper
        self.clock = clock or time.time
        self.sleeper = sleeper or time.sleep
        self.async_repeat = async_repeat
        self.alerts_dir = alerts_dir
        # v15: moi trang thai key theo (kind, track_id) de 2 nguoi
        # khong lan nhau. track_id=None = canh bao khong gan nguoi.
        self.last_alert = {(k, None): 0.0 for k in
                           ("fall", "zone", "inactive", "urgent", "cry",
                            "help")}
        self._ack = {}
        self._lock = threading.Lock()
        os.makedirs(alerts_dir, exist_ok=True)
        # --- v4: leo thang 2 nguoi ---
        # escalation_sender(text, photo_path, kind, track_id=None):
        # gui cho nguoi thu 2 (second_chat_id). Chi gui 1 lan /
        # su kien, khi het escalation_minutes ma chua ai xac nhan
        # (ack).
        self.escalation_sender = escalation_sender
        self.escalation_minutes = escalation_minutes
        self._alert_started = {}   # (kind, track_id) -> thoi diem bat dau dot
        self._escalated = {}       # (kind, track_id) -> da leo thang chua

    @staticmethod
    def _key(kind, track_id=None):
        """Khoa trang thai: (kind, track_id). track_id=None = hanh
        vi cu (1 nguoi / khong gan nguoi)."""
        try:
            tid = int(track_id) if track_id is not None else None
        except Exception:
            tid = None
        return (str(kind), tid)

    def clear_track(self, track_id):
        """Xoa het trang thai canh bao cua 1 track (nguoi da roi
        khoi khung hinh lau / doi camera) de khong lan sang nguoi
        moi duoc gan lai id do."""
        if track_id is None:
            return
        with self._lock:
            for store in (self.last_alert, self._ack,
                          self._alert_started, self._escalated):
                for key in [k for k in store if k[1] == int(track_id)]:
                    store.pop(key, None)

    def clear_all_tracks(self):
        """Xoa het trang thai gan track (doi camera / dung giam sat),
        giu lai trang thai khong gan track (track_id=None)."""
        with self._lock:
            for store in (self.last_alert, self._ack,
                          self._alert_started, self._escalated):
                for key in [k for k in store if k[1] is not None]:
                    store.pop(key, None)

    # --- goi ham ngoai: tuong thich ham cu chi nhan 3/1 doi so ---
    def _call_sender(self, text, photo_path, kind, track_id):
        if self.sender is None:
            return
        if track_id is None:
            self.sender(text, photo_path, kind)
            return
        try:
            self.sender(text, photo_path, kind, track_id)
        except TypeError:
            # Sender cu (test / code ngoai) chi nhan 3 doi so.
            self.sender(text, photo_path, kind)

    def _call_escalation_sender(self, text, photo_path, kind, track_id):
        if self.escalation_sender is None:
            return
        if track_id is None:
            self.escalation_sender(text, photo_path, kind)
            return
        try:
            self.escalation_sender(text, photo_path, kind, track_id)
        except TypeError:
            self.escalation_sender(text, photo_path, kind)

    def _ack_checked(self, kind, track_id):
        """Hoi ack_check neu co (uu tien Telegram), neu khong thi
        dung co noi bo. Ham ack_check cu chi nhan 1 doi so van chay."""
        if self.ack_check is not None:
            if track_id is None:
                return bool(self.ack_check(kind))
            try:
                return bool(self.ack_check(kind, track_id))
            except TypeError:
                return bool(self.ack_check(kind))
        with self._lock:
            return bool(self._ack.get(self._key(kind, track_id), False))

    # --- ack (dung chung khi khong co telegram_alert) ---
    def is_acknowledged(self, kind, track_id=None):
        return self._ack_checked(kind, track_id)

    def set_ack(self, kind, track_id=None):
        with self._lock:
            self._ack[self._key(kind, track_id)] = True

    def clear_ack(self, kind, track_id=None):
        with self._lock:
            self._ack.pop(self._key(kind, track_id), None)
        # Su kien moi bat dau -> cho phep leo thang lai tu dau.
        self._escalated[self._key(kind, track_id)] = False

    # --- v4: leo thang cho nguoi thu 2 ---
    def escalation_due(self, kind, now=None, track_id=None):
        """True neu da het escalation_minutes ke tu khi bat dau dot canh
        bao ma chua ai xac nhan va chua leo thang lan nao cho su kien nay.
        Ham thuan tuy, khong gui gi - dung cho test va UI. v15: tinh
        rieng tung track (Nguoi 2 leo thang doc lap voi Nguoi 1)."""
        if self.escalation_sender is None:
            return False
        if self.is_acknowledged(kind, track_id):
            return False
        started = self._alert_started.get(self._key(kind, track_id))
        if started is None:
            return False
        if self._escalated.get(self._key(kind, track_id)):
            return False
        now = self.clock() if now is None else now
        return (now - started) >= self.escalation_minutes * 60.0

    def check_escalation(self, kind, text, photo_path=None, track_id=None):
        """Neu den luc leo thang thi gui cho nguoi thu 2 (1 lan) va
        tra True. Chua den luc / da ack / da leo thang -> False."""
        if not self.escalation_due(kind, track_id=track_id):
            return False
        self._escalated[self._key(kind, track_id)] = True
        try:
            self._call_escalation_sender(text, photo_path, kind, track_id)
        except Exception:
            pass
        return True

    # --- trigger ---
    def trigger(self, kind, text, frame=None, track_id=None):
        """Gui 1 dot canh bao. Tra True neu bat dau gui, False neu bi chan
        (da xac nhan, hoac chua het 5 phut ke tu dot truoc).
        v15: cooldown / ack tinh rieng tung track — Nguoi 2 te nga
        van duoc gui dot moi du Nguoi 1 dang trong cooldown."""
        now = self.clock()
        key = self._key(kind, track_id)
        if self.is_acknowledged(kind, track_id):
            return False
        if now - self.last_alert.get(key, 0.0) < self.cooldown:
            return False
        self.last_alert[key] = now
        self._alert_started[key] = now
        self._escalated[key] = False

        photo_path = None
        if frame is not None:
            stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(now))
            # Them phan tram giay de 2 dot lien tiep khong trung ten file.
            stamp = f"{stamp}_{int((now % 1) * 1000):03d}"
            # v15: ten anh them id track de 2 nguoi bao cung luc
            # khong ghi de len nhau.
            track_suffix = (f"_t{int(track_id)}"
                            if track_id is not None else "")
            photo_path = os.path.join(
                self.alerts_dir, f"{kind}{track_suffix}_{stamp}.jpg")
            if self.saver is not None:
                try:
                    self.saver(frame, photo_path)
                except Exception:
                    photo_path = None
            else:
                try:
                    import cv2
                    cv2.imwrite(photo_path, frame)
                except Exception:
                    photo_path = None

        if self.async_repeat:
            t = threading.Thread(target=self._repeat,
                                 args=(kind, text, photo_path, track_id),
                                 daemon=True)
            t.start()
        else:
            self._repeat(kind, text, photo_path, track_id)
        return True

    def _repeat(self, kind, text, photo_path, track_id=None):
        for i in range(1, self.repeat + 1):
            if self.is_acknowledged(kind, track_id):
                break
            if self.beeper is not None:
                try:
                    self.beeper()
                except Exception:
                    pass
            label = f"{text} (lan {i}/{self.repeat})"
            if self.sender is not None:
                try:
                    self._call_sender(label, photo_path, kind, track_id)
                except Exception:
                    pass
            if i < self.repeat:
                self.sleeper(self.interval)


class AlertHistory:
    """Lich su canh bao, luu vao alerts/history.json (toi da 200 muc).
    File loi / chua co -> tra danh sach rong, khong crash app."""

    def __init__(self, history_file="alerts/history.json", max_entries=200):
        self.history_file = history_file
        self.max_entries = max_entries
        os.makedirs(os.path.dirname(history_file) or ".", exist_ok=True)

    def load(self):
        try:
            with open(self.history_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def append(self, kind, text, photo_path=None, video_path=None, when=None):
        entry = {
            "time": when or time.strftime("%Y-%m-%d %H:%M:%S"),
            "kind": kind,
            "text": text,
            "photo": photo_path or "",
            "video": video_path or "",
        }
        entries = self.load()
        entries.append(entry)
        entries = entries[-self.max_entries:]
        try:
            with open(self.history_file, "w", encoding="utf-8") as f:
                json.dump(entries, f, indent=2, ensure_ascii=False)
        except Exception:
            pass
        return entry

    def recent(self, n=20):
        return self.load()[-n:]


class VideoClipRecorder:
    """Vong dem (ring buffer) giu CLIP_SECONDS giay video gan nhat.
    Khi co canh bao, ghi toan bo buffer ra file .mp4 (mp4v).
    Khong co OpenCV (lab test) thi add_frame van giu frame, save_clip
    tra False chu khong raise - app van chay binh thuong, chi khong
    co video."""

    def __init__(self, max_frames=CLIP_SECONDS * CLIP_FPS, fps=CLIP_FPS):
        self.max_frames = max_frames
        self.fps = fps
        self.buffer = deque(maxlen=max_frames)

    def add_frame(self, frame):
        try:
            self.buffer.append(frame.copy())
        except Exception:
            self.buffer.append(frame)

    def __len__(self):
        return len(self.buffer)

    def save_clip(self, path):
        """Ghi clip .mp4. Tra True neu ghi duoc file, False neu khong."""
        if not self.buffer:
            return False
        try:
            import cv2
        except Exception:
            return False
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            first = self.buffer[0]
            h, w = first.shape[:2]
            writer = cv2.VideoWriter(
                path, cv2.VideoWriter_fourcc(*"mp4v"), self.fps, (w, h))
            if not writer.isOpened():
                return False
            for frame in self.buffer:
                writer.write(frame)
            writer.release()
            return os.path.exists(path) and os.path.getsize(path) > 0
        except Exception:
            return False
