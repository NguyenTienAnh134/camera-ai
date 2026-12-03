# cameras.py — Camera AI v10: nhieu camera (USB webcam + camera IP RTSP).
#
# 1 app giam sat toi da 4 camera: moi camera co ten, nguon (chi so USB
# hoac URL RTSP), trang thai bat/tat, va vung an toan / vung giuong
# RIENG (theo doi te nga / ra khoi vung / khong cu dong rieng tung
# camera — xem TEST_REPORT_v10.md).
#
# CPU cua user (i5-6440HQ) khong chay noi 4 YOLO song song, nen app
# chi giam sat TRUC TIEP camera dang chon; cac camera khac o che do
# cho (khong mo capture, khong ton CPU), chuyen qua la giam sat ngay.
# Module nay thuan tuy (khong Tkinter), test duoc headless; chi mo
# cv2 khi that su mo / kiem tra ket noi, thieu cv2 thi bao loi nhe
# chu khong crash.
import logging

try:
    import cv2
except Exception:
    cv2 = None

log = logging.getLogger("camera-ai")

MAX_CAMERAS = 4
DEFAULT_SAFE_ZONE = [0.15, 0.20, 0.85, 0.95]
DEFAULT_CAMERA_NAME = "Camera 1"


def _clean_chat_id(value):
    """Chat Telegram rieng cua camera (v23): chi so (co the am
    cho nhom, vd -1001234567890). Rong / khong phai so -> '' (dung
    chat chinh). Khong bao gio raise."""
    try:
        text = str(value or "").strip()
    except Exception:
        return ""
    if not text:
        return ""
    if text.startswith("-"):
        digits = text[1:]
    else:
        digits = text
    if digits and digits.isdigit():
        return text
    return ""


def is_valid_chat_id(text):
    """Hop le de nhap o hop thoai them camera (v23): rong (dung
    chat chinh) hoac so nguyen (co the am cho nhom)."""
    try:
        text = str(text or "").strip()
    except Exception:
        return False
    if not text:
        return True
    if text.startswith("-"):
        text = text[1:]
    return bool(text) and text.isdigit()


def camera_chat_id(camera):
    """Chat Telegram rieng cua 1 camera, '' neu khong dat."""
    try:
        return _clean_chat_id((camera or {}).get("telegram_chat_id"))
    except Exception:
        return ""


def _clean_zone(value):
    """Vung an toan chu nhat: 4 so 0-1, sai thi ve mac dinh."""
    try:
        z = [float(x) for x in value]
        if len(z) == 4 and all(0.0 <= v <= 1.0 for v in z):
            return z
    except Exception:
        pass
    return list(DEFAULT_SAFE_ZONE)


def _clean_polygon(value):
    """Polygon: danh sach >= 3 diem [x, y] 0-1, sai thi []."""
    try:
        pts = []
        for p in value or []:
            x, y = float(p[0]), float(p[1])
            pts.append([max(0.0, min(1.0, x)), max(0.0, min(1.0, y))])
        return pts if len(pts) >= 3 else []
    except Exception:
        return []


def _clean_bed(value):
    """Vung giuong: chu nhat 4 so hoac polygon >= 3 diem, sai thi []."""
    try:
        if value and len(value) == 4 and all(
                isinstance(v, (int, float)) for v in value):
            return [max(0.0, min(1.0, float(v))) for v in value]
        return _clean_polygon(value)
    except Exception:
        return []


def _clean_source(cam_type, source):
    """Chuan hoa nguon: USB -> int >= 0 (chap nhan '0', '1');
    RTSP -> chuoi bat dau rtsp:// hoac rtmp://. Sai thi None."""
    if cam_type == "usb":
        if isinstance(source, bool):
            return None
        try:
            text = str(source).strip()
            idx = int(text)
        except Exception:
            return None
        if idx >= 0 and str(idx) == text:
            return idx
        return None
    # rtsp
    try:
        url = str(source or "").strip()
    except Exception:
        return None
    if url.startswith(("rtsp://", "rtmp://")):
        return url
    return None


