# validate_dataset.py — Kiem chung te nga tren dataset chuan (v6).
#
# Chay DUNG pipeline cua app (DetectorState.update, khong shortcut),
# quyet dinh THEO CLIP (NEXT_LOOP.md §1.3): 1 clip duoc tinh la app
# bao te neu DetectorState bao te BAT KY luc nao trong clip.
# Do theo frame se lam specificity phinh len gia tao — khong lam.
#
# Chay:
#   python validate_dataset.py --synthetic 20
#       (khong can dataset, khong can YOLO/cv2: sinh clip gia tu hop)
#   python validate_dataset.py GMDCSA-24 --fps 30
#       (doc Subject*/Fall/*.mp4 + Subject*/ADL/*.mp4; can cv2+YOLO)
#   python validate_dataset.py URFD --fps 30
#       (doc fall-*/ + adl-*/: thu muc anh RGB camera 0)
#   python validate_dataset.py data/ --labels labels.csv
#       (labels.csv: clip,label  — label fall hoac adl)
#   python validate_dataset.py GMDCSA-24 --backend onnx --fps 30
#       (v12: do backend ONNX roi so voi Torch; can onnxruntime +
#       yolov8n.onnx — chay python export_onnx.py truoc. Ket qua
#       in them ms/frame moi clip de so toc do 2 backend.)
#   python validate_dataset.py GMDCSA-24 --backend torch --fps 30
#       (v12: do backend Torch de so sanh — chay 2 lan, 1 lan moi
#       backend, roi so sensitivity / bao nham / ms/frame.)
#
# Tai dataset (KHONG tu tai trong script nay):
#   GMDCSA-24 v2.1 (~2 GB, 160 clip, CC BY 4.0):
#     https://doi.org/10.5281/zenodo.13354453
#     repo: https://github.com/ekramalam/GMDCSA24-A-Dataset-for-Human-Fall-Detection-in-Videos
#   URFD (~5 GB, 70 clip): http://fenix.ur.edu.pl/~mkepski/ds/uf.html
#     (neu link chet, thu fenix.univ.rzeszow.pl hoac
#      https://paperswithcode.com/dataset/urfd-dataset)
#   Chi dung anh RGB camera 0 cua URFD (app chi co 1 webcam RGB).
#
# Khoa nguong TRUOC KHI do (fall_time=3.0, goc Pose 60 do, phieu 3/5,
# van toc roi 120 px/s); khong chinh nguong de so dep tren cung tap.
# Muc tieu thuc te (NEXT_LOOP.md §1): Sensitivity >= 90%,
# ti le bao nham theo clip <= 10%.
import argparse
import csv
import json
import os
import random
import sys
import time

from camera_ai_core import DetectorState

# --- Sinh clip gia (khong can video that) ---
# Moi "clip" la chuoi hop (x1, y1, x2, y2) hoac None, 30 fps.
# Nguoi dung 100x200 tam (320, 240); nguoi nam 200x100 tam (320, 320).
FPS_DEFAULT = 30


def _stand(cx=320, cy=240, w=100, h=200):
    return (cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2)


def _lie(cx=320, cy=320, w=200, h=100):
    return (cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2)


def synthetic_clip(kind, seconds=6, fps=FPS_DEFAULT, seed=0):
    """Sinh 1 clip gia. kind:
    - "fall": dung 2 giay -> nam yen den het clip (phai bao te).
    - "adl_walk": dung, di qua lai cham trong vung (khong bao).
    - "adl_pickup": dung -> cui/nga tam 1 giay -> dung lai (khong bao).
    - "adl_sleep": nam yen tren giuong tu dau (nam chu dong; neu co
      bed_zone thi khong bao — o day khong dat bed_zone nen hop nam
      keo dai se bao te: day la ca kho co y de do bao nham).
    Tra list hop (hoac None) dai seconds*fps."""
    rng = random.Random(seed)
    n = int(seconds * fps)
    boxes = []
    if kind == "fall":
        for i in range(n):
            boxes.append(_stand() if i < 2 * fps else _lie())
    elif kind == "adl_walk":
        for i in range(n):
            cx = 320 + int(60 * (i / fps % 4 - 2) / 2)
            boxes.append(_stand(cx=cx))
    elif kind == "adl_pickup":
        for i in range(n):
            if 2 * fps <= i < 3 * fps:
                boxes.append(_lie(cx=320, cy=300))
            else:
                boxes.append(_stand())
    elif kind == "adl_sleep":
        for i in range(n):
            boxes.append(_lie())
    else:
        raise ValueError(f"loai clip gia khong biet: {kind}")
    # Nhieu YOLO nho +-5 px (khong du gay reset EMA).
    out = []
    for b in boxes:
        if b is None:
            out.append(None)
        else:
            out.append(tuple(v + rng.randint(-5, 5) for v in b))
    return out


