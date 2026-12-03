# onnx_detector.py — Detector nguoi bang ONNX Runtime (v12).
#
# Cung hop dong dau ra voi duong Torch (ultralytics YOLO) de app.py,
# bench.py va validate_dataset.py dung chung 1 giao dien:
#     detector.detect(frame, imgsz=640, conf=0.25)
#         -> list [(x1, y1, x2, y2, conf), ...] theo toa do pixel
#            cua frame goc (chi class person = 0).
#     detector.detect(frame, imgsz, conf, classes=(0, 14, 15, 16))
#         -> list [(x1, y1, x2, y2, conf, cls), ...] cho cac lop
#            yeu cau (v14: loc thu vat). Mac dinh classes=None nen
#            bench.py / validate_dataset.py khong doi hanh vi.
#
# - OnnxPersonDetector: chay yolov8n.onnx bang onnxruntime
#   (CPUExecutionProvider). Tien xu ly letterbox nhu ultralytics
#   export (giữ ti le, dem vao 0), giai ma output YOLOv8
#   (1, 84, 8400) = 4 toa do + 80 diem lop, loc class 0, NMS.
# - TorchPersonDetector: boc ultralytics YOLO, cung hop dong.
# - load_detector(backend): backend "onnx" ma thieu onnxruntime,
#   thieu file .onnx hoac file hong -> TU DONG ve Torch + ghi chu
#   (khong bao gio crash app). Backend "torch" ma thieu ultralytics
#   -> tra (None, "none", loi) de app bao loi nhe nhu cu.
#
# LUU Y GIAY PHEP (NEXT_LOOP.md §2.3, nhu export_onnx.py): xuat sang
# ONNX KHONG doi giay phep. YOLO Ultralytics la AGPL-3.0 — weights,
# kien truc, pipeline deu AGPL. Muon ban app dong thi mo source theo
# AGPL, hoac mua Enterprise License, hoac thay detector bang model
# Apache-2.0/MIT (EfficientDet-Lite0). Khong phai tu van phap ly.
import os

VALID_BACKENDS = ("torch", "onnx")
DEFAULT_TORCH_MODEL = "yolov8n.pt"
DEFAULT_ONNX_MODEL = "yolov8n.onnx"
NMS_IOU = 0.45


def normalize_backend(value):
    """Chi giu 'torch'/'onnx', bat ky gia tri nao khac -> 'torch'."""
    try:
        v = str(value or "torch").strip().lower()
    except Exception:
        return "torch"
    return v if v in VALID_BACKENDS else "torch"


def _iou(a, b):
    """IoU cua 2 hop (x1, y1, x2, y2)."""
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    w = max(0.0, x2 - x1)
    h = max(0.0, y2 - y1)
    inter = w * h
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def nms(boxes, scores, iou_thresh=NMS_IOU):
    """Non-maximum suppression thuan tuy. boxes: list (x1,y1,x2,y2),
    scores: list float. Tra list chi so giu lai (theo conf giam dan).
    Khong can numpy — chay duoc ca khi chi co onnxruntime."""
    order = sorted(range(len(boxes)), key=lambda i: scores[i],
                   reverse=True)
    keep = []
    for i in order:
        ok = True
        for j in keep:
            if _iou(boxes[i], boxes[j]) > iou_thresh:
                ok = False
                break
        if ok:
            keep.append(i)
    return keep


def _resize_nearest(frame, new_w, new_h):
    """Resize nearest-neighbour thuan numpy (du phong khi thieu cv2 —
    app chinh can cv2, nhung detector van chay duoc o muc co ban)."""
    import numpy as np
    h, w = frame.shape[:2]
    ys = (np.linspace(0, h - 1, new_h)).astype(int)
    xs = (np.linspace(0, w - 1, new_w)).astype(int)
    return frame[ys[:, None], xs]


def letterbox(frame, imgsz):
    """Resize giu ti le + dem (giong ultralytics letterbox, dem = 114).
    Tra (img_chw_float32, scale, pad_x, pad_y). Can numpy."""
    import numpy as np
    h, w = frame.shape[:2]
    scale = min(imgsz / w, imgsz / h)
    new_w, new_h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    try:
        import cv2
        resized = cv2.resize(frame, (new_w, new_h))
    except Exception:
        resized = _resize_nearest(frame, new_w, new_h)
    img = np.full((imgsz, imgsz, 3), 114, dtype=np.uint8)
    pad_x = (imgsz - new_w) // 2
    pad_y = (imgsz - new_h) // 2
    img[pad_y:pad_y + new_h, pad_x:pad_x + new_w] = resized
    # BGR -> RGB, CHW, /255, float32.
    img = img[:, :, ::-1].transpose(2, 0, 1).astype("float32") / 255.0
    return img, scale, pad_x, pad_y


