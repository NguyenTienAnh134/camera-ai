# tests/test_onnx_v12.py — Test cho v12 (ONNX detector + bench + validate).
#
# Lab khong co onnxruntime / ultralytics / cv2 / yolov8n.onnx nen
# moi test dung mock (fake session / fake model) hoac duong khong
# can model that. Test that tren Windows (co du thu vien) phai chay
# bang mo phong nay + do that bang bench.py / validate_dataset.py.
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _FakeInput:
    def __init__(self, name="images", shape=None):
        self.name = name
        self.shape = shape or [1, 3, 640, 640]


class _FakeSession:
    """Gia onnxruntime InferenceSession: tra output YOLOv8 gia."""

    def __init__(self, output, input_shape=None):
        self._output = output
        self._shape = input_shape or [1, 3, 640, 640]
        self.seen_inputs = []

    def get_inputs(self):
        return [_FakeInput("images", self._shape)]

    def run(self, _outputs, inputs):
        self.seen_inputs.append(inputs)
        return [self._output]


def _yolov8_output(persons, n_anchors=8400):
    """Tao output YOLOv8 (1, 84, N). persons: list
    (cx, cy, w, h, score) theo toa do model (da letterbox)."""
    out = np.zeros((1, 84, n_anchors), dtype=np.float32)
    for i, (cx, cy, w, h, s) in enumerate(persons):
        out[0, 0, i] = cx
        out[0, 1, i] = cy
        out[0, 2, i] = w
        out[0, 3, i] = h
        out[0, 4, i] = s
    return out


class TestOnnxDetectorContract(unittest.TestCase):
    def test_detect_person_mocked_session(self):
        """Hop dong dau ra: session gia tra 1 nguoi dung o
        (270,140)-(370,340) tren frame 640x480 -> detect tra dung
        hop do (sai so <= 2 px do lam tron letterbox)."""
        import onnx_detector as od
        # Frame 640x480, imgsz 640: scale=1.0, pad_x=0, pad_y=80.
        # Hop frame (270,140,370,340) -> model (cx=320, cy=320, w=100, h=200).
        sess = _FakeSession(_yolov8_output([(320, 320, 100, 200, 0.9)]))
        det = od.OnnxPersonDetector(sess, "yolov8n.onnx")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        boxes = det.detect(frame, imgsz=640, conf=0.25)
        self.assertEqual(len(boxes), 1)
        x1, y1, x2, y2, conf = boxes[0]
        self.assertAlmostEqual(x1, 270, delta=2)
        self.assertAlmostEqual(y1, 140, delta=2)
        self.assertAlmostEqual(x2, 370, delta=2)
        self.assertAlmostEqual(y2, 340, delta=2)
        self.assertAlmostEqual(conf, 0.9, delta=0.01)
        self.assertEqual(det.backend, "onnx")
        # Input dua vao session phai la (1,3,640,640) float32.
        inp = sess.seen_inputs[0]["images"]
        self.assertEqual(inp.shape, (1, 3, 640, 640))
        self.assertEqual(inp.dtype, np.float32)

    def test_detect_no_person_returns_empty(self):
        import onnx_detector as od
        sess = _FakeSession(_yolov8_output([(320, 320, 100, 200, 0.1)]))
        det = od.OnnxPersonDetector(sess, "yolov8n.onnx")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        self.assertEqual(det.detect(frame, imgsz=640, conf=0.25), [])

    def test_detect_broken_session_returns_empty_not_raise(self):
        import onnx_detector as od

        class Broken:
            def get_inputs(self):
                return [_FakeInput("images")]

            def run(self, _o, _i):
                raise RuntimeError("session hong")

        det = od.OnnxPersonDetector(Broken(), "yolov8n.onnx")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        self.assertEqual(det.detect(frame, imgsz=640, conf=0.25), [])
        self.assertEqual(det.detect(None, imgsz=640, conf=0.25), [])

    def test_nms_keeps_highest_conf_only(self):
        import onnx_detector as od
        boxes = [(10, 10, 100, 100), (12, 12, 102, 102), (300, 300, 400, 400)]
        scores = [0.5, 0.9, 0.8]
        kept = od.nms(boxes, scores)
        self.assertEqual(sorted(kept), [1, 2])

    def test_letterbox_shape_and_scale(self):
        import onnx_detector as od
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        img, scale, pad_x, pad_y = od.letterbox(frame, 640)
        self.assertEqual(img.shape, (3, 640, 640))
        self.assertEqual(img.dtype, np.float32)
        self.assertAlmostEqual(scale, 1.0)
        self.assertEqual((pad_x, pad_y), (0, 80))


