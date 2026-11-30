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
                 missed_grace=TRACK_MISSED_GRACE):
        self.fall_time = fall_time
        self.out_time = out_time
        self.inactivity_time = inactivity_time
        self.move_threshold = move_threshold
        self.vote_window = vote_window
        self.vote_needed = vote_needed
        self.missed_grace = missed_grace
        self.lying_start = None
        self.outside_start = None
        self.last_center = None
        self.last_move_time = None
        self._lying_votes = deque(maxlen=vote_window)
        self._missed = 0
        self.track_id = 0

    def reset(self):
        self.lying_start = None
        self.outside_start = None
        self.last_center = None
        self.last_move_time = None
        self._lying_votes.clear()
        self._missed = 0

    def _no_person_state(self):
        return {
            "person_found": False, "lying": False, "outside": False,
            "inactive": False, "inactive_seconds": 0.0,
            "fall_seconds": 0.0, "outside_seconds": 0.0,
            "fall_score": 0.0, "smoothed_lying": False,
            "valid_box": False, "track_id": self.track_id,
            "missed_frames": self._missed,
        }

    def update(self, box, frame_w, frame_h, now, pose_lying=None):
        if box is None:
            self._missed += 1
            if self._missed > self.missed_grace:
                self.reset()
                self.track_id += 1
                return self._no_person_state()
            # Trong thoi gian grace: giu nguyen dong ho, chi bao mat dau.
            st = self._no_person_state()
            st["fall_seconds"] = (
                now - self.lying_start if self.lying_start is not None else 0.0)
            st["outside_seconds"] = (
                now - self.outside_start if self.outside_start is not None else 0.0)
            st["inactive_seconds"] = (
                now - self.last_move_time if self.last_move_time else 0.0)
            return st
        self._missed = 0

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

        if self.last_center is None:
            self.last_center = (cx, cy)
            self.last_move_time = now
        elif distance((cx, cy), self.last_center) > self.move_threshold:
            self.last_center = (cx, cy)
            self.last_move_time = now

        inactive_seconds = now - self.last_move_time if self.last_move_time else 0.0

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
            }

        # --- Te nga v3: box + tu the, loc phieu ---
        box_lying = is_lying(x1, y1, x2, y2)
        score = fall_score(box_lying, pose_lying, pose_lying is not None)
        candidate = score >= 1.0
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
        fall_seconds = now - self.lying_start if self.lying_start is not None else 0.0

        inside = is_inside_zone(cx, cy, frame_w, frame_h)
        if not inside:
            if self.outside_start is None:
                self.outside_start = now
        else:
            self.outside_start = None
        outside_seconds = now - self.outside_start if self.outside_start is not None else 0.0

        return {
            "person_found": True,
            "lying": smoothed and fall_seconds >= self.fall_time,
            "outside": (not inside) and outside_seconds >= self.out_time,
            "inactive": inactive_seconds >= self.inactivity_time,
            "inactive_seconds": inactive_seconds,
            "fall_seconds": fall_seconds,
            "outside_seconds": outside_seconds,
            "fall_score": score,
            "smoothed_lying": smoothed,
            "valid_box": True,
            "track_id": self.track_id,
            "missed_frames": 0,
        }


class AlertManager:
    """Quan ly gui canh bao: 3 lan / dot, cach 10 giay, lap lai sau 5 phut,
    dung khi nguoi nhan da xac nhan (ack).

    sender(text, photo_path, kind): ham gui that (Telegram). Neu None thi chi
        in ra log, khong gui di dau - dung cho test va khi chua cau hinh Telegram.
    ack_check(kind) -> bool: tra True neu loai canh bao nay da duoc xac nhan.
    saver(frame, filename): luu anh. Neu None va frame la numpy array thi dung
        cv2.imwrite, neu khong co cv2 thi bo qua viec luu anh.
    beeper(): keu bip. Neu None thi bo qua (tranh loi tren Linux/Mac).
    clock / sleeper: cho phep test gia lap thoi gian ma khong phai cho that.
    async_repeat: True (mac dinh, app that) thi gui lap lai o thread rieng,
        khong chan vong lap camera. False thi gui dong bo, dung cho test.
    """

    def __init__(self, repeat=ALERT_REPEAT, interval=ALERT_INTERVAL,
                 cooldown=ALERT_COOLDOWN, sender=None, ack_check=None,
                 saver=None, beeper=None, clock=None, sleeper=None,
                 async_repeat=True, alerts_dir="alerts"):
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
        self.last_alert = {"fall": 0.0, "zone": 0.0, "inactive": 0.0}
        self._ack = {"fall": False, "zone": False, "inactive": False}
        self._lock = threading.Lock()
        os.makedirs(alerts_dir, exist_ok=True)

    # --- ack (dung chung khi khong co telegram_alert) ---
    def is_acknowledged(self, kind):
        if self.ack_check is not None:
            return bool(self.ack_check(kind))
        with self._lock:
            return bool(self._ack.get(kind, False))

    def set_ack(self, kind):
        with self._lock:
            self._ack[kind] = True

    def clear_ack(self, kind):
        with self._lock:
            self._ack[kind] = False

    # --- trigger ---
    def trigger(self, kind, text, frame=None):
        """Gui 1 dot canh bao. Tra True neu bat dau gui, False neu bi chan
        (da xac nhan, hoac chua het 5 phut ke tu dot truoc)."""
        now = self.clock()
        if self.is_acknowledged(kind):
            return False
        if now - self.last_alert.get(kind, 0.0) < self.cooldown:
            return False
        self.last_alert[kind] = now

        photo_path = None
        if frame is not None:
            stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(now))
            # Them phan tram giay de 2 dot lien tiep khong trung ten file.
            stamp = f"{stamp}_{int((now % 1) * 1000):03d}"
            photo_path = os.path.join(self.alerts_dir, f"{kind}_{stamp}.jpg")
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
            t = threading.Thread(target=self._repeat, args=(kind, text, photo_path),
                                 daemon=True)
            t.start()
        else:
            self._repeat(kind, text, photo_path)
        return True

    def _repeat(self, kind, text, photo_path):
        for i in range(1, self.repeat + 1):
            if self.is_acknowledged(kind):
                break
            if self.beeper is not None:
                try:
                    self.beeper()
                except Exception:
                    pass
            label = f"{text} (lan {i}/{self.repeat})"
            if self.sender is not None:
                try:
                    self.sender(label, photo_path, kind)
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
