# tests/test_quiet_v19.py — Test vong cai tien lon v19
# (Installer Cleanup + Gio yen lang + Nhac dung thu sap het).
# Headless, khong can camera / mic / Telegram / Windows / ISCC.
# Test logic thuan tuy trong camera_ai_core.py (gio yen lang),
# license.py (nhac dung thu), config / settings_backup, cac dau
# hieu tich hop trong app.py, va cac marker trong
# installer/CameraAI.iss. .iss that chi bien dich duoc tren
# Windows; gio yen lang that chi test duoc tren Windows.
import json
import os
import sys
import tempfile
import time
import types
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import camera_ai_core
import license as license_mod
import settings_backup
import version
from camera_ai_core import (
    AlertHistory, AlertManager, VideoClipRecorder, is_alert_muted,
    is_quiet_hour, normalize_quiet_mute_kinds, parse_quiet_time,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _at(hour, minute=0):
    """datetime gia o 1 gio cu the trong ngay (de test gio yen lang)."""
    return datetime(2026, 12, 4, hour, minute)


def _night_ts():
    """Timestamp tuong ung 23:30 gio dia phuong (trong gio yen
    lang 22:00-07:00), de gia lap time.time() bang mock."""
    return time.mktime((2026, 12, 4, 23, 30, 0, 0, 0, -1))


class TestParseQuietTime(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_quiet_time("22:00"), (22, 0))
        self.assertEqual(parse_quiet_time("7:05"), (7, 5))
        self.assertEqual(parse_quiet_time("9"), (9, 0))

    def test_invalid(self):
        self.assertIsNone(parse_quiet_time("25:00"))
        self.assertIsNone(parse_quiet_time("22:60"))
        self.assertIsNone(parse_quiet_time("abc"))
        self.assertIsNone(parse_quiet_time(""))
        self.assertIsNone(parse_quiet_time(None))


class TestIsQuietHour(unittest.TestCase):
    def test_overnight_range(self):
        # Mac dinh 22:00-07:00, qua nua dem.
        self.assertTrue(is_quiet_hour(_at(22, 0)))
        self.assertTrue(is_quiet_hour(_at(23, 30)))
        self.assertTrue(is_quiet_hour(_at(0, 0)))
        self.assertTrue(is_quiet_hour(_at(3, 15)))
        self.assertTrue(is_quiet_hour(_at(6, 59)))
        self.assertFalse(is_quiet_hour(_at(7, 0)))   # gio ket thuc: doc quyen
        self.assertFalse(is_quiet_hour(_at(12, 0)))
        self.assertFalse(is_quiet_hour(_at(21, 59)))

    def test_daytime_range(self):
        self.assertTrue(is_quiet_hour(_at(9, 0), "09:00", "12:00"))
        self.assertTrue(is_quiet_hour(_at(11, 59), "09:00", "12:00"))
        self.assertFalse(is_quiet_hour(_at(12, 0), "09:00", "12:00"))
        self.assertFalse(is_quiet_hour(_at(8, 59), "09:00", "12:00"))

    def test_start_equals_end_means_no_quiet(self):
        self.assertFalse(is_quiet_hour(_at(10, 0), "08:00", "08:00"))
        self.assertFalse(is_quiet_hour(_at(23, 0), "22:00", "22:00"))

    def test_invalid_strings_fall_back_to_default(self):
        # Gio sai dinh dang -> ve mac dinh 22:00-07:00.
        self.assertTrue(is_quiet_hour(_at(23, 0), "xx", "yy"))
        self.assertFalse(is_quiet_hour(_at(12, 0), "xx", "yy"))

    def test_timestamp_input(self):
        self.assertTrue(is_quiet_hour(_night_ts()))


class TestNormalizeMuteKinds(unittest.TestCase):
    def test_strips_never_mute_kinds(self):
        # fall / help / urgent KHONG BAO GIO tat duoc, du config co ghi.
        self.assertEqual(
            normalize_quiet_mute_kinds(
                ["zone", "fall", "help", "urgent", "cry"]),
            ["zone", "cry"])

    def test_dedupes_and_drops_unknown(self):
        self.assertEqual(
            normalize_quiet_mute_kinds(
                ["zone", "zone", "bogus", "inactive"]),
            ["zone", "inactive"])

    def test_garbage_gives_default(self):
        self.assertEqual(normalize_quiet_mute_kinds(None),
                         ["zone", "inactive", "cry"])
        self.assertEqual(normalize_quiet_mute_kinds([]),
                         ["zone", "inactive", "cry"])
        self.assertEqual(normalize_quiet_mute_kinds(["fall"]),
                         ["zone", "inactive", "cry"])
        self.assertEqual(normalize_quiet_mute_kinds("zone"),
                         ["zone", "inactive", "cry"])


class TestIsAlertMuted(unittest.TestCase):
    def _muted(self, kind, now, **kw):
        base = dict(quiet_enabled=True, quiet_start="22:00",
                    quiet_end="07:00",
                    quiet_mute_kinds=["zone", "inactive", "cry"])
        base.update(kw)
        return is_alert_muted(kind, now=now, **base)

    def test_fall_help_urgent_never_muted(self):
        for kind in ("fall", "help", "urgent"):
            self.assertFalse(self._muted(kind, _at(23, 0)),
                             kind)

    def test_muted_kinds_muted_at_night(self):
        for kind in ("zone", "inactive", "cry"):
            self.assertTrue(self._muted(kind, _at(23, 0)), kind)
            self.assertTrue(self._muted(kind, _at(3, 0)), kind)

    def test_not_muted_outside_quiet_hours(self):
        for kind in ("zone", "inactive", "cry"):
            self.assertFalse(self._muted(kind, _at(12, 0)), kind)

    def test_not_muted_when_disabled(self):
        self.assertFalse(self._muted("zone", _at(23, 0),
                                     quiet_enabled=False))

    def test_custom_mute_list_respected(self):
        # Chi tat "zone" thi tieng khoc van bao ban dem.
        self.assertTrue(self._muted("zone", _at(23, 0),
                                    quiet_mute_kinds=["zone"]))
        self.assertFalse(self._muted("cry", _at(23, 0),
                                     quiet_mute_kinds=["zone"]))

    def test_unknown_kind_never_muted(self):
        self.assertFalse(self._muted("bogus", _at(23, 0)))
        self.assertFalse(self._muted("", _at(23, 0)))


class TestTrialReminder(unittest.TestCase):
    def _cfg(self, first, key=""):
        return {"first_run_date": first, "license_key": key}

    def test_licensed_never_shows(self):
        cfg = self._cfg("2026-11-27", key=license_mod.make_license_key())
        st = license_mod.trial_reminder_state(cfg, today="2026-12-04")
        self.assertFalse(st["show"])

    def test_more_than_3_days_left_hides(self):
        # Chay dau 2026-12-01 -> het 2026-12-07; hom nay 12-03
        # con 5 ngay -> chua can nhac.
        st = license_mod.trial_reminder_state(
            self._cfg("2026-12-01"), today="2026-12-03")
        self.assertFalse(st["show"])
        self.assertEqual(st["days_left"], 5)

    def test_3_days_left_shows_warning(self):
        st = license_mod.trial_reminder_state(
            self._cfg("2026-12-01"), today="2026-12-05")
        self.assertTrue(st["show"])
        self.assertFalse(st["expired"])
        self.assertEqual(st["days_left"], 3)
        self.assertEqual(st["end_label"], "07/12/2026")

    def test_1_day_left_shows_warning(self):
        st = license_mod.trial_reminder_state(
            self._cfg("2026-12-01"), today="2026-12-07")
        self.assertTrue(st["show"])
        self.assertFalse(st["expired"])
        self.assertEqual(st["days_left"], 1)

    def test_expired_shows_expired(self):
        st = license_mod.trial_reminder_state(
            self._cfg("2026-12-01"), today="2026-12-08")
        self.assertTrue(st["show"])
        self.assertTrue(st["expired"])
        self.assertEqual(st["days_left"], 0)


class TestQuietConfig(unittest.TestCase):
    def test_default_config_has_quiet_keys(self):
        import app
        self.assertFalse(app.DEFAULT_CONFIG["quiet_hours_enabled"])
        self.assertEqual(app.DEFAULT_CONFIG["quiet_start"], "22:00")
        self.assertEqual(app.DEFAULT_CONFIG["quiet_end"], "07:00")
        self.assertEqual(app.DEFAULT_CONFIG["quiet_mute_kinds"],
                         ["zone", "inactive", "cry"])

    def test_load_config_normalizes_quiet(self):
        import app
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"quiet_hours_enabled": True,
                           "quiet_start": "25:99",
                           "quiet_end": "07:00",
                           "quiet_mute_kinds": ["zone", "fall",
                                                "bogus", "zone"]}, f)
            old = app.CONFIG_FILE
            try:
                app.CONFIG_FILE = cfg_path
                cfg = app.load_config()
            finally:
                app.CONFIG_FILE = old
        # Gio sai -> ve mac dinh; fall bi loc khoi danh sach tat.
        self.assertTrue(cfg["quiet_hours_enabled"])
        self.assertEqual(cfg["quiet_start"], "22:00")
        self.assertEqual(cfg["quiet_end"], "07:00")
        self.assertEqual(cfg["quiet_mute_kinds"], ["zone"])

    def test_backup_keys_include_quiet(self):
        for key in ("quiet_hours_enabled", "quiet_start", "quiet_end",
                    "quiet_mute_kinds"):
            self.assertIn(key, settings_backup.KNOWN_KEYS)

    def test_config_example_has_quiet_keys(self):
        with open(os.path.join(ROOT, "config.example.json"),
                  encoding="utf-8") as f:
            example = json.load(f)
        self.assertFalse(example["quiet_hours_enabled"])
        self.assertEqual(example["quiet_start"], "22:00")
        self.assertEqual(example["quiet_mute_kinds"],
                         ["zone", "inactive", "cry"])