def score_clip(detector, boxes, fps=FPS_DEFAULT, pose_lying=None):
    """Chay DetectorState het 1 clip, tra (bao_te: bool, thoi_diem_bao).
    now la thoi gian trong clip (frame_index/fps), khong phai wall-clock.
    pose_lying: True/False/None — None = box-only (khi khong co Pose)."""
    detector.reset()
    for i, box in enumerate(boxes):
        now = i / fps
        st = detector.update(box, 640, 480, 1000.0 + now,
                             pose_lying=pose_lying)
        if st.get("lying"):
            return True, now
    return False, None


def compute_metrics(results):
    """results: list {"clip": str, "label": "fall"/"adl", "predicted": bool,
    "delay": float|None}. Tra dict 4 so + danh sach bao nham."""
    tp = sum(1 for r in results if r["label"] == "fall" and r["predicted"])
    fn = sum(1 for r in results if r["label"] == "fall" and not r["predicted"])
    fp = sum(1 for r in results if r["label"] == "adl" and r["predicted"])
    tn = sum(1 for r in results if r["label"] == "adl" and not r["predicted"])
    total = tp + fn + fp + tn
    total_hours = sum(r.get("duration_s", 6.0) for r in results
                      if r["label"] == "adl") / 3600.0
    return {
        "clips": total, "TP": tp, "FN": fn, "FP": fp, "TN": tn,
        "sensitivity": tp / (tp + fn) if tp + fn else None,
        "specificity": tn / (tn + fp) if tn + fp else None,
        "precision": tp / (tp + fp) if tp + fp else None,
        "false_alarm_rate": fp / (tn + fp) if tn + fp else None,
        "false_alarms_per_hour": (fp / total_hours if total_hours > 0
                                  else None),
        "false_alarm_clips": [r["clip"] for r in results
                              if r["label"] == "adl" and r["predicted"]],
        "missed_clips": [r["clip"] for r in results
                         if r["label"] == "fall" and not r["predicted"]],
    }


def print_metrics(m):
    def pct(v):
        return f"{v * 100:5.1f}%" if v is not None else "  n/a "
    print(f"Clip: {m['clips']}  (TP={m['TP']} FN={m['FN']} "
          f"FP={m['FP']} TN={m['TN']})")
    print(f"Sensitivity (bat duoc te that):      {pct(m['sensitivity'])}  (muc >= 90%)")
    print(f"Specificity (dung sinh hoat):        {pct(m['specificity'])}  (muc >= 90%)")
    print(f"Precision (bao te nao dung):         {pct(m['precision'])}  (muc >= 80%)")
    print(f"Ti le bao nham theo clip:            {pct(m['false_alarm_rate'])}  (muc <= 10%)")
    fah = m["false_alarms_per_hour"]
    print(f"Bao nham / gio video sinh hoat:      {fah:.1f}" if fah is not None
          else "Bao nham / gio video sinh hoat:      n/a")
    print(f"Clip bao nham: {m['false_alarm_clips'] or 'khong co'}")
    print(f"Clip bo sot te: {m['missed_clips'] or 'khong co'}")
    ok = ((m["sensitivity"] or 0) >= 0.90
          and (m["false_alarm_rate"] or 1) <= 0.10)
    print("KET LUAN:", "DAT muc tieu" if ok else "CHUA DAT muc tieu "
          "(xem NEXT_LOOP.md §1.4 de sua nguong — chi sua tren nua tap A, "
          "do chot tren nua tap B)")


