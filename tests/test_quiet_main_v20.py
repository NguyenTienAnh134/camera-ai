# tests/test_quiet_main_v20.py — Test vong cai tien lon v20
# (Gio yen lang o main.py + cat tia du lieu hoat dong + don
# media canh bao cu). Headless, khong can camera / mic /
# Telegram / Windows. Test logic thuan tuy trong activity.py,
# camera_ai_core.py, digest.py, config / settings_backup, cac
# dau hieu tich hop trong app.py / main.py. Gio yen lang that
# trong main.py chi test duoc tren Windows (chay python main.py
# vao ban dem).
import json
import os
import sys
import tempfile
import time
import types
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import activity as activity_mod
import camera_ai_core
import digest as digest_mod
import settings_backup
import version
from activity import ActivityStore
from camera_ai_core import cleanup_old_alert_media

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _at(hour, minute=0):
    """datetime gia o 1 gio cu the trong ngay (de test gio yen lang)."""
    return datetime(2026, 12, 4, hour, minute)


def _load_main():
    """Nap main.py ma khong can cv2 that (lab khong co cv2):
    chen module cv2 gia vao sys.modules truoc khi import, roi
    GO RA NGAY sau khi import xong — de test khac van skip
    dung khi import cv2 that that bai (truoc day stub de lai
    lam test test_enhance_dark_frame... that bai thay vi skip)."""
    if "main" in sys.modules:
        return sys.modules["main"]
    added = "cv2" not in sys.modules
    stub = types.ModuleType("cv2")
    sys.modules.setdefault("cv2", stub)
    try:
        import main as main_mod
    finally:
        if added:
            sys.modules.pop("cv2", None)
    return main_mod


def _quiet_cfg(enabled=True, start="22:00", end="07:00",
               kinds=("zone", "inactive", "cry")):
    return {
        "quiet_hours_enabled": enabled,
        "quiet_start": start,
        "quiet_end": end,
        "quiet_mute_kinds": list(kinds),
    }


class TestMainQuietHours(unittest.TestCase):
    """v20-1: main.py ap dung gio yen lang nhu app.py (dong ho gia)."""

    def test_zone_muted_at_night(self):
        main = _load_main()
        self.assertTrue(
            main._is_quiet_muted("zone", _quiet_cfg(), _at(23, 30)))
        self.assertTrue(
            main._is_quiet_muted("inactive", _quiet_cfg(), _at(3, 0)))

    def test_zone_not_muted_in_daytime(self):
        main = _load_main()
        self.assertFalse(
            main._is_quiet_muted("zone", _quiet_cfg(), _at(12, 0)))
        self.assertFalse(
            main._is_quiet_muted("zone", _quiet_cfg(), _at(7, 0)))

    def test_disabled_quiet_hours_never_mutes(self):
        main = _load_main()
        self.assertFalse(
            main._is_quiet_muted(
                "zone", _quiet_cfg(enabled=False), _at(23, 30)))

    def test_fall_help_urgent_never_muted_in_main(self):
        main = _load_main()
        cfg = _quiet_cfg(kinds=("zone", "inactive", "cry", "fall",
                                "help", "urgent"))
        for kind in ("fall", "help", "urgent"):
            self.assertFalse(main._is_quiet_muted(kind, cfg, _at(23, 30)))

    def test_cry_muted_but_not_when_not_in_list(self):
        main = _load_main()
        self.assertTrue(
            main._is_quiet_muted("cry", _quiet_cfg(), _at(23, 30)))
        self.assertFalse(
            main._is_quiet_muted(
                "zone", _quiet_cfg(kinds=("inactive",)), _at(23, 30)))

    def test_invalid_quiet_times_fall_back_to_defaults(self):
        main = _load_main()
        cfg = _quiet_cfg(start="25:00", end="x")
        # Gio bat dau sai -> ve 22:00, gio ket thuc sai -> ve 07:00.
        self.assertTrue(main._is_quiet_muted("zone", cfg, _at(23, 30)))
        self.assertFalse(main._is_quiet_muted("zone", cfg, _at(12, 0)))

    def test_load_config_defaults(self):
        main = _load_main()
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            try:
                os.chdir(tmp)  # khong doc config.json that
                cfg = main._load_config()
            finally:
                os.chdir(old)
        self.assertFalse(cfg["quiet_hours_enabled"])
        self.assertEqual(cfg["quiet_start"], "22:00")
        self.assertEqual(cfg["quiet_end"], "07:00")
        self.assertEqual(cfg["quiet_mute_kinds"],
                         ["zone", "inactive", "cry"])
        self.assertEqual(cfg["activity_keep_days"], 30)
        self.assertEqual(cfg["alert_media_keep_days"], 30)


