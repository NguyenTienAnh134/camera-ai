# tests/test_alerts_v15.py
# Test headless cho Camera AI v15 — canh bao rieng tung nguoi
# (per-track): 3 lan / 5 phut / ack / leo thang theo (kind, track_id).
# Khong can webcam, YOLO that, Telegram that hay token that.
# Chay:  python -m unittest tests.test_alerts_v15 -v
"""v15: per-track alerts + main.py parity + demo script guards."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from camera_ai_core import AlertManager


class FakeClock:
    """Dong ho gia (giong tests/test_core.py) de gia lap thoi gian."""
    def __init__(self, start=None):
        if start is None:
            start = time.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1))
        self.now = start

    def time(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def _make_manager(clock, sent, saved=None, escalation=None):
    """AlertManager test: sender 4 doi so (nhan track_id)."""
    def sender(text, photo_path, kind, track_id=None):
        sent.append((text, photo_path, kind, track_id))

    def saver(frame, path):
        if saved is not None:
            saved.append(path)

    return AlertManager(
        repeat=3, interval=10.0, cooldown=300.0,
        sender=sender, saver=saver, beeper=lambda: None,
        clock=clock.time, sleeper=lambda s: clock.advance(s),
        async_repeat=False, alerts_dir="/tmp/camera_ai_test_alerts_v15",
        escalation_sender=escalation, escalation_minutes=5.0)


class TestPerTrackTrigger(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.sent = []
        self.saved = []
        self.mgr = _make_manager(self.clock, self.sent, self.saved)

    def test_two_tracks_trigger_independently(self):
        """Nguoi 1 va Nguoi 2 te nga cung luc: moi nguoi 1 dot
        3 lan rieng, khong lan nhau."""
        self.assertTrue(self.mgr.trigger("fall", "TE NGA 1",
                                         frame=b"f", track_id=1))
        self.assertTrue(self.mgr.trigger("fall", "TE NGA 2",
                                         frame=b"f", track_id=2))
        self.assertEqual(len(self.sent), 6)
        t1 = [s for s in self.sent if s[3] == 1]
        t2 = [s for s in self.sent if s[3] == 2]
        self.assertEqual(len(t1), 3)
        self.assertEqual(len(t2), 3)
        self.assertIn("TE NGA 1", t1[0][0])
        self.assertIn("TE NGA 2", t2[0][0])
        self.assertIn("(lan 1/3)", t1[0][0])
        self.assertIn("(lan 3/3)", t2[2][0])

    def test_cooldown_is_per_track(self):
        """Nguoi 1 dang trong 5 phut cooldown thi Nguoi 2 te nga
        van duoc gui dot moi ngay lap tuc (loi v14 da sua)."""
        self.mgr.trigger("fall", "TE NGA 1", frame=b"f", track_id=1)
        self.assertEqual(len(self.sent), 3)
        # Nguoi 1 gui lai ngay -> bi chan (cooldown 5 phut).
        self.assertFalse(self.mgr.trigger("fall", "TE NGA 1",
                                          frame=b"f", track_id=1))
        self.assertEqual(len(self.sent), 3)
        # Nguoi 2 khong bi anh huong.
        self.assertTrue(self.mgr.trigger("fall", "TE NGA 2",
                                         frame=b"f", track_id=2))
        self.assertEqual(len(self.sent), 6)

    def test_ack_one_track_leaves_other_alerting(self):
        """Ack Nguoi 1 chi dung canh bao cua Nguoi 1; Nguoi 2
        te nga sau do van duoc bao day du."""
        self.mgr.set_ack("fall", track_id=1)
        self.assertFalse(self.mgr.trigger("fall", "TE NGA 1",
                                          frame=b"f", track_id=1))
        self.assertEqual(self.sent, [])
        self.assertTrue(self.mgr.trigger("fall", "TE NGA 2",
                                         frame=b"f", track_id=2))
        self.assertEqual(len(self.sent), 3)
        # Xoa ack Nguoi 1 xong thi Nguoi 1 bao lai duoc.
        self.mgr.clear_ack("fall", track_id=1)
        self.clock.advance(301)
        self.assertTrue(self.mgr.trigger("fall", "TE NGA 1",
                                         frame=b"f", track_id=1))

    def test_ack_mid_repeat_stops_only_that_track(self):
        """Nguoi nhan bam ack cua Nguoi 1 giua dot 3 lan: chi
        dung cac lan con lai cua Nguoi 1, Nguoi 2 van du 3 lan."""
        holder = {}

        def sender(text, photo_path, kind, track_id=None):
            self.sent.append((text, photo_path, kind, track_id))
            if track_id == 1:
                holder["mgr"].set_ack(kind, track_id=1)

        mgr = AlertManager(
            repeat=3, interval=10.0, cooldown=300.0,
            sender=sender, saver=lambda f, p: None, beeper=None,
            clock=self.clock.time, sleeper=lambda s: None,
            async_repeat=False, alerts_dir="/tmp/camera_ai_test_alerts_v15")
        holder["mgr"] = mgr
        mgr.trigger("fall", "TE NGA 1", frame=b"f", track_id=1)
        mgr.trigger("fall", "TE NGA 2", frame=b"f", track_id=2)
        t1 = [s for s in self.sent if s[3] == 1]
        t2 = [s for s in self.sent if s[3] == 2]
        self.assertEqual(len(t1), 1)  # chi lan 1, dung 2 lan sau
        self.assertEqual(len(t2), 3)

    def test_photo_filename_has_track_suffix(self):
        """2 nguoi bao cung luc khong ghi de anh cua nhau."""
        self.mgr.trigger("fall", "TE NGA 1", frame=b"f", track_id=1)
        self.mgr.trigger("fall", "TE NGA 2", frame=b"f", track_id=2)
        self.assertEqual(len(self.saved), 2)
        self.assertNotEqual(self.saved[0], self.saved[1])
        self.assertIn("_t1_", self.saved[0])
        self.assertIn("_t2_", self.saved[1])

    def test_clear_track_drops_state(self):
        """Track bien mat -> xoa trang thai cu: nguoi moi (id cu
        duoc tai su dung) khong bi cooldown cu chan."""
        self.mgr.trigger("fall", "TE NGA", frame=b"f", track_id=1)
        self.assertFalse(self.mgr.trigger("fall", "TE NGA",
                                          frame=b"f", track_id=1))
        self.mgr.clear_track(1)
        self.assertTrue(self.mgr.trigger("fall", "TE NGA",
                                         frame=b"f", track_id=1))
        self.assertEqual(len(self.sent), 6)

    def test_single_person_text_identical_to_v14(self):
        """track_id=None (1 nguoi / che do cu): nhan gui, so lan,
        ten anh giong het v14 — khong co hau to _t trong ten file."""
        ok = self.mgr.trigger("fall", "CANH BAO: Phat hien te nga!",
                              frame=b"f")
        self.assertTrue(ok)
        self.assertEqual(len(self.sent), 3)
        self.assertEqual(self.sent[0][2], "fall")
        self.assertIsNone(self.sent[0][3])
        self.assertIn("(lan 1/3)", self.sent[0][0])
        self.assertIn("(lan 3/3)", self.sent[2][0])
        self.assertEqual(len(self.saved), 1)
        self.assertNotIn("_t", os.path.basename(self.saved[0]))

    def test_old_3arg_sender_still_works(self):
        """Sender cu chi nhan 3 doi so van chay duoc khi co track
        (goi thu 4 doi so, TypeError thi goi lai 3 doi so)."""
        sent3 = []

        def sender3(text, photo_path, kind):
            sent3.append((text, photo_path, kind))

        mgr = AlertManager(
            repeat=3, interval=10.0, cooldown=300.0,
            sender=sender3, saver=lambda f, p: None, beeper=None,
            clock=self.clock.time, sleeper=lambda s: self.clock.advance(s),
            async_repeat=False, alerts_dir="/tmp/camera_ai_test_alerts_v15")
        self.assertTrue(mgr.trigger("fall", "TE NGA", frame=b"f",
                                    track_id=2))
        self.assertEqual(len(sent3), 3)


class TestPerTrackEscalation(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.sent = []
        self.sent_second = []
        self.mgr = _make_manager(
            self.clock, self.sent,
            escalation=lambda t, p, k, tid=None: self.sent_second.append(
                (t, k, tid)))

    def test_escalation_is_per_track(self):
        """Nguoi 1 het 5 phut khong ack thi leo thang; Nguoi 2
        moi te nga 1 phut truoc thi chua den luc leo thang."""
        self.mgr.trigger("fall", "TE NGA 1", frame=b"f", track_id=1)
        self.clock.advance(4 * 60)
        self.mgr.trigger("fall", "TE NGA 2", frame=b"f", track_id=2)
        self.clock.advance(61)  # Nguoi 1: 5 phut 1 giay; Nguoi 2: 1 phut 1 giay
        self.assertTrue(self.mgr.check_escalation(
            "fall", "TE NGA 1", track_id=1))
        self.assertFalse(self.mgr.check_escalation(
            "fall", "TE NGA 2", track_id=2))
        self.assertEqual(len(self.sent_second), 1)
        self.assertEqual(self.sent_second[0][2], 1)
        # Nguoi 2 den 5 phut thi leo thang rieng.
        self.clock.advance(4 * 60)
        self.assertTrue(self.mgr.check_escalation(
            "fall", "TE NGA 2", track_id=2))
        self.assertEqual(len(self.sent_second), 2)

    def test_ack_one_track_does_not_block_other_escalation(self):
        """Ack Nguoi 1 chi chan leo thang cua Nguoi 1."""
        self.mgr.trigger("fall", "TE NGA 1", frame=b"f", track_id=1)
        self.mgr.trigger("fall", "TE NGA 2", frame=b"f", track_id=2)
        self.mgr.set_ack("fall", track_id=1)
        self.clock.advance(10 * 60)
        self.assertFalse(self.mgr.check_escalation(
            "fall", "TE NGA 1", track_id=1))
        self.assertTrue(self.mgr.check_escalation(
            "fall", "TE NGA 2", track_id=2))
        self.assertEqual(len(self.sent_second), 1)
        self.assertEqual(self.sent_second[0][2], 2)


class TestTelegramPerTrackAck(unittest.TestCase):
    def setUp(self):
        import telegram_alert
        self.ta = telegram_alert
        for kind in ("fall", "zone", "inactive", "urgent", "cry"):
            for tid in (None, 1, 2):
                self.ta.clear_ack(kind, tid)

    def tearDown(self):
        for kind in ("fall", "zone", "inactive", "urgent", "cry"):
            for tid in (None, 1, 2):
                self.ta.clear_ack(kind, tid)

    def test_parse_ack_callback(self):
        self.assertEqual(self.ta._parse_ack_callback("ack_fall"),
                         ("fall", None))
        self.assertEqual(self.ta._parse_ack_callback("ack_fall_t2"),
                         ("fall", 2))
        self.assertEqual(self.ta._parse_ack_callback("ack_zone_t12"),
                         ("zone", 12))
        self.assertEqual(self.ta._parse_ack_callback("ack_urgent_t1"),
                         ("urgent", 1))
        self.assertEqual(self.ta._parse_ack_callback("hello"),
                         (None, None))
        self.assertEqual(self.ta._parse_ack_callback("ack_"), (None, None))
        self.assertEqual(self.ta._parse_ack_callback(None), (None, None))

    def test_ack_keyboard_carries_track_id(self):
        kb = self.ta._ack_keyboard("fall")
        self.assertEqual(kb["inline_keyboard"][0][0]["callback_data"],
                         "ack_fall")
        kb2 = self.ta._ack_keyboard("fall", track_id=2)
        self.assertEqual(kb2["inline_keyboard"][0][0]["callback_data"],
                         "ack_fall_t2")

    def test_ack_flags_are_per_track(self):
        """Ack Nguoi 2 khong dung canh bao cua Nguoi 1 hay cua
        canh bao khong gan nguoi."""
        self.ta.set_ack("fall", track_id=2)
        self.assertTrue(self.ta.is_acknowledged("fall", track_id=2))
        self.assertFalse(self.ta.is_acknowledged("fall", track_id=1))
        self.assertFalse(self.ta.is_acknowledged("fall"))
        self.ta.set_ack("fall")
        self.assertTrue(self.ta.is_acknowledged("fall"))
        self.assertFalse(self.ta.is_acknowledged("fall", track_id=1))
        # Xoa ack Nguoi 2 xong thi Nguoi 2 bao lai duoc.
        self.ta.clear_ack("fall", track_id=2)
        self.assertFalse(self.ta.is_acknowledged("fall", track_id=2))
        self.assertTrue(self.ta.is_acknowledged("fall"))

    def test_clear_track_drops_ack(self):
        self.ta.set_ack("fall", track_id=1)
        self.ta.set_ack("zone", track_id=1)
        self.ta.set_ack("fall", track_id=2)
        self.ta.clear_track(1)
        self.assertFalse(self.ta.is_acknowledged("fall", track_id=1))
        self.assertFalse(self.ta.is_acknowledged("zone", track_id=1))
        self.assertTrue(self.ta.is_acknowledged("fall", track_id=2))


class TestAppV15Markers(unittest.TestCase):
    """Kiem tra app.py / main.py co du code v15 (khong chay UI)."""

    def _read(self, name):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, name), encoding="utf-8") as f:
            return f.read()

    def test_app_trigger_alert_takes_track_id(self):
        src = self._read("app.py")
        # v16: _trigger_alert them tham so count=False cho bao test
        # (khong dem vao hoat dong ngay); v17: them voice_path cho
        # clip am thanh gui kem — chu ky 3 dong.
        self.assertIn("def _trigger_alert(self, kind, text, frame, track_id=None,\n"
                      "                       count=True, voice_path=None):",
                      src)
        self.assertIn("def _trigger_urgent(self, frame, fall_seconds, state_obj=None,\n                        name=\"\", track_id=None)",
                      src)
        self.assertIn("def _telegram_sender(self, text, photo_path, kind, track_id=None)",
                      src)
        self.assertIn("def _escalation_sender(self, text, photo_path, kind, track_id=None)",
                      src)
        # Luu text leo thang theo (kind, track_id), khong phai theo kind.
        self.assertIn("self._last_alert_text[(kind, track_id)] = text", src)
        self.assertIn("self._last_alert_photo[(kind, track_id)]", src)

    def test_app_handle_track_results_passes_track_id(self):
        src = self._read("app.py")
        self.assertIn("frame, track_id=tid)", src)
        self.assertIn("telegram_alert.clear_ack(\"fall\", tid)", src)
        self.assertIn("telegram_alert.clear_ack(\"inactive\", tid)", src)
        self.assertIn("telegram_alert.clear_ack(\"zone\", tid)", src)
        # Don dep track da bien mat khoi khung hinh.
        self.assertIn("self.manager.clear_track(tid)", src)
        self.assertIn("telegram_alert.clear_track(tid)", src)

    def test_main_uses_tracker_and_detection_copy(self):
        src = self._read("main.py")
        self.assertIn("PersonTracker", src)
        self.assertIn("tracker.update(", src)
        self.assertIn("is_animal_overlap", src)
        self.assertIn("track_id=tid", src)
        # Tang sang chi tren ban sao detect_frame, khong ghi de frame hien thi.
        self.assertIn("detect_frame = enhance_dark_frame(frame)", src)
        # Dong cu (ghi de frame goc) khong duoc con: dong nay phai bat
        # dau bang 'frame = ', khong phai 'detect_frame = '.
        self.assertNotIn("\n                frame = enhance_dark_frame(frame)",
                         src)
        self.assertIn("should_enhance_dark(", src)
        # Phat hien ca lop thu vat (khong chi person).
        self.assertIn("ANIMAL_CLASS_IDS", src)

    def test_demo_scripts_importable_without_side_effects(self):
        """Import safe_zone / inactivity_detection khong mo webcam,
        khong tai model, khong can cv2 (v15: demo nam trong main())."""
        import safe_zone
        import inactivity_detection
        self.assertTrue(hasattr(safe_zone, "main"))
        self.assertTrue(hasattr(inactivity_detection, "main"))
        self.assertFalse(hasattr(safe_zone, "cap"))
        self.assertFalse(hasattr(safe_zone, "model"))
        self.assertFalse(hasattr(inactivity_detection, "cap"))
        self.assertFalse(hasattr(inactivity_detection, "model"))
        self.assertNotIn("cv2", sys.modules)
        # Hang so demo van giu nguyen.
        self.assertEqual(safe_zone.SAFE_ZONE, (0.15, 0.20, 0.85, 0.95))
        self.assertEqual(safe_zone.OUT_TIME, 5.0)
        self.assertEqual(inactivity_detection.INACTIVITY_TIME, 30.0)
        self.assertEqual(inactivity_detection.MOVE_THRESHOLD, 25)


if __name__ == "__main__":
    unittest.main()