def _decode_yolov8_output(out, frame_w, frame_h, imgsz, scale, pad_x,
                          pad_y, conf_thresh, classes=None):
    """Giai ma output YOLOv8 ONNX (1, 84, N): 4 toa do cx,cy,w,h +
    80 diem lop. Lay lop co diem CAO NHAT moi anchor (giong
    ultralytics: b.cls la argmax), loc conf, doi ve toa do frame goc.
    classes=None -> chi lay person (0), tra 5-tuple nhu cu.
    classes=(0, 14, 15, 16) -> lay ca lop do, tra 6-tuple
    (x1, y1, x2, y2, conf, cls). NMS chay RIENG tung lop: hop cho
    trung hop nguoi khong duoc xoa nhau — loc thu vat v14 can ca 2
    hop de tinh IoU (NMS chung 1 nhom se xoa mat 1 trong 2)."""
    import numpy as np
    arr = np.asarray(out)
    if arr.ndim == 3:
        arr = arr[0]  # (84, N)
    if arr.ndim != 2 or arr.shape[0] < 5:
        return []
    arr = arr.transpose(1, 0)  # (N, 84)
    wanted = None if classes is None else set(int(c) for c in classes)
    class_scores = arr[:, 4:]
    best_cls = np.argmax(class_scores, axis=1)
    best_score = class_scores[np.arange(arr.shape[0]), best_cls]
    cands = []  # (hop, diem, lop)
    for i in range(arr.shape[0]):
        cls = int(best_cls[i])
        if wanted is None:
            if cls != 0:
                continue
        elif cls not in wanted:
            continue
        s = float(best_score[i])
        if s < conf_thresh:
            continue
        cx, cy, bw, bh = (float(v) for v in arr[i, :4])
        x1 = (cx - bw / 2 - pad_x) / scale
        y1 = (cy - bh / 2 - pad_y) / scale
        x2 = (cx + bw / 2 - pad_x) / scale
        y2 = (cy + bh / 2 - pad_y) / scale
        # Kep vao trong frame.
        x1 = max(0.0, min(float(frame_w), x1))
        y1 = max(0.0, min(float(frame_h), y1))
        x2 = max(0.0, min(float(frame_w), x2))
        y2 = max(0.0, min(float(frame_h), y2))
        if x2 - x1 < 2 or y2 - y1 < 2:
            continue
        cands.append(((x1, y1, x2, y2), s, cls))
    if not cands:
        return []
    out = []
    by_cls = {}
    for box, s, cls in cands:
        by_cls.setdefault(cls, []).append((box, s))
    for cls, items in by_cls.items():
        kept = nms([b for b, _ in items], [s for _, s in items])
        for i in kept:
            (x1, y1, x2, y2), s = items[i]
            base = (int(round(x1)), int(round(y1)),
                    int(round(x2)), int(round(y2)), float(s))
            out.append(base if classes is None else base + (cls,))
    return out


class OnnxPersonDetector:
    """Detector nguoi bang ONNX Runtime. session co the truyen vao
    (de test mock) hoac tu nap tu model_path."""

    backend = "onnx"

    def __init__(self, session, model_path=DEFAULT_ONNX_MODEL):
        self.session = session
        self.model_path = model_path
        self.input_name = session.get_inputs()[0].name

    def detect(self, frame, imgsz=640, conf=0.25, classes=None):
        """Tra list hop (x1, y1, x2, y2, conf) theo pixel cua frame
        goc khi classes=None (chi person, nhu cu). Khi truyen classes
        (vi du (0, 14, 15, 16)) thi tra 6-tuple (..., cls) cho cac lop
        do — app dung de loc thu vat (v14). Loi thi tra [] (khong
        raise — app van chay)."""
        try:
            if frame is None or getattr(frame, "shape", None) is None:
                return []
            h, w = frame.shape[:2]
            img, scale, pad_x, pad_y = letterbox(frame, int(imgsz))
            out = self.session.run(
                None, {self.input_name: img[None, :, :, :]})
            if not out:
                return []
            return _decode_yolov8_output(
                out[0], w, h, int(imgsz), scale, pad_x, pad_y,
                float(conf), classes=classes)
        except Exception:
            return []

    def __repr__(self):
        return f"OnnxPersonDetector({self.model_path})"


