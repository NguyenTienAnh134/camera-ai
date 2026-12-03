# tests/test_audio_v17.py — Test vong cai tien lon v17
# (Cry & Help Audio: am thanh thanh canh bao chinh thuc).
# Headless, khong can camera / mic / YAMNet / Telegram / mang.
# Test logic thuan tuy trong audio_alert.py, telegram_alert.py
# (voice), camera_ai_core.py (kind "help"), history_tools.py
# (chip "Am thanh"), config / settings_backup, va cac dau hieu
# tich hop trong app.py. Mic/YAMNet that chi test duoc tren Windows.
import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import audio_alert
import history_tools
import settings_backup
import telegram_alert
import version

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _scores(cry=0.0, help_=0.0):
    """Vector diem YAMNet gia: chi set lop khoc (19/20) / keu (6)."""
    s = [0.0] * 521
    s[19] = cry / 2.0
    s[20] = cry / 2.0
    s[6] = help_
    return s


def _chunk(amplitude=12000, samples=15360):
    """1 patch am thanh gia (~0,96 giay, 16 kHz int16)."""
    return struct.pack("<%dh" % samples, *([amplitude] * samples))


class TestAudioEventDetector(unittest.TestCase):
    def test_three_consecutive_windows_trigger_cry(self):
        det = audio_alert.AudioEventDetector(
            cry_threshold=0.5, help_threshold=0.5)
        kind, c, h = det.update(_scores(cry=0.6), 1000.0)
        self.assertIsNone(kind)
        kind, c, h = det.update(_scores(cry=0.7), 1001.0)
        self.assertIsNone(kind)
        kind, c, h = det.update(_scores(cry=0.6), 1002.0)
        self.assertEqual(kind, "cry")
        self.assertAlmostEqual(c, 0.6)

    def test_two_windows_then_drop_does_not_trigger(self):
        det = audio_alert.AudioEventDetector(
            cry_threshold=0.5, help_threshold=0.5)
        det.update(_scores(cry=0.9), 1000.0)
        det.update(_scores(cry=0.9), 1001.0)
        kind, _, _ = det.update(_scores(cry=0.0), 1002.0)
        self.assertIsNone(kind)
        # Dem reset: can lai 3 cua so moi tu dau.
        det.update(_scores(cry=0.9), 1003.0)
        kind, _, _ = det.update(_scores(cry=0.9), 1004.0)
        self.assertIsNone(kind)

    def test_below_threshold_never_triggers(self):
        det = audio_alert.AudioEventDetector(
            cry_threshold=0.5, help_threshold=0.5)
        for t in range(1000, 1010):
            kind, _, _ = det.update(_scores(cry=0.49, help_=0.49), float(t))
            self.assertIsNone(kind)

    def test_help_triggers_with_own_threshold(self):
        det = audio_alert.AudioEventDetector(
            cry_threshold=0.5, help_threshold=0.3)
        det.update(_scores(help_=0.4), 1000.0)
        det.update(_scores(help_=0.4), 1001.0)
        kind, _, h = det.update(_scores(help_=0.4), 1002.0)
        self.assertEqual(kind, "help")
        self.assertAlmostEqual(h, 0.4)

    def test_cry_and_help_streaks_are_independent(self):
        det = audio_alert.AudioEventDetector(
            cry_threshold=0.5, help_threshold=0.5)
        # 2 cua so khoc, roi 1 cua so chi co tieng keu: dem khoc
        # bi ngat (khong lien tuc nua) nhung dem keu van 1.
        det.update(_scores(cry=0.6), 1000.0)
        det.update(_scores(cry=0.6), 1001.0)
        kind, _, _ = det.update(_scores(help_=0.6), 1002.0)
        self.assertIsNone(kind)
        # Khoc lai tu dau: can du 3 cua so lien tiep moi bao.
        det.update(_scores(cry=0.6), 1003.0)
        det.update(_scores(cry=0.6), 1004.0)
        kind, _, _ = det.update(_scores(cry=0.6), 1005.0)
        self.assertEqual(kind, "cry")
        # Rieng tieng keu: 1 cua so khong du, 3 cua so lien tiep moi bao.
        det2 = audio_alert.AudioEventDetector(
            cry_threshold=0.5, help_threshold=0.5)
        det2.update(_scores(help_=0.6), 1000.0)
        kind, _, _ = det2.update(_scores(help_=0.0), 1001.0)
        self.assertIsNone(kind)

    def test_no_retrigger_until_sound_drops(self):
        det = audio_alert.AudioEventDetector(
            cry_threshold=0.5, help_threshold=0.5)
        for t in range(1000, 1003):
            det.update(_scores(cry=0.9), float(t))
        # Vua bao xong: tiep tuc khoc cung khong bao lai ngay.
        for t in range(1003, 1010):
            kind, _, _ = det.update(_scores(cry=0.9), float(t))
            self.assertIsNone(kind)
        # Ha xuong duoi nguong (re-arm) roi khoc lai -> bao lai.
        det.update(_scores(cry=0.0), 1011.0)
        det.update(_scores(cry=0.9), 1012.0)
        det.update(_scores(cry=0.9), 1013.0)
        kind, _, _ = det.update(_scores(cry=0.9), 1014.0)
        self.assertEqual(kind, "cry")

    def test_cry_wins_when_both_above(self):
        det = audio_alert.AudioEventDetector(
            cry_threshold=0.5, help_threshold=0.5)
        det.update(_scores(cry=0.9, help_=0.9), 1000.0)
        det.update(_scores(cry=0.9, help_=0.9), 1001.0)
        kind, _, _ = det.update(_scores(cry=0.9, help_=0.9), 1002.0)
        self.assertEqual(kind, "cry")


