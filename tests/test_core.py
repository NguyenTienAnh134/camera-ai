# tests/test_core.py
# Test headless cho Camera AI - khong can webcam, khong can YOLO that,
# khong can Telegram that, khong can token that.
# Chay:  python -m pytest tests/test_core.py -v
#   hoac: python tests/test_core.py
"""Headless logic tests: detectors, 3x repeat, 5-min cooldown, ack."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from camera_ai_core import (
    AlertManager, DetectorState, box_aspect, is_inside_zone, is_lying,
)


class FakeClock:
    # Bat dau luc 12h trua ngay 2026-12-01 (gio dia phuong) de mac dinh
    # la BAN NGAY - quan trong tu v4 vi ban dem co out_time ngan hon.
    # Dung epoch 1000 (00:16 dem) se lam cac test vung cu sai.
    def __init__(self, start=None):
        if start is None:
            start = time.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1))
        self.now = start

    def time(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class TestGeometry(unittest.TestCase):
    def test_aspect_standing_vs_lying(self):
        self.assertAlmostEqual(box_aspect(0, 0, 100, 200), 0.5)
        self.assertAlmostEqual(box_aspect(0, 0, 200, 100), 2.0)
        self.assertFalse(is_lying(0, 0, 100, 200))   # dung: cao > rong
        self.assertTrue(is_lying(0, 0, 200, 100))    # nam: rong > cao

    def test_zone(self):
        # Khung 640x480, vung mac dinh 0.15,0.20,0.85,0.95
        self.assertTrue(is_inside_zone(320, 240, 640, 480))
        self.assertFalse(is_inside_zone(10, 240, 640, 480))   # trai
        self.assertFalse(is_inside_zone(630, 240, 640, 480))  # phai
        self.assertFalse(is_inside_zone(320, 10, 640, 480))   # tren


class TestDetector(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.det = DetectorState(fall_time=3.0, out_time=5.0,
                                 inactivity_time=30.0)

    def _standing_centre(self):
        # Hop dung 100x200, tam (320, 240) -> trong vung an toan.
        return (270, 140, 370, 340)

    def test_fall_needs_3s_continuous(self):
        lying = (220, 190, 420, 290)  # rong 200, cao 100
        st = self.det.update(lying, 640, 480, self.clock.time())
        self.assertFalse(st["lying"])
        self.clock.advance(2.0)
        st = self.det.update(lying, 640, 480, self.clock.time())
        self.assertFalse(st["lying"])
        self.clock.advance(1.5)  # tong 3.5 giay
        st = self.det.update(lying, 640, 480, self.clock.time())
        self.assertTrue(st["lying"])

    def test_fall_resets_when_standing_up(self):
        lying = (220, 190, 420, 290)
        self.det.update(lying, 640, 480, self.clock.time())
        self.clock.advance(4.0)
        st = self.det.update(lying, 640, 480, self.clock.time())
        self.assertTrue(st["lying"])
        st = self.det.update(self._standing_centre(), 640, 480, self.clock.time())
        self.assertFalse(st["lying"])

    def test_zone_needs_5s_continuous(self):
        outside = (0, 140, 100, 340)  # tam x=50, ngoai vung trai
        st = self.det.update(outside, 640, 480, self.clock.time())
        self.assertFalse(st["outside"])
        self.clock.advance(4.0)
        st = self.det.update(outside, 640, 480, self.clock.time())
        self.assertFalse(st["outside"])
        self.clock.advance(2.0)
        st = self.det.update(outside, 640, 480, self.clock.time())
        self.assertTrue(st["outside"])

    def test_inactivity_30s_then_move_resets(self):
        box = self._standing_centre()
        # v4.1: EMA can 30 frame am truoc khi chot moc tham chieu (o toc
        # do that ~10 frame/giay chi mat 3 giay). Nap 30 frame dung yen.
        for _ in range(30):
            st = self.det.update(box, 640, 480, self.clock.time())
            self.clock.advance(0.1)
        self.assertFalse(st["inactive"])
        self.clock.advance(27.0)
        st = self.det.update(box, 640, 480, self.clock.time())
        self.assertFalse(st["inactive"])
        self.clock.advance(2.0)
        st = self.det.update(box, 640, 480, self.clock.time())
        self.assertTrue(st["inactive"])
        # Cu dong that (>25 px, giu nguyen vi tri moi): EMA (alpha 0.05)
        # tien toi vi tri moi sau ~6 frame, xac nhan sau them 6 frame.
        # v4.1: 1 frame nhay don le KHONG reset nua (do la nhieu YOLO).
        moved = (370, 140, 470, 340)
        for _ in range(12):
            self.clock.advance(0.1)
            st = self.det.update(moved, 640, 480, self.clock.time())
        self.assertFalse(st["inactive"])

    def test_no_person_grace_then_reset(self):
        # v3: mat dau vai frame thi GIU dong ho (grace 15 frame), qua
        # grace moi reset nhu khong thay nguoi.
        lying = (220, 190, 420, 290)
        self.det.update(lying, 640, 480, self.clock.time())
        self.clock.advance(4.0)
        st = self.det.update(lying, 640, 480, self.clock.time())
        self.assertTrue(st["lying"])
        # Mat dau 5 frame: van giu dong ho te nga
        for _ in range(5):
            st = self.det.update(None, 640, 480, self.clock.time())
        self.assertFalse(st["person_found"])
        self.assertGreaterEqual(st["fall_seconds"], 4.0)
        # Mat dau them 15 frame nua (tong > 15): reset het
        for _ in range(15):
            st = self.det.update(None, 640, 480, self.clock.time())
        self.assertFalse(st["person_found"])
        self.assertEqual(st["fall_seconds"], 0.0)
        self.assertFalse(st["inactive"])


class TestAlertManager(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.sent = []
        self.saved = []

        def sender(text, photo_path, kind):
            self.sent.append((text, photo_path, kind))

        def saver(frame, path):
            self.saved.append(path)
            # Ghi file that nho (gia lap anh) de kiem tra duong dan.
            with open(path, "wb") as f:
                f.write(b"FAKE-JPG")

        self.mgr = AlertManager(
            repeat=3, interval=10.0, cooldown=300.0,
            sender=sender, saver=saver, beeper=lambda: None,
            clock=self.clock.time, sleeper=lambda s: self.clock.advance(s),
            async_repeat=False, alerts_dir="/tmp/camera_ai_test_alerts")

    def test_repeat_3_times_with_labels(self):
        ok = self.mgr.trigger("fall", "CANH BAO: Phat hien te nga!", frame=b"frame")
        self.assertTrue(ok)
        self.assertEqual(len(self.sent), 3)
        self.assertIn("(lan 1/3)", self.sent[0][0])
        self.assertIn("(lan 2/3)", self.sent[1][0])
        self.assertIn("(lan 3/3)", self.sent[2][0])
        self.assertEqual(self.sent[0][2], "fall")
        self.assertEqual(len(self.saved), 1)  # chi luu 1 anh / dot

    def test_cooldown_5_minutes_blocks_repeat_batch(self):
        self.mgr.trigger("fall", "CANH BAO", frame=b"f")
        self.assertEqual(len(self.sent), 3)
        # Luu y: dot gui 3 lan da lam dong ho gia tien 20 giay (2 x 10 giay
        # giua cac lan gui), nen tu luc trigger la 1000, dong ho dang o 1020.
        # Goi lai ngay lap tuc -> bi chan
        ok = self.mgr.trigger("fall", "CANH BAO", frame=b"f")
        self.assertFalse(ok)
        self.assertEqual(len(self.sent), 3)
        # Sau 279 giay nua (tong 299 giay tu dot truoc) van bi chan
        self.clock.advance(279)
        self.assertFalse(self.mgr.trigger("fall", "CANH BAO", frame=b"f"))
        # Sau du 300 giay -> duoc gui dot moi
        self.clock.advance(2)
        self.assertTrue(self.mgr.trigger("fall", "CANH BAO", frame=b"f"))
        self.assertEqual(len(self.sent), 6)

    def test_cooldown_is_per_kind(self):
        self.mgr.trigger("fall", "TE NGA", frame=b"f")
        # Loai khac khong bi anh huong boi cooldown cua fall
        self.assertTrue(self.mgr.trigger("zone", "ROI VUNG", frame=b"f"))

    def test_ack_stops_further_sends(self):
        self.mgr.set_ack("fall")
        self.assertFalse(self.mgr.trigger("fall", "TE NGA", frame=b"f"))
        self.assertEqual(self.sent, [])
        self.mgr.clear_ack("fall")
        self.assertTrue(self.mgr.trigger("fall", "TE NGA", frame=b"f"))
        self.assertEqual(len(self.sent), 3)

    def test_ack_mid_repeat_stops_remaining(self):
        calls = []
        holder = {}

        def sender(text, photo_path, kind):
            calls.append(text)
            # Nguoi nhan bam nut xac nhan ngay sau lan gui 1
            holder["mgr"].set_ack(kind)

        mgr = AlertManager(repeat=3, interval=10.0, cooldown=300.0,
                           sender=sender, saver=lambda f, p: None,
                           beeper=None, clock=self.clock.time,
                           sleeper=lambda s: None, async_repeat=False,
                           alerts_dir="/tmp/camera_ai_test_alerts")
        holder["mgr"] = mgr
        mgr.trigger("zone", "ROI VUNG", frame=b"f")
        self.assertEqual(len(calls), 1)  # chi gui lan 1, dung 2 lan sau


class TestTelegramAckModule(unittest.TestCase):
    def test_ack_keyboard_and_flags(self):
        import telegram_alert
        kb = telegram_alert._ack_keyboard("fall")
        btn = kb["inline_keyboard"][0][0]
        self.assertEqual(btn["callback_data"], "ack_fall")
        self.assertIn("Đã nhận", btn["text"])
        telegram_alert.clear_ack("fall")
        self.assertFalse(telegram_alert.is_acknowledged("fall"))
        telegram_alert.set_ack("fall")
        self.assertTrue(telegram_alert.is_acknowledged("fall"))
        telegram_alert.clear_ack("fall")

    def test_send_without_config_does_not_crash(self):
        import telegram_alert
        # Khong co token that trong moi truong test -> phai tra False, khong raise.
        self.assertFalse(telegram_alert.send_telegram_message("test", kind="fall"))


class TestCanvasBugFix(unittest.TestCase):
    def test_app_uses_canvas_640x480_not_tiny_label(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "app.py"), encoding="utf-8") as f:
            src = f.read()
        # Chap nhan Canvas(video_card, ...) hoac Canvas(left, ...) mien la 640x480
        self.assertIn("tk.Canvas(", src)
        self.assertIn("width=640, height=480", src)
        self.assertIn("CAP_PROP_FRAME_WIDTH, 640", src)
        self.assertIn("CAP_PROP_FRAME_HEIGHT, 480", src)
        self.assertNotIn("width=80, height=30", src)
        self.assertIn("create_image(0, 0", src)

    def test_no_real_token_in_repo_files(self):
        import re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        # Khong file nao duoc chua token Telegram that (dang
        # <so>:<chuoi dai>). Chi duoc chua placeholder.
        # Khong nhung bat ky gia tri token cu the nao vao day.
        token_re = re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b")
        for name in os.listdir(root):
            if name.endswith(".py") or name.endswith(".json") or name.endswith(".md"):
                with open(os.path.join(root, name), encoding="utf-8",
                          errors="ignore") as f:
                    content = f.read()
                self.assertIsNone(token_re.search(content), msg=name)
        # File cau hinh that khong duoc ton tai trong repo nay.
        self.assertFalse(os.path.exists(os.path.join(root, "telegram_config.py")))
        self.assertFalse(os.path.exists(os.path.join(root, "config.json")))


class TestPoseFall(unittest.TestCase):
    def test_torso_angle_upright_vs_horizontal(self):
        from camera_ai_core import pose_is_lying, torso_angle_deg
        # Vai o tren hong, than dung -> goc ~0
        self.assertAlmostEqual(torso_angle_deg((320, 140), (320, 240)), 0.0, places=1)
        # Vai ngang hong, than nam ngang -> goc ~90
        self.assertAlmostEqual(torso_angle_deg((420, 240), (320, 240)), 90.0, places=1)
        # Vai cheo 45 do
        self.assertAlmostEqual(torso_angle_deg((370, 190), (320, 240)), 45.0, places=0)
        self.assertFalse(pose_is_lying((320, 140), (320, 240)))
        self.assertTrue(pose_is_lying((420, 240), (320, 240)))
        self.assertIsNone(pose_is_lying(None, (320, 240)))

    def test_fall_score_needs_both_signals_when_pose_available(self):
        from camera_ai_core import fall_candidate, fall_score
        self.assertEqual(fall_score(True, True, True), 1.0)
        self.assertEqual(fall_score(True, False, True), 0.5)   # box nam, tu the dung
        self.assertEqual(fall_score(False, True, True), 0.5)   # box dung, tu the nam
        self.assertEqual(fall_score(False, False, True), 0.0)
        # Khong co tu the -> box-only nhu ban cu
        self.assertEqual(fall_score(True, None, False), 1.0)
        self.assertEqual(fall_score(False, None, False), 0.0)
        self.assertTrue(fall_candidate(True, True))
        self.assertFalse(fall_candidate(True, False))  # chi box nam thi chua du
        self.assertTrue(fall_candidate(True, None))    # khong co pose -> box du

    def test_pose_veto_prevents_false_fall(self):
        # Hop nam nhung tu the dung (cui xuong nhat do) -> khong bao te nga.
        clock = FakeClock()
        det = DetectorState(fall_time=3.0, out_time=5.0, inactivity_time=30.0)
        lying = (220, 190, 420, 290)
        for i in range(5):
            st = det.update(lying, 640, 480, clock.time(), pose_lying=False)
            clock.advance(1.0)
        self.assertFalse(st["lying"])
        self.assertEqual(st["fall_score"], 0.5)
        # Cung hop do, tu the nam -> bao te nga sau du 3 giay
        det2 = DetectorState(fall_time=3.0, out_time=5.0, inactivity_time=30.0)
        clock2 = FakeClock()
        for i in range(4):
            st = det2.update(lying, 640, 480, clock2.time(), pose_lying=True)
            clock2.advance(1.0)
        self.assertTrue(st["lying"])

    def test_vote_smoothing_ignores_single_flicker(self):
        clock = FakeClock()
        det = DetectorState(fall_time=0.5, out_time=5.0, inactivity_time=30.0)
        lying = (220, 190, 420, 290)
        standing = (270, 140, 370, 340)
        # Nam 1 frame, dung ngay (nhieu) -> khong tinh la nam
        det.update(lying, 640, 480, clock.time())
        st = det.update(standing, 640, 480, clock.time())
        self.assertFalse(st["smoothed_lying"])
        self.assertEqual(st["fall_seconds"], 0.0)

    def test_valid_box_filter(self):
        from camera_ai_core import is_valid_person_box
        self.assertTrue(is_valid_person_box(270, 140, 370, 340))   # dung 100x200
        self.assertTrue(is_valid_person_box(220, 190, 420, 290))   # nam 200x100
        self.assertFalse(is_valid_person_box(300, 200, 330, 230))  # hop ti 30x30

    def test_tracking_new_person_resets_timers(self):
        clock = FakeClock()
        det = DetectorState(fall_time=3.0, out_time=5.0, inactivity_time=30.0)
        lying = (220, 190, 420, 290)
        det.update(lying, 640, 480, clock.time())
        clock.advance(4.0)
        st = det.update(lying, 640, 480, clock.time())
        self.assertTrue(st["lying"])
        tid = st["track_id"]
        # Cung hop nam nhung o goc khac hoan toan (tam nhay >150 px)
        # -> coi la nguoi khac, reset dong ho te nga
        far_lying = (420, 300, 620, 400)
        st = det.update(far_lying, 640, 480, clock.time())
        self.assertNotEqual(st["track_id"], tid)
        self.assertFalse(st["lying"])


class TestFrameSkip(unittest.TestCase):
    def test_should_run_detection(self):
        from camera_ai_core import should_run_detection
        self.assertTrue(should_run_detection(0, 3))
        self.assertFalse(should_run_detection(1, 3))
        self.assertFalse(should_run_detection(2, 3))
        self.assertTrue(should_run_detection(3, 3))
        self.assertTrue(should_run_detection(5, 1))  # skip=1: chay moi frame
        self.assertTrue(should_run_detection(0, 0))  # skip<=0: ve 1, khong chia 0


class TestLicense(unittest.TestCase):
    def test_key_format(self):
        import license as lic
        self.assertTrue(lic.validate_license_key("CAMERA-AI-DEMO-2026-XXXX"))
        self.assertTrue(lic.validate_license_key("camera-ai-abcdefgh"))
        self.assertFalse(lic.validate_license_key("CAMERA-AI-ABC"))  # qua ngan
        self.assertFalse(lic.validate_license_key("CAMERA-12345678"))
        self.assertFalse(lic.validate_license_key(""))
        self.assertFalse(lic.validate_license_key(None))

    def test_trial_7_days(self):
        import license as lic
        self.assertEqual(lic.trial_days_left("2026-12-01", today="2026-12-01"), 7)
        self.assertEqual(lic.trial_days_left("2026-12-01", today="2026-12-04"), 4)
        self.assertEqual(lic.trial_days_left("2026-12-01", today="2026-12-08"), 0)
        self.assertEqual(lic.trial_days_left("2026-12-01", today="2026-12-20"), 0)
        self.assertEqual(lic.trial_days_left("", today="2026-12-01"), 7)

    def test_license_status(self):
        import license as lic
        st = lic.license_status({"first_run_date": "2026-12-01", "license_key": ""},
                                today="2026-12-03")
        self.assertEqual(st["status"], "trial")
        self.assertEqual(st["days_left"], 5)
        st = lic.license_status({"first_run_date": "2026-12-01", "license_key": ""},
                                today="2026-12-10")
        self.assertEqual(st["status"], "expired")
        st = lic.license_status({"first_run_date": "2026-11-01",
                                 "license_key": "CAMERA-AI-DEMO-2026-XXXX"})
        self.assertEqual(st["status"], "licensed")
        self.assertIn("còn 5 ngày", lic.license_label(
            {"first_run_date": "2026-12-01", "license_key": ""}, today="2026-12-03"))

    def test_ensure_first_run_sets_today(self):
        import license as lic
        cfg, changed = lic.ensure_first_run({})
        self.assertTrue(changed)
        self.assertTrue(lic.parse_date(cfg["first_run_date"]) is not None)
        cfg2, changed2 = lic.ensure_first_run({"first_run_date": "2026-12-01"})
        self.assertFalse(changed2)
        self.assertEqual(cfg2["first_run_date"], "2026-12-01")


class TestAlertHistory(unittest.TestCase):
    def test_append_and_load(self):
        import tempfile
        from camera_ai_core import AlertHistory
        with tempfile.TemporaryDirectory() as d:
            h = AlertHistory(history_file=os.path.join(d, "history.json"))
            self.assertEqual(h.load(), [])
            e = h.append("fall", "CANH BAO: Te nga!", photo_path="a.jpg",
                         video_path="a.mp4", when="2026-12-01 01:00:00")
            self.assertEqual(e["kind"], "fall")
            self.assertEqual(e["video"], "a.mp4")
            self.assertEqual(len(h.load()), 1)
            self.assertEqual(len(h.recent(20)), 1)

    def test_corrupt_file_returns_empty(self):
        import tempfile
        from camera_ai_core import AlertHistory
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "history.json")
            with open(p, "w", encoding="utf-8") as f:
                f.write("{khong phai json")
            self.assertEqual(AlertHistory(history_file=p).load(), [])

    def test_max_entries_cap(self):
        import tempfile
        from camera_ai_core import AlertHistory
        with tempfile.TemporaryDirectory() as d:
            h = AlertHistory(history_file=os.path.join(d, "history.json"),
                             max_entries=3)
            for i in range(5):
                h.append("fall", f"bao {i}")
            self.assertEqual(len(h.load()), 3)
            self.assertEqual(h.load()[-1]["text"], "bao 4")


class TestVideoClipRecorder(unittest.TestCase):
    def test_ring_buffer_keeps_last_frames(self):
        from camera_ai_core import VideoClipRecorder
        rec = VideoClipRecorder(max_frames=5, fps=15)
        for i in range(8):
            rec.add_frame(f"frame-{i}")
        self.assertEqual(len(rec), 5)
        self.assertEqual(list(rec.buffer)[0], "frame-3")

    def test_save_clip_real_mp4_when_cv2_available(self):
        import tempfile
        from camera_ai_core import VideoClipRecorder
        try:
            import cv2
            import numpy as np
        except Exception:
            self.skipTest("Khong co cv2/numpy trong lab, bo qua ghi mp4 that")
        rec = VideoClipRecorder(max_frames=10, fps=15)
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        for _ in range(5):
            rec.add_frame(frame)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "clip.mp4")
            self.assertTrue(rec.save_clip(path))
            self.assertTrue(os.path.exists(path))
            self.assertGreater(os.path.getsize(path), 0)
            cap = cv2.VideoCapture(path)
            self.assertTrue(cap.isOpened())
            ok, _ = cap.read()
            self.assertTrue(ok)
            cap.release()

    def test_save_clip_empty_buffer_is_false(self):
        from camera_ai_core import VideoClipRecorder
        rec = VideoClipRecorder(max_frames=10, fps=15)
        self.assertFalse(rec.save_clip("/tmp/camera_ai_nope_clip.mp4"))


class TestAppV3Features(unittest.TestCase):
    def _app_src(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "app.py"), encoding="utf-8") as f:
            return f.read()

    def test_app_v3_markers(self):
        src = self._app_src()
        # Hieu nang: YOLO moi N frame, thread rieng, FPS
        self.assertIn("frame_skip", src)
        self.assertIn("should_run_detection", src)
        self.assertIn("threading.Thread", src)
        self.assertIn("FPS:", src)
        # Do chinh xac: MediaPipe Pose + loc phieu
        self.assertIn("mediapipe", src)
        self.assertIn("pose_is_lying", src)
        # Video clip + lich su (history.json nam trong camera_ai_core,
        # app.py dung AlertHistory cua core).
        self.assertIn("VideoClipRecorder", src)
        self.assertIn("save_clip", src)
        self.assertIn("AlertHistory", src)
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "camera_ai_core.py"), encoding="utf-8") as f:
            self.assertIn("history.json", f.read())
        # Ve vung an toan bang chuot
        self.assertIn("ButtonPress-1", src)
        self.assertIn("ButtonRelease-1", src)
        self.assertIn("safe_zone", src)
        # Giao dien: doi kich thuoc + sang/toi + test canh bao + am bao
        self.assertIn("minsize", src)
        self.assertIn("Giao diện", src)
        # v5: nut Test doi thanh tieng Viet co dau theo UI_PLAN_v5.md.
        self.assertIn("Test cảnh báo", src)
        self.assertIn("alarm_sound", src)
        # Ban quyen dung thu 7 ngay
        self.assertIn("license", src)
        self.assertIn("CAMERA-AI-", src)
        # Mat camera: tu mo lai
        self.assertIn("Mat ket noi camera", src)
        # Log loi ra file, khong crash
        self.assertIn("app.log", src)

    def test_telegram_video_sender_exists(self):
        import telegram_alert
        self.assertTrue(hasattr(telegram_alert, "send_telegram_video"))
        # Khong co cau hinh -> tra False, khong raise, khong gui di dau
        self.assertFalse(telegram_alert.send_telegram_video(
            "/tmp/khong-co-file.mp4", kind="fall"))

    def test_main_uses_frame_skip_and_history(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "main.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("should_run_detection", src)
        self.assertIn("AlertHistory", src)
        self.assertIn("VideoClipRecorder", src)
        self.assertIn("Mat ket noi camera", src)


class TestPolygonZone(unittest.TestCase):
    def test_point_in_polygon_square_and_triangle(self):
        from camera_ai_core import point_in_polygon
        square = [(0, 0), (10, 0), (10, 10), (0, 10)]
        self.assertTrue(point_in_polygon(5, 5, square))
        self.assertFalse(point_in_polygon(15, 5, square))
        self.assertFalse(point_in_polygon(5, 5, [(0, 0), (1, 0)]))  # < 3 diem
        tri = [(0, 0), (10, 0), (5, 10)]
        self.assertTrue(point_in_polygon(5, 3, tri))
        self.assertFalse(point_in_polygon(9, 9, tri))

    def test_polygon_zone_overrides_rectangle(self):
        from camera_ai_core import is_inside_safe
        # Polygon nho o goc trai tren; diem (320,240) trong chu nhat mac
        # dinh nhung ngoai polygon -> phai la False.
        poly = [[0.05, 0.05], [0.30, 0.05], [0.30, 0.30], [0.05, 0.30]]
        self.assertTrue(is_inside_safe(100, 100, 640, 480, polygon=poly))
        self.assertFalse(is_inside_safe(320, 240, 640, 480, polygon=poly))
        # Khong co polygon -> ve chu nhat cu.
        self.assertTrue(is_inside_safe(320, 240, 640, 480, polygon=[]))
        self.assertFalse(is_inside_safe(10, 240, 640, 480, polygon=None))

    def test_detector_uses_polygon(self):
        clock = FakeClock()
        poly = [[0.05, 0.05], [0.30, 0.05], [0.30, 0.30], [0.05, 0.30]]
        det = DetectorState(fall_time=3.0, out_time=1.0, inactivity_time=30.0,
                            safe_polygon=poly)
        # Hop dung tam (320,240): trong chu nhat cu nhung ngoai polygon
        # -> phai bao outside sau 1 giay.
        box = (270, 140, 370, 340)
        st = det.update(box, 640, 480, clock.time())
        self.assertFalse(st["outside"])
        clock.advance(1.5)
        st = det.update(box, 640, 480, clock.time())
        self.assertTrue(st["outside"])


class TestNightMode(unittest.TestCase):
    def test_is_night_time_wraps_midnight(self):
        from camera_ai_core import is_night_time
        import time as _t
        # 23h dem, 3h dem, 12h trua khong phai dem (22h-05h).
        self.assertTrue(is_night_time(_t.mktime((2026, 12, 1, 23, 0, 0, 0, 0, -1))))
        self.assertTrue(is_night_time(_t.mktime((2026, 12, 2, 3, 0, 0, 0, 0, -1))))
        self.assertFalse(is_night_time(_t.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1))))
        self.assertFalse(is_night_time(_t.mktime((2026, 12, 1, 6, 0, 0, 0, 0, -1))))
        # Khung dem 0h-6h: 3h la dem, 12h khong phai dem.
        self.assertTrue(is_night_time(_t.mktime((2026, 12, 1, 3, 0, 0, 0, 0, -1)),
                                      night_start=0, night_end=6))
        self.assertFalse(is_night_time(_t.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1)),
                                       night_start=0, night_end=6))

    def test_night_out_time_is_shorter(self):
        import time as _t
        clock = FakeClock()
        det = DetectorState(fall_time=3.0, out_time=5.0, inactivity_time=30.0,
                            night_out_time=2.0)
        # Gia lap 23h dem: ra khoi vung 2,5 giay da bao (ban ngay can 5 giay).
        night_now = _t.mktime((2026, 12, 1, 23, 0, 0, 0, 0, -1))
        outside = (0, 140, 100, 340)
        st = det.update(outside, 640, 480, night_now)
        self.assertTrue(st["is_night"])
        self.assertEqual(st["out_time_effective"], 2.0)
        self.assertFalse(st["outside"])
        st = det.update(outside, 640, 480, night_now + 2.5)
        self.assertTrue(st["outside"])

    def test_enhance_dark_frame_never_crashes(self):
        from camera_ai_core import enhance_dark_frame
        try:
            import numpy as np
        except Exception:
            self.skipTest("Khong co numpy trong lab")
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        out = enhance_dark_frame(frame)
        self.assertEqual(out.shape, frame.shape)


class TestFallVelocity(unittest.TestCase):
    def test_fast_downward_centre_movement(self):
        clock = FakeClock()
        det = DetectorState(fall_time=3.0, out_time=5.0, inactivity_time=30.0)
        # Dung yen: tam y=240, van toc ~0.
        standing = (270, 140, 370, 340)
        st = det.update(standing, 640, 480, clock.time())
        self.assertAlmostEqual(st["fall_velocity"], 0.0, delta=1.0)
        self.assertFalse(st["fast_fall"])
        # 0,6 giay sau tam tut xuong 150 px (y 240 -> 390): van toc ~250 px/s.
        clock.advance(0.6)
        fallen = (220, 340, 420, 440)
        st = det.update(fallen, 640, 480, clock.time())
        self.assertGreater(st["fall_velocity"], 120.0)
        self.assertTrue(st["fast_fall"])

    def test_slow_lie_down_is_not_fast_fall(self):
        clock = FakeClock()
        det = DetectorState(fall_time=3.0, out_time=5.0, inactivity_time=30.0)
        standing = (270, 140, 370, 340)
        det.update(standing, 640, 480, clock.time())
        # Nam xuong tu tu trong 3 giay, tam chi tut 30 px.
        clock.advance(3.0)
        lying = (220, 205, 420, 305)  # tam y 255
        st = det.update(lying, 640, 480, clock.time())
        self.assertLess(st["fall_velocity"], 120.0)
        self.assertFalse(st["fast_fall"])


class TestBedZone(unittest.TestCase):
    def test_parse_bed_zone_rect_and_polygon(self):
        from camera_ai_core import is_inside_bed, parse_bed_zone
        self.assertIsNone(parse_bed_zone([]))
        self.assertIsNone(parse_bed_zone(None))
        self.assertEqual(parse_bed_zone([0.1, 0.2, 0.5, 0.6])[0], "rect")
        self.assertEqual(parse_bed_zone([[0, 0], [1, 0], [1, 1]])[0], "polygon")
        self.assertTrue(is_inside_bed(200, 200, 640, 480,
                                       bed_zone=[0.15, 0.20, 0.85, 0.95]))
        self.assertFalse(is_inside_bed(10, 10, 640, 480,
                                        bed_zone=[0.15, 0.20, 0.85, 0.95]))
        self.assertFalse(is_inside_bed(200, 200, 640, 480, bed_zone=[]))

    def test_lying_in_bed_does_not_trigger_fall(self):
        clock = FakeClock()
        det = DetectorState(fall_time=3.0, out_time=5.0, inactivity_time=30.0,
                            bed_zone=[0.15, 0.20, 0.85, 0.95])
        lying = (220, 190, 420, 290)  # tam (320, 240) nam trong vung giuong
        for _ in range(5):
            st = det.update(lying, 640, 480, clock.time())
            clock.advance(1.0)
        self.assertTrue(st["in_bed"])
        self.assertFalse(st["lying"])
        self.assertEqual(st["fall_seconds"], 0.0)

    def test_lying_outside_bed_still_triggers_fall(self):
        clock = FakeClock()
        det = DetectorState(fall_time=3.0, out_time=5.0, inactivity_time=30.0,
                            bed_zone=[0.05, 0.05, 0.20, 0.20])  # giuong o goc
        lying = (220, 190, 420, 290)  # tam (320, 240) ngoai giuong
        for _ in range(5):
            st = det.update(lying, 640, 480, clock.time())
            clock.advance(1.0)
        self.assertFalse(st["in_bed"])
        self.assertTrue(st["lying"])


class TestLongLyingUrgent(unittest.TestCase):
    def test_urgent_due_after_90s_lying_once_per_event(self):
        clock = FakeClock()
        det = DetectorState(fall_time=3.0, out_time=5.0, inactivity_time=30.0,
                            long_lying_time=90.0)
        lying = (220, 190, 420, 290)
        # Nam 3 giay -> bao te nga thuong, chua bao KHAN.
        for _ in range(4):
            st = det.update(lying, 640, 480, clock.time())
            clock.advance(1.0)
        self.assertTrue(st["lying"])
        self.assertFalse(st["long_lying"])
        self.assertFalse(st["urgent_due"])
        # Nam them toi 90 giay -> bao KHAN, chi 1 lan.
        clock.advance(86.0)
        st = det.update(lying, 640, 480, clock.time())
        self.assertTrue(st["long_lying"])
        self.assertTrue(st["urgent_due"])
        det.mark_urgent_sent()
        st = det.update(lying, 640, 480, clock.time())
        self.assertFalse(st["urgent_due"])  # da gui roi thi khong gui lai
        # Dung day lien tuc vai frame (loc phieu can vai frame de xac
        # nhan het nam) -> reset, su kien moi lai bao KHAN duoc.
        standing = (270, 140, 370, 340)
        for _ in range(5):
            st = det.update(standing, 640, 480, clock.time())
            clock.advance(1.0)
        self.assertFalse(st["lying"])
        self.assertFalse(det._urgent_sent)


class TestEscalation(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.sent_main = []
        self.sent_second = []
        self.mgr = AlertManager(
            repeat=1, interval=0.0, cooldown=300.0,
            sender=lambda t, p, k: self.sent_main.append((t, k)),
            saver=lambda f, p: None, beeper=None,
            clock=self.clock.time, sleeper=lambda s: None,
            async_repeat=False, alerts_dir="/tmp/camera_ai_test_alerts",
            escalation_sender=lambda t, p, k: self.sent_second.append((t, k)),
            escalation_minutes=5.0)

    def test_escalation_after_5_min_without_ack(self):
        self.assertTrue(self.mgr.trigger("fall", "TE NGA", frame=b"f"))
        self.assertFalse(self.mgr.escalation_due("fall"))
        self.clock.advance(4 * 60)
        self.assertFalse(self.mgr.check_escalation("fall", "TE NGA"))
        self.assertEqual(self.sent_second, [])
        self.clock.advance(61)  # tong 5 phut 1 giay
        self.assertTrue(self.mgr.check_escalation("fall", "TE NGA"))
        self.assertEqual(len(self.sent_second), 1)
        # Chi leo thang 1 lan / su kien.
        self.clock.advance(600)
        self.assertFalse(self.mgr.check_escalation("fall", "TE NGA"))
        self.assertEqual(len(self.sent_second), 1)

    def test_ack_prevents_escalation(self):
        self.mgr.trigger("fall", "TE NGA", frame=b"f")
        self.mgr.set_ack("fall")
        self.clock.advance(10 * 60)
        self.assertFalse(self.mgr.escalation_due("fall"))
        self.assertFalse(self.mgr.check_escalation("fall", "TE NGA"))
        self.assertEqual(self.sent_second, [])

    def test_no_escalation_sender_means_no_escalation(self):
        mgr = AlertManager(repeat=1, interval=0.0, cooldown=300.0,
                           sender=lambda t, p, k: None,
                           saver=lambda f, p: None, beeper=None,
                           clock=self.clock.time, sleeper=lambda s: None,
                           async_repeat=False, alerts_dir="/tmp/camera_ai_test_alerts")
        mgr.trigger("fall", "TE NGA", frame=b"f")
        self.clock.advance(10 * 60)
        self.assertFalse(mgr.escalation_due("fall"))


class TestAudioCry(unittest.TestCase):
    def test_cry_score_uses_yamnet_classes_19_and_20(self):
        import audio_alert
        scores = [0.0] * 521
        scores[19] = 0.05
        scores[20] = 0.04
        self.assertAlmostEqual(audio_alert.cry_score(scores), 0.09)
        self.assertAlmostEqual(audio_alert.cry_score({19: 0.05, 20: 0.04}), 0.09)
        self.assertEqual(audio_alert.cry_score(None), 0.0)
        self.assertEqual(audio_alert.cry_score([0.0] * 521), 0.0)

    def test_help_score_includes_shout_and_scream(self):
        import audio_alert
        scores = [0.0] * 521
        scores[6] = 0.03   # Shout
        scores[11] = 0.04  # Screaming
        self.assertAlmostEqual(audio_alert.help_score(scores), 0.07)

    def test_cry_needs_sustained_sound(self):
        import audio_alert
        det = audio_alert.CryDetector(threshold=0.08, sustain_seconds=2.5,
                                      cooldown=60.0)
        scores = [0.0] * 521
        scores[20] = 0.10  # Baby cry
        # 1 giay chua du.
        triggered, _ = det.update(scores, 1000.0)
        self.assertFalse(triggered)
        # 2,6 giay lien tuc -> bao.
        triggered, _ = det.update(scores, 1002.6)
        self.assertTrue(triggered)
        # Cooldown: ngay sau do khong bao lai.
        triggered, _ = det.update(scores, 1005.0)
        self.assertFalse(triggered)
        # Tieng ngan roi dut -> khong bao.
        det2 = audio_alert.CryDetector(threshold=0.08, sustain_seconds=2.5,
                                       cooldown=60.0)
        det2.update(scores, 1000.0)
        triggered, _ = det2.update([0.0] * 521, 1001.0)
        self.assertFalse(triggered)

    def test_audio_monitor_without_model_does_not_crash(self):
        import audio_alert
        # Khong co YAMNet trong lab -> start() tra False, khong raise.
        mon = audio_alert.AudioMonitor(on_cry=lambda s: None)
        self.assertFalse(mon.start())
        self.assertTrue(mon.status.startswith("loi"))
        self.assertFalse(mon._running)


class TestTelegramSecondChat(unittest.TestCase):
    def test_send_to_second_chat_without_config_returns_false(self):
        import telegram_alert
        self.assertFalse(telegram_alert.send_to_second_chat("test", kind="fall"))
        self.assertEqual(telegram_alert.get_second_chat_id(), "")

    def test_ack_kinds_include_urgent_and_cry(self):
        import telegram_alert
        for kind in ("urgent", "cry"):
            telegram_alert.clear_ack(kind)
            self.assertFalse(telegram_alert.is_acknowledged(kind))
            telegram_alert.set_ack(kind)
            self.assertTrue(telegram_alert.is_acknowledged(kind))
            telegram_alert.clear_ack(kind)


class TestAppV4Features(unittest.TestCase):
    def _read(self, name):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, name), encoding="utf-8") as f:
            return f.read()

    def test_app_v4_markers(self):
        src = self._read("app.py")
        self.assertIn("long_lying_time", src)
        self.assertIn("urgent_due", src)
        self.assertIn("KHẨN", src)
        self.assertIn("second_chat_id", src)
        self.assertIn("escalation", src)
        self.assertIn("safe_zone_polygon", src)
        self.assertIn("bed_zone", src)
        self.assertIn("night", src)
        self.assertIn("audio_alert", src)
        self.assertIn("Âm thanh", src)
        self.assertIn("enhance_dark_frame", src)
        self.assertIn("Vẽ polygon", src)
        self.assertIn("Vẽ vùng giường", src)

    def test_main_v4_markers(self):
        src = self._read("main.py")
        self.assertIn("urgent_due", src)
        self.assertIn("check_escalation", src)
        self.assertIn("safe_zone_polygon", src)
        self.assertIn("bed_zone", src)
        self.assertIn("is_night_time", src)

    def test_config_example_has_v4_keys(self):
        import json
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "config.example.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        for key in ("long_lying_time", "escalation_minutes", "second_chat_id",
                    "audio_enabled", "audio_threshold", "night_start",
                    "night_end", "night_out_time", "safe_zone_polygon",
                    "bed_zone"):
            self.assertIn(key, cfg)
        self.assertEqual(cfg["long_lying_time"], 90.0)
        self.assertEqual(cfg["audio_enabled"], False)
        self.assertEqual(cfg["night_start"], 22)
        self.assertEqual(cfg["night_end"], 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)


    def test_single_jitter_frame_does_not_reset(self):
        # v4.1: 1 frame tam nhay 100 px roi quay lai ngay (nhieu don le)
        # khong duoc reset dong ho khong cu dong.
        box = self._standing_centre()
        for _ in range(30):
            self.det.update(box, 640, 480, self.clock.time())
            self.clock.advance(0.1)
        self.clock.advance(28.0)
        st = self.det.update(box, 640, 480, self.clock.time())
        self.assertTrue(st["inactive"])
        moved = (370, 140, 470, 340)
        st = self.det.update(moved, 640, 480, self.clock.time())
        self.assertTrue(st["inactive"])  # 1 frame nhay -> van bao


class TestV41Bugfix(unittest.TestCase):
    """Hoi quy cho 2 loi nguoi dung bao 2026-12-01: khong cu dong va
    ra khoi vung an toan khong hoat dong (v4.1). Tam FakeClock la 12h
    trua (ban ngay) nen out_time mac dinh 5 giay, khong phai 2 giay dem."""

    def setUp(self):
        self.clock = FakeClock()
        self.det = DetectorState(fall_time=3.0, out_time=5.0,
                                 inactivity_time=30.0)

    def _box_at(self, cx, cy, w=100, h=200):
        return (cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2)

    def test_jitter_30px_still_triggers_inactivity(self):
        # Tam YOLO lac xen ke +-30 px moi frame (nhieu): truoc v4.1 thi
        # inactive_seconds mai ~0, khong bao gio bao.
        st = None
        for i in range(71):
            dx = 30 if i % 2 == 0 else -30
            dy = 30 if i % 2 == 0 else -30
            st = self.det.update(self._box_at(320 + dx, 240 + dy),
                                 640, 480, self.clock.time())
            self.clock.advance(0.5)
        self.assertTrue(st["inactive"])
        self.assertGreaterEqual(st["inactive_seconds"], 30.0)

    def test_jitter_random_30px_still_triggers_inactivity(self):
        # Cung vay voi nhieu ngau nhien (seed co dinh): 10 seed deu qua
        # khi quet ngoai test (xem TEST_REPORT_v4.md muc v4.1).
        import random
        rng = random.Random(1)
        st = None
        for _ in range(71):
            dx = rng.choice([-30, 30])
            dy = rng.choice([-30, 30])
            st = self.det.update(self._box_at(320 + dx, 240 + dy),
                                 640, 480, self.clock.time())
            self.clock.advance(0.5)
        self.assertTrue(st["inactive"])

    def test_real_move_100px_and_stays_resets_timer(self):
        # Cu dong that: tam nhay 100 px roi O YEN vi tri moi -> dong
        # ho khong cu dong phai reset (sau ~12 frame xac nhan, ~1,2 giay
        # o toc do that). Truoc v4.1 thi 1 frame nhay da reset ngay.
        box = self._box_at(320, 240)
        for _ in range(30):
            self.det.update(box, 640, 480, self.clock.time())
            self.clock.advance(0.1)
        self.clock.advance(29.0)
        st = self.det.update(box, 640, 480, self.clock.time())
        self.assertTrue(st["inactive"])
        moved = (370, 140, 470, 340)  # tam (420, 240), nhay 100 px
        for _ in range(12):
            self.clock.advance(0.1)
            st = self.det.update(moved, 640, 480, self.clock.time())
        self.assertFalse(st["inactive"])

    def test_walk_out_of_frame_keeps_zone_alert(self):
        # Nguoi dang o ngoai vung 6 giay (da bao), roi di khoi khung
        # hinh (box None): truoc v4.1 thi outside_seconds reset ve 0
        # sau grace 15 frame va khong bao nua.
        outside = self._box_at(50, 240)
        st = self.det.update(outside, 640, 480, self.clock.time())
        for _ in range(12):
            self.clock.advance(0.5)
            st = self.det.update(outside, 640, 480, self.clock.time())
        self.assertTrue(st["outside"])
        for _ in range(24):  # bien mat 12 giay
            self.clock.advance(0.5)
            st = self.det.update(None, 640, 480, self.clock.time())
        self.assertFalse(st["person_found"])
        self.assertTrue(st["outside"])
        self.assertGreaterEqual(st["outside_seconds"], 6.0)
        self.assertEqual(st["missing_status"], "KHONG THAY NGUOI")

    def test_inside_then_disappears_triggers_zone(self):
        # Nguoi dang trong vung roi bien mat khoi khung hinh > 10 giay
        # (di ra khoi phong): coi la roi khoi vung, phai bao.
        box = self._box_at(320, 240)
        for _ in range(30):
            self.det.update(box, 640, 480, self.clock.time())
            self.clock.advance(0.1)
        st = None
        for _ in range(24):  # bien mat 12 giay
            self.clock.advance(0.5)
            st = self.det.update(None, 640, 480, self.clock.time())
        self.assertTrue(st["outside"])
        self.assertGreaterEqual(st["missing_seconds"], 10.0)

    def test_empty_room_never_triggers_zone(self):
        # Phong trong tu dau (chua tung thay nguoi): bien mat khong
        # phai la roi vung, tuyet doi khong bao nham.
        st = None
        for _ in range(60):
            self.clock.advance(0.5)
            st = self.det.update(None, 640, 480, self.clock.time())
        self.assertFalse(st["outside"])
        self.assertEqual(st["outside_seconds"], 0.0)

    def test_falsy_zero_last_move_time(self):
        # v4.1: last_move_time == 0.0 la gia tri hop le, khong duoc
        # tinh inactive_seconds = 0 (loi `if last_move_time else`).
        self.det.last_move_time = 0.0
        self.det.last_center = (320, 240)
        st = self.det.update(self._box_at(320, 240), 640, 480, 30.0)
        self.assertAlmostEqual(st["inactive_seconds"], 30.0)

    def test_missing_zone_time_configurable(self):
        det = DetectorState(fall_time=3.0, out_time=5.0,
                            inactivity_time=30.0, missing_zone_time=5.0)
        box = self._box_at(320, 240)
        for _ in range(30):
            det.update(box, 640, 480, self.clock.time())
            self.clock.advance(0.1)
        st = None
        for _ in range(12):  # bien mat 6 giay > 5 giay cau hinh
            self.clock.advance(0.5)
            st = det.update(None, 640, 480, self.clock.time())
        self.assertTrue(st["outside"])


class TestV41AppMarkers(unittest.TestCase):
    """v4.1 o tang app: che do test + dong ho dem nguoc truc tiep."""

    def test_app_has_test_mode_and_timers(self):
        import os
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        src = open(os.path.join(here, "app.py"), encoding="utf-8").read()
        for marker in ("test_mode", "Chế độ test", "Không cử động:",
                       "Ngoài vùng:", "timers_text", "_last_timers"):
            self.assertIn(marker, src)
        import json
        cfg = json.loads(open(os.path.join(here, "config.example.json"),
                              encoding="utf-8").read())
        self.assertIs(cfg["test_mode"], False)
        self.assertEqual(cfg["missing_zone_time"], 10.0)
        self.assertEqual(cfg["inactivity_time"], 300.0)

    def test_main_handles_missing_person_zone(self):
        import os
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        src = open(os.path.join(here, "main.py"), encoding="utf-8").read()
        self.assertIn("KHONG THAY NGUOI", src)
        self.assertIn("test_mode", src)


class TestUIv5(unittest.TestCase):
    """Giao dien v5 (UI_PLAN_v5.md): ui_kit fallback + bo cuc moi.
    Test widget that chi chay khi co man hinh (DISPLAY); o lab
    headless thi bo qua, con test marker + import thi chay luon."""

    def _app_src(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "app.py"), encoding="utf-8") as f:
            return f.read()

    def test_ui_kit_imports_without_customtkinter(self):
        # Lab nay chua cai customtkinter -> HAS_CTK phai la False va
        # moi ham fallback van ton tai, goi duoc (khong raise ImportError).
        import ui_kit
        self.assertIsInstance(ui_kit.HAS_CTK, bool)
        for name in ("make_root", "make_card", "make_button", "make_entry",
                     "make_switch", "make_segmented", "make_scroll",
                     "make_progress", "set_progress", "make_textbox",
                     "append_text", "apply_theme", "make_toplevel"):
            self.assertTrue(callable(getattr(ui_kit, name)), msg=name)
        # Mau v5 theo plan muc 3.1.
        self.assertEqual(ui_kit.GREEN, "#16A34A")
        self.assertEqual(ui_kit.RED, "#DC2626")
        self.assertEqual(ui_kit.AMBER, "#D97706")
        self.assertEqual(ui_kit.AMBER_BG, "#FEF3C7")
        self.assertEqual(ui_kit.INDIGO, "#4F46E5")

    def test_ui_kit_fallback_constants_when_no_ctk(self):
        import ui_kit
        if ui_kit.HAS_CTK:
            self.skipTest("May nay co customtkinter, khong test duong fallback")
        self.assertIsNone(ui_kit.ctk)

    def test_app_does_not_import_customtkinter_directly(self):
        # Plan muc 1.4: chi ui_kit.py duoc import customtkinter.
        # Kiem tra lenh import that (regex), khong tinh dong comment
        # giai thich trong app.py.
        import re
        src = self._app_src()
        self.assertIsNone(
            re.search(r"(?m)^\s*(import customtkinter|from customtkinter)\b",
                      src))
        self.assertIn("import ui_kit", src)
        self.assertIn("ui_kit.make_root()", src)

    def test_app_v5_layout_markers(self):
        src = self._app_src()
        # v7.1: cua so vua man hinh that (khong con 1280x800 co dinh —
        # cao hon man 1366x768 cua user). Tinh theo winfo_screen*.
        self.assertIn("winfo_screenwidth", src)
        self.assertIn("winfo_screenheight", src)
        self.assertIn("min(1280", src)
        self.assertIn("min(780", src)
        # Header: pill ban dem + pill dung thu + nut theme.
        self.assertIn("night_badge_text", src)
        self.assertIn("license_pill", src)
        # Nut chinh: chi 2 nut mau day, dung qua ui_kit.
        self.assertIn('kind="primary"', src)
        self.assertIn('kind="danger"', src)
        self.assertIn("Bắt đầu giám sát", src)
        # Cot phai cuon duoc, the thu gon, segmented 3 che do ve.
        self.assertIn("make_scroll", src)
        self.assertIn("_collapsible", src)
        self.assertIn("_toggle_section", src)
        self.assertIn("make_segmented", src)
        self.assertIn("Vẽ polygon", src)
        self.assertIn("Vẽ vùng giường", src)
        # Switch thay checkbox.
        self.assertIn("make_switch", src)
        # 3 chip dem nguoc luon hien + thanh tien do + lich su 3 cot.
        self.assertIn("_chips", src)
        self.assertIn("_update_chips", src)
        self.assertIn("make_progress", src)
        self.assertIn("set_progress", src)
        self.assertIn("fall_seconds", src)
        # Nhat ky o cua so rieng, lich su bam doi de mo anh/clip.
        self.assertIn("_open_log_window", src)
        self.assertIn("_open_history_entry", src)
        self.assertIn("Double-Button-1", src)
        # Canvas video van la tk.Canvas (CustomTkinter khong co CTkCanvas).
        self.assertIn("tk.Canvas(", src)
        # Trang thai luon co mau + chu + ky hieu, khong chi dung mau.
        for marker in ("● ", "▲ ", "✖ "):
            self.assertIn(marker, src)

    def test_app_v5_theme_palette(self):
        src = self._app_src()
        for marker in ("amber_bg", "amber_text", "night_bg", "info_bg"):
            self.assertIn(marker, src)
        self.assertIn("#FEF3C7", src)   # nen vang chip dang dem
        self.assertIn("#4F46E5", src)   # indigo ban dem

    def test_requirements_pins_customtkinter(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "requirements.txt"),
                  encoding="utf-8") as f:
            req = f.read()
        self.assertIn("customtkinter==5.2.2", req)

    def test_ui_kit_widgets_fallback(self):
        # Can man hinh that; lab headless thi bo qua (khong fail).
        import tkinter as tk
        import ui_kit
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Khong co man hinh (DISPLAY), bo qua test widget")
        try:
            root.withdraw()
            card = ui_kit.make_card(root)
            card.pack()
            btn = ui_kit.make_button(card, text="Test", kind="primary",
                                     command=lambda: None)
            btn.pack()
            self.assertEqual(btn.cget("state"), "normal")
            btn.configure(state="disabled")
            self.assertEqual(btn.cget("state"), "disabled")
            entry = ui_kit.make_entry(card)
            entry.pack()
            entry.insert(0, "abc")
            self.assertEqual(entry.get(), "abc")
            var = tk.BooleanVar(value=False)
            sw = ui_kit.make_switch(card, "Bật", var)
            sw.pack()
            seg = ui_kit.make_segmented(
                card, [("Vẽ chữ nhật", "rect"), ("Vẽ polygon", "polygon")],
                command=lambda v: None)
            seg.pack()
            seg.set("polygon")
            bar = ui_kit.make_progress(card)
            bar.pack()
            ui_kit.set_progress(bar, 0.5)
            box = ui_kit.make_textbox(card)
            box.pack()
            ui_kit.append_text(box, "dong test\n")
        finally:
            root.destroy()

    def test_ui_kit_segmented_mapping(self):
        # Anh xa nhan hien thi -> gia tri phai dung. Duong CTk: goi
        # truc tiep _on_select (khong can click that); duong fallback:
        # bam nut that. Ca 2 can man hinh nen headless thi bo qua.
        import tkinter as tk
        import ui_kit
        try:
            root = tk.Tk() if not ui_kit.HAS_CTK else ui_kit.make_root()
        except tk.TclError:
            self.skipTest("Khong co man hinh (DISPLAY), bo qua test widget")
        try:
            root.withdraw()
            got = []
            seg = ui_kit.make_segmented(
                root, [("Vẽ chữ nhật", "rect"), ("Vẽ polygon", "polygon"),
                       ("Vẽ vùng giường", "bed")],
                command=lambda v: got.append(v))
            seg.pack()
            seg.set("polygon")
            if ui_kit.HAS_CTK:
                seg._on_select("Vẽ vùng giường")
            else:
                seg._buttons["bed"].invoke()
            self.assertEqual(got, ["bed"])
        finally:
            root.destroy()


# ================= v6: hieu chinh + bench + validate + ONNX =================

class TestCalibration(unittest.TestCase):
    def test_median_box_needs_min_samples(self):
        import calibration
        self.assertIsNone(calibration.median_box([(0, 0, 10, 10)]))
        self.assertIsNotNone(calibration.median_box(
            [(270, 140, 370, 340)] * 5))

    def test_standing_baseline(self):
        import calibration
        base = calibration.standing_baseline([(270, 140, 370, 340)] * 5)
        self.assertIsNotNone(base)
        self.assertAlmostEqual(base["centre"][0], 320.0)
        self.assertAlmostEqual(base["centre"][1], 240.0)
        self.assertAlmostEqual(base["height"], 200.0)

    def test_suggest_safe_zone_contains_person_and_min_size(self):
        import calibration
        zone = calibration.suggest_safe_zone([(270, 140, 370, 340)] * 5)
        self.assertIsNotNone(zone)
        self.assertEqual(len(zone), 4)
        for v in zone:
            self.assertGreaterEqual(v, 0.0)
            self.assertLessEqual(v, 1.0)
        self.assertGreaterEqual(zone[2] - zone[0], 0.50)
        self.assertGreaterEqual(zone[3] - zone[1], 0.60)
        # Tam nguoi (0.5, 0.5) phai nam trong vung goi y.
        self.assertTrue(zone[0] <= 0.5 <= zone[2])
        self.assertTrue(zone[1] <= 0.5 <= zone[3])

    def test_suggest_safe_zone_needs_samples(self):
        import calibration
        self.assertIsNone(calibration.suggest_safe_zone([]))

    def test_suggest_bed_zone(self):
        import calibration
        bed = calibration.suggest_bed_zone((220, 270, 420, 370))
        self.assertIsNotNone(bed)
        self.assertEqual(len(bed), 4)
        # Hop nam (220..420, 270..370) tren 640x480 + bien 0.05.
        self.assertAlmostEqual(bed[0], 220 / 640 - 0.05, places=3)
        self.assertAlmostEqual(bed[2], 420 / 640 + 0.05, places=3)
        self.assertIsNone(calibration.suggest_bed_zone((10, 10, 5, 5)))

    def test_build_and_apply_calibration(self):
        import calibration
        cal = calibration.build_calibration(
            [(270, 140, 370, 340)] * 5, [(220, 270, 420, 370)] * 5)
        self.assertIsNotNone(cal)
        self.assertTrue(cal["done"])
        cfg = calibration.apply_calibration(
            cal, {"safe_zone": [0.15, 0.2, 0.85, 0.95], "bed_zone": []})
        self.assertTrue(cfg["calibration_done"])
        self.assertEqual(cfg["safe_zone"], cal["suggested_safe_zone"])
        self.assertEqual(cfg["bed_zone"], cal["suggested_bed_zone"])
        self.assertEqual(cfg["calibration"], cal)

    def test_apply_calibration_none_keeps_config(self):
        import calibration
        cfg = {"safe_zone": [0.15, 0.2, 0.85, 0.95]}
        self.assertEqual(calibration.apply_calibration(None, cfg), cfg)

    def test_calibration_summary(self):
        import calibration
        self.assertIn("hiệu chỉnh",
                      calibration.calibration_summary(None).lower())
        cal = calibration.build_calibration(
            [(270, 140, 370, 340)] * 5, [(220, 270, 420, 370)] * 5)
        self.assertIn("hiệu chỉnh",
                      calibration.calibration_summary(cal).lower())


class TestValidateSynthetic(unittest.TestCase):
    def test_fall_clip_is_detected(self):
        from validate_dataset import score_clip, synthetic_clip
        det = DetectorState(fall_time=3.0)
        pred, delay = score_clip(det, synthetic_clip("fall", seed=0))
        self.assertTrue(pred)
        self.assertIsNotNone(delay)
        # Dung 2 giay + giu nam 3 giay moi bao (fall_time=3.0).
        self.assertGreaterEqual(delay, 4.5)
        self.assertLessEqual(delay, 6.0)

    def test_adl_walk_and_pickup_not_detected(self):
        from validate_dataset import score_clip, synthetic_clip
        for kind in ("adl_walk", "adl_pickup"):
            det = DetectorState(fall_time=3.0)
            pred, _ = score_clip(det, synthetic_clip(kind, seed=1))
            self.assertFalse(pred, f"{kind} khong duoc bao te")

    def test_adl_sleep_is_known_hard_case(self):
        # Nam yen tu dau (khong co bed_zone) se bao te — ca kho co y:
        # day chinh la ly do wizard buoc 2 phai do vung giuong.
        from validate_dataset import score_clip, synthetic_clip
        det = DetectorState(fall_time=3.0)
        pred, _ = score_clip(det, synthetic_clip("adl_sleep", seed=2))
        self.assertTrue(pred)

    def test_compute_metrics(self):
        from validate_dataset import compute_metrics
        results = [
            {"clip": "f1", "label": "fall", "predicted": True,
             "duration_s": 6.0},
            {"clip": "a1", "label": "adl", "predicted": False,
             "duration_s": 6.0},
            {"clip": "a2", "label": "adl", "predicted": False,
             "duration_s": 6.0},
            {"clip": "a3", "label": "adl", "predicted": True,
             "duration_s": 6.0},
        ]
        m = compute_metrics(results)
        self.assertEqual((m["TP"], m["FN"], m["FP"], m["TN"]), (1, 0, 1, 2))
        self.assertAlmostEqual(m["sensitivity"], 1.0)
        self.assertAlmostEqual(m["specificity"], 2 / 3)
        self.assertAlmostEqual(m["precision"], 0.5)
        self.assertAlmostEqual(m["false_alarm_rate"], 1 / 3)
        self.assertEqual(m["false_alarm_clips"], ["a3"])
        self.assertEqual(m["missed_clips"], [])

    def test_discover_clips_layouts(self):
        import tempfile
        from validate_dataset import discover_clips
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "Subject 1", "Fall"))
            os.makedirs(os.path.join(d, "Subject 1", "ADL"))
            open(os.path.join(d, "Subject 1", "Fall", "f1.mp4"), "w").close()
            open(os.path.join(d, "Subject 1", "ADL", "a1.mp4"), "w").close()
            open(os.path.join(d, "Subject 1", "ADL", "ghi_chu.txt"), "w").close()
            found = discover_clips(d)
            self.assertEqual(len(found), 2)
            labels = dict((os.path.basename(p), lab) for p, lab in found)
            self.assertEqual(labels["f1.mp4"], "fall")
            self.assertEqual(labels["a1.mp4"], "adl")

    def test_synthetic_unknown_kind_raises(self):
        from validate_dataset import synthetic_clip
        with self.assertRaises(ValueError):
            synthetic_clip("khong_co_loai_nay")


class TestBench(unittest.TestCase):
    def test_run_config_without_yolo_does_not_crash(self):
        import bench
        row = bench.run_config(None, None, None, 5, 640, 3,
                               {"cv2": None, "numpy": None, "psutil": None})
        self.assertIsNone(row["yolo_ms"])
        self.assertIsNotNone(row["detector_ms"])
        self.assertGreater(row["display_fps"], 0)
        self.assertIsNone(row["detect_fps"])
        self.assertEqual(row["verdict"], "DAT")

    def test_verdict_thresholds(self):
        import bench
        base = {"display_fps": 20.0, "detect_fps": 8.0, "cpu_pct": 50.0}
        self.assertEqual(bench.verdict(base), "DAT")
        slow = dict(base, display_fps=10.0)
        self.assertIn("KHONG DAT", bench.verdict(slow))
        slow_det = dict(base, detect_fps=3.0)
        self.assertIn("KHONG DAT", bench.verdict(slow_det))
        hot = dict(base, cpu_pct=90.0)
        self.assertIn("KHONG DAT", bench.verdict(hot))
        # Khau khong do duoc (None) thi bo qua, khong tinh rot.
        self.assertEqual(bench.verdict(
            {"display_fps": None, "detect_fps": None, "cpu_pct": None}), "DAT")

    def test_bench_cli_runs_headless(self):
        import bench
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = bench.main(["--frames", "2",
                             "--configs", "640:3,320:3"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("KET QUA", out)
        self.assertIn("640", out)
        self.assertIn("320", out)

    def test_synthetic_frame_without_numpy(self):
        import bench
        self.assertIsNone(bench.make_synthetic_frame(None))


class TestExportOnnx(unittest.TestCase):
    def test_export_skips_gracefully_without_ultralytics(self):
        # Lab headless khong co ultralytics: phai tra skipped + huong dan,
        # khong duoc raise (de chay duoc ca khi thieu thu vien).
        import export_onnx
        res = export_onnx.export_model("yolov8n.pt", "yolov8n.onnx")
        self.assertIn(res["status"], ("skipped", "failed"))
        if res["status"] == "skipped":
            self.assertIn("ultralytics", res["error"])


class TestAppV6Markers(unittest.TestCase):
    def _read(self, name):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, name), encoding="utf-8") as f:
            return f.read()

    def test_app_v6_wizard_markers(self):
        src = self._read("app.py")
        for marker in ("Hiệu chỉnh camera", "calibration",
                       "open_calibration_wizard",
                       "calibration_done", "calibration_skipped",
                       "imgsz", "conf"):
            self.assertIn(marker, src)
        # v7.1: wizard KHONG tu mo nua (after(600) che mat nut mo
        # camera o v6) — chi mo khi user bam "Hiệu chỉnh camera".
        self.assertNotIn("_maybe_show_wizard", src)
        self.assertNotIn("self.root.after(600", src)

    def test_main_v6_markers(self):
        src = self._read("main.py")
        self.assertIn("imgsz", src)
        self.assertIn("conf", src)

    def test_config_example_has_v6_keys(self):
        import json
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "config.example.json"),
                  encoding="utf-8") as f:
            cfg = json.load(f)
        for key in ("imgsz", "conf", "calibration",
                    "calibration_done", "calibration_skipped"):
            self.assertIn(key, cfg)
        self.assertEqual(cfg["imgsz"], 640)
        self.assertEqual(cfg["conf"], 0.25)
        self.assertEqual(cfg["calibration_done"], False)

    def test_v6_files_exist(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("bench.py", "validate_dataset.py", "export_onnx.py",
                     "calibration.py", "TEST_REPORT_v6.md"):
            self.assertTrue(os.path.exists(os.path.join(root, name)), name)

    def test_requirements_mentions_onnxruntime_optional(self):
        req = self._read("requirements.txt")
        self.assertIn("onnxruntime", req)


class TestSystemHealth(unittest.TestCase):
    """v7: watchdog camera / Telegram / mic (NEXT_LOOP.md §4.3).
    Dung FakeClock de gia lap thoi gian ma khong phai cho that."""

    def setUp(self):
        from system_health import HealthMonitor
        self.clock = FakeClock()
        self.mon = HealthMonitor(clock=self.clock.time)

    def _down_for(self, source, seconds, step=10.0):
        """Bao loi lien tuc `seconds` giay, tra TAT CA su kien trong
        khoang do (khong chi lan goi cuoi - vi sau khi da bao 1 lan
        thi cac lan goi sau tra ve rong cho toi het cooldown)."""
        all_events = []
        t = 0.0
        while t <= seconds:
            all_events.extend(
                self.mon.update(source, False, self.clock.time()))
            self.clock.advance(step)
            t += step
        return all_events

    def test_no_alert_before_60s(self):
        events = self._down_for("camera", 50.0)
        self.assertEqual(events, [])

    def test_alert_after_60s_down(self):
        events = self._down_for("camera", 70.0)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "down")
        self.assertEqual(events[0]["source"], "camera")
        self.assertIn("camera", events[0]["text"])

    def test_alert_only_once_then_cooldown_30min(self):
        self._down_for("camera", 70.0)
        # Loi van tiep tuc them 10 phut: khong bao lai.
        events = self._down_for("camera", 600.0)
        self.assertEqual(events, [])
        # Qua 30 phut cooldown: bao lai 1 lan.
        events = self._down_for("camera", 1800.0)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "down")

    def test_recovered_after_alert(self):
        self._down_for("camera", 70.0)
        events = self.mon.update("camera", True, self.clock.time())
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "recovered")

    def test_no_recovered_without_alert(self):
        # Loi 30 giay roi khoi phuc (chua du nguong bao): khong co
        # su kien nao, vi chua bao loi thi khong can bao khoi phuc.
        self._down_for("camera", 30.0)
        events = self.mon.update("camera", True, self.clock.time())
        self.assertEqual(events, [])

    def test_ok_keeps_quiet(self):
        for _ in range(10):
            events = self.mon.update("camera", True, self.clock.time())
            self.clock.advance(10.0)
        self.assertEqual(events, [])

    def test_telegram_failure_needs_60s_too(self):
        events = self.mon.record_telegram_send(False, self.clock.time())
        self.assertEqual(events, [])
        self.clock.advance(61.0)
        events = self.mon.record_telegram_send(False, self.clock.time())
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["source"], "telegram")

    def test_telegram_success_clears_failure(self):
        self._down_for("telegram", 30.0)
        events = self.mon.record_telegram_send(True, self.clock.time())
        self.assertEqual(events, [])
        self.assertTrue(self.mon.status("telegram")["ok"])

    def test_ping_due_after_6h_without_success(self):
        # Chua bao gio gui thanh cong -> can ping ngay.
        self.assertTrue(self.mon.ping_due(self.clock.time()))
        self.mon.record_telegram_send(True, self.clock.time())
        self.assertFalse(self.mon.ping_due(self.clock.time()))
        self.clock.advance(6 * 3600 + 1)
        self.assertTrue(self.mon.ping_due(self.clock.time()))
        self.mon.mark_ping_sent(self.clock.time())
        self.assertFalse(self.mon.ping_due(self.clock.time()))

    def test_ping_not_due_when_unconfigured(self):
        from system_health import HealthMonitor
        mon = HealthMonitor(telegram_configured=False,
                            clock=self.clock.time)
        self.assertFalse(mon.ping_due(self.clock.time()))

    def test_audio_down_and_recovered(self):
        events = self._down_for("audio", 70.0)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["source"], "audio")
        events = self.mon.update("audio", True, self.clock.time())
        self.assertEqual(events[0]["kind"], "recovered")

    def test_down_text_and_any_alerted(self):
        self.assertFalse(self.mon.any_alerted())
        self.assertEqual(self.mon.down_text(), "")
        self._down_for("camera", 70.0)
        self.assertTrue(self.mon.any_alerted())
        self.assertIn("camera", self.mon.down_text())
        self.assertTrue(self.mon.any_down(self.clock.time()))
        self.assertTrue(self.mon.status("camera")["alerted"])

    def test_unknown_source_ignored(self):
        self.assertEqual(self.mon.update("unknown", False), [])


class TestAppV7Markers(unittest.TestCase):
    def _read(self, name):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, name), encoding="utf-8") as f:
            return f.read()

    def test_app_v7_watchdog_markers(self):
        src = self._read("app.py")
        for marker in ("system_health", "HealthMonitor",
                       "Kiểm tra hệ thống", "test_system_health",
                       "_send_system_alert", "_health_check_now",
                       "health_banner", "health_enabled",
                       "CẢNH BÁO HỆ THỐNG"):
            self.assertIn(marker, src)

    def test_main_v7_markers(self):
        src = self._read("main.py")
        for marker in ("system_health", "HealthMonitor",
                       "CẢNH BÁO HỆ THỐNG"):
            self.assertIn(marker, src)

    def test_telegram_ok_helper_exists(self):
        src = self._read("telegram_alert.py")
        self.assertIn("def telegram_ok", src)
        self.assertIn("def telegram_configured", src)
        self.assertIn("getMe", src)

    def test_config_example_has_v7_keys(self):
        import json
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "config.example.json"),
                  encoding="utf-8") as f:
            cfg = json.load(f)
        for key in ("health_enabled", "health_camera_down_seconds",
                    "health_cooldown_minutes", "health_ping_hours"):
            self.assertIn(key, cfg)
        self.assertEqual(cfg["health_enabled"], True)
        self.assertEqual(cfg["health_camera_down_seconds"], 60.0)
        self.assertEqual(cfg["health_cooldown_minutes"], 30.0)
        self.assertEqual(cfg["health_ping_hours"], 6.0)

    def test_v7_files_exist(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("system_health.py", "TEST_REPORT_v7.md"):
            self.assertTrue(os.path.exists(os.path.join(root, name)), name)

    def test_system_alert_not_using_fall_ack(self):
        # Canh bao he thong phai GUI RIENG, khong dung AlertManager
        # 3 lan / nut ack cua canh bao te nga.
        src = self._read("app.py")
        idx = src.find("def _send_system_alert")
        self.assertNotEqual(idx, -1)
        body = src[idx:idx + 2000]
        self.assertNotIn("AlertManager", body)
        self.assertIn("send_telegram_message", body)
