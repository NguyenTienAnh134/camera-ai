# tests/test_tracking_v14.py — Test cho v14 (loc thu vat + theo doi
# nhieu nguoi + tang sang ban dem).
#
# Lab khong co ultralytics / cv2 / webcam nen moi test dung hop gia,
# DetectorState that, mock session/model hoac duong khong can model.
# Hanh vi that (cho nam san, 2 nguoi trong phong, phong toi) phai
# test tren Windows — xem TEST_REPORT_v14.md.
import json
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_app():
    """Nap app.py headless (nhu test_onnx_v12). Tra None neu khong nap
    duoc — test dung no se skip thay vi fail oan."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "app_under_test_v14", os.path.join(ROOT, "app.py"))
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception:
        return None
    return mod


class TestAnimalOverlap(unittest.TestCase):
    def test_iou_values(self):
        from fall_detection import box_iou
        self.assertAlmostEqual(
            box_iou((0, 0, 100, 100), (0, 0, 100, 100)), 1.0)
        self.assertAlmostEqual(
            box_iou((0, 0, 100, 100), (200, 200, 300, 300)), 0.0)
        # Giao 50x100 / hop 100x100 + 100x100 - giao.
        self.assertAlmostEqual(
            box_iou((0, 0, 100, 100), (50, 0, 150, 100)), 1.0 / 3.0)
        self.assertEqual(box_iou((0, 0, 0, 0), (0, 0, 100, 100)), 0.0)

    def test_overlap_true_when_dog_covers_person_box(self):
        """Cho nam san: hop 'nguoi' nam gon trong hop cho -> IoU
        cao -> loc (khong bao te nga nham)."""
        from fall_detection import is_animal_overlap
        person = (100, 200, 300, 260)  # hop rong, giong nguoi nam
        dog = (90, 190, 310, 270)
        self.assertTrue(is_animal_overlap(person, [dog]))

    def test_overlap_false_when_small_overlap(self):
        """Nguoi dung canh cho: giao nhau it -> khong loc."""
        from fall_detection import is_animal_overlap
        person = (100, 100, 200, 300)  # nguoi dung
        dog = (180, 280, 260, 340)     # cho o goc duoi, giao nho
        self.assertFalse(is_animal_overlap(person, [dog]))

    def test_overlap_false_no_animals(self):
        from fall_detection import is_animal_overlap
        self.assertFalse(is_animal_overlap((0, 0, 100, 200), []))
        self.assertFalse(is_animal_overlap((0, 0, 100, 200), None))

    def test_overlap_threshold_param(self):
        """IoU ~0.4: nguong mac dinh 0.5 -> False; nguong 0.3 -> True."""
        from fall_detection import box_iou, is_animal_overlap
        person = (0, 0, 100, 100)
        animal = (60, 0, 160, 100)  # IoU = 0.25? tinh that:
        iou = box_iou(person, animal)
        self.assertGreater(iou, 0.2)
        self.assertLess(iou, 0.5)
        self.assertFalse(is_animal_overlap(person, [animal]))
        self.assertTrue(
            is_animal_overlap(person, [animal], iou_thresh=0.2))

    def test_fall_detection_import_safe(self):
        """Import fall_detection.py khong duoc mo webcam / tai
        model (demo da go vao main())."""
        import fall_detection
        self.assertTrue(hasattr(fall_detection, "is_animal_overlap"))
        self.assertEqual(fall_detection.ANIMAL_CLASS_IDS, (14, 15, 16))
        self.assertEqual(fall_detection.ASPECT_THRESHOLD, 1.0)


class TestPersonTracker(unittest.TestCase):
    def _factory(self):
        from camera_ai_core import DetectorState
        return lambda: DetectorState(
            fall_time=0.5, out_time=5.0, inactivity_time=300.0)

    def test_single_person_keeps_id(self):
        from tracker import PersonTracker
        tr = PersonTracker(self._factory())
        box = (100, 100, 200, 300)
        ids = set()
        for i in range(5):
            res = tr.update([box], 640, 480, now=float(i))
            ids.add(res[0]["track_id"])
            self.assertEqual(tr.active_count, 1)
        self.assertEqual(ids, {1})

    def test_two_people_get_different_ids(self):
        from tracker import PersonTracker
        tr = PersonTracker(self._factory())
        res = tr.update([(100, 100, 200, 300), (400, 100, 500, 300)],
                        640, 480, now=0.0)
        self.assertEqual(sorted(r["track_id"] for r in res), [1, 2])
        self.assertEqual(tr.active_count, 2)
        self.assertEqual(tr.person_label(2), "Người 2 ")

    def test_person_label_empty_when_single(self):
        from tracker import PersonTracker
        tr = PersonTracker(self._factory())
        tr.update([(100, 100, 200, 300)], 640, 480, now=0.0)
        self.assertEqual(tr.person_label(1), "")

    def test_id_stable_when_person_moves_slowly(self):
        """Nguoi di cham 20 px/frame: IoU van > 0.3 -> cung id."""
        from tracker import PersonTracker
        tr = PersonTracker(self._factory())
        ids = set()
        for i in range(5):
            x = 100 + i * 20
            res = tr.update([(x, 100, x + 100, 300)], 640, 480,
                            now=float(i))
            ids.add(res[0]["track_id"])
        self.assertEqual(ids, {1})

    def test_track_dropped_after_max_missed(self):
        from tracker import PersonTracker
        tr = PersonTracker(self._factory(), max_missed=30)
        tr.update([(100, 100, 200, 300)], 640, 480, now=0.0)
        # 29 frame mat: track van con (box=None) de chay logic
        # "bien mat -> roi vung" cua DetectorState.
        for i in range(1, 30):
            res = tr.update([], 640, 480, now=float(i))
            self.assertEqual(len(res), 1)
            self.assertIsNone(res[0]["box"])
        # Frame mat thu 30: xoa han.
        res = tr.update([], 640, 480, now=30.0)
        self.assertEqual(res, [])
        self.assertEqual(tr.active_count, 0)

    def test_new_person_gets_new_id_after_first_leaves(self):
        from tracker import PersonTracker
        tr = PersonTracker(self._factory(), max_missed=5)
        tr.update([(100, 100, 200, 300)], 640, 480, now=0.0)
        for i in range(1, 6):
            tr.update([], 640, 480, now=float(i))
        res = tr.update([(400, 100, 500, 300)], 640, 480, now=6.0)
        self.assertEqual(res[0]["track_id"], 2)

    def test_per_track_fall_votes_independent(self):
        """Nguoi A nam (hop rong) + nguoi B dung: chi A bao te nga,
        B khong bi keo theo (truoc v14 chi co 1 dong ho chung)."""
        from tracker import PersonTracker
        tr = PersonTracker(self._factory())
        lying = (100, 100, 300, 150)    # rong 200 / cao 50 -> nam
        standing = (400, 100, 470, 300)  # rong 70 / cao 200 -> dung
        res = None
        for i in range(6):
            res = tr.update([lying, standing], 640, 480,
                            now=float(i) * 0.5)
        by_id = {r["track_id"]: r["state"] for r in res}
        lying_id = next(
            r["track_id"] for r in res if r["box"] == lying)
        standing_id = next(
            r["track_id"] for r in res if r["box"] == standing)
        self.assertTrue(by_id[lying_id]["lying"])
        self.assertFalse(by_id[standing_id]["lying"])

    def test_pose_only_applies_to_largest_track(self):
        """Pose True (MediaPipe nhan nguoi lon nhat) chi anh huong
        track hop lon; track nho van dung box-only."""
        from tracker import PersonTracker
        tr = PersonTracker(self._factory())
        big_standing = (400, 100, 480, 300)  # hop lon, dang dung
        small_lying = (100, 100, 300, 150)   # hop nho, dang nam
        res = None
        for i in range(6):
            res = tr.update([big_standing, small_lying], 640, 480,
                            now=float(i) * 0.5, pose_lying=True)
        by_box = {r["box"]: r["state"] for r in res}
        # Track lon: box dung + pose nam -> diem 0.5, khong du
        # phieu te nga. Track nho: box-only, box nam -> co phieu.
        self.assertFalse(by_box[big_standing]["smoothed_lying"])
        self.assertTrue(by_box[small_lying]["smoothed_lying"])

    def test_update_zone_applies_to_new_tracks(self):
        from tracker import PersonTracker
        tr = PersonTracker(self._factory())
        poly = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
        tr.update_zone((0.1, 0.1, 0.9, 0.9), poly, [])
        res = tr.update([(100, 100, 200, 300)], 640, 480, now=0.0)
        state_obj = res[0]["state_obj"]
        self.assertEqual(state_obj.safe_zone, (0.1, 0.1, 0.9, 0.9))
        self.assertEqual(state_obj.safe_polygon, poly)

    def test_reset_clears_tracks(self):
        from tracker import PersonTracker
        tr = PersonTracker(self._factory())
        tr.update([(100, 100, 200, 300)], 640, 480, now=0.0)
        tr.reset()
        res = tr.update([(100, 100, 200, 300)], 640, 480, now=1.0)
        self.assertEqual(res[0]["track_id"], 1)
        self.assertEqual(tr.active_count, 1)


class TestNightEnhance(unittest.TestCase):
    def test_should_enhance_dark(self):
        from camera_ai_core import should_enhance_dark
        self.assertTrue(should_enhance_dark(30, True, True))
        self.assertTrue(should_enhance_dark(59.9, True, True))
        self.assertFalse(should_enhance_dark(60.0, True, True))
        self.assertFalse(should_enhance_dark(200, True, True))
        self.assertFalse(should_enhance_dark(30, False, True))
        self.assertFalse(should_enhance_dark(30, True, False))
        self.assertFalse(should_enhance_dark(30, True, True,
                                             dark_threshold=20.0))

    def test_enhance_dark_frame_brightens_dark_frame(self):
        try:
            import cv2
        except Exception:
            self.skipTest("thieu cv2 trong lab")
        from camera_ai_core import enhance_dark_frame
        dark = np.full((100, 100, 3), 20, dtype=np.uint8)
        out = enhance_dark_frame(dark)
        self.assertEqual(out.shape, dark.shape)
        self.assertGreater(float(np.mean(out)), float(np.mean(dark)))


class _FakeInput:
    def __init__(self, name="images", shape=None):
        self.name = name
        self.shape = shape or [1, 3, 640, 640]


class _FakeSession:
    def __init__(self, output):
        self._output = output

    def get_inputs(self):
        return [_FakeInput("images")]

    def run(self, _outputs, _inputs):
        return [self._output]


def _yolov8_output_cls(detections, n_anchors=8400):
    """Output YOLOv8 gia (1, 84, N). detections: list
    (cx, cy, w, h, cls, score) theo toa do model."""
    out = np.zeros((1, 84, n_anchors), dtype=np.float32)
    for i, (cx, cy, w, h, cls, s) in enumerate(detections):
        out[0, 0, i] = cx
        out[0, 1, i] = cy
        out[0, 2, i] = w
        out[0, 3, i] = h
        out[0, 4 + cls, i] = s
    return out


class _FakeUltralyticsBox:
    def __init__(self, cls, xyxy, conf):
        self.cls = np.array([cls], dtype=np.float32)
        self.xyxy = np.array([xyxy], dtype=np.float32)
        self.conf = np.array([conf], dtype=np.float32)


class _FakeUltralyticsResult:
    def __init__(self, boxes):
        self.boxes = boxes


class _FakeYoloModel:
    def __init__(self, boxes):
        self._boxes = boxes

    def __call__(self, _frame, **_kw):
        return [_FakeUltralyticsResult(self._boxes)]


class TestDetectorClassesParam(unittest.TestCase):
    def test_torch_detect_default_person_only(self):
        import onnx_detector as od
        model = _FakeYoloModel([
            _FakeUltralyticsBox(0, [100, 100, 200, 300], 0.8),
            _FakeUltralyticsBox(16, [300, 100, 400, 300], 0.9),
        ])
        det = od.TorchPersonDetector(model, "yolov8n.pt")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        boxes = det.detect(frame)
        self.assertEqual(len(boxes), 1)
        self.assertEqual(len(boxes[0]), 5)  # 5-tuple nhu cu

    def test_torch_detect_classes_returns_cls(self):
        import onnx_detector as od
        model = _FakeYoloModel([
            _FakeUltralyticsBox(0, [100, 100, 200, 300], 0.8),
            _FakeUltralyticsBox(16, [300, 100, 400, 300], 0.9),
            _FakeUltralyticsBox(15, [500, 100, 560, 200], 0.7),
        ])
        det = od.TorchPersonDetector(model, "yolov8n.pt")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        boxes = det.detect(frame, classes=(0, 15, 16))
        self.assertEqual(len(boxes), 3)
        self.assertEqual(sorted(b[5] for b in boxes), [0, 15, 16])
        self.assertEqual(
            [b for b in boxes if b[5] == 16][0][:4], (300, 100, 400, 300))

    def test_onnx_detect_classes_returns_cls(self):
        """Frame 640x480, imgsz 640: hop frame (270,140)-(370,340)
        -> model (cx=320, cy=320, w=100, h=200)."""
        import onnx_detector as od
        sess = _FakeSession(_yolov8_output_cls([
            (320, 320, 100, 200, 0, 0.9),    # nguoi
            (320, 320, 80, 180, 16, 0.85),   # cho (trung hop nguoi)
        ]))
        det = od.OnnxPersonDetector(sess, "yolov8n.onnx")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        boxes = det.detect(frame, imgsz=640, conf=0.25,
                           classes=(0, 14, 15, 16))
        self.assertEqual(len(boxes), 2)
        self.assertEqual(sorted(b[5] for b in boxes), [0, 16])

    def test_onnx_nms_per_class_keeps_overlapping_dog(self):
        """NMS rieng tung lop: cho trung hop nguoi (IoU > 0.45) van
        duoc giu — loc thu vat can ca 2 hop de tinh IoU."""
        import onnx_detector as od
        sess = _FakeSession(_yolov8_output_cls([
            (320, 320, 100, 200, 0, 0.9),
            (320, 320, 80, 180, 16, 0.85),
        ]))
        det = od.OnnxPersonDetector(sess, "yolov8n.onnx")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        boxes = det.detect(frame, imgsz=640, conf=0.25,
                           classes=(0, 16))
        self.assertEqual(len(boxes), 2)

    def test_onnx_default_ignores_dog_only(self):
        """Chi co cho (lop 16 diem cao): mac dinh person-only thi
        tra [] — khong nhan nham cho thanh nguoi."""
        import onnx_detector as od
        sess = _FakeSession(_yolov8_output_cls([
            (320, 320, 100, 200, 16, 0.9),
        ]))
        det = od.OnnxPersonDetector(sess, "yolov8n.onnx")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        self.assertEqual(det.detect(frame, imgsz=640, conf=0.25), [])


class TestAppV14Markers(unittest.TestCase):
    def _read(self, name):
        with open(os.path.join(ROOT, name), encoding="utf-8") as f:
            return f.read()

    def test_app_has_v14_wiring(self):
        src = self._read("app.py")
        for marker in ("night_enhance", "PersonTracker", "tracker_mod",
                       "is_animal_overlap", "ANIMAL_CLASS_IDS",
                       "_handle_track_results", "_split_person_animal",
                       "detect_frame", "Tăng sáng ban đêm",
                       "_night_enhanced", "should_enhance_dark",
                       "_last_animal_log"):
            self.assertIn(marker, src, marker)
        # Khong doi logic cu: van con fit video v9 + digest v8 + onnx v12.
        for marker in ("_fit_video_height", "send_digest_now",
                       "detector_backend", "_largest_box_from_list"):
            self.assertIn(marker, src, marker)

    def test_config_example_has_night_enhance(self):
        with open(os.path.join(ROOT, "config.example.json"),
                  encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertIs(cfg.get("night_enhance"), True)

    def test_version_14_everywhere(self):
        # Ten test giu nguyen tu v14; noi dung doi theo phien ban
        # hien tai (khong cung so co dinh — xem TEST_REPORT_v15.md).
        import version
        self.assertEqual(self._read("VERSION.txt").strip(),
                         version.VERSION)
        iss = self._read(os.path.join("installer", "CameraAI.iss"))
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)

    def test_split_person_animal(self):
        mod = _load_app()
        if mod is None:
            self.skipTest("khong import duoc app.py headless")
        fn = mod.CameraApp._split_person_animal
        persons, animals = fn(None, [
            (10, 10, 100, 300, 0.9, 0),    # nguoi dung
            (20, 20, 90, 90, 0.8, 16),     # cho
            (300, 300, 360, 400, 0.7, 15),  # meo
            (0, 0, 5, 5, 0.99, 0),          # qua nho -> bo
            (400, 100, 500, 300, 0.85),     # 5-tuple -> coi la nguoi
        ])
        self.assertEqual(persons, [(10, 10, 100, 300),
                                   (400, 100, 500, 300)])
        self.assertEqual(animals, [(20, 20, 90, 90),
                                   (300, 300, 360, 400)])

    def test_app_default_config_has_night_enhance(self):
        mod = _load_app()
        if mod is None:
            self.skipTest("khong import duoc app.py headless")
        self.assertIs(mod.DEFAULT_CONFIG.get("night_enhance"), True)


if __name__ == "__main__":
    unittest.main()