def parse_camera(entry, index=0):
    """Chuan hoa 1 muc camera trong config. Tra ve dict day du hoac
    None neu muc loi (app se bo qua muc do, ghi log — fix (a) v10).
    index: vi tri trong danh sach (dung de dat ten mac dinh)."""
    if not isinstance(entry, dict):
        return None
    raw_type = str(entry.get("type", "usb") or "usb").strip().lower()
    if raw_type in ("usb", "webcam"):
        cam_type = "usb"
    elif raw_type in ("rtsp", "rtmp", "ip"):
        cam_type = "rtsp"
    else:
        return None
    source = _clean_source(cam_type, entry.get("source"))
    if source is None:
        return None
    name = str(entry.get("name") or "").strip()
    if not name:
        name = f"Camera {index + 1}"
    name = name[:30]
    return {
        "name": name,
        "type": cam_type,
        "source": source,
        "enabled": bool(entry.get("enabled", True)),
        # v23: chat Telegram rieng (rong = dung chat chinh).
        # Muc cu khong co khoa nay -> _clean_chat_id tra ''.
        "telegram_chat_id": _clean_chat_id(
            entry.get("telegram_chat_id")),
        "safe_zone": _clean_zone(entry.get("safe_zone")),
        "safe_zone_polygon": _clean_polygon(
            entry.get("safe_zone_polygon")),
        "bed_zone": _clean_bed(entry.get("bed_zone")),
    }


def migrate_legacy_config(cfg):
    """Chuyen cau hinh 1 camera cu (khoa safe_zone... toan cuc)
    thanh 1 camera trong danh sach moi."""
    cfg = cfg or {}
    return {
        "name": DEFAULT_CAMERA_NAME,
        "type": "usb",
        "source": 0,
        "enabled": True,
        "telegram_chat_id": "",
        "safe_zone": _clean_zone(cfg.get("safe_zone")),
        "safe_zone_polygon": _clean_polygon(
            cfg.get("safe_zone_polygon")),
        "bed_zone": _clean_bed(cfg.get("bed_zone")),
    }


def normalize_cameras(raw, legacy=None):
    """Chuan hoa danh sach camera tu config.
    - raw None / khong phai list -> chuyen tu cau hinh cu (1 camera).
    - Muc loi thi bo qua + ghi log (khong crash app).
    - Toi da MAX_CAMERAS camera; neu khong con muc hop le nao thi
      ve 1 camera USB mac dinh (app luon co camera de mo)."""
    legacy = legacy or {}
    if not isinstance(raw, list):
        return [migrate_legacy_config(legacy)]
    out = []
    for i, entry in enumerate(raw):
        cam = parse_camera(entry, i)
        if cam is None:
            log.warning("Bo qua muc camera loi o vi tri %d: %r", i, entry)
            continue
        out.append(cam)
        if len(out) >= MAX_CAMERAS:
            if len(raw) > MAX_CAMERAS:
                log.warning("Chi dung toi da %d camera, bo cac camera "
                            "thua", MAX_CAMERAS)
            break
    if not out:
        return [migrate_legacy_config(legacy)]
    return out


def alert_prefix(camera, multi=False):
    """Tien to '[Ten] ' gan truoc text canh bao.
    Camera 1 mac dinh duy nhat thi tra '' (giu nguyen text cu, khong
    lam phien nguoi dung 1 camera). Camera co ten rieng hoac khi co
    nhieu camera thi luon gan ten de biet canh bao tu phong nao."""
    name = ""
    try:
        name = str((camera or {}).get("name") or "").strip()
    except Exception:
        name = ""
    if not name:
        name = DEFAULT_CAMERA_NAME
    if not multi and name == DEFAULT_CAMERA_NAME:
        return ""
    return f"[{name}] "


