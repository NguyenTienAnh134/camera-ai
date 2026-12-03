# tests/test_cameras_v10.py
# Hoi quy v10 — nhieu camera (USB + RTSP).
#
# cameras.py thuan tuy (khong Tkinter), test duoc headless:
#  1. parse_camera: USB (int + chuoi "1"), RTSP hop le, muc loi -> None.
#  2. normalize_cameras: gioi han 4 camera, bo muc loi, chuyen tu
#     cau hinh cu, tat ca loi -> ve camera mac dinh.
#  3. alert_prefix: camera 1 duy nhat -> '' (giu text cu), camera
#     co ten / nhieu camera -> '[Ten] '.
#  4. Trang thai doc lap tung camera: 2 DetectorState vung khac nhau,
#     cung 1 hop nguoi -> chi camera co vung hep moi bao roi vung;
#     1 detector thay nguoi nam, detector kia thay nguoi dung.
#  5. CameraSource mo loi thi tra False, khong raise (camera IP chet
#     khong crash app); thieu cv2 thi open_capture -> None.
#  6. app.load_config: config cu (khong co "cameras") chuyen thanh
#     1 camera giu nguyen safe_zone; muc loi trong danh sach bi bo.
# GUI (Xvfb + CustomTkinter, skip neu thieu):
#  7. Thanh chuyen camera hien du: 2 nut camera + nut Them; doi
#     camera thi chip dem nguoc hien theo camera moi (fix (b)).
#  8. Mac dinh 1 camera: thanh chi co 1 nut + nut Them.
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cameras as cameras_mod
from camera_ai_core import DetectorState

APP_PATH = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "app.py")

try:
    import customtkinter  # noqa: F401
    HAS_CTK = True
except Exception:
    HAS_CTK = False


def _can_open_display():
    if not HAS_CTK:
        return False
    if not os.environ.get("DISPLAY"):
        return False
    try:
        import tkinter as tk
        root = tk.Tk()
        root.destroy()
        return True
    except Exception:
        return False


def _noon():
    # 12h trua 2026-12-01: ban ngay (khong bi out_time ban dem lam lech).
    return time.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1))


class TestParseCamera(unittest.TestCase):

    def test_usb_int_and_string(self):
        cam = cameras_mod.parse_camera(
            {"name": "Webcam", "type": "usb", "source": 0}, 0)
        self.assertEqual(cam["type"], "usb")
        self.assertEqual(cam["source"], 0)
        self.assertEqual(cam["name"], "Webcam")
        self.assertTrue(cam["enabled"])
        cam2 = cameras_mod.parse_camera(
            {"type": "usb", "source": "1"}, 1)
        self.assertEqual(cam2["source"], 1)
        self.assertEqual(cam2["name"], "Camera 2")

    def test_rtsp_valid(self):
        cam = cameras_mod.parse_camera({
            "name": "Phòng ngủ", "type": "rtsp",
            "source": "rtsp://admin:matkhau@192.168.1.64:554/stream1"},
            1)
        self.assertEqual(cam["type"], "rtsp")
        self.assertTrue(cam["source"].startswith("rtsp://"))
        self.assertEqual(cam["name"], "Phòng ngủ")

    def test_parse_invalid(self):
        bad = [
            {"type": "foo", "source": 0},          # loai khong biet
            {"type": "usb", "source": -1},         # chi so am
            {"type": "usb", "source": "abc"},      # khong phai so
            {"type": "usb", "source": 1.5},        # so thap phan
            {"type": "rtsp", "source": "http://x"},  # khong phai rtsp
            {"type": "rtsp", "source": ""},        # rong
            "khong phai dict",                     # khong phai dict
            None,
        ]
        for entry in bad:
            self.assertIsNone(cameras_mod.parse_camera(entry, 0),
                              f"muc loi phai tra None: {entry!r}")

    def test_zone_cleaning(self):
        cam = cameras_mod.parse_camera({
            "type": "usb", "source": 0,
            "safe_zone": [0.1, 0.1, 0.9, 0.9],
            "safe_zone_polygon": [[0.1, 0.1], [0.9, 0.1], [0.5, 0.9]],
            "bed_zone": [0.6, 0.7, 0.9, 0.95]}, 0)
        self.assertEqual(cam["safe_zone"], [0.1, 0.1, 0.9, 0.9])
        self.assertEqual(len(cam["safe_zone_polygon"]), 3)
        self.assertEqual(cam["bed_zone"], [0.6, 0.7, 0.9, 0.95])
        # Vung sai -> ve mac dinh, polygon < 3 diem -> [].
        cam2 = cameras_mod.parse_camera({
            "type": "usb", "source": 0, "safe_zone": [0.1, 0.2],
            "safe_zone_polygon": [[0.1, 0.1], [0.2, 0.2]]}, 0)
        self.assertEqual(cam2["safe_zone"], [0.15, 0.20, 0.85, 0.95])
        self.assertEqual(cam2["safe_zone_polygon"], [])


