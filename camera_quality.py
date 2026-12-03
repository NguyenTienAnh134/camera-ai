# camera_quality.py — Kiem tra chat luong khung hinh camera (v22).
#
# Van de goc: hau het bao nham / bo sot te nga den tu camera dat
# sai cho — ong kinh mo, phong toi, nguoi trong hinh qua nho
# (camera xa qua) hoac qua lon (camera gan qua). Module nay cho
# nguoi dung tu kiem tra trong 3 giay va goi y cach sua, thay vi
# phai doan mo.
#
# Ham thuan tuy, test duoc headless. Chi can numpy (da co trong
# requirements.txt); KHONG can OpenCV — Laplacian tinh bang dich
# mang numpy de chay duoc ca tren may chua cai opencv. Thieu
# numpy thi cac ham do tra None (khong bao gio raise).
import numpy as np

# Nguong do mo (phuong sai Laplacian — anh cang net thi cang cao):
# < 50 = mo, 50-99 = hoi mo, >= 100 = tot. Anh tu nhien net
# thuong 100-1000+; anh mo han (mat net) thuong < 20.
BLUR_SHARP_MIN = 100.0
BLUR_BLURRY_MAX = 50.0
# Nguong do sang trung binh (0-255): < 40 = toi, > 220 = qua sang.
BRIGHT_DARK_MAX = 40.0
BRIGHT_BRIGHT_MIN = 220.0
# Kich thuoc nguoi (chieu cao hop / chieu cao khung hinh):
# < 8% = qua xa, > 80% = qua gan. Dat camera cach 2-3m, thay
# toan than thi hop nguoi thuong 30-70% chieu cao khung.
PERSON_TOO_FAR = 0.08
PERSON_TOO_NEAR = 0.80


def _to_gray(frame):
    """Frame (BGR / xam, numpy array) -> anh xam float64.
    Tra None neu khong phai array / khong doc duoc."""
    if np is None:
        return None
    try:
        arr = np.asarray(frame)
    except Exception:
        return None
    try:
        if arr.ndim == 2:
            return arr.astype(np.float64)
        if arr.ndim == 3 and arr.shape[2] >= 3:
            # OpenCV: BGR — trong so chuan cho do sang.
            return (0.114 * arr[:, :, 0] + 0.587 * arr[:, :, 1]
                    + 0.299 * arr[:, :, 2])
    except Exception:
        return None
    return None


def blur_score(frame):
    """Do mo cua frame: phuong sai cua Laplacian (cang cao cang net).
    Tra float, hoac None neu khong do duoc (thieu numpy / frame loi).
    Khong can cv2: Laplacian 3x3 tinh bang dich mang numpy."""
    gray = _to_gray(frame)
    if gray is None or gray.shape[0] < 3 or gray.shape[1] < 3:
        return None
    try:
        padded = np.pad(gray, 1, mode="edge")
        lap = (padded[:-2, 1:-1] + padded[2:, 1:-1]
               + padded[1:-1, :-2] + padded[1:-1, 2:]
               - 4.0 * padded[1:-1, 1:-1])
        return float(np.var(lap))
    except Exception:
        return None


def brightness_score(frame):
    """Do sang trung binh cua frame (0-255). Tra float, hoac None
    neu khong do duoc."""
    gray = _to_gray(frame)
    if gray is None or gray.size == 0:
        return None
    try:
        return float(np.mean(gray))
    except Exception:
        return None


def blur_label(score):
    """Nhan tieng Viet cho diem do mo."""
    if score is None:
        return "không đo được"
    if score < BLUR_BLURRY_MAX:
        return "mờ"
    if score < BLUR_SHARP_MIN:
        return "hơi mờ"
    return "tốt"


def brightness_label(score):
    """Nhan tieng Viet cho diem do sang."""
    if score is None:
        return "không đo được"
    if score < BRIGHT_DARK_MAX:
        return "tối"
    if score > BRIGHT_BRIGHT_MIN:
        return "quá sáng"
    return "tốt"


def person_size_guidance(box, frame_w, frame_h):
    """Danh gia kich thuoc nguoi trong hinh tu hop lon nhat:
    "quá xa" (hop < 8% chieu cao khung), "quá gần" (> 80%),
    "tốt". box=None (khong thay nguoi) -> None."""
    if box is None:
        return None
    try:
        x1, y1, x2, y2 = (float(v) for v in box[:4])
        h = y2 - y1
        frame_h = float(frame_h)
        if frame_h <= 0:
            return None
        ratio = h / frame_h
    except Exception:
        return None
    if ratio < PERSON_TOO_FAR:
        return "quá xa"
    if ratio > PERSON_TOO_NEAR:
        return "quá gần"
    return "tốt"