class TestTriggerAlertQuiet(unittest.TestCase):
    """_trigger_alert that: loai bi tat tieng thi KHONG gui
    Telegram (sender khong duoc goi) nhung VAN ghi Lich su +
    dem vao hoat dong ngay; te nga ban dem van gui binh thuong.
    Dung App that voi namespace gia (khong can Tkinter / camera)."""

    def _make_ns(self, quiet_enabled=True):
        import app
        tmp = tempfile.mkdtemp()
        sent = []
        activity_calls = []
        logs = []

        def _sender(text, photo, kind, track_id=None):
            sent.append((kind, text))

        manager = AlertManager(
            repeat=3, interval=10.0, cooldown=300.0,
            sender=_sender, clock=lambda: 1000000.0,
            sleeper=lambda s: None, async_repeat=False,
            alerts_dir=os.path.join(tmp, "alerts"))
        history = AlertHistory(
            history_file=os.path.join(tmp, "alerts", "history.json"))

        class _Activity:
            def record_alert(self, kind, day=None, camera=None):
                activity_calls.append(kind)

        ns = types.SimpleNamespace(
            manager=manager,
            activity=_Activity(),
            history=history,
            config={"quiet_hours_enabled": quiet_enabled,
                    "quiet_start": "22:00",
                    "quiet_end": "07:00",
                    "quiet_mute_kinds": ["zone", "inactive", "cry"],
                    "record_video": False},
            _last_alert_text={},
            _last_alert_photo={},
            _last_photo_path=None,
            recorder=VideoClipRecorder(),
            _last_quiet_record={},
            _alert_prefix=lambda: "",
            _activity_camera_name=lambda: "Camera 1",
            refresh_history=lambda: None,
            log=lambda text: logs.append(text),
        )
        # Gan phuong thuc that cua App (de test ca luong
        # _is_quiet_muted cua app, khong phai ban gia).
        ns._is_quiet_muted = types.MethodType(
            app.CameraApp._is_quiet_muted, ns)
        return ns, sent, activity_calls, history, logs, tmp

    def test_muted_zone_not_sent_but_recorded(self):
        import app
        ns, sent, activity_calls, history, logs, _tmp = self._make_ns()
        with mock.patch.object(time, "time", return_value=_night_ts()):
            ok = app.CameraApp._trigger_alert(ns, "zone",
                                        "CANH BAO: Roi khoi vung an toan!",
                                        None)
        self.assertTrue(ok)
        self.assertEqual(sent, [])  # KHONG gui Telegram
        self.assertEqual(activity_calls, ["zone"])  # van dem
        entries = history.load()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["kind"], "zone")
        self.assertIn("giờ yên lặng", entries[0]["text"])

    def test_muted_alert_rate_limited(self):
        import app
        ns, sent, _ac, history, _logs, _tmp = self._make_ns()
        with mock.patch.object(time, "time", return_value=_night_ts()):
            self.assertTrue(app.CameraApp._trigger_alert(
                ns, "zone", "CANH BAO: Roi khoi vung an toan!", None))
            # Goi lai ngay (van trong 5 phut) -> khong ghi them.
            self.assertFalse(app.CameraApp._trigger_alert(
                ns, "zone", "CANH BAO: Roi khoi vung an toan!", None))
        self.assertEqual(len(history.load()), 1)

    def test_fall_at_night_still_sent(self):
        import app
        ns, sent, _ac, history, _logs, _tmp = self._make_ns()
        with mock.patch.object(time, "time", return_value=_night_ts()):
            ok = app.CameraApp._trigger_alert(
                ns, "fall", "CANH BAO: Phat hien te nga!", None)
        self.assertTrue(ok)
        self.assertEqual(len(sent), 3)  # du 3 lan nhu hop dong
        self.assertTrue(all(k == "fall" for k, _ in sent))
        self.assertEqual(len(history.load()), 1)
        self.assertNotIn("giờ yên lặng", history.load()[0]["text"])

    def test_zone_in_daytime_still_sent(self):
        import app
        ns, sent, _ac, _h, _logs, _tmp = self._make_ns()
        day_ts = time.mktime((2026, 12, 4, 12, 0, 0, 0, 0, -1))
        with mock.patch.object(time, "time", return_value=day_ts):
            ok = app.CameraApp._trigger_alert(
                ns, "zone", "CANH BAO: Roi khoi vung an toan!", None)
        self.assertTrue(ok)
        self.assertEqual(len(sent), 3)