class TestLoadDetectorFallback(unittest.TestCase):
    def test_normalize_backend(self):
        import onnx_detector as od
        self.assertEqual(od.normalize_backend("ONNX"), "onnx")
        self.assertEqual(od.normalize_backend("torch"), "torch")
        self.assertEqual(od.normalize_backend("yolo"), "torch")
        self.assertEqual(od.normalize_backend(None), "torch")
        self.assertEqual(od.normalize_backend(""), "torch")

    def test_load_onnx_missing_file(self):
        import onnx_detector as od
        det, err = od.load_onnx_detector("khong_co_file.onnx")
        self.assertIsNone(det)
        self.assertIn("export_onnx", err)

    def test_load_detector_onnx_falls_back_to_torch(self):
        import onnx_detector as od
        fake = object()
        real_onnx = od.load_onnx_detector
        real_torch = od.load_torch_detector
        try:
            od.load_onnx_detector = lambda p: (None, "onnx hong gia")
            od.load_torch_detector = lambda p: (fake, None)
            det, actual, note = od.load_detector("onnx")
            self.assertIs(det, fake)
            self.assertEqual(actual, "torch")
            self.assertIn("ONNX loi", note)
        finally:
            od.load_onnx_detector = real_onnx
            od.load_torch_detector = real_torch

    def test_load_detector_both_fail(self):
        import onnx_detector as od
        real_onnx = od.load_onnx_detector
        real_torch = od.load_torch_detector
        try:
            od.load_onnx_detector = lambda p: (None, "onnx hong")
            od.load_torch_detector = lambda p: (None, "torch hong")
            det, actual, note = od.load_detector("onnx")
            self.assertIsNone(det)
            self.assertEqual(actual, "none")
            self.assertIn("ONNX loi", note)
            self.assertIn("Torch loi", note)
        finally:
            od.load_onnx_detector = real_onnx
            od.load_torch_detector = real_torch

    def test_load_detector_invalid_backend_is_torch(self):
        import onnx_detector as od
        real_torch = od.load_torch_detector
        try:
            od.load_torch_detector = lambda p: ("fake-torch", None)
            det, actual, _note = od.load_detector("khong-hop-le")
            self.assertEqual(det, "fake-torch")
            self.assertEqual(actual, "torch")
        finally:
            od.load_torch_detector = real_torch


class _FakeUltralyticsBox:
    def __init__(self, cls, xyxy, conf):
        self.cls = [cls]
        self.xyxy = [xyxy]
        self.conf = [conf]


class _FakeUltralyticsResult:
    def __init__(self, boxes):
        self.boxes = boxes


class _FakeYoloModel:
    def __init__(self, results):
        self._results = results
        self.seen = []

    def __call__(self, frame, imgsz=640, conf=0.25, verbose=False):
        self.seen.append((imgsz, conf))
        return self._results


class TestTorchDetectorContract(unittest.TestCase):
    def test_torch_detect_same_contract_as_onnx(self):
        import onnx_detector as od
        model = _FakeYoloModel([_FakeUltralyticsResult([
            _FakeUltralyticsBox(0, [100, 100, 200, 300], 0.8),
            _FakeUltralyticsBox(1, [0, 0, 50, 50], 0.99),  # khong phai person
        ])])
        det = od.TorchPersonDetector(model, "yolov8n.pt")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        boxes = det.detect(frame, imgsz=640, conf=0.25)
        self.assertEqual(boxes, [(100, 100, 200, 300, 0.8)])
        self.assertEqual(det.backend, "torch")
        self.assertEqual(model.seen, [(640, 0.25)])

    def test_torch_detect_model_error_returns_empty(self):
        import onnx_detector as od

        class BrokenModel:
            def __call__(self, *a, **k):
                raise RuntimeError("model hong")

        det = od.TorchPersonDetector(BrokenModel(), "yolov8n.pt")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        self.assertEqual(det.detect(frame), [])