# --- Doc dataset that ---
def discover_clips(folder):
    """Tim clip trong thu muc dataset, tra list (duong_dan, label).
    Nhan dang: GMDCSA-24 (Subject*/Fall|ADL/*.mp4), URFD (fall-*/,
    adl-*/ thu muc anh), chung (fall|adl/*.mp4), ten file chua
    'fall'/'adl'. Thu muc anh URFD tra duong dan thu muc."""
    found = []
    for root, dirs, files in os.walk(folder):
        base = os.path.basename(root).lower()
        parent = os.path.basename(os.path.dirname(root)).lower()
        label = None
        if base in ("fall",) or base.startswith("fall-") or "fall" in parent:
            label = "fall"
        elif base in ("adl",) or base.startswith("adl-") or "adl" in parent:
            label = "adl"
        for name in sorted(files):
            low = name.lower()
            lab = label
            if lab is None:
                if "fall" in low:
                    lab = "fall"
                elif "adl" in low:
                    lab = "adl"
                else:
                    continue
            if low.endswith(".mp4") or low.endswith(".avi"):
                found.append((os.path.join(root, name), lab))
        # Thu muc anh URFD: nhieu .jpg/.png, khong co mp4.
        imgs = [f for f in files if f.lower().endswith((".jpg", ".png"))]
        if imgs and label is not None:
            found.append((root, label))
    # Bo trung (thu muc anh vua duoc them vua co mp4 thi giu mp4).
    seen = set()
    out = []
    for path, lab in found:
        key = (path, lab)
        if key not in seen:
            seen.add(key)
            out.append((path, lab))
    return sorted(out)


def _detect_boxes(detector_or_model, frame, imgsz=640, conf=0.25):
    """Chay detector tren 1 frame, tra hop person lon nhat
    (x1, y1, x2, y2) hoac None. Nhan ca detector v12 (co .detect)
    va model YOLO ultralytics cu (goi truc tiep) de ham doc clip
    cu van chay duoc."""
    from camera_ai_core import is_valid_person_box
    if detector_or_model is None:
        return None
    if hasattr(detector_or_model, "detect"):
        boxes = detector_or_model.detect(frame, imgsz=int(imgsz),
                                         conf=float(conf))
        best, best_area = None, 0
        for b in boxes or []:
            x1, y1, x2, y2 = int(b[0]), int(b[1]), int(b[2]), int(b[3])
            if not is_valid_person_box(x1, y1, x2, y2):
                continue
            area = (x2 - x1) * (y2 - y1)
            if area > best_area:
                best_area, best = area, (x1, y1, x2, y2)
        return best
    # Model YOLO ultralytics cu (khong co .detect).
    results = detector_or_model(frame, imgsz=int(imgsz),
                                conf=float(conf), verbose=False)
    best, best_area = None, 0
    for r in results:
        for b in r.boxes:
            if int(b.cls[0]) != 0:
                continue
            x1, y1, x2, y2 = map(int, b.xyxy[0])
            if not is_valid_person_box(x1, y1, x2, y2):
                continue
            area = (x2 - x1) * (y2 - y1)
            if area > best_area:
                best_area, best = area, (x1, y1, x2, y2)
    return best


def _read_video_boxes(path, fps, model, pose_fn, frame_skip=3,
                      detector=None, imgsz=640, conf=0.25):
    """Doc clip that, chay detector moi frame_skip frame,
    tra (boxes, duration_s, detect_ms_per_frame). Can cv2 + detector;
    thieu thi raise RuntimeError voi huong dan ro rang (khong tu doan
    box). detector (v12, co .detect) uu tien hon model YOLO cu.
    detect_ms_per_frame = thoi gian detect trung binh moi frame detect
    (de so toc do Torch vs ONNX); None neu khong detect frame nao."""
    try:
        import cv2
    except Exception:
        raise RuntimeError(
            "can OpenCV de doc video that (pip install opencv-python)")
    src = detector if detector is not None else model
    if src is None:
        raise RuntimeError(
            "can detector de detect video that (backend torch: "
            "pip install ultralytics; backend onnx: pip install "
            "onnxruntime + chay python export_onnx.py)")
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError(f"khong mo duoc clip: {path}")
    from camera_ai_core import should_run_detection
    boxes, last_box, idx = [], None, 0
    detect_s, detect_n = 0.0, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.resize(frame, (640, 480))
        if should_run_detection(idx, frame_skip):
            try:
                t = time.perf_counter()
                found = _detect_boxes(src, frame, imgsz, conf)
                detect_s += time.perf_counter() - t
                detect_n += 1
                if found is not None:
                    last_box = found
            except Exception:
                pass
        boxes.append(last_box)
        idx += 1
    cap.release()
    ms = (detect_s / detect_n * 1000.0) if detect_n else None
    return boxes, idx / fps if fps else 0.0, ms


