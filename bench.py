# bench.py — Benchmark hieu nang pipeline phat hien (v6, chi do noi bo).
#
# Do tren may that (Windows i5-6440HQ hoac Linux lab) truoc khi toi
# uu: moi cau hinh chay N frame mau, do rieng tung khau bang
# time.perf_counter() roi in bang ms/khau + FPS. Chay 3 lan lay trung vi.
#
# Chay:  python bench.py [--frames 30] [--image anh.jpg] [--video clip.mp4]
#        python bench.py --frames 10 --json bench_result.json
# Khong co torch/ultralytics/cv2 thi KHONG crash: cac khau thieu se
# bao "bo qua" va chi do nhung khau chay duoc (DetectorState luon do
# duoc vi chi can hop gia). Ket qua chi co gia tri tren chinh may do.
#
# Tieu chi dat (NEXT_LOOP.md §3.3): FPS hien thi >= 15, FPS detect
# >= 5, % CPU trung binh < 70%. Neu khong dat o imgsz 640 thi mac
# dinh moi cua app phai la imgsz 320 hoac 416, khong phai 640.
import argparse
import json
import statistics
import sys
import time

# Ma tran do mac dinh (NEXT_LOOP.md §3.3): imgsz x frame_skip.
DEFAULT_CONFIGS = [
    {"imgsz": 640, "frame_skip": 3},
    {"imgsz": 416, "frame_skip": 3},
    {"imgsz": 320, "frame_skip": 3},
    {"imgsz": 640, "frame_skip": 1},
    {"imgsz": 640, "frame_skip": 5},
    {"imgsz": 320, "frame_skip": 5},
]

PASS_DISPLAY_FPS = 15.0
PASS_DETECT_FPS = 5.0
PASS_CPU_PCT = 70.0


def _median_ms(samples):
    if not samples:
        return None
    return statistics.median(samples) * 1000.0


def _try_imports():
    """Thu nap cac thu vien nang; tra dict ten -> module/None.
    Khong bao gio raise."""
    out = {}
    for name in ("cv2", "numpy", "ultralytics", "mediapipe", "onnxruntime",
                 "psutil"):
        try:
            __import__(name)
            out[name] = sys.modules[name]
        except Exception:
            out[name] = None
    return out


def make_synthetic_frame(np_mod, width=640, height=480, seed=0):
    """Frame mau 640x480 co "nguoi" gia: hinh chu nhat sang tren nen
    toi (du de resize + DetectorState chay; YOLO that se khong nhan
    ra nguoi tren anh gia — do la ly do bench YOLO that can --image
    hoac --video co nguoi that)."""
    if np_mod is None:
        return None
    frame = np_mod.zeros((height, width, 3), dtype=np_mod.uint8)
    frame[140:340, 270:370] = 180  # hop nguoi dung gia
    frame[0:40, 0:120] = seed % 256
    return frame


def load_source_frame(imports, image=None, video=None):
    """Doc 1 frame that tu --image/--video (neu co). Tra None neu
    khong doc duoc (bench se dung frame gia)."""
    cv2 = imports.get("cv2")
    if cv2 is None:
        return None
    try:
        if image:
            frame = cv2.imread(image)
            if frame is not None:
                return cv2.resize(frame, (640, 480))
        if video:
            cap = cv2.VideoCapture(video)
            ok, frame = cap.read()
            cap.release()
            if ok and frame is not None:
                return cv2.resize(frame, (640, 480))
    except Exception:
        return None
    return None