class TestAppIntegrationMarkers(unittest.TestCase):
    def test_app_quiet_markers(self):
        src = _read("app.py")
        for marker in ("quiet_hours_enabled", "quiet_start",
                       "quiet_end", "quiet_mute_kinds",
                       "_is_quiet_muted", "_last_quiet_record",
                       "_update_trial_banner", "_show_trial_banner",
                       "_hide_trial_banner", "_focus_license_entry",
                       "trial_banner", "Giờ yên lặng",
                       "entry_quiet_start", "entry_quiet_end",
                       "quiet_var", "Dùng thử còn",
                       "Té ngã và kêu cứu luôn báo"):
            self.assertIn(marker, src)

    def test_app_saves_quiet_settings(self):
        src = _read("app.py")
        self.assertIn(
            'self.config["quiet_hours_enabled"] = bool('
            'self.quiet_var.get())', src)
        # Luu gio bat dau / ket thuc qua vong lap (_key) nen chi
        # kiem tra ten khoa + o nhap co mat trong save_settings.
        self.assertIn('"quiet_start"', src)
        self.assertIn('"quiet_end"', src)
        self.assertIn("self.entry_quiet_start", src)
        self.assertIn("self.entry_quiet_end", src)

    def test_core_quiet_helpers_exist(self):
        self.assertTrue(hasattr(camera_ai_core, "is_quiet_hour"))
        self.assertTrue(hasattr(camera_ai_core, "is_alert_muted"))
        self.assertTrue(
            hasattr(camera_ai_core, "normalize_quiet_mute_kinds"))
        self.assertIn("fall", camera_ai_core.QUIET_NEVER_MUTE)
        self.assertIn("help", camera_ai_core.QUIET_NEVER_MUTE)
        self.assertIn("urgent", camera_ai_core.QUIET_NEVER_MUTE)