class TestNormalizeCameras(unittest.TestCase):

    def test_caps_at_four(self):
        raw = [{"type": "usb", "source": i} for i in range(6)]
        cams = cameras_mod.normalize_cameras(raw)
        self.assertEqual(len(cams), 4)

    def test_skips_invalid_entries(self):
        raw = [
            {"type": "usb", "source": 0, "name": "A"},
            {"type": "nope", "source": 0},
            {"type": "rtsp", "source": "rtsp://192.168.1.2/stream",
             "name": "B"},
            {"type": "usb", "source": -5},
        ]
        cams = cameras_mod.normalize_cameras(raw)
        self.assertEqual([c["name"] for c in cams], ["A", "B"])

    def test_migrates_legacy_config(self):
        legacy = {"safe_zone": [0.1, 0.1, 0.9, 0.9],
                  "safe_zone_polygon": [[0.1, 0.1], [0.9, 0.1], [0.5, 0.9]],
                  "bed_zone": [0.6, 0.7, 0.9, 0.95]}
        cams = cameras_mod.normalize_cameras(None, legacy)
        self.assertEqual(len(cams), 1)
        self.assertEqual(cams[0]["name"], "Camera 1")
        self.assertEqual(cams[0]["type"], "usb")
        self.assertEqual(cams[0]["source"], 0)
        self.assertEqual(cams[0]["safe_zone"], [0.1, 0.1, 0.9, 0.9])
        self.assertEqual(len(cams[0]["safe_zone_polygon"]), 3)
        self.assertEqual(cams[0]["bed_zone"], [0.6, 0.7, 0.9, 0.95])
        # Khong phai list cung chuyen nhu None.
        self.assertEqual(len(cameras_mod.normalize_cameras("x", legacy)), 1)

    def test_all_invalid_falls_back_to_default(self):
        cams = cameras_mod.normalize_cameras(
            [{"type": "nope"}, {"type": "usb", "source": -1}])
        self.assertEqual(len(cams), 1)
        self.assertEqual(cams[0]["type"], "usb")
        self.assertEqual(cams[0]["source"], 0)


class TestAlertPrefix(unittest.TestCase):

    def test_default_single_camera_no_prefix(self):
        cam = {"name": "Camera 1", "type": "usb", "source": 0}
        self.assertEqual(cameras_mod.alert_prefix(cam, multi=False), "")
        self.assertEqual(cameras_mod.alert_prefix(cam, multi=True),
                         "[Camera 1] ")

    def test_named_camera_prefixed(self):
        cam = {"name": "Phòng khách", "type": "usb", "source": 0}
        self.assertEqual(cameras_mod.alert_prefix(cam, multi=False),
                         "[Phòng khách] ")
        self.assertEqual(cameras_mod.alert_prefix(cam, multi=True),
                         "[Phòng khách] ")