class TestMainSourceMarkers(unittest.TestCase):
    """v20-1: main.py di qua _maybe_trigger (khong goi thang
    manager.trigger o cac diem bao nua)."""

    def test_maybe_trigger_gate(self):
        src = _read("main.py")
        self.assertIn("is_alert_muted", src)
        self.assertIn("def _is_quiet_muted", src)
        self.assertIn("def _maybe_trigger", src)
        self.assertIn("(giờ yên lặng — chưa gửi Telegram)", src)
        self.assertIn("ActivityStore", src)
        self.assertIn("record_alert", src)
        self.assertIn(".prune(", src)
        # Chi con 1 cho goi manager.trigger (ben trong
        # _maybe_trigger); 5 diem bao cu deu di qua cong do.
        self.assertEqual(src.count("manager.trigger("), 1)
        for kind in ('_maybe_trigger(\n                            "fall"',
                     '_maybe_trigger("urgent"',
                     '_maybe_trigger(\n                            "inactive"',
                     '_maybe_trigger(\n                            "zone"'):
            self.assertIn(kind, src)


class TestActivityPrune(unittest.TestCase):
    """v20-2: cat tia du lieu hoat dong (chi giu 30 ngay gan nhat)."""

    def _store_with_days(self, tmp, n_days, end):
        store = ActivityStore(path=os.path.join(tmp, "activity.json"))
        for i in range(n_days):
            day = (end - timedelta(days=n_days - 1 - i)).isoformat()
            store.record_minute(day, "Camera 1", "active")
        return store

    def test_prune_keeps_exactly_30_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            end = date(2026, 12, 4)
            store = self._store_with_days(tmp, 40, end)
            self.assertEqual(store.day_count(), 40)
            removed = store.prune(30, today=end)
            self.assertEqual(removed, 10)
            self.assertEqual(store.day_count(), 30)
            # Ngay cu nhat con lai = 30 ngay truoc hom nay (05/11).
            self.assertEqual(store.day_summary("2026-11-04")["uptime_min"], 0)
            self.assertEqual(store.day_summary("2026-11-05")["uptime_min"], 1)
            self.assertEqual(store.day_summary("2026-12-04")["uptime_min"], 1)

    def test_prune_nothing_old_returns_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            end = date(2026, 12, 4)
            store = self._store_with_days(tmp, 5, end)
            self.assertEqual(store.prune(30, today=end), 0)
            self.assertEqual(store.day_count(), 5)

    def test_prune_keep_one_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            end = date(2026, 12, 4)
            store = self._store_with_days(tmp, 5, end)
            self.assertEqual(store.prune(1, today=end), 4)
            self.assertEqual(store.day_count(), 1)

    def test_prune_keeps_malformed_day_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ActivityStore(path=os.path.join(tmp, "activity.json"))
            store.record_minute("2026-12-04", "Camera 1", "active")
            store._data["days"]["khong-phai-ngay"] = {"minutes": {}}
            store._data["days"]["2026-01-01"] = {"minutes": {}}
            removed = store.prune(30, today=date(2026, 12, 4))
            self.assertEqual(removed, 1)  # chi xoa 2026-01-01
            self.assertIn("khong-phai-ngay", store._data["days"])

    def test_prune_persists_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "activity.json")
            end = date(2026, 12, 4)
            store = self._store_with_days(tmp, 35, end)
            store.prune(30, today=end)
            again = ActivityStore(path=path)
            self.assertEqual(again.day_count(), 30)