class TestAudioLevels(unittest.TestCase):
    def test_rms_silence_is_zero_and_loud_is_higher(self):
        self.assertEqual(audio_alert.rms_level(b""), 0.0)
        self.assertEqual(audio_alert.rms_level(_chunk(0)), 0.0)
        quiet = audio_alert.rms_level(_chunk(500))
        loud = audio_alert.rms_level(_chunk(20000))
        self.assertGreater(loud, quiet)
        self.assertLessEqual(loud, 1.0)

    def test_level_label_boundaries(self):
        self.assertEqual(audio_alert.level_label(0.0), "yên lặng")
        self.assertEqual(audio_alert.level_label(0.02), "thấp")
        self.assertEqual(audio_alert.level_label(0.1), "vừa")
        self.assertEqual(audio_alert.level_label(0.5), "cao")
        self.assertEqual(audio_alert.level_label(None), "yên lặng")


class TestAudioClipRecorder(unittest.TestCase):
    def test_save_wav_is_valid_and_trimmed(self):
        rec = audio_alert.AudioClipRecorder(clip_seconds=3)
        # Day vao 5 giay am thanh -> chi giu 3 giay cuoi.
        for _ in range(6):
            rec.push(_chunk(8000, samples=16000))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "clip.wav")
            self.assertTrue(rec.save_wav(path))
            with wave.open(path, "rb") as w:
                self.assertEqual(w.getnchannels(), 1)
                self.assertEqual(w.getsampwidth(), 2)
                self.assertEqual(w.getframerate(), 16000)
                frames = w.getnframes()
            self.assertAlmostEqual(frames / 16000.0, 3.0, places=1)

    def test_save_too_short_clip_returns_false(self):
        rec = audio_alert.AudioClipRecorder(clip_seconds=3)
        rec.push(_chunk(8000, samples=1000))  # ~0,06 giay
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(rec.save_wav(os.path.join(tmp, "c.wav")))


class TestAudioMonitor(unittest.TestCase):
    def test_start_without_model_or_mic_does_not_crash(self):
        # Lab khong co YAMNet / sounddevice -> start() False, khong raise.
        mon = audio_alert.AudioMonitor(on_cry=lambda s: None)
        self.assertFalse(mon.start())
        self.assertTrue(mon.status.startswith("loi"))
        self.assertFalse(mon._running)

    def test_fake_predict_triggers_event_with_clip(self):
        events = []

        def fake_predict(_audio):
            return _scores(cry=0.8)

        with tempfile.TemporaryDirectory() as tmp:
            mon = audio_alert.AudioMonitor(
                on_event=lambda k, s, p: events.append((k, s, p)),
                cry_threshold=0.5, help_threshold=0.5,
                clip_seconds=3, predict_fn=fake_predict,
                alerts_dir=tmp)
            for _ in range(3):
                mon._process_chunk(_chunk(12000))
            self.assertEqual(len(events), 1)
            kind, score, clip = events[0]
            self.assertEqual(kind, "cry")
            self.assertAlmostEqual(score, 0.8)
            self.assertIsNotNone(clip)
            self.assertTrue(os.path.exists(clip))
            with wave.open(clip, "rb") as w:
                self.assertEqual(w.getframerate(), 16000)
            self.assertGreater(mon.last_level, 0.0)
            self.assertAlmostEqual(mon.last_cry_score, 0.8)

    def test_clip_seconds_zero_means_no_clip_file(self):
        events = []

        def fake_predict(_audio):
            return _scores(help_=0.8)

        with tempfile.TemporaryDirectory() as tmp:
            mon = audio_alert.AudioMonitor(
                on_event=lambda k, s, p: events.append((k, s, p)),
                cry_threshold=0.5, help_threshold=0.5,
                clip_seconds=0, predict_fn=fake_predict,
                alerts_dir=tmp)
            for _ in range(3):
                mon._process_chunk(_chunk(12000))
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0][0], "help")
            self.assertIsNone(events[0][2])
            self.assertEqual(os.listdir(tmp), [])

    def test_no_predict_fn_is_silent(self):
        mon = audio_alert.AudioMonitor(
            on_event=lambda k, s, p: (_ for _ in ()).throw(
                AssertionError("khong duoc goi")))
        mon._process_chunk(_chunk(12000))  # khong raise, khong callback

    def test_legacy_on_cry_still_called(self):
        got = []

        def fake_predict(_audio):
            return _scores(cry=0.8)

        mon = audio_alert.AudioMonitor(
            on_cry=lambda s: got.append(s),
            cry_threshold=0.5, help_threshold=0.5,
            clip_seconds=0, predict_fn=fake_predict,
            alerts_dir=tempfile.gettempdir())
        for _ in range(3):
            mon._process_chunk(_chunk(12000))
        self.assertEqual(len(got), 1)
        self.assertAlmostEqual(got[0], 0.8)