def open_capture(camera):
    """Mo capture cho 1 camera (USB: VideoCapture(index) 640x480;
    RTSP: VideoCapture(url), giam bo dem de do tre). Tra ve capture
    da mo hoac None neu mo loi / thieu cv2 (khong raise)."""
    if cv2 is None:
        return None
    try:
        cam_type = (camera or {}).get("type", "usb")
        source = (camera or {}).get("source")
        if cam_type == "rtsp":
            cap = cv2.VideoCapture(str(source))
            try:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:
                pass
        else:
            cap = cv2.VideoCapture(int(source))
            try:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            except Exception:
                pass
        if cap is not None and cap.isOpened():
            return cap
        try:
            if cap is not None:
                cap.release()
        except Exception:
            pass
    except Exception as e:
        log.warning("Khong mo duoc camera %r: %s", camera, e)
    return None


def test_connection(camera):
    """Thu ket noi 1 camera: mo + doc 1 khung hinh roi dong ngay.
    Tra ve (ok, thong_bao_tieng_Viet). Dung cho nut 'Kiem tra ket
    noi' o hop thoai them camera."""
    if cv2 is None:
        return (False, "Thiếu OpenCV — chạy: pip install -r "
                       "requirements.txt")
    cap = open_capture(camera)
    if cap is None:
        name = (camera or {}).get("name", "")
        if (camera or {}).get("type") == "rtsp":
            return (False, f"Không mở được camera '{name}' — kiểm tra "
                           "URL RTSP, tài khoản/mật khẩu và mạng LAN.")
        return (False, f"Không mở được camera '{name}' — kiểm tra "
                       "webcam / camera USB đã cắm chưa.")
    try:
        import time
        ok, frame = False, None
        for _ in range(20):  # RTSP can 1-2 giay moi co frame dau
            ok, frame = cap.read()
            if ok and frame is not None:
                break
            time.sleep(0.1)
        if ok and frame is not None:
            return (True, "Kết nối OK — đã đọc được 1 khung hình.")
        return (False, "Mở được nhưng không đọc được hình — kiểm tra "
                       "mạng / URL RTSP.")
    except Exception as e:
        return (False, f"Lỗi khi kiểm tra kết nối: {e}")
    finally:
        try:
            cap.release()
        except Exception:
            pass


class CameraSource:
    """Lop vo 1 nguon camera: mo / doc / mo lai / dong.
    Loi chi tra False, khong bao gio raise — camera IP chet khong
    duoc phep lam crash app (watchdog v7 se bao rieng).
    Vong lap _worker_loop cua app.py la 'frame-grabber thread' cua
    camera dang chon; cac camera khac khong co CameraSource dang mo
    (che do cho, khong ton CPU)."""

    def __init__(self, camera):
        self.camera = dict(camera or {})
        self.cap = None
        self.fail_count = 0
        self.last_error = ""

    @property
    def name(self):
        return str(self.camera.get("name") or DEFAULT_CAMERA_NAME)

    def open(self):
        """Mo nguon. Tra True neu mo duoc."""
        self.release()
        self.cap = open_capture(self.camera)
        if self.cap is None:
            self.last_error = "Không mở được camera"
            return False
        self.fail_count = 0
        self.last_error = ""
        return True

    def is_open(self):
        try:
            return self.cap is not None and self.cap.isOpened()
        except Exception:
            return False

    def read(self):
        """Doc 1 frame. Tra (True, frame) hoac (False, None)."""
        if self.cap is None:
            return (False, None)
        try:
            ok, frame = self.cap.read()
        except Exception:
            self.fail_count += 1
            return (False, None)
        if not ok or frame is None:
            self.fail_count += 1
            return (False, None)
        self.fail_count = 0
        return (True, frame)

    def release(self):
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

    def reopen(self):
        """Dong roi mo lai (dung khi mat ket noi)."""
        return self.open()