class TestWeeklyDigestMissingDays(unittest.TestCase):
    """v20-2: bao cao tuan van chay khi tuan thieu ngay."""

    def test_weekly_digest_with_only_two_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ActivityStore(path=os.path.join(tmp, "activity.json"))
            store.record_minute("2026-12-03", "Camera 1", "active")
            store.record_alert("fall", day="2026-12-03")
            store.record_minute("2026-12-04", "Camera 1", "inactive")
            text = digest_mod.build_weekly_digest(store, "2026-12-04")
            # Van co du 7 dong ngay (ngay thieu hien 0), tong dung.
            self.assertEqual(text.count("\n• "), 7)
            self.assertIn("Té ngã 1", text)
            self.assertIn("03/12", text)
            self.assertIn("04/12", text)

    def test_weekly_digest_empty_week(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ActivityStore(path=os.path.join(tmp, "activity.json"))
            text = digest_mod.build_weekly_digest(store, "2026-12-04")
            self.assertIn("chưa giám sát phút nào", text)


class TestMediaCleanup(unittest.TestCase):
    """v20-3: don anh / clip / ghi am canh bao cu."""

    def _touch(self, path, days_ago, now_ts):
        with open(path, "wb") as f:
            f.write(b"x")
        mtime = now_ts - days_ago * 86400.0
        os.utime(path, (mtime, mtime))

    def test_deletes_only_old_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            now = datetime(2026, 12, 4, 12, 0)
            now_ts = now.timestamp()
            old_jpg = os.path.join(tmp, "fall_20261001_120000.jpg")
            old_mp4 = os.path.join(tmp, "zone_20261001_120000.mp4")
            old_wav = os.path.join(tmp, "audio_cry_20261001.wav")
            new_jpg = os.path.join(tmp, "fall_20261201_120000.jpg")
            today_jpg = os.path.join(tmp, "fall_20261204_120000.jpg")
            self._touch(old_jpg, 64, now_ts)
            self._touch(old_mp4, 40, now_ts)
            self._touch(old_wav, 31, now_ts)
            self._touch(new_jpg, 3, now_ts)
            self._touch(today_jpg, 0, now_ts)
            removed = cleanup_old_alert_media(tmp, 30, now=now)
            self.assertEqual(removed, 3)
            for p in (old_jpg, old_mp4, old_wav):
                self.assertFalse(os.path.exists(p))
            for p in (new_jpg, today_jpg):
                self.assertTrue(os.path.exists(p))

    def test_never_deletes_today_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            now = datetime(2026, 12, 4, 23, 59)
            path = os.path.join(tmp, "fall_20261204_000001.jpg")
            self._touch(path, 0, now.timestamp())
            self.assertEqual(cleanup_old_alert_media(tmp, 30, now=now), 0)
            self.assertTrue(os.path.exists(path))

    def test_keeps_non_media_and_subdirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            now = datetime(2026, 12, 4, 12, 0)
            now_ts = now.timestamp()
            for name in ("history.json", "activity.json", "app.log",
                         "notes.txt"):
                self._touch(os.path.join(tmp, name), 90, now_ts)
            sub = os.path.join(tmp, "old")
            os.makedirs(sub)
            self._touch(os.path.join(sub, "fall_old.jpg"), 90, now_ts)
            removed = cleanup_old_alert_media(tmp, 30, now=now)
            self.assertEqual(removed, 0)
            for name in ("history.json", "activity.json", "app.log",
                         "notes.txt"):
                self.assertTrue(os.path.exists(os.path.join(tmp, name)))
            self.assertTrue(
                os.path.exists(os.path.join(sub, "fall_old.jpg")))

    def test_boundary_exactly_30_days_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            now = datetime(2026, 12, 4, 12, 0)
            path = os.path.join(tmp, "fall_old.jpg")
            self._touch(path, 30, now.timestamp())
            # Cu dung 30 ngay thi GIU (chi xoa khi CU HON 30 ngay).
            self.assertEqual(cleanup_old_alert_media(tmp, 30, now=now), 0)
            self.assertTrue(os.path.exists(path))

    def test_missing_dir_returns_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                cleanup_old_alert_media(os.path.join(tmp, "khong-co"),
                                        30, now=datetime(2026, 12, 4)), 0)

    def test_invalid_keep_days_falls_back_to_30(self):
        with tempfile.TemporaryDirectory() as tmp:
            now = datetime(2026, 12, 4, 12, 0)
            path = os.path.join(tmp, "fall_old.jpg")
            self._touch(path, 40, now.timestamp())
            self.assertEqual(
                cleanup_old_alert_media(tmp, "abc", now=now), 1)