class TestTelegramVoice(unittest.TestCase):
    def setUp(self):
        self._orig_post = telegram_alert.requests.post
        self.calls = []

        def fake_post(url, data=None, files=None, timeout=None):
            self.calls.append((url, data, files))
            return _FakeResp(200)

        telegram_alert.requests.post = fake_post
        telegram_alert._load_credentials = lambda: ("TOKEN", "123")

    def tearDown(self):
        telegram_alert.requests.post = self._orig_post
        import importlib
        importlib.reload(telegram_alert)

    def test_send_voice_hits_send_voice_endpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.wav")
            with open(path, "wb") as f:
                f.write(b"RIFF....")
            ok = telegram_alert.send_telegram_voice(
                path, caption="test", kind="cry")
        self.assertTrue(ok)
        self.assertEqual(len(self.calls), 1)
        url, data, files = self.calls[0]
        self.assertIn("sendVoice", url)
        self.assertEqual(data["chat_id"], "123")
        self.assertIn("voice", files)
        # Nut ack kem theo (kind=cry).
        self.assertIn("ack_cry", data["reply_markup"])

    def test_send_voice_missing_file_returns_false(self):
        self.assertFalse(telegram_alert.send_telegram_voice(
            "/tmp/khong-ton-tai-v17.wav", kind="cry"))
        self.assertEqual(self.calls, [])

    def test_send_alert_async_sends_voice_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.wav")
            with open(path, "wb") as f:
                f.write(b"RIFF....")
            telegram_alert.send_alert_async(
                "CANH BAO cry", kind="cry", voice_path=path)
            deadline = time.time() + 5.0
            while len(self.calls) < 2 and time.time() < deadline:
                time.sleep(0.05)
        urls = [c[0] for c in self.calls]
        self.assertTrue(any("sendMessage" in u for u in urls))
        self.assertEqual(sum("sendVoice" in u for u in urls), 1)


class _FakeResp:
    def __init__(self, status_code):
        self.status_code = status_code
        self.text = "ok"


class TestAlertManagerHelp(unittest.TestCase):
    def test_help_kind_triggers_like_cry(self):
        from camera_ai_core import AlertManager
        sent = []
        with tempfile.TemporaryDirectory() as tmp:
            mgr = AlertManager(
                repeat=1, interval=0, cooldown=300,
                sender=lambda t, p, k, tid=None: sent.append((k, t)),
                ack_check=lambda k, tid=None: False,
                async_repeat=False, alerts_dir=tmp)
            self.assertTrue(mgr.trigger("help", "KEU CUU"))
            self.assertTrue(mgr.trigger("cry", "KHOC"))
            self.assertEqual([k for k, _ in sent], ["help", "cry"])
            # Cooldown rieng tung kind: help dang cooldown, cry
            # khong anh huong (va nguoc lai).
            self.assertFalse(mgr.trigger("help", "KEU CUU 2"))