class TestPerCameraDetectorIndependence(unittest.TestCase):
    """Cung 1 hop nguoi, 2 detector vung khac nhau phai ket luan khac nhau."""

    def test_zone_independence(self):
        now = _noon()
        det_wide = DetectorState(
            fall_time=3.0, out_time=1.0, inactivity_time=300.0,
            safe_zone=(0.15, 0.20, 0.85, 0.95))
        det_narrow = DetectorState(
            fall_time=3.0, out_time=1.0, inactivity_time=300.0,
            safe_zone=(0.50, 0.20, 0.95, 0.95))
        # Hop dung, tam (200, 240): trong vung rong, ngoai vung hep.
        box = (150, 140, 250, 340)
        st_wide = st_narrow = None
        for i in range(5):
            t = now + i * 0.5
            st_wide = det_wide.update(box, 640, 480, t)
            st_narrow = det_narrow.update(box, 640, 480, t)
        self.assertFalse(st_wide["outside"],
                         "trong vung rong ma bao roi vung")
        self.assertTrue(st_narrow["outside"],
                        "ngoai vung hep 2 giay ma khong bao roi vung")
        self.assertGreater(st_narrow["outside_seconds"], 1.0)

    def test_fall_independence(self):
        now = _noon()
        det_fall = DetectorState(
            fall_time=1.0, out_time=5.0, inactivity_time=300.0)
        det_ok = DetectorState(
            fall_time=1.0, out_time=5.0, inactivity_time=300.0)
        lying_box = (100, 300, 400, 350)    # nam: rong 300 > cao 50
        standing_box = (270, 140, 370, 340)  # dung: rong 100 < cao 200
        st_fall = st_ok = None
        for i in range(6):
            t = now + i * 0.5
            st_fall = det_fall.update(lying_box, 640, 480, t)
            st_ok = det_ok.update(standing_box, 640, 480, t)
        self.assertTrue(st_fall["lying"], "nguoi nam 2.5 giay ma khong bao te nga")
        self.assertFalse(st_ok["lying"], "nguoi dung ma bao te nga")
        self.assertEqual(st_ok["fall_seconds"], 0.0)


class TestCameraSourceGraceful(unittest.TestCase):

    def test_open_returns_none_without_cv2(self):
        # Lab khong co cv2 (neu co thi skip, test nay chi y nghia
        # khi cv2 thieu — mo loi van phai tra None chu khong raise).
        if cameras_mod.cv2 is not None:
            self.skipTest("lab co cv2, bo qua test thieu cv2")
        self.assertIsNone(cameras_mod.open_capture(
            {"type": "usb", "source": 0}))
        ok, msg = cameras_mod.test_connection(
            {"type": "usb", "source": 0, "name": "Camera 1"})
        self.assertFalse(ok)
        self.assertIn("OpenCV", msg)

    def test_source_open_failure_no_raise(self):
        # Gia lap cv2 mo that bai: VideoCapture tra stub isOpened False.
        class _FakeCap:
            def isOpened(self):
                return False

            def release(self):
                pass

            def read(self):
                return (False, None)

        class _FakeCv2:
            CAP_PROP_FRAME_WIDTH = 3
            CAP_PROP_FRAME_HEIGHT = 4
            CAP_PROP_BUFFERSIZE = 38

            def VideoCapture(self, *a, **k):
                return _FakeCap()

        old = cameras_mod.cv2
        cameras_mod.cv2 = _FakeCv2()
        try:
            src = cameras_mod.CameraSource(
                {"name": "Camera IP", "type": "rtsp",
                 "source": "rtsp://192.168.1.2/stream"})
            self.assertFalse(src.open())
            self.assertFalse(src.is_open())
            self.assertEqual(src.read(), (False, None))
            self.assertFalse(src.reopen())
            src.release()  # khong raise
            ok, msg = cameras_mod.test_connection(
                {"name": "Camera IP", "type": "rtsp",
                 "source": "rtsp://192.168.1.2/stream"})
            self.assertFalse(ok)
        finally:
            cameras_mod.cv2 = old

    def test_source_read_failure_counts(self):
        class _FakeCap:
            def __init__(self):
                self.n = 0

            def isOpened(self):
                return True

            def release(self):
                pass

            def read(self):
                self.n += 1
                return (False, None)

        class _FakeCv2:
            CAP_PROP_FRAME_WIDTH = 3
            CAP_PROP_FRAME_HEIGHT = 4
            CAP_PROP_BUFFERSIZE = 38

            def VideoCapture(self, *a, **k):
                return _FakeCap()

        old = cameras_mod.cv2
        cameras_mod.cv2 = _FakeCv2()
        try:
            src = cameras_mod.CameraSource(
                {"name": "Camera 1", "type": "usb", "source": 0})
            self.assertTrue(src.open())
            self.assertTrue(src.is_open())
            self.assertEqual(src.read(), (False, None))
            self.assertEqual(src.fail_count, 1)
        finally:
            cameras_mod.cv2 = old