def _build_report(blur, bright, size):
    """Ghep bao cao tu 3 diem da do: dict co issues / advice /
    summary (1 dong ghi log) / text (hien hop thoai)."""
    issues = []
    advice = []
    if blur is not None and blur < BLUR_BLURRY_MAX:
        issues.append("mờ")
        advice.append("Lau ống kính camera / lấy nét lại")
    elif blur is not None and blur < BLUR_SHARP_MIN:
        issues.append("hơi mờ")
        advice.append("Lau ống kính camera")
    if bright is not None and bright < BRIGHT_DARK_MAX:
        issues.append("tối")
        advice.append("Bật thêm đèn trong phòng")
    elif bright is not None and bright > BRIGHT_BRIGHT_MIN:
        issues.append("quá sáng")
        advice.append("Tránh để camera đối diện cửa sổ / đèn mạnh")
    if size == "quá xa":
        issues.append("người quá nhỏ")
        advice.append("Đặt camera gần hơn (cách 2-3m, thấy toàn thân)")
    elif size == "quá gần":
        issues.append("người quá lớn")
        advice.append("Đặt camera xa hơn (cách 2-3m, thấy toàn thân)")
    if size is None:
        issues.append("không thấy người")
        advice.append("Đứng vào khung hình rồi kiểm tra lại")
    ok = not issues
    summary = ("tốt" if ok else ", ".join(issues))
    lines = [
        "Độ mờ: %s (%s)" % (
            ("%.0f" % blur) if blur is not None else "—",
            blur_label(blur)),
        "Độ sáng: %s (%s)" % (
            ("%.0f" % bright) if bright is not None else "—",
            brightness_label(bright)),
        "Kích thước người: %s" % (size if size is not None
                                  else "không thấy người"),
        "",
    ]
    if ok:
        lines.append("✅ Chất lượng camera tốt — không cần chỉnh gì.")
    else:
        lines.append("⚠️ Cần chỉnh:")
        for tip in advice:
            lines.append("• " + tip)
    return {
        "blur": blur,
        "blur_label": blur_label(blur),
        "brightness": bright,
        "brightness_label": brightness_label(bright),
        "size": size,
        "issues": issues,
        "advice": advice,
        "ok": ok,
        "summary": summary,
        "text": "\n".join(lines),
    }


def assess_frame(frame, person_box=None, frame_w=640, frame_h=480):
    """Bao cao chat luong cho 1 frame. person_box: hop nguoi lon
    nhat (x1, y1, x2, y2) hoac None."""
    blur = blur_score(frame)
    bright = brightness_score(frame)
    size = person_size_guidance(person_box, frame_w, frame_h)
    return _build_report(blur, bright, size)


def assess_frames(frames, person_box=None, frame_w=640, frame_h=480):
    """Bao cao chat luong trung binh tren nhieu frame (nut kiem
    tra lay mau 3 giay). Frame loi / khong do duoc thi bo qua.
    Khong co frame do duoc -> bao cao 'khong do duoc'."""
    blurs = []
    brights = []
    for frame in frames or []:
        b = blur_score(frame)
        if b is not None:
            blurs.append(b)
        br = brightness_score(frame)
        if br is not None:
            brights.append(br)
    blur = (sum(blurs) / len(blurs)) if blurs else None
    bright = (sum(brights) / len(brights)) if brights else None
    size = person_size_guidance(person_box, frame_w, frame_h)
    return _build_report(blur, bright, size)


# --- v22: goi y dat camera trong luc giam sat ---
# Neu hop nguoi lon nhat giu "qua xa" hoac "qua gan" lien tuc
# 60 giay thi app hien goi y 1 lan / phien / huong (khong spam).
# Ve "tot" hoac khong thay nguoi thi an goi y + tinh lai dong ho.
# May trang thai thuan tuy de test headless (app chi goi update()
# moi frame roi doc ket qua de an/hien nhan).
PLACEMENT_HOLD_SECONDS = 60.0
_PLACEMENT_DIRECTIONS = {"quá xa": "xa", "quá gần": "gần"}


class PlacementHintTracker:
    """May trang thai goi y dat camera.

    update(guidance, now) -> "xa" / "gần" (huong dang hien) hoac
    None (khong hien). guidance la ket qua cua
    person_size_guidance: "quá xa" / "quá gần" / "tốt" / None.
    reset() bat dau phien moi (duoc hien lai ca 2 huong)."""

    def __init__(self, hold_seconds=PLACEMENT_HOLD_SECONDS):
        try:
            self.hold_seconds = float(hold_seconds)
        except Exception:
            self.hold_seconds = PLACEMENT_HOLD_SECONDS
        self._direction = None   # huong dang bi (chua du thoi gian)
        self._since = None       # thoi diem huong do bat dau
        self._current = None     # huong dang hien
        self._shown = set()      # huong da hien trong phien nay

    def update(self, guidance, now):
        direction = _PLACEMENT_DIRECTIONS.get(guidance)
        if direction is None:
            # Tot / khong thay nguoi: an goi y, tinh lai dong ho.
            self._direction = None
            self._since = None
            self._current = None
            return None
        try:
            now = float(now)
        except Exception:
            return self._current
        if direction != self._direction:
            # Huong moi: an goi y cu (neu co), bat dong ho moi.
            self._direction = direction
            self._since = now
            self._current = None
            return None
        if (self._current is None and direction not in self._shown
                and self._since is not None
                and now - self._since >= self.hold_seconds):
            self._shown.add(direction)
            self._current = direction
        return self._current

    def reset(self):
        """Phien giam sat moi: duoc hien lai ca 2 huong."""
        self._direction = None
        self._since = None
        self._current = None
        self._shown = set()