class TestHistoryAudioFilter(unittest.TestCase):
    def _entry(self, kind):
        return {"kind": kind, "time": "2026-12-04 00:00:00",
                "text": "x"}

    def test_audio_filter_includes_cry_help_audio(self):
        entries = [self._entry(k) for k in
                   ("cry", "help", "audio", "fall", "zone")]
        got = history_tools.filter_history(entries, "audio")
        self.assertEqual([e["kind"] for e in got],
                         ["cry", "help", "audio"])

    def test_audio_filter_excludes_fall_and_zone(self):
        entries = [self._entry(k) for k in ("fall", "zone", "inactive")]
        self.assertEqual(history_tools.filter_history(entries, "audio"), [])

    def test_kind_labels_for_audio(self):
        self.assertEqual(history_tools.kind_label("cry"),
                         "Tiếng khóc em bé")
        self.assertEqual(history_tools.kind_label("help"), "Tiếng kêu cứu")
        self.assertIn(("Âm thanh", "audio"),
                      history_tools.FILTER_LABELS)


class TestAudioConfig(unittest.TestCase):
    def test_default_config_has_new_keys(self):
        import app
        self.assertFalse(app.DEFAULT_CONFIG["audio_enabled"])
        self.assertEqual(app.DEFAULT_CONFIG["audio_cry_threshold"], 0.5)
        self.assertEqual(app.DEFAULT_CONFIG["audio_help_threshold"], 0.5)
        self.assertEqual(app.DEFAULT_CONFIG["audio_clip_seconds"], 3)

    def test_load_config_migrates_legacy_threshold(self):
        import app
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"audio_threshold": 0.15}, f)
            old = app.CONFIG_FILE
            try:
                app.CONFIG_FILE = cfg_path
                cfg = app.load_config()
            finally:
                app.CONFIG_FILE = old
        # Config cu chi co audio_threshold -> 2 khoa moi ke thua no.
        self.assertAlmostEqual(cfg["audio_cry_threshold"], 0.15)
        self.assertAlmostEqual(cfg["audio_help_threshold"], 0.15)

    def test_load_config_clamps_bad_values(self):
        import app
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"audio_cry_threshold": 5.0,
                           "audio_help_threshold": -1.0,
                           "audio_clip_seconds": 99}, f)
            old = app.CONFIG_FILE
            try:
                app.CONFIG_FILE = cfg_path
                cfg = app.load_config()
            finally:
                app.CONFIG_FILE = old
        self.assertEqual(cfg["audio_cry_threshold"], 1.0)
        self.assertEqual(cfg["audio_help_threshold"], 0.01)
        self.assertEqual(cfg["audio_clip_seconds"], 10)

    def test_backup_keys_include_audio(self):
        for key in ("audio_cry_threshold", "audio_help_threshold",
                    "audio_clip_seconds"):
            self.assertIn(key, settings_backup.KNOWN_KEYS)
        # Round-trip: xuat -> nhap giu nguyen gia tri, khoa la bi bo.
        cfg = {"audio_cry_threshold": 0.2, "audio_help_threshold": 0.3,
               "audio_clip_seconds": 2, "telegram_token": "SECRET",
               "khoa_la": 123}
        out = settings_backup.export_settings(cfg)
        self.assertEqual(out["settings"]["audio_cry_threshold"], 0.2)
        self.assertNotIn("telegram_token", out["settings"])
        restored = settings_backup.import_settings(out, {"telegram_token": "SECRET"})
        self.assertEqual(restored["audio_cry_threshold"], 0.2)
        self.assertEqual(restored["telegram_token"], "SECRET")
        self.assertNotIn("khoa_la", restored)

    def test_config_example_has_new_keys(self):
        with open(os.path.join(ROOT, "config.example.json"),
                  encoding="utf-8") as f:
            example = json.load(f)
        self.assertEqual(example["audio_cry_threshold"], 0.5)
        self.assertEqual(example["audio_help_threshold"], 0.5)
        self.assertEqual(example["audio_clip_seconds"], 3)


class _StubVar:
    def __init__(self, value=""):
        self._value = value

    def set(self, value):
        self._value = value

    def get(self):
        return self._value


class _StubHistory:
    def __init__(self):
        self.entries = []

    def append(self, kind, text, photo_path=None, video_path=None):
        self.entries.append((kind, text))