class TestBenchSuggest(unittest.TestCase):
    def test_suggest_prefers_largest_passing_imgsz(self):
        import bench
        rows = [
            {"imgsz": 640, "frame_skip": 3, "detect_fps": 8.0,
             "display_fps": 20.0},
            {"imgsz": 416, "frame_skip": 3, "detect_fps": 12.0,
             "display_fps": 25.0},
            {"imgsz": 320, "frame_skip": 3, "detect_fps": 20.0,
             "display_fps": 30.0},
        ]
        s = bench.suggest_config(rows)
        self.assertEqual((s["imgsz"], s["frame_skip"]), (640, 3))
        self.assertTrue(s["passed"])

    def test_suggest_none_passing_picks_fastest(self):
        import bench
        rows = [
            {"imgsz": 640, "frame_skip": 3, "detect_fps": 2.0,
             "display_fps": 10.0},
            {"imgsz": 320, "frame_skip": 5, "detect_fps": 4.0,
             "display_fps": 20.0},
            {"imgsz": 320, "frame_skip": 3, "detect_fps": 4.5,
             "display_fps": 18.0},
        ]
        s = bench.suggest_config(rows)
        self.assertEqual((s["imgsz"], s["frame_skip"]), (320, 5))
        self.assertFalse(s["passed"])

    def test_suggest_empty_rows_safe_default(self):
        import bench
        s = bench.suggest_config([])
        self.assertEqual((s["imgsz"], s["frame_skip"]), (320, 5))
        self.assertFalse(s["passed"])

    def test_suggest_unmeasured_stage_is_not_a_fail(self):
        import bench
        rows = [{"imgsz": 640, "frame_skip": 3, "detect_fps": None,
                 "display_fps": 20.0}]
        s = bench.suggest_config(rows)
        self.assertTrue(s["passed"])
        # Khau chua do thi ghi "chua do", khong ghi 0.0 gay hieu lam.
        self.assertIn("chua do", s["reason"])

    def test_run_config_with_unified_detector(self):
        import bench

        class FakeDetector:
            backend = "onnx"

            def detect(self, frame, imgsz=640, conf=0.25):
                return [(270, 140, 370, 340, 0.9)]

        frame = bench.make_synthetic_frame(np)
        row = bench.run_config(FakeDetector(), None, frame, 5, 640, 3,
                               {"cv2": None, "numpy": np, "psutil": None})
        self.assertIsNotNone(row["yolo_ms"])
        self.assertIsNotNone(row["detect_fps"])
        self.assertGreater(row["detect_fps"], 0)

    def test_load_detector_for_bench_without_libs(self):
        import bench
        det, actual, err = bench.load_detector_for_bench(
            {"cv2": None, "numpy": None, "ultralytics": None,
             "onnxruntime": None, "psutil": None},
            backend="onnx", model_path="khong_co.pt",
            onnx_path="khong_co.onnx")
        self.assertIsNone(det)
        self.assertEqual(actual, "none")
        self.assertIsNotNone(err)

    def test_bench_cli_backend_arg(self):
        import bench
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = bench.main(["--frames", "2", "--backend", "onnx",
                             "--configs", "320:3"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("De xuat", out)
        self.assertIn("onnx", out.lower())


class TestValidateBackend(unittest.TestCase):
    def test_validate_cli_backend_parsing_synthetic(self):
        import json
        import tempfile
        import validate_dataset as vd
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "res.json")
            rc = vd.main(["--synthetic", "1", "--backend", "onnx",
                          "--json", out])
            self.assertEqual(rc, 0)
            with open(out, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["metrics"]["backend"], "onnx")

    def test_validate_cli_invalid_backend_rejected(self):
        import validate_dataset as vd
        with self.assertRaises(SystemExit):
            vd.main(["--synthetic", "1", "--backend", "khong-co"])

    def test_detect_boxes_with_unified_detector(self):
        import validate_dataset as vd

        class FakeDetector:
            def detect(self, frame, imgsz=640, conf=0.25):
                return [(270, 140, 370, 340, 0.9),
                        (10, 10, 20, 20, 0.5)]  # hop nho: khong hop le

        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        box = vd._detect_boxes(FakeDetector(), frame)
        self.assertEqual(box, (270, 140, 370, 340))

    def test_detect_boxes_with_legacy_yolo_model(self):
        import validate_dataset as vd
        model = _FakeYoloModel([_FakeUltralyticsResult([
            _FakeUltralyticsBox(0, [100, 100, 200, 300], 0.8),
        ])])
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        box = vd._detect_boxes(model, frame)
        self.assertEqual(box, (100, 100, 200, 300))


class TestAppV12Markers(unittest.TestCase):
    def _read(self, name):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, name), encoding="utf-8") as f:
            return f.read()

    def test_app_has_onnx_wiring(self):
        src = self._read("app.py")
        for marker in ("detector_backend", "onnx_detector",
                       "Đo hiệu năng", "_run_bench", "_bench_thread",
                       "_bench_done", "_largest_box_from_list",
                       "_update_detector_label", "Detector: "):
            self.assertIn(marker, src)
        # Khong doi logic cu: van con fit video v9 + digest v8.
        self.assertIn("_fit_video_height", src)
        self.assertIn("send_digest_now", src)

    def test_app_largest_box_from_list(self):
        # Goi method khong can instance Tk (chi dung is_valid_person_box).
        import importlib.util
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        spec = importlib.util.spec_from_file_location(
            "app_under_test", os.path.join(root, "app.py"))
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception:
            self.skipTest("khong import duoc app.py headless")
        fn = mod.CameraApp._largest_box_from_list
        boxes = [(10, 10, 50, 200, 0.9),   # hop nho (dung)
                 (300, 100, 500, 400, 0.8),  # hop lon nhat
                 (0, 0, 5, 5, 0.99)]        # qua nho -> bo
        self.assertEqual(fn(None, boxes), (300, 100, 500, 400))
        self.assertIsNone(fn(None, []))
        self.assertIsNone(fn(None, None))

    def test_config_example_has_detector_backend(self):
        import json
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "config.example.json"),
                  encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertEqual(cfg.get("detector_backend"), "torch")

    def test_requirements_mentions_onnxruntime_optional(self):
        src = self._read("requirements.txt")
        self.assertIn("onnxruntime", src)
        self.assertIn("v12", src)


if __name__ == "__main__":
    unittest.main()