class TestAppLoadConfigMigration(unittest.TestCase):
    """app.load_config chuyen config cu / bo muc loi (fix (a) v10)."""

    def _load_in_tmp(self, config_dict):
        import json
        import tempfile
        import app as app_mod

        self._tmp = tempfile.TemporaryDirectory()
        self._old_cwd = os.getcwd()
        os.chdir(self._tmp.name)
        if config_dict is not None:
            with open("config.json", "w", encoding="utf-8") as f:
                json.dump(config_dict, f)
        cfg = app_mod.load_config()
        return cfg

    def tearDown(self):
        os.chdir(getattr(self, "_old_cwd", os.getcwd()))
        if hasattr(self, "_tmp"):
            self._tmp.cleanup()

    def test_legacy_config_migrates(self):
        cfg = self._load_in_tmp(
            {"safe_zone": [0.1, 0.1, 0.9, 0.9], "telegram_token": ""})
        self.assertEqual(len(cfg["cameras"]), 1)
        self.assertEqual(cfg["cameras"][0]["name"], "Camera 1")
        self.assertEqual(cfg["cameras"][0]["safe_zone"],
                         [0.1, 0.1, 0.9, 0.9])

    def test_invalid_entries_skipped(self):
        cfg = self._load_in_tmp({"cameras": [
            {"name": "A", "type": "usb", "source": 0},
            {"type": "nope", "source": 0},
            {"name": "B", "type": "rtsp",
             "source": "rtsp://192.168.1.2/stream"},
            {"type": "usb", "source": -3},
        ]})
        self.assertEqual([c["name"] for c in cfg["cameras"]], ["A", "B"])

    def test_no_cameras_key_defaults_to_one(self):
        cfg = self._load_in_tmp({})
        self.assertEqual(len(cfg["cameras"]), 1)
        self.assertEqual(cfg["cameras"][0]["type"], "usb")
        self.assertEqual(cfg["cameras"][0]["source"], 0)

    def test_app_source_mentions_multicam(self):
        with open(APP_PATH, encoding="utf-8") as f:
            src = f.read()
        for marker in ("def select_camera", "def _rebuild_camera_bar",
                       "def _open_camera_dialog", "def _alert_prefix",
                       "cameras_mod.CameraSource",
                       "self._cam_states"):
            self.assertIn(marker, src, f"thieu {marker} trong app.py")


def _fake_timers(inactive=0.0, outside=0.0):
    return {"inactive_seconds": inactive, "inactive_target": 300.0,
            "outside_seconds": outside, "outside_target": 5.0,
            "missing_seconds": 0.0, "fall_seconds": 0.0,
            "fall_target": 3.0}


@unittest.skipUnless(_can_open_display(),
                     "can CustomTkinter + DISPLAY (Xvfb) de test GUI")