class TorchPersonDetector:
    """Boc ultralytics YOLO ve cung hop dong .detect() nhu ONNX."""

    backend = "torch"

    def __init__(self, model, model_path=DEFAULT_TORCH_MODEL):
        self.model = model
        self.model_path = model_path

    def detect(self, frame, imgsz=640, conf=0.25, classes=None):
        """Cung hop dong nhu OnnxPersonDetector.detect: classes=None
        -> 5-tuple person-only; truyen classes -> 6-tuple (..., cls)."""
        try:
            if frame is None:
                return []
            wanted = None if classes is None else set(
                int(c) for c in classes)
            results = self.model(frame, imgsz=int(imgsz),
                                 conf=float(conf), verbose=False)
            boxes = []
            for r in results:
                for b in r.boxes:
                    cls = int(b.cls[0])
                    if wanted is None:
                        if cls != 0:
                            continue
                    elif cls not in wanted:
                        continue
                    x1, y1, x2, y2 = map(int, b.xyxy[0])
                    item = (x1, y1, x2, y2, float(b.conf[0]))
                    boxes.append(item if classes is None
                                 else item + (cls,))
            return boxes
        except Exception:
            return []

    def __repr__(self):
        return f"TorchPersonDetector({self.model_path})"


def load_onnx_detector(model_path=DEFAULT_ONNX_MODEL, session=None):
    """Nap detector ONNX. Tra (detector|None, loi|None).
    session truyen vao thi dung luon (de test); khong thi tu nap
    bang onnxruntime (can file .onnx + thu vien)."""
    if session is None:
        if not os.path.exists(model_path):
            return None, (f"khong thay {model_path} — chay "
                          "python export_onnx.py de xuat tu yolov8n.pt")
        try:
            import onnxruntime as ort
        except Exception:
            return None, ("thieu onnxruntime — chay: "
                          "pip install onnxruntime (xem requirements.txt)")
        try:
            session = ort.InferenceSession(
                model_path, providers=["CPUExecutionProvider"])
        except Exception as e:
            return None, f"khong nap duoc {model_path}: {e}"
    try:
        det = OnnxPersonDetector(session, model_path)
        # Chay thu 1 lan de phat hien file hong ngay luc nap.
        # Dung dung kich thuoc input ma model khai bao (file xuat
        # dynamic=False co shape co dinh, vi du 1x3x640x640 — chay
        # dummy 64x64 se bi tu choi du file khong hong).
        import numpy as np
        shape = list(det.session.get_inputs()[0].shape or [])
        h = int(shape[2]) if len(shape) > 2 and shape[2] else 640
        w = int(shape[3]) if len(shape) > 3 and shape[3] else 640
        dummy = np.zeros((1, 3, h, w), dtype=np.float32)
        det.session.run(None, {det.input_name: dummy})
    except Exception as e:
        return None, f"file {model_path} hong hoac khong chay duoc: {e}"
    return det, None


def load_torch_detector(model_path=DEFAULT_TORCH_MODEL, model=None):
    """Nap detector Torch (ultralytics YOLO). Tra (detector|None,
    loi|None). model truyen vao thi dung luon (de test)."""
    if model is None:
        try:
            from ultralytics import YOLO
        except Exception:
            return None, ("thieu ultralytics — chay: "
                          "pip install ultralytics")
        try:
            model = YOLO(model_path)  # lan dau chay tu tai ve (~6 MB)
        except Exception as e:
            return None, f"khong nap duoc {model_path}: {e}"
    return TorchPersonDetector(model, model_path), None


def load_detector(backend="torch", torch_path=DEFAULT_TORCH_MODEL,
                  onnx_path=DEFAULT_ONNX_MODEL):
    """Nap detector theo backend cau hinh.
    Tra (detector|None, backend_thuc_te, ghi_chu):
    - "onnx": thu ONNX truoc; loi -> tu ve Torch (ghi chu noi ro ly
      do), Torch cung loi -> (None, "none", loi).
    - "torch": chi thu Torch.
    - backend la -> coi nhu "torch"."""
    backend = normalize_backend(backend)
    if backend == "onnx":
        det, err = load_onnx_detector(onnx_path)
        if det is not None:
            return det, "onnx", ""
        det2, err2 = load_torch_detector(torch_path)
        if det2 is not None:
            note = (f"ONNX loi ({err}) — tam dung Torch thay. "
                    "Chay python export_onnx.py roi doi detector_backend "
                    "sang onnx de thu lai.")
            return det2, "torch", note
        return None, "none", f"ONNX loi ({err}); Torch loi ({err2})"
    det, err = load_torch_detector(torch_path)
    if det is not None:
        return det, "torch", ""
    return None, "none", err or "khong nap duoc detector"