class TestInstallerV19(unittest.TestCase):
    def test_version_19_everywhere(self):
        # 3 cho phai khop nhau (version.py / VERSION.txt / .iss).
        # So cu the lay tu version.VERSION (khong cung so co dinh
        # o day de vong sau doi so khong vo test — giong cach
        # sua o v12/v15/v18).
        parts = version.VERSION.split(".")
        self.assertEqual(len(parts), 3)
        self.assertTrue(all(p.isdigit() for p in parts))
        with open(os.path.join(ROOT, "VERSION.txt"),
                  encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), version.VERSION)
        iss = _read("installer/CameraAI.iss")
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)

    def test_iss_removes_run_key_on_uninstall(self):
        iss = _read("installer/CameraAI.iss")
        self.assertIn("[Registry]", iss)
        self.assertIn("uninsdeletevalue", iss)
        self.assertIn(
            'Subkey: "Software\\Microsoft\\Windows\\CurrentVersion\\Run"',
            iss)
        self.assertIn('ValueName: "CameraAI"', iss)

    def test_iss_deletes_startup_shortcut_on_uninstall(self):
        iss = _read("installer/CameraAI.iss")
        self.assertIn("[UninstallDelete]", iss)
        self.assertIn('{commonstartup}\\Camera AI.lnk', iss)
        self.assertIn('{userstartup}\\Camera AI.lnk', iss)

    def test_iss_watcher_shortcut_task(self):
        iss = _read("installer/CameraAI.iss")
        self.assertIn('Name: "watcher"', iss)
        self.assertIn("Camera AI (Giám sát)", iss)
        self.assertIn("watcher.py", iss)
        # watcher.py phai duoc dong goi vao bo cai dat (v18 chua co).
        self.assertIn('Source: "..\\watcher.py"; DestDir: "{app}"', iss)
        self.assertIn("Tasks: watcher", iss)

    def test_build_docs_mention_v19_uninstall(self):
        build = _read("BUILD_WINDOWS.md")
        self.assertIn("uninsdeletevalue", build)
        self.assertIn("Camera AI (Giám sát)", build)