class TestConfigDefaultsV20(unittest.TestCase):
    """v20: config mac dinh + sao luu cho 2 khoa moi."""

    def _load_in_tmp(self, config_obj=None):
        """Chay load_config() trong thu muc tam (khong doc
        config.json that); config_obj=None -> khong co file."""
        import app as app_mod
        with tempfile.TemporaryDirectory() as tmp:
            if config_obj is not None:
                with open(os.path.join(tmp, "config.json"), "w",
                          encoding="utf-8") as f:
                    json.dump(config_obj, f)
            old = os.getcwd()
            try:
                os.chdir(tmp)
                return app_mod.load_config()
            finally:
                os.chdir(old)

    def test_load_config_defaults(self):
        cfg = self._load_in_tmp()
        self.assertEqual(cfg["activity_keep_days"], 30)
        self.assertEqual(cfg["alert_media_keep_days"], 30)

    def test_load_config_clamps_keep_days(self):
        cfg = self._load_in_tmp({"activity_keep_days": 0,
                                 "alert_media_keep_days": 999})
        self.assertEqual(cfg["activity_keep_days"], 1)
        self.assertEqual(cfg["alert_media_keep_days"], 365)
        cfg = self._load_in_tmp({"activity_keep_days": "abc",
                                 "alert_media_keep_days": None})
        self.assertEqual(cfg["activity_keep_days"], 30)
        self.assertEqual(cfg["alert_media_keep_days"], 30)

    def test_config_example_has_new_keys(self):
        with open(os.path.join(ROOT, "config.example.json"),
                  encoding="utf-8") as f:
            example = json.load(f)
        self.assertEqual(example["activity_keep_days"], 30)
        self.assertEqual(example["alert_media_keep_days"], 30)

    def test_backup_round_trip_keeps_new_keys(self):
        cfg = {"activity_keep_days": 7, "alert_media_keep_days": 14,
               "telegram_token": "SECRET", "fall_time": 3.0}
        exported = settings_backup.export_settings(cfg)
        self.assertEqual(exported["settings"]["activity_keep_days"], 7)
        self.assertEqual(exported["settings"]["alert_media_keep_days"], 14)
        self.assertNotIn("telegram_token", exported["settings"])
        merged = settings_backup.import_settings(exported, cfg)
        self.assertEqual(merged["activity_keep_days"], 7)
        self.assertEqual(merged["alert_media_keep_days"], 14)


class TestAppMarkersV20(unittest.TestCase):
    """v20: app.py goi cat tia + don media + hien ghi chu Cai dat."""

    def test_hygiene_markers(self):
        src = _read("app.py")
        for marker in ("cleanup_old_alert_media", "_run_data_hygiene",
                       "_start_data_hygiene", "_update_data_hygiene_note",
                       "data_hygiene_text", "activity_keep_days",
                       "alert_media_keep_days", "_last_hygiene_date",
                       ".prune("):
            self.assertIn(marker, src)

    def test_version_20_everywhere(self):
        parts = version.VERSION.split(".")
        self.assertEqual(len(parts), 3)
        self.assertTrue(all(p.isdigit() for p in parts))
        with open(os.path.join(ROOT, "VERSION.txt"),
                  encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), version.VERSION)
        iss = _read("installer/CameraAI.iss")
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)


if __name__ == "__main__":
    unittest.main()