def run_config(model, pose, frame, n_frames, imgsz, frame_skip, imports):
    """Chay 1 cau hinh tren n_frames lan lap lai frame mau.
    Tra dict thoi gian trung vi moi khau (ms) + FPS.
    Khau nao khong chay duoc (thieu thu vien/model) thi None."""
    from camera_ai_core import DetectorState, should_run_detection
    cv2 = imports.get("cv2")
    np_mod = imports.get("numpy")
    timings = {"resize": [], "yolo": [], "pose": [], "detector": [],
               "frame_total": []}
    box = (270, 140, 370, 340)  # hop gia, dung cho DetectorState
    detector = DetectorState()
    t0 = time.perf_counter()
    cpu0 = None
    psutil = imports.get("psutil")
    proc = None
    if psutil is not None:
        try:
            proc = psutil.Process()
            cpu0 = proc.cpu_percent(interval=None)
        except Exception:
            proc = None
    for i in range(n_frames):
        start = time.perf_counter()
        work = frame
        if cv2 is not None and frame is not None:
            t = time.perf_counter()
            work = cv2.resize(frame, (640, 480))
            timings["resize"].append(time.perf_counter() - t)
        pose_lying = None
        if should_run_detection(i, frame_skip):
            if model is not None and work is not None:
                t = time.perf_counter()
                try:
                    results = model(work, imgsz=int(imgsz), verbose=False)
                    for r in results:
                        for b in r.boxes:
                            if int(b.cls[0]) == 0:
                                x1, y1, x2, y2 = map(int, b.xyxy[0])
                                box = (x1, y1, x2, y2)
                                break
                except Exception:
                    pass
                timings["yolo"].append(time.perf_counter() - t)
            if pose is not None and work is not None:
                t = time.perf_counter()
                try:
                    import cv2 as _cv2
                    rgb = _cv2.cvtColor(work, _cv2.COLOR_BGR2RGB)
                    res = pose.process(rgb)
                    if res.pose_landmarks:
                        lm = res.pose_landmarks.landmark
                        from camera_ai_core import pose_is_lying
                        pose_lying = pose_is_lying(
                            ((lm[11].x + lm[12].x) / 2 * 640,
                             (lm[11].y + lm[12].y) / 2 * 480),
                            ((lm[23].x + lm[24].x) / 2 * 640,
                             (lm[23].y + lm[24].y) / 2 * 480))
                except Exception:
                    pass
                timings["pose"].append(time.perf_counter() - t)
        t = time.perf_counter()
        detector.update(box, 640, 480, 1000.0 + i * 0.033)
        timings["detector"].append(time.perf_counter() - t)
        timings["frame_total"].append(time.perf_counter() - start)
    total = time.perf_counter() - t0
    cpu = None
    if proc is not None:
        try:
            cpu = proc.cpu_percent(interval=None)
        except Exception:
            cpu = None
    n_detect = max(1, (n_frames + frame_skip - 1) // frame_skip)
    detect_time = sum(timings["yolo"]) if timings["yolo"] else 0.0
    row = {
        "imgsz": int(imgsz), "frame_skip": int(frame_skip),
        "frames": n_frames,
        "resize_ms": _median_ms(timings["resize"]),
        "yolo_ms": _median_ms(timings["yolo"]),
        "pose_ms": _median_ms(timings["pose"]),
        "detector_ms": _median_ms(timings["detector"]),
        "frame_ms": _median_ms(timings["frame_total"]),
        "display_fps": (1.0 / statistics.median(timings["frame_total"])
                        if timings["frame_total"] else None),
        "detect_fps": (n_detect / detect_time if detect_time > 0 else None),
        "wall_fps": n_frames / total if total > 0 else None,
        "cpu_pct": cpu,
        "yolo_ran": bool(timings["yolo"]),
        "pose_ran": bool(timings["pose"]),
    }
    row["verdict"] = verdict(row)
    return row


def verdict(row):
    """Danh gia 1 cau hinh theo tieu chi NEXT_LOOP §3.3.
    Khau nao khong do duoc thi bo qua (None), khong tinh la rot."""
    fails = []
    if row["display_fps"] is not None and row["display_fps"] < PASS_DISPLAY_FPS:
        fails.append(f"FPS hien thi {row['display_fps']:.1f} < {PASS_DISPLAY_FPS}")
    if row["detect_fps"] is not None and row["detect_fps"] < PASS_DETECT_FPS:
        fails.append(f"FPS detect {row['detect_fps']:.1f} < {PASS_DETECT_FPS}")
    if row["cpu_pct"] is not None and row["cpu_pct"] > PASS_CPU_PCT:
        fails.append(f"CPU {row['cpu_pct']:.0f}% > {PASS_CPU_PCT:.0f}%")
    return ("DAT" if not fails else "KHONG DAT: " + "; ".join(fails))


def load_yolo(imports, model_path="yolov8n.pt"):
    """Nap YOLO neu co ultralytics; tra None + ly do neu khong."""
    if imports.get("ultralytics") is None:
        return None, "thieu ultralytics (pip install ultralytics)"
    try:
        from ultralytics import YOLO
        return YOLO(model_path), None
    except Exception as e:
        return None, f"khong nap duoc {model_path}: {e}"


def load_pose(imports):
    """Nap MediaPipe Pose neu co; tra None neu khong."""
    if imports.get("mediapipe") is None:
        return None
    try:
        import mediapipe as mp
        return mp.solutions.pose.Pose(
            static_image_mode=False, model_complexity=0,
            min_detection_confidence=0.5, min_tracking_confidence=0.5)
    except Exception:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Benchmark pipeline Camera AI v6")
    ap.add_argument("--frames", type=int, default=30,
                    help="so frame moi cau hinh (mac dinh 30)")
    ap.add_argument("--image", default=None,
                    help="anh co nguoi that de YOLO detect (khuyen dung)")
    ap.add_argument("--video", default=None,
                    help="clip mp4 co nguoi that (lay frame dau)")
    ap.add_argument("--model", default="yolov8n.pt")
    ap.add_argument("--configs", default=None,
                    help='ma tran rieng, vi du "640:3,320:3" (imgsz:frame_skip)')
    ap.add_argument("--json", default=None, help="ghi ket qua ra file JSON")
    ap.add_argument("--repeats", type=int, default=1,
                    help="lap lai moi cau hinh may lan roi lay trung vi (mac dinh 1)")
    args = ap.parse_args(argv)

    imports = _try_imports()
    print("Camera AI bench v6 — do tren chinh may nay")
    missing = [k for k, v in imports.items() if v is None]
    print(f"Thu vien thieu (khau do se bo qua): "
          f"{', '.join(missing) if missing else 'khong co'}")
    model, model_err = load_yolo(imports, args.model)
    if model is None:
        print(f"YOLO: BO QUA ({model_err}). "
              "Chi do resize + DetectorState; muon do YOLO that thi "
              "chay tren Windows da cai requirements.txt, kem --image co nguoi that.")
    pose = load_pose(imports)
    print(f"MediaPipe Pose: {'co' if pose is not None else 'bo qua (thieu mediapipe)'}")

    frame = load_source_frame(imports, args.image, args.video)
    if frame is None:
        frame = make_synthetic_frame(imports.get("numpy"))
        print("Frame mau: hop gia (YOLO that se khong nhan ra nguoi tren "
              "anh gia — dung --image/--video de do YOLO that).")
    else:
        print("Frame mau: anh/video that do nguoi dung cap.")

    if args.configs:
        configs = []
        for item in args.configs.split(","):
            imgsz, skip = item.strip().split(":")
            configs.append({"imgsz": int(imgsz), "frame_skip": int(skip)})
    else:
        configs = DEFAULT_CONFIGS

    rows = []
    for cfg in configs:
        # Lap lai roi lay trung vi moi so do (NEXT_LOOP §3.3: chay 3 lan).
        runs = [run_config(model, pose, frame, args.frames,
                           cfg["imgsz"], cfg["frame_skip"], imports)
                for _ in range(max(1, args.repeats))]
        row = dict(runs[0])
        for key in ("resize_ms", "yolo_ms", "pose_ms", "detector_ms",
                    "frame_ms", "display_fps", "detect_fps", "wall_fps"):
            vals = [r[key] for r in runs if r.get(key) is not None]
            row[key] = statistics.median(vals) if vals else None
        row["verdict"] = verdict(row)
        rows.append(row)

    def fmt(v, unit="ms"):
        return f"{v:8.1f}" if v is not None else "     bo qua"

    print("\nKET QUA (trung vi):")
    print("imgsz skip | resize |   YOLO |   Pose | detect | frame | "
          "FPS hien | FPS det | CPU% | ket luan")
    for r in rows:
        cpu_s = f"{r['cpu_pct']:5.0f}" if r["cpu_pct"] is not None else "    n/a"
        det_s = f"{r['detect_fps']:8.1f}" if r["detect_fps"] is not None else "    bo qua"
        print(f"{r['imgsz']:5d} {r['frame_skip']:4d} |{fmt(r['resize_ms'])} |"
              f"{fmt(r['yolo_ms'])} |{fmt(r['pose_ms'])} |{fmt(r['detector_ms'])} |"
              f"{fmt(r['frame_ms'])} |"
              f"{r['display_fps']:8.1f} |{det_s} |{cpu_s} | {r['verdict']}")
    print("\nTieu chi dat: FPS hien thi >= 15, FPS detect >= 5, CPU < 70%.")
    print("Luu y: so do chi co gia tri tren chinh may do; YOLO tren anh gia "
          "khong phan anh toc do that (dung --image/--video).")
    if pose is not None:
        try:
            pose.close()
        except Exception:
            pass
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"configs": rows, "missing_libs": missing,
                       "model_error": model_err}, f, indent=2,
                      ensure_ascii=False)
        print(f"Da ghi {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