class TestBannerLayoutFixV19(unittest.TestCase):
    """Hoi quy 2 loi tim thay khi smoke v19 (khong phai loi logic
    gio yen lang): banner dung thu bo cot phai lai + RecursionError
    o _fit_video_height. Test headless bang widget gia (khong can
    man hinh that); smoke Xvfb kiem tra lai tren giao dien that."""

    def test_fit_video_height_has_reentry_guard(self):
        src = _read("app.py")
        self.assertIn("_fitting_video", src)
        self.assertIn(
            'if getattr(self, "_fitting_video", False):', src)
        self.assertIn("self._fitting_video = False", src)
        self.assertIn("_fit_video_height_inner", src)

    def test_banner_wrap_helper_exists_and_called(self):
        src = _read("app.py")
        self.assertIn("def _fit_banner_wraps(self):", src)
        self.assertIn("self._fit_banner_wraps()", src)
        # Tinh theo chieu rong cua so tru cot phai 360 px.
        self.assertIn("root_w - 400", src)
        self.assertIn("trial_banner_text", src)
        self.assertIn("health_banner", src)
        self.assertIn("update_banner", src)

    def test_banner_default_wraps_are_safe(self):
        # wraplength mac dinh khong duoc vuot qua chieu rong cot
        # trai o cua so 1240 px (840 px): trial 480, suc khoe /
        # cap nhat 700. Truoc day trial 700 + nut 150 lam banner
        # xin ~866 px -> bo cot phai 360 xuong 341 px.
        src = _read("app.py")
        import re

        def _wrap_of(assign):
            at = src.index(assign)
            chunk = src[at:at + 500]
            m = re.search(r"wraplength=(\d+)", chunk)
            self.assertIsNotNone(m, assign)
            return int(m.group(1))

        self.assertLessEqual(
            _wrap_of("self.trial_banner_text = tk.Label("), 560)
        self.assertLessEqual(
            _wrap_of("self.health_banner = tk.Label("), 720)
        self.assertLessEqual(
            _wrap_of("self.update_banner = tk.Label("), 720)

    # --- test hanh vi _fit_banner_wraps bang widget gia ---
    def _fake_self(self, root_w, trial_wrap=480, btn_w=150):
        import app as app_mod  # noqa: F401  (chi de goi phuong thuc)

        class FakeLabel:
            def __init__(self, wrap):
                self._wrap = wrap
                self.configured = []

            def cget(self, key):
                assert key == "wraplength"
                return self._wrap

            def configure(self, **kw):
                self.configured.append(kw)
                if "wraplength" in kw:
                    self._wrap = kw["wraplength"]

        class FakeRoot:
            def winfo_width(self):
                return root_w

        class FakeButton:
            def winfo_reqwidth(self):
                return btn_w

        ns = types.SimpleNamespace(
            root=FakeRoot(),
            trial_banner_btn=FakeButton(),
            health_banner=FakeLabel(700),
            update_banner=FakeLabel(700),
            trial_banner_text=FakeLabel(trial_wrap))
        return ns

    def test_fit_banner_wraps_wide_window(self):
        import app as app_mod
        fake = self._fake_self(root_w=1240)
        app_mod.CameraApp._fit_banner_wraps(fake)
        # cot trai 840 px: suc khoe / cap nhat 820, dung thu
        # 840 - nut 162 - 20 = 658 -> banner khong xin qua 840.
        self.assertEqual(fake.health_banner._wrap, 820)
        self.assertEqual(fake.update_banner._wrap, 820)
        self.assertEqual(fake.trial_banner_text._wrap, 658)

    def test_fit_banner_wraps_narrow_window(self):
        import app as app_mod
        fake = self._fake_self(root_w=1024)
        app_mod.CameraApp._fit_banner_wraps(fake)
        # cot trai 624 px: dung thu 624 - 162 - 20 = 442.
        self.assertEqual(fake.trial_banner_text._wrap, 442)
        self.assertEqual(fake.health_banner._wrap, 604)

    def test_fit_banner_wraps_unmapped_window(self):
        import app as app_mod
        fake = self._fake_self(root_w=1)
        app_mod.CameraApp._fit_banner_wraps(fake)
        # Chua map xong: khong doi wraplength.
        self.assertEqual(fake.trial_banner_text.configured, [])
        self.assertEqual(fake.health_banner.configured, [])

    def test_fit_video_height_reentry_guard(self):
        import app as app_mod
        calls = []

        # Lan long (dang chay do): tra ve ngay, khong goi gi ca.
        fake = types.SimpleNamespace(
            _fitting_video=True,
            _fit_banner_wraps=lambda: calls.append("wrap"),
            _fit_video_height_inner=lambda: calls.append("inner"))
        app_mod.CameraApp._fit_video_height(fake)
        self.assertEqual(calls, [])

        # Lan ngoai binh thuong: chay ca 2 buoc, co duoc ha xuong.
        fake = types.SimpleNamespace(
            _fitting_video=False,
            _fit_banner_wraps=lambda: calls.append("wrap"),
            _fit_video_height_inner=lambda: calls.append("inner"))
        app_mod.CameraApp._fit_video_height(fake)
        self.assertEqual(calls, ["wrap", "inner"])
        self.assertIs(fake._fitting_video, False)


if __name__ == "__main__":
    unittest.main()
