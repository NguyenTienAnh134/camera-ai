# calibration.py — Logic thuan tuy cho wizard hieu chinh camera (v6).
#
# Khong phu thuoc Tkinter / webcam / YOLO: chi tinh toan tu cac hop
# nguoi (x1, y1, x2, y2) da do duoc. app.py dung module nay de hien
# wizard 3 buoc; test headless dung truc tiep cac ham o day.
#
# Y tuong (NEXT_LOOP.md §4.1): moi nha dat camera khac nhau (cao/thap,
# xa/gan) nen goc than "dung" va chieu cao hop chuan khac nhau. Wizard
# do 2 moc trong 1 phut:
#   Buoc 1 — dung thang 10 giay: lay tam + chieu cao hop trung vi.
#   Buoc 2 — nam tren giuong/ghe 5 giay: lay hop nam lam vung giuong.
#   Buoc 3 — goi y vung an toan tu vung nguoi da di chuyen + bien.
# Ket qua luu vao config.json (khoa "calibration"), khong doi logic
# te nga (nguong FALL_TIME / goc Pose 60 do giu nguyen).
import math
import time

# Bien mo rong vung an toan goi y quanh vung nguoi da di chuyen
# (ti le khung hinh). 0.15 ~ 96 px tren anh 640 px.
SAFE_MARGIN = 0.15
# Bien mo rong vung giuong quanh hop nam (ti le khung hinh).
BED_MARGIN = 0.05
# Vung an toan goi y toi thieu (neu nguoi dung gan nhu dung yen):
# rong 0.5 x cao 0.6 khung hinh, de vung khong be xiu.
MIN_SAFE_W = 0.50
MIN_SAFE_H = 0.60
# So mau toi thieu moi buoc moi tinh la do duoc.
MIN_SAMPLES = 3


def _median(values):
    """Trung vi (khong can numpy). Tra None neu rong."""
    vals = sorted(values)
    n = len(vals)
    if n == 0:
        return None
    mid = n // 2
    if n % 2:
        return float(vals[mid])
    return (float(vals[mid - 1]) + float(vals[mid])) / 2.0


def _clamp01(v):
    return max(0.0, min(1.0, float(v)))


def box_centre(box):
    """Tam hop (x, y) dang pixel."""
    x1, y1, x2, y2 = box
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def median_box(boxes):
    """Hop trung vi tu nhieu hop: trung vi tung toa do.
    Tra None neu < MIN_SAMPLES hop hop le."""
    good = [b for b in boxes
            if b is not None and len(b) == 4 and b[2] > b[0] and b[3] > b[1]]
    if len(good) < MIN_SAMPLES:
        return None
    return tuple(_median([b[i] for b in good]) for i in range(4))


def standing_baseline(boxes):
    """Buoc 1: tu cac hop dung thang, tra dict chuan.
    {"centre": (cx, cy), "height": h, "width": w, "box": (...)}
    Tra None neu khong du mau."""
    med = median_box(boxes)
    if med is None:
        return None
    x1, y1, x2, y2 = med
    return {
        "centre": box_centre(med),
        "height": float(y2 - y1),
        "width": float(x2 - x1),
        "box": tuple(float(v) for v in med),
    }


def suggest_safe_zone(boxes, frame_w=640, frame_h=480):
    """Buoc 3: goi y vung an toan (toa do tuong doi 0-1) tu cac hop
    nguoi da thu duoc (ca buoc dung + buoc nam): khung bao cua toan
    bo hop + bien SAFE_MARGIN, dam bao kich thuoc toi thieu.
    Tra None neu < MIN_SAMPLES hop."""
    good = [b for b in boxes
            if b is not None and len(b) == 4 and b[2] > b[0] and b[3] > b[1]]
    if len(good) < MIN_SAMPLES:
        return None
    x1 = min(b[0] for b in good) / frame_w - SAFE_MARGIN
    y1 = min(b[1] for b in good) / frame_h - SAFE_MARGIN
    x2 = max(b[2] for b in good) / frame_w + SAFE_MARGIN
    y2 = max(b[3] for b in good) / frame_h + SAFE_MARGIN
    # Mo rong ve kich thuoc toi thieu, giu tam.
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    if x2 - x1 < MIN_SAFE_W:
        x1, x2 = cx - MIN_SAFE_W / 2.0, cx + MIN_SAFE_W / 2.0
    if y2 - y1 < MIN_SAFE_H:
        y1, y2 = cy - MIN_SAFE_H / 2.0, cy + MIN_SAFE_H / 2.0
    return [_clamp01(x1), _clamp01(y1), _clamp01(x2), _clamp01(y2)]


