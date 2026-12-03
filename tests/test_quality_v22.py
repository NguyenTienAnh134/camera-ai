# tests/test_quality_v22.py — Test vong cai tien lon v22
# (Chat luong camera + FPS thich ung + Goi y dat camera).
# Headless, khong can camera / mic / Telegram / Windows.
# Test logic thuan tuy trong camera_quality.py (do mo / do sang /
# co nguoi / goi y dat camera), camera_ai_core.py (AdaptiveFps),
# config / settings_backup, va cac dau hieu tich hop trong app.py.
# Hanh vi camera that chi test duoc tren Windows.
import json
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import camera_quality
import settings_backup
import version
from camera_ai_core import AdaptiveFps
from camera_quality import (
    PlacementHintTracker, assess_frame, assess_frames,
    blur_label, blur_score, brightness_label, brightness_score,
    person_size_guidance,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _checkerboard(w=640, h=480, cell=8):
    """Anh caro net (nhieu canh sac) — diem do mo phai rat cao."""
    yy, xx = np.mgrid[0:h, 0:w]
    return (((xx // cell) + (yy // cell)) % 2 * 255).astype(np.uint8)


def _box_blur(arr, iters=1):
    """Lam mo bang trung binh 3x3 (khong can cv2)."""
    out = np.asarray(arr, dtype=np.float64)
    for _ in range(iters):
        p = np.pad(out, 1, mode="edge")
        out = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]
               + p[1:-1, 1:-1] + p[:-2, :-2] + p[:-2, 2:]
               + p[2:, :-2] + p[2:, 2:]) / 9.0
    return out


def _flat(value, w=640, h=480):
    return np.full((h, w), value, dtype=np.uint8)


class TestBlurScore(unittest.TestCase):
    def test_sharp_higher_than_blurred(self):
        sharp = _checkerboard()
        blurred = _box_blur(sharp, iters=5)
        s_sharp = blur_score(sharp)
        s_blur = blur_score(blurred)
        self.assertIsNotNone(s_sharp)
        self.assertIsNotNone(s_blur)
        self.assertGreater(s_sharp, s_blur)
        # Anh net phai vuot nguong "tot" (>= 100).
        self.assertGreaterEqual(s_sharp, 100.0)

    def test_flat_frame_is_blurry(self):
        # Anh phang (khong co canh) thi Laplacian ~ 0 -> "mo".
        # (Phong toi om cung vay — khong do duoc do net trong bong toi.)
        score = blur_score(_flat(128))
        self.assertIsNotNone(score)
        self.assertLess(score, 50.0)
        self.assertEqual(blur_label(score), "mờ")

    def test_blur_labels(self):
        self.assertEqual(blur_label(None), "không đo được")
        self.assertEqual(blur_label(10.0), "mờ")
        self.assertEqual(blur_label(49.9), "mờ")
        self.assertEqual(blur_label(50.0), "hơi mờ")
        self.assertEqual(blur_label(75.0), "hơi mờ")
        self.assertEqual(blur_label(100.0), "tốt")
        self.assertEqual(blur_label(5000.0), "tốt")

    def test_blur_invalid_input(self):
        self.assertIsNone(blur_score(None))
        self.assertIsNone(blur_score("khong phai anh"))
        self.assertIsNone(blur_score(np.zeros((1, 1), dtype=np.uint8)))


class TestBrightnessScore(unittest.TestCase):
    def test_values(self):
        self.assertAlmostEqual(brightness_score(_flat(15)), 15.0)
        self.assertAlmostEqual(brightness_score(_flat(128)), 128.0)
        self.assertAlmostEqual(brightness_score(_flat(230)), 230.0)

    def test_brightness_labels(self):
        self.assertEqual(brightness_label(None), "không đo được")
        self.assertEqual(brightness_label(15.0), "tối")
        self.assertEqual(brightness_label(39.9), "tối")
        self.assertEqual(brightness_label(40.0), "tốt")
        self.assertEqual(brightness_label(200.0), "tốt")
        self.assertEqual(brightness_label(220.0), "tốt")
        self.assertEqual(brightness_label(220.1), "quá sáng")

    def test_brightness_invalid_input(self):
        self.assertIsNone(brightness_score(None))


class TestPersonSizeGuidance(unittest.TestCase):
    def test_too_far(self):
        # Hop cao 30 px / khung 480 px = 6,25% < 8%.
        self.assertEqual(
            person_size_guidance((0, 0, 100, 30), 640, 480), "quá xa")

    def test_too_near(self):
        # Hop cao 400 px / 480 = 83% > 80%.
        self.assertEqual(
            person_size_guidance((0, 0, 100, 400), 640, 480), "quá gần")

    def test_good(self):
        self.assertEqual(
            person_size_guidance((0, 0, 100, 200), 640, 480), "tốt")

    def test_boundaries_are_good(self):
        # Dung 8% / 80% thi van "tot" (chi vuot nguong moi bao).
        self.assertEqual(
            person_size_guidance((0, 0, 100, 38.4), 640, 480), "tốt")
        self.assertEqual(
            person_size_guidance((0, 0, 100, 384), 640, 480), "tốt")

    def test_no_person(self):
        self.assertIsNone(person_size_guidance(None, 640, 480))
        self.assertIsNone(person_size_guidance((0, 0, 0, 0), 640, 0))


class TestAssessFrame(unittest.TestCase):
    def test_good_frame(self):
        rep = assess_frame(_checkerboard(), (0, 0, 100, 200))
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["issues"], [])
        self.assertEqual(rep["size"], "tốt")
        self.assertEqual(rep["summary"], "tốt")
        self.assertIn("✅", rep["text"])

    def test_dark_far_frame(self):
        rep = assess_frame(_flat(15), (0, 0, 100, 30))
        self.assertFalse(rep["ok"])
        self.assertIn("tối", rep["issues"])
        self.assertIn("người quá nhỏ", rep["issues"])
        self.assertIn("Bật thêm đèn trong phòng", rep["advice"])
        self.assertIn("Đặt camera gần hơn", rep["advice"][2])
        self.assertIn("⚠️", rep["text"])

    def test_no_person(self):
        rep = assess_frame(_checkerboard(), None)
        self.assertFalse(rep["ok"])
        self.assertIn("không thấy người", rep["issues"])
        self.assertIn("Đứng vào khung hình rồi kiểm tra lại",
                      rep["advice"])

    def test_assess_frames_averages(self):
        rep = assess_frames([_flat(15), _flat(200)],
                            person_box=(0, 0, 100, 200))
        # Do sang trung binh (15+200)/2 = 107,5 -> "tot".
        self.assertAlmostEqual(rep["brightness"], 107.5)
        self.assertEqual(rep["brightness_label"], "tốt")

    def test_assess_frames_empty(self):
        rep = assess_frames([])
        self.assertFalse(rep["ok"])
        self.assertIsNone(rep["blur"])
        self.assertIsNone(rep["brightness"])
        self.assertIn("không thấy người", rep["issues"])


class TestAdaptiveFps(unittest.TestCase):
    def _feed(self, af, fps, start, seconds):
        """Dua fps deu moi giay tu start, tra skip sau cung."""
        skip = af.effective_skip
        for i in range(seconds + 1):
            skip = af.update(fps, start + i)
        return skip

    def test_step_up_after_10s_low(self):
        af = AdaptiveFps(base_skip=3)
        self.assertEqual(af.effective_skip, 3)
        # FPS 3 lien tuc: sau 10 giay thi tang 1 nac.
        self.assertEqual(self._feed(af, 3.0, 0, 9), 3)
        self.assertEqual(af.update(3.0, 10), 4)

    def test_step_down_after_30s_high(self):
        af = AdaptiveFps(base_skip=3)
        # Buoc 1: FPS thap lien tuc 10 giay -> tang len 4.
        self.assertEqual(self._feed(af, 3.0, 0, 10), 4)
        # Buoc 2: FPS cao lien tuc — trung binh cua so truot can
        # thoi gian moi vuot 12 (mau thap cu van trong cua so
        # 30), roi can them 30 giay lien tuc moi ha 1 nac ve 3.
        self.assertEqual(self._feed(af, 15.0, 11, 51), 4)  # t=11..62
        self.assertEqual(af.update(15.0, 63), 3)

    def test_never_below_base(self):
        af = AdaptiveFps(base_skip=3)
        self.assertEqual(self._feed(af, 20.0, 0, 70), 3)

    def test_never_above_max(self):
        af = AdaptiveFps(base_skip=3, max_skip=6)
        # FPS 1 lien tuc 100 giay: 3 -> 4 (10s) -> 5 (20s) -> 6
        # (30s), dung o 6 du co cham tiep.
        self.assertEqual(self._feed(af, 1.0, 0, 100), 6)

    def test_mid_range_resets_timers(self):
        af = AdaptiveFps(base_skip=3)
        self._feed(af, 3.0, 0, 4)     # thap 5 giay (chua du 10)
        self._feed(af, 8.0, 5, 4)     # giua 2 nguong -> reset dong ho
        self._feed(af, 3.0, 10, 4)    # thap lai 5 giay (chua du 10)
        self.assertEqual(af.effective_skip, 3)

    def test_average_and_reset(self):
        af = AdaptiveFps(base_skip=3)
        self.assertIsNone(af.average_fps)
        af.update(10.0, 0)
        af.update(20.0, 1)
        self.assertAlmostEqual(af.average_fps, 15.0)
        af.reset()
        self.assertIsNone(af.average_fps)
        self.assertEqual(af.effective_skip, 3)

    def test_invalid_fps_ignored(self):
        af = AdaptiveFps(base_skip=3)
        self.assertEqual(af.update(0.0, 0), 3)
        self.assertEqual(af.update(-5.0, 1), 3)
        self.assertEqual(af.update("khong phai so", 2), 3)
        self.assertIsNone(af.average_fps)


class TestPlacementHintTracker(unittest.TestCase):
    def test_show_after_60s(self):
        tr = PlacementHintTracker(hold_seconds=60.0)
        self.assertIsNone(tr.update("tốt", 0))
        self.assertIsNone(tr.update("quá xa", 0))
        self.assertIsNone(tr.update("quá xa", 59))
        self.assertEqual(tr.update("quá xa", 60), "xa")
        self.assertEqual(tr.update("quá xa", 120), "xa")

    def test_clears_when_good(self):
        tr = PlacementHintTracker(hold_seconds=60.0)
        tr.update("quá xa", 0)
        self.assertEqual(tr.update("quá xa", 60), "xa")
        self.assertIsNone(tr.update("tốt", 61))

    def test_once_per_session_per_direction(self):
        tr = PlacementHintTracker(hold_seconds=60.0)
        tr.update("quá xa", 0)
        self.assertEqual(tr.update("quá xa", 60), "xa")
        self.assertIsNone(tr.update("tốt", 61))
        # Xa lai trong cung phien: khong hien nua.
        tr.update("quá xa", 62)
        self.assertIsNone(tr.update("quá xa", 200))
        # Nhung huong khac van duoc hien 1 lan.
        tr.update("quá gần", 201)
        self.assertEqual(tr.update("quá gần", 261), "gần")

    def test_no_person_resets_timer(self):
        tr = PlacementHintTracker(hold_seconds=60.0)
        tr.update("quá xa", 0)
        tr.update("quá xa", 30)
        tr.update(None, 31)          # mat nguoi: tinh lai dong ho
        tr.update("quá xa", 32)
        self.assertIsNone(tr.update("quá xa", 91))   # moi 59 giay
        self.assertEqual(tr.update("quá xa", 92), "xa")

    def test_reset_new_session(self):
        tr = PlacementHintTracker(hold_seconds=60.0)
        tr.update("quá xa", 0)
        self.assertEqual(tr.update("quá xa", 60), "xa")
        tr.reset()
        tr.update("quá xa", 100)
        self.assertEqual(tr.update("quá xa", 160), "xa")


class TestQualityConfig(unittest.TestCase):
    def test_default_config_has_adaptive_keys(self):
        import app
        self.assertTrue(app.DEFAULT_CONFIG["adaptive_fps"])
        self.assertEqual(app.DEFAULT_CONFIG["fps_low_threshold"], 5)
        self.assertEqual(app.DEFAULT_CONFIG["fps_high_threshold"], 12)

    def test_load_config_normalizes_adaptive(self):
        import app
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"adaptive_fps": True,
                           "fps_low_threshold": 0,
                           "fps_high_threshold": 1}, f)
            old = app.CONFIG_FILE
            try:
                app.CONFIG_FILE = cfg_path
                cfg = app.load_config()
            finally:
                app.CONFIG_FILE = old
        # Nguong thap 0 -> kep ve 1; nguong cao 1 <= nguong thap
        # thi ve nguong thap + 1 = 2.
        self.assertTrue(cfg["adaptive_fps"])
        self.assertEqual(cfg["fps_low_threshold"], 1)
        self.assertEqual(cfg["fps_high_threshold"], 2)

    def test_load_config_bad_types_fall_back(self):
        import app
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"fps_low_threshold": "khong phai so",
                           "fps_high_threshold": "khong phai so"}, f)
            old = app.CONFIG_FILE
            try:
                app.CONFIG_FILE = cfg_path
                cfg = app.load_config()
            finally:
                app.CONFIG_FILE = old
        self.assertEqual(cfg["fps_low_threshold"], 5)
        self.assertEqual(cfg["fps_high_threshold"], 12)

    def test_backup_keys_include_adaptive(self):
        for key in ("adaptive_fps", "fps_low_threshold",
                    "fps_high_threshold"):
            self.assertIn(key, settings_backup.KNOWN_KEYS)

    def test_config_example_has_adaptive_keys(self):
        with open(os.path.join(ROOT, "config.example.json"),
                  encoding="utf-8") as f:
            example = json.load(f)
        self.assertTrue(example["adaptive_fps"])
        self.assertEqual(example["fps_low_threshold"], 5)
        self.assertEqual(example["fps_high_threshold"], 12)


class TestAppMarkers(unittest.TestCase):
    def test_app_v22_markers(self):
        src = _read("app.py")
        for marker in ("camera_quality", "AdaptiveFps",
                       "Kiểm tra chất lượng camera",
                       "_run_quality_check", "_quality_check_thread",
                       "_quality_check_done",
                       "_refresh_placement_hint", "_placement_hint_label",
                       "adaptive_fps", "fps_low_threshold",
                       "fps_high_threshold", "_effective_frame_skip",
                       "_adaptive_fps", "_last_person_box",
                       "Tu giam tai: frame_skip"):
            self.assertIn(marker, src)

    def test_core_has_adaptive_fps(self):
        src = _read("camera_ai_core.py")
        self.assertIn("class AdaptiveFps", src)
        self.assertIn("ADAPTIVE_FPS_MAX_SKIP", src)

    def test_version_22_everywhere(self):
        self.assertEqual(version.VERSION, "22.0.0")
        with open(os.path.join(ROOT, "VERSION.txt"),
                  encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), version.VERSION)
        iss = _read("installer/CameraAI.iss")
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)


if __name__ == "__main__":
    unittest.main()