def _read_image_dir_boxes(path, fps, model, frame_skip=3,
                          detector=None, imgsz=640, conf=0.25):
    """Doc thu muc anh URFD (sap xep theo ten file), nhu _read_video_boxes.
    Tra (boxes, duration_s, detect_ms_per_frame)."""
    try:
        import cv2
    except Exception:
        raise RuntimeError(
            "can OpenCV de doc anh URFD (pip install opencv-python)")
    src = detector if detector is not None else model
    if src is None:
        raise RuntimeError("can detector de detect anh URFD "
                           "(xem _read_video_boxes)")
    names = sorted(f for f in os.listdir(path)
                   if f.lower().endswith((".jpg", ".png")))
    if not names:
        return [], 0.0, None
    from camera_ai_core import should_run_detection
    boxes, last_box = [], None
    detect_s, detect_n = 0.0, 0
    for idx, name in enumerate(names):
        frame = cv2.imread(os.path.join(path, name))
        if frame is None:
            boxes.append(last_box)
            continue
        frame = cv2.resize(frame, (640, 480))
        if should_run_detection(idx, frame_skip):
            try:
                t = time.perf_counter()
                found = _detect_boxes(src, frame, imgsz, conf)
                detect_s += time.perf_counter() - t
                detect_n += 1
                if found is not None:
                    last_box = found
            except Exception:
                pass
        boxes.append(last_box)
    ms = (detect_s / detect_n * 1000.0) if detect_n else None
    return boxes, len(names) / fps if fps else 0.0, ms


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Kiem chung te nga theo clip (Camera AI v6)")
    ap.add_argument("folder", nargs="?", default=None,
                    help="thu muc dataset (GMDCSA-24 / URFD / thu muc tu do)")
    ap.add_argument("--synthetic", type=int, default=0,
                    help="so clip gia moi loai (fall/adl_walk/adl_pickup/adl_sleep)")
    ap.add_argument("--fps", type=float, default=FPS_DEFAULT)
    ap.add_argument("--labels", default=None,
                    help="file labels.csv (cot clip,label)")
    ap.add_argument("--frame-skip", type=int, default=3)
    ap.add_argument("--model", default="yolov8n.pt")
    # v12: chon backend de do + so sanh (khong tu ve backend khi do —
    # do sai backend thi so sanh vo nghia, nen ONNX loi la dung lai
    # bao loi chu khong lang lang ve Torch).
    ap.add_argument("--backend", default="torch", choices=["torch", "onnx"],
                    help="backend detector de do (mac dinh torch)")
    ap.add_argument("--onnx", default="yolov8n.onnx",
                    help="file .onnx khi --backend onnx")
    ap.add_argument("--imgsz", type=int, default=640,
                    help="kich thuoc anh dua vao detector (320/416/640)")
    ap.add_argument("--conf", type=float, default=0.25,
                    help="nguong tin cay detector (mac dinh 0.25)")
    ap.add_argument("--fall-time", type=float, default=3.0,
                    help="khoa truoc khi do; doi la phai ghi ro trong bao cao")
    ap.add_argument("--json", default=None, help="ghi ket qua ra file JSON")
    args = ap.parse_args(argv)

    results = []
    if args.synthetic:
        print(f"Che do --synthetic: {args.synthetic} clip moi loai "
              "(khong can dataset/YOLO/cv2).")
        kinds = [("fall", "fall"), ("adl_walk", "adl"),
                 ("adl_pickup", "adl"), ("adl_sleep", "adl")]
        for kind, label in kinds:
            for i in range(args.synthetic):
                boxes = synthetic_clip(kind, seed=i)
                det = DetectorState(fall_time=args.fall_time)
                pred, delay = score_clip(det, boxes, fps=args.fps)
                results.append({"clip": f"synthetic/{kind}-{i}",
                                "label": label, "predicted": pred,
                                "delay": delay, "duration_s": 6.0})
    else:
        if not args.folder:
            ap.error("can thu muc dataset hoac --synthetic N")
        labels = {}
        if args.labels:
            with open(args.labels, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    labels[row["clip"]] = row["label"].strip().lower()
        clips = discover_clips(args.folder)
        if labels:
            clips = [(p, labels.get(os.path.basename(p),
                                    labels.get(p, lab)))
                     for p, lab in clips]
            clips = [(p, l) for p, l in clips if l in ("fall", "adl")]
        if not clips:
            print(f"Khong tim thay clip nao trong {args.folder}. "
                  "Cau truc dung: Subject*/Fall|ADL/*.mp4 (GMDCSA-24), "
                  "fall-*/adl-*/ anh (URFD), hoac fall|adl/*.mp4, "
                  "hoac kem --labels labels.csv.")
            return 2
        print(f"Tim thay {len(clips)} clip trong {args.folder}. "
              "Can YOLO + OpenCV — chay tren Windows da cai requirements.txt.")
        # v12: nap detector theo --backend (ONNX loi thi dung lai bao
        # loi, KHONG tu ve Torch — so sanh phai ro backend nao).
        detector = None
        if args.backend == "onnx":
            try:
                import onnx_detector as od
            except Exception as e:
                print(f"Khong nap duoc onnx_detector ({e}).")
                return 2
            detector, err = od.load_onnx_detector(args.onnx)
            if detector is None:
                print(f"Khong nap duoc ONNX ({err}). Chay "
                      "python export_onnx.py de xuat yolov8n.onnx, hoac "
                      "cai onnxruntime (pip install onnxruntime).")
                return 2
            print(f"Backend: ONNX ({args.onnx}, imgsz={args.imgsz}, "
                  f"conf={args.conf})")
        else:
            try:
                from ultralytics import YOLO
                import onnx_detector as od
                detector, _err = od.load_torch_detector(args.model)
                if detector is None:
                    raise RuntimeError("khong nap duoc YOLO")
            except Exception as e:
                print(f"Khong nap duoc YOLO ({e}). Dung --synthetic de test "
                      "harness khong can YOLO, hoac cai ultralytics truoc.")
                return 2
            print(f"Backend: Torch ({args.model}, imgsz={args.imgsz}, "
                  f"conf={args.conf})")
        model = None  # doc clip chi dung detector thong nhat (v12).
        for path, label in clips:
            name = os.path.relpath(path, args.folder)
            try:
                if os.path.isdir(path):
                    boxes, dur, ms = _read_image_dir_boxes(
                        path, args.fps, model, args.frame_skip,
                        detector=detector, imgsz=args.imgsz,
                        conf=args.conf)
                else:
                    boxes, dur, ms = _read_video_boxes(
                        path, args.fps, model, None, args.frame_skip,
                        detector=detector, imgsz=args.imgsz,
                        conf=args.conf)
            except RuntimeError as e:
                print(f"Bo qua {name}: {e}")
                continue
            det = DetectorState(fall_time=args.fall_time)
            pred, delay = score_clip(det, boxes, fps=args.fps)
            results.append({"clip": name, "label": label,
                            "predicted": pred, "delay": delay,
                            "duration_s": dur,
                            "detect_ms_per_frame": ms})
            print(f"  {name}: {'BAO TE' if pred else 'khong bao'}"
                  f"{f' sau {delay:.1f}s' if delay is not None else ''}"
                  f"{f' (detect {ms:.1f} ms/frame)' if ms is not None else ''}")

    if not results:
        print("Khong co ket qua nao de tinh.")
        return 2
    m = compute_metrics(results)
    ms_vals = [r["detect_ms_per_frame"] for r in results
               if r.get("detect_ms_per_frame") is not None]
    m["detect_ms_per_frame_avg"] = (
        sum(ms_vals) / len(ms_vals) if ms_vals else None)
    m["backend"] = args.backend
    print(f"\nKET QUA ({len(results)} clip, backend={args.backend}, "
          f"fall_time={args.fall_time}s, frame_skip={args.frame_skip}, "
          f"imgsz={args.imgsz}):")
    print_metrics(m)
    if m["detect_ms_per_frame_avg"] is not None:
        print(f"Toc do detect trung binh: "
              f"{m['detect_ms_per_frame_avg']:.1f} ms/frame "
              f"(backend {args.backend})")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"metrics": m, "results": results}, f, indent=2,
                      ensure_ascii=False)
        print(f"Da ghi {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