class TestAppAudioIntegration(unittest.TestCase):
    def _stub_app(self, config):
        import app
        obj = app.CameraApp.__new__(app.CameraApp)
        obj.config = dict(config)
        obj.audio_text = _StubVar("Âm thanh: tắt")
        obj.audio_level_text = _StubVar("")
        obj._audio_bar = None
        obj._audio_monitor = None
        obj._last_audio_level_update = 0.0
        obj.last_frame = None
        obj._last_alert_text = {}
        obj._last_alert_photo = {}
        obj._last_photo_path = None
        obj.activity = None
        obj.history = _StubHistory()
        obj.refresh_history = lambda: None
        obj.log = lambda *a: None
        obj.cameras = [{"name": "Phòng khách"}]
        return obj

    def test_toggle_off_does_not_start_monitor(self):
        import app
        obj = self._stub_app({"audio_enabled": False})
        obj._start_audio()
        self.assertIsNone(obj._audio_monitor)
        self.assertEqual(obj.audio_text.get(), "Âm thanh: tắt")

    def test_mic_missing_reports_error_once_no_crash(self):
        import app
        obj = self._stub_app({"audio_enabled": True,
                              "audio_threshold": 0.08,
                              "audio_cry_threshold": 0.5,
                              "audio_help_threshold": 0.5,
                              "audio_clip_seconds": 3})
        obj._start_audio()  # lab khong co YAMNet/mic -> tat, khong raise
        self.assertIsNone(obj._audio_monitor)
        self.assertIn("tắt", obj.audio_text.get())

    def test_on_audio_event_triggers_cry_alert_with_voice(self):
        import app
        from camera_ai_core import AlertManager
        with tempfile.TemporaryDirectory() as tmp:
            sent = []
            mgr = AlertManager(
                repeat=1, interval=0, cooldown=300,
                sender=lambda t, p, k, tid=None: sent.append((k, t)),
                ack_check=lambda k, tid=None: False,
                async_repeat=False, alerts_dir=tmp)
            obj = self._stub_app({"audio_enabled": True,
                                  "record_video": False})
            obj.manager = mgr
            obj._trigger_alert = app.CameraApp._trigger_alert.__get__(
                obj, app.CameraApp)
            # _alert_prefix can cameras_mod=None de tra "".
            old_mod = app.cameras_mod
            app.cameras_mod = None
            try:
                obj._on_audio_event("cry", 0.75, "/tmp/nope-v17.wav")
            finally:
                app.cameras_mod = old_mod
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], "cry")
        self.assertIn("tiếng khóc em bé", sent[0][1])
        self.assertIn("0.75", sent[0][1])
        self.assertEqual(obj.history.entries[0][0], "cry")

    def test_on_audio_event_help_names_the_sound(self):
        import app
        from camera_ai_core import AlertManager
        with tempfile.TemporaryDirectory() as tmp:
            sent = []
            mgr = AlertManager(
                repeat=1, interval=0, cooldown=300,
                sender=lambda t, p, k, tid=None: sent.append((k, t)),
                ack_check=lambda k, tid=None: False,
                async_repeat=False, alerts_dir=tmp)
            obj = self._stub_app({"audio_enabled": True,
                                  "record_video": False})
            obj.manager = mgr
            obj._trigger_alert = app.CameraApp._trigger_alert.__get__(
                obj, app.CameraApp)
            old_mod = app.cameras_mod
            app.cameras_mod = None
            try:
                obj._on_audio_event("help", 0.9, None)
            finally:
                app.cameras_mod = old_mod
        self.assertEqual(sent[0][0], "help")
        self.assertIn("tiếng kêu cứu", sent[0][1])

    def test_refresh_audio_level_updates_meter_text(self):
        import app
        obj = self._stub_app({"audio_enabled": True})
        mon = audio_alert.AudioMonitor(
            predict_fn=lambda a: _scores(cry=0.0))
        mon._running = True
        mon.last_level = 0.12
        obj._audio_monitor = mon
        obj._refresh_audio_level()
        self.assertIn("mức ồn: vừa", obj.audio_text.get())
        self.assertEqual(obj.audio_level_text.get(), "12%")


class TestAppV17Markers(unittest.TestCase):
    def test_app_v17_markers(self):
        src = _read("app.py")
        for marker in ("audio_cry_threshold", "audio_help_threshold",
                       "audio_clip_seconds", "_on_audio_event",
                       "send_telegram_voice", "_refresh_audio_level",
                       "🎤  Nghe tiếng khóc / kêu cứu",
                       "audio_level_text"):
            self.assertIn(marker, src)

    def test_telegram_voice_marker(self):
        src = _read("telegram_alert.py")
        self.assertIn("def send_telegram_voice", src)
        self.assertIn("sendVoice", src)

    def test_version_17_everywhere(self):
        # Phien ban hien tai phai khop o ca 3 cho (version.py,
        # VERSION.txt, .iss); so cu the doi theo tung vong nen
        # chi kiem tra su khop nhau, khong cung so co dinh.
        self.assertEqual(len(version.VERSION.split(".")), 3)
        with open(os.path.join(ROOT, "VERSION.txt"),
                  encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), version.VERSION)
        iss = _read("installer/CameraAI.iss")
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)


if __name__ == "__main__":
    unittest.main()