def suggest_bed_zone(lying_box, frame_w=640, frame_h=480):
    """Buoc 2: goi y vung giuong (toa do tuong doi 0-1, dang chu
    nhat [x1, y1, x2, y2]) tu hop nam do duoc + bien BED_MARGIN.
    Tra None neu hop khong hop le."""
    if lying_box is None or len(lying_box) != 4:
        return None
    x1, y1, x2, y2 = (float(v) for v in lying_box)
    if x2 <= x1 or y2 <= y1:
        return None
    return [
        _clamp01(x1 / frame_w - BED_MARGIN),
        _clamp01(y1 / frame_h - BED_MARGIN),
        _clamp01(x2 / frame_w + BED_MARGIN),
        _clamp01(y2 / frame_h + BED_MARGIN),
    ]


def build_calibration(standing_boxes, lying_boxes, frame_w=640, frame_h=480,
                      when=None):
    """Gop 2 buoc do thanh 1 ban hieu chinh day du.
    Tra dict san sang luu vao config["calibration"], hoac None neu
    ca 2 buoc deu khong du mau (nguoi dung bo qua het)."""
    standing = standing_baseline(standing_boxes)
    lying_med = median_box(lying_boxes)
    bed = suggest_bed_zone(lying_med, frame_w, frame_h) if lying_med else None
    all_boxes = [b for b in (standing_boxes or []) + (lying_boxes or [])
                 if b is not None]
    safe = suggest_safe_zone(all_boxes, frame_w, frame_h)
    if standing is None and safe is None and bed is None:
        return None
    return {
        "done": True,
        "when": when or time.strftime("%Y-%m-%d %H:%M:%S"),
        "frame": [int(frame_w), int(frame_h)],
        "standing_centre": (list(standing["centre"])
                            if standing else None),
        "standing_height": (standing["height"] if standing else None),
        "standing_width": (standing["width"] if standing else None),
        "suggested_safe_zone": safe,
        "suggested_bed_zone": bed,
    }


def apply_calibration(calibration, config):
    """Ap dung ban hieu chinh vao config (tra config moi, khong sua
    config goc). Chi ghi de safe_zone / bed_zone khi co goi y hop le;
    luon luu khoa "calibration" + "calibration_done": True.
    Config cu (khong co calibration) van chay binh thuong."""
    cfg = dict(config or {})
    if not calibration:
        return cfg
    safe = calibration.get("suggested_safe_zone")
    if safe and len(safe) == 4:
        try:
            cfg["safe_zone"] = [float(v) for v in safe]
            cfg["safe_zone_polygon"] = []  # vung chu nhat moi thay polygon cu
        except Exception:
            pass
    bed = calibration.get("suggested_bed_zone")
    if bed and len(bed) == 4:
        try:
            cfg["bed_zone"] = [float(v) for v in bed]
        except Exception:
            pass
    cfg["calibration"] = dict(calibration)
    cfg["calibration_done"] = True
    return cfg


def calibration_summary(calibration):
    """1 dong tieng Viet tom tat hieu chinh de hien trong app/log."""
    if not calibration:
        return "Chưa hiệu chỉnh camera"
    parts = []
    h = calibration.get("standing_height")
    if h:
        parts.append(f"cao người đứng ~{h:.0f}px")
    if calibration.get("suggested_safe_zone"):
        parts.append("đã gợi ý vùng an toàn")
    if calibration.get("suggested_bed_zone"):
        parts.append("đã gợi ý vùng giường")
    when = calibration.get("when", "")
    base = ", ".join(parts) if parts else "đã lưu"
    return f"Đã hiệu chỉnh camera ({base})" + (f" lúc {when}" if when else "")