class TestV10SwitcherBar(unittest.TestCase):
    """CameraApp that: thanh chuyen camera + doi camera reset chip."""

    def _make_app(self, config_dict=None):
        import json
        import tempfile
        import ui_kit
        import app as app_mod

        self._tmp = tempfile.TemporaryDirectory()
        self._old_cwd = os.getcwd()
        os.chdir(self._tmp.name)
        if config_dict is not None:
            with open("config.json", "w", encoding="utf-8") as f:
                json.dump(config_dict, f)
        self.root = ui_kit.make_root()
        self.app = app_mod.CameraApp(self.root)
        self.root.update_idletasks()
        self.root.update()

    def tearDown(self):
        try:
            self.app.stop()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
        os.chdir(self._old_cwd)
        self._tmp.cleanup()

    def _bar_labels(self):
        labels = []
        for child in self.app._cam_bar.winfo_children():
            try:
                labels.append(child.cget("text"))
            except Exception:
                pass
        return labels

    def test_switcher_bar_renders_two_cameras(self):
        self._make_app({"cameras": [
            {"name": "Phòng khách", "type": "usb", "source": 0},
            {"name": "Phòng ngủ", "type": "usb", "source": 1},
        ]})
        self.assertEqual(len(self.app.cameras), 2)
        self.assertTrue(self.app._cam_bar.winfo_viewable(),
                        "thanh chuyen camera khong hien")
        labels = self._bar_labels()
        self.assertIn("Phòng khách", labels)
        self.assertIn("Phòng ngủ", labels)
        self.assertIn("＋ Thêm camera", labels)
        self.assertEqual(self.app._cam_index, 0)
        # Nut MO CAMERA + nut Dieu khien van hien (khong bi thanh moi che).
        self.assertTrue(self.app.btn_start_big.winfo_viewable())

    def test_switch_camera_resets_chips(self):
        self._make_app({"cameras": [
            {"name": "Phòng khách", "type": "usb", "source": 0,
             "safe_zone": [0.15, 0.20, 0.85, 0.95]},
            {"name": "Phòng ngủ", "type": "usb", "source": 1,
             "safe_zone": [0.05, 0.05, 0.60, 0.60]},
        ]})
        app = self.app
        # Gia lap: camera 1 dang dem khong cu dong 250 giay.
        app._last_timers = _fake_timers(inactive=250.0)
        app._update_chips()
        self.root.update()
        frame, lab, _bar, _name = app._chips["inactive"]
        self.assertIn("250", lab.cget("text"))
        # Camera 2 chua co runtime -> dong ho ve 0, vung doi theo.
        app.select_camera(1)
        self.root.update()
        self.assertEqual(app._cam_index, 1)
        self.assertIsNone(app._last_timers)
        self.assertEqual(app._zone, (0.05, 0.05, 0.60, 0.60))
        frame, lab, _bar, _name = app._chips["inactive"]
        self.assertIn("—", lab.cget("text"),
                      "doi camera ma chip van hien dong ho camera cu")
        # Quay lai camera 1: dong ho cu khong tu phuc hoi (chua chay
        # that) nhung vung phai ve dung camera 1.
        app.select_camera(0)
        self.root.update()
        self.assertEqual(app._cam_index, 0)
        self.assertEqual(app._zone, (0.15, 0.20, 0.85, 0.95))

    def test_switch_camera_keeps_other_runtime_timers(self):
        self._make_app({"cameras": [
            {"name": "Phòng khách", "type": "usb", "source": 0},
            {"name": "Phòng ngủ", "type": "usb", "source": 1},
        ]})
        app = self.app
        # Gia lap runtime da co san cua camera 2 (nhu sau 1 lan chay).
        app._cam_states[1] = {"detector": None, "manager": None,
                              "last_alert_text": {}, "last_alert_photo": {},
                              "timers": _fake_timers(inactive=42.0)}
        app._last_timers = _fake_timers(inactive=250.0)
        app.select_camera(1)
        self.root.update()
        self.assertEqual(app._last_timers["inactive_seconds"], 42.0)
        frame, lab, _bar, _name = app._chips["inactive"]
        self.assertIn("42", lab.cget("text"))

    def test_single_camera_default_bar(self):
        self._make_app(None)
        self.assertEqual(len(self.app.cameras), 1)
        self.assertEqual(self.app.cameras[0]["name"], "Camera 1")
        labels = self._bar_labels()
        self.assertIn("Camera 1", labels)
        self.assertIn("＋ Thêm camera", labels)
        # Camera 1 duy nhat: canh bao khong gan tien to.
        self.assertEqual(self.app._alert_prefix(), "")

    def test_alert_prefix_with_two_cameras(self):
        self._make_app({"cameras": [
            {"name": "Phòng khách", "type": "usb", "source": 0},
            {"name": "Phòng ngủ", "type": "usb", "source": 1},
        ]})
        self.assertEqual(self.app._alert_prefix(), "[Phòng khách] ")
        self.app.select_camera(1)
        self.assertEqual(self.app._alert_prefix(), "[Phòng ngủ] ")


if __name__ == "__main__":
    unittest.main()
