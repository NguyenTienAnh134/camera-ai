# tests/test_activity_v16.py — Test vong cai tien lon v16
# (Family Care Dashboard: hoat dong hang ngay + giac ngu + bao cao
# tuan). Headless, khong can camera / Telegram / mang. Test logic
# thuan tuy trong activity.py, digest.py (bao cao tuan) va cac dau
# hieu tich hop trong app.py / config / settings_backup.
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import activity
import digest
import settings_backup
import version
from activity import ActivityStore

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _store(tmp):
    return ActivityStore(path=os.path.join(tmp, "activity.json"))


def _fill_week(store):
    """7 ngay gia (2026-11-24 .. 2026-11-30): moi ngay 300 phut
    van dong, 60 phut ngoi yen, 120 phut vang; dem 27/11 te nga 2
    lan + ra khoi vung 1; cac dem ngu 450 phut (22:30-06:00)."""
    base = datetime(2026, 11, 24)
    for i in range(7):
        day = (base + timedelta(days=i)).strftime("%Y-%m-%d")
        for _ in range(300):
            store.record_minute(day, "Phòng khách", "active")
        for _ in range(60):
            store.record_minute(day, "Phòng khách", "inactive")
        for _ in range(120):
            store.record_minute(day, "Phòng khách", "absent")
        night = base + timedelta(days=i)
        store.tick_sleep(night.replace(hour=22, minute=30), True)
        store.tick_sleep(night.replace(hour=22, minute=30)
                         + timedelta(hours=7, minutes=30), False)
    store.record_alert("fall", "2026-11-27")
    store.record_alert("fall", "2026-11-27")
    store.record_alert("zone", "2026-11-27")
    store.record_alert("inactive", "2026-11-25")


class TestClassifyMinute(unittest.TestCase):
    def test_absent_when_no_person(self):
        self.assertEqual(activity.classify_minute(False, 0.0), "absent")
        self.assertEqual(activity.classify_minute(False, 999.0), "absent")

    def test_active_when_moved_recently(self):
        self.assertEqual(activity.classify_minute(True, 0.0), "active")
        self.assertEqual(activity.classify_minute(True, 59.0), "active")

    def test_inactive_after_60s_still(self):
        self.assertEqual(activity.classify_minute(True, 60.0), "inactive")
        self.assertEqual(activity.classify_minute(True, 300.0), "inactive")


class TestIsSleeping(unittest.TestCase):
    def _state(self, **kw):
        st = {"person_found": True, "is_night": True, "in_bed": True,
              "inactive_seconds": 120.0}
        st.update(kw)
        return st

    def test_sleeping_when_lying_in_bed_at_night(self):
        # Hop nam ngang (rong > cao).
        self.assertTrue(activity.is_sleeping(
            self._state(), (100, 200, 400, 260)))

    def test_sleeping_without_box(self):
        self.assertTrue(activity.is_sleeping(self._state(), None))

    def test_not_sleeping_daytime(self):
        self.assertFalse(activity.is_sleeping(self._state(is_night=False)))

    def test_not_sleeping_outside_bed(self):
        self.assertFalse(activity.is_sleeping(self._state(in_bed=False)))

    def test_not_sleeping_when_moved_recently(self):
        self.assertFalse(activity.is_sleeping(
            self._state(inactive_seconds=10.0)))

    def test_not_sleeping_when_sitting_up(self):
        # Hop dung (cao > rong) -> ngoi tren giuong, khong phai ngu.
        self.assertFalse(activity.is_sleeping(
            self._state(), (100, 100, 200, 400)))

    def test_not_sleeping_no_person(self):
        self.assertFalse(activity.is_sleeping(
            self._state(person_found=False)))


class TestFormatHelpers(unittest.TestCase):
    def test_format_minutes(self):
        self.assertEqual(activity.format_minutes(0), "0 phút")
        self.assertEqual(activity.format_minutes(45), "45 phút")
        self.assertEqual(activity.format_minutes(60), "1h")
        self.assertEqual(activity.format_minutes(465), "7h45")
        self.assertEqual(activity.format_minutes(120), "2h")

    def test_format_sleep(self):
        self.assertEqual(
            activity.format_sleep("2026-12-03 22:30",
                                  "2026-12-04 06:15", 465),
            "22:30 – 06:15 (7h45)")


class TestActivityStoreMinutes(unittest.TestCase):
    def test_record_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            for _ in range(10):
                s.record_minute("2026-12-04", "Phòng khách", "active")
            for _ in range(3):
                s.record_minute("2026-12-04", "Phòng khách", "inactive")
            for _ in range(2):
                s.record_minute("2026-12-04", "Phòng ngủ", "absent")
            out = s.day_summary("2026-12-04")
            self.assertEqual(out["active_min"], 10)
            self.assertEqual(out["inactive_min"], 3)
            self.assertEqual(out["absent_min"], 2)
            self.assertEqual(out["uptime_min"], 15)
            # Loc theo camera: chi lay so cua camera do.
            cam = s.day_summary("2026-12-04", camera="Phòng ngủ")
            self.assertEqual(cam["absent_min"], 2)
            self.assertEqual(cam["active_min"], 0)
            self.assertEqual(cam["uptime_min"], 2)

    def test_invalid_state_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            s.record_minute("2026-12-04", "Phòng khách", "ngu")
            s.record_minute("2026-12-04", "Phòng khách", "")
            self.assertEqual(s.day_summary("2026-12-04")["uptime_min"], 0)

    def test_empty_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            out = s.day_summary("2026-12-04")
            self.assertEqual(out["active_min"], 0)
            self.assertEqual(out["falls"], 0)
            self.assertEqual(out["sleep_minutes"], 0)

    def test_persists_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            s.record_minute("2026-12-04", "Phòng khách", "active")
            s2 = ActivityStore(path=os.path.join(tmp, "activity.json"))
            self.assertEqual(
                s2.day_summary("2026-12-04")["active_min"], 1)

    def test_corrupt_file_starts_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "activity.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{hong json")
            s = ActivityStore(path=path)
            self.assertEqual(s.day_summary("2026-12-04")["uptime_min"], 0)


class TestActivityStoreAlerts(unittest.TestCase):
    def test_counts_only_activity_kinds(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            s.record_alert("fall", "2026-12-04")
            s.record_alert("fall", "2026-12-04")
            s.record_alert("zone", "2026-12-04")
            s.record_alert("inactive", "2026-12-04")
            # urgent (tiep noi cua te nga) + cry khong dem.
            s.record_alert("urgent", "2026-12-04")
            s.record_alert("cry", "2026-12-04")
            s.record_alert("health", "2026-12-04")
            out = s.day_summary("2026-12-04")
            self.assertEqual(out["falls"], 2)
            self.assertEqual(out["zone_exits"], 1)
            self.assertEqual(out["inactivity_alerts"], 1)


class TestActivityStoreSleep(unittest.TestCase):
    def test_sleep_session_crosses_midnight(self):
        # Ngu 22:30 ngay 3 -> 06:15 ngay 4: thuoc ve ngay 4.
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            s.tick_sleep(datetime(2026, 12, 3, 22, 30), True)
            s.tick_sleep(datetime(2026, 12, 4, 6, 15), False)
            d3 = s.day_summary("2026-12-03")
            d4 = s.day_summary("2026-12-04")
            self.assertEqual(d3["sleep_minutes"], 0)
            self.assertEqual(d4["sleep_minutes"], 465)
            self.assertEqual(d4["sleep_start"], "2026-12-03 22:30")
            self.assertEqual(d4["sleep_end"], "2026-12-04 06:15")

    def test_short_session_discarded(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            s.tick_sleep(datetime(2026, 12, 4, 22, 30), True)
            s.tick_sleep(datetime(2026, 12, 4, 22, 30, 30), False)
            self.assertEqual(s.day_summary("2026-12-04")["sleep_minutes"], 0)

    def test_open_session_reported_by_last_sleep(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            s.tick_sleep(datetime(2026, 12, 4, 22, 30), True)
            last = s.last_sleep()
            self.assertIsNotNone(last)
            self.assertTrue(last[3])  # dang mo
            self.assertEqual(last[0], "2026-12-04 22:30")
            # Dong phien xong thi last_sleep tra phien da dong.
            s.tick_sleep(datetime(2026, 12, 5, 6, 0), False)
            last = s.last_sleep()
            self.assertFalse(last[3])
            self.assertEqual(last[2], 450)

    def test_last_sleep_none_when_no_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            self.assertIsNone(s.last_sleep())


class TestWeekSummary(unittest.TestCase):
    def test_seven_days_totals_and_worst(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            _fill_week(s)
            days, totals = s.week_summary("2026-11-30")
            self.assertEqual(len(days), 7)
            self.assertEqual(days[0][0], "2026-11-24")
            self.assertEqual(days[-1][0], "2026-11-30")
            self.assertEqual(totals["falls"], 2)
            self.assertEqual(totals["zone_exits"], 1)
            self.assertEqual(totals["inactivity_alerts"], 1)
            self.assertEqual(totals["active_min"], 7 * 300)
            # 7 phien ngu mo, nhung phien dem 30/11 ket thuc 01/12
            # (ngoai tuan) nen trong tuan chi co 6 dem co du lieu.
            self.assertEqual(totals["sleep_nights"], 6)
            self.assertEqual(totals["sleep_avg_min"], 450)
            # Ngay te nhat: 27/11 (2 te nga).
            self.assertEqual(totals["worst_day"], "2026-11-27")

    def test_worst_day_empty_when_no_alerts(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ActivityStore(path=os.path.join(tmp, "b.json"))
            store.record_minute("2026-11-30", "Phòng khách", "active")
            _, totals = store.week_summary("2026-11-30")
            self.assertEqual(totals["worst_day"], "")


class TestWeeklyDigest(unittest.TestCase):
    def test_weekly_digest_with_7_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            _fill_week(s)
            text = digest.build_weekly_digest(s, "2026-11-30")
            self.assertIn("Báo cáo tuần", text)
            self.assertIn("24/11", text)
            self.assertIn("30/11/2026", text)
            self.assertIn("Té ngã 2", text)
            self.assertIn("Ra khỏi vùng 1", text)
            self.assertIn("Ngày tệ nhất: 27/11", text)
            self.assertIn("Ngủ TB: 7h30/đêm", text)
            # 7 dong ngay, moi dong co gio van dong + ngu + so canh bao.
            day_lines = [ln for ln in text.splitlines()
                         if ln.startswith("• ")]
            self.assertEqual(len(day_lines), 7)
            self.assertLessEqual(len(text), digest.MAX_WEEKLY_DIGEST_CHARS)

    def test_weekly_digest_no_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = _store(tmp)
            text = digest.build_weekly_digest(s, "2026-11-30")
            self.assertIn("chưa giám sát phút nào", text)

    def test_weekly_digest_no_store(self):
        text = digest.build_weekly_digest(None, "2026-11-30")
        self.assertIn("Chưa có dữ liệu", text)


class TestShouldSendWeeklyDigest(unittest.TestCase):
    def test_sunday_after_hour(self):
        # 2026-11-29 la Chu nhat.
        self.assertTrue(digest.should_send_weekly_digest(
            datetime(2026, 11, 29, 21, 30), ""))

    def test_saturday_no_send(self):
        self.assertFalse(digest.should_send_weekly_digest(
            datetime(2026, 11, 28, 21, 30), ""))

    def test_sunday_before_hour_no_send(self):
        self.assertFalse(digest.should_send_weekly_digest(
            datetime(2026, 11, 29, 20, 59), ""))

    def test_already_sent_this_sunday(self):
        self.assertFalse(digest.should_send_weekly_digest(
            datetime(2026, 11, 29, 21, 30), "2026-11-29"))

    def test_disabled_never_sends(self):
        self.assertFalse(digest.should_send_weekly_digest(
            datetime(2026, 11, 29, 21, 30), "",
            digest_enabled=False))

    def test_last_sunday_does_not_block_this_sunday(self):
        self.assertTrue(digest.should_send_weekly_digest(
            datetime(2026, 11, 29, 21, 30), "2026-11-22"))


class TestAppV16Markers(unittest.TestCase):
    def test_dashboard_and_weekly_markers_in_app(self):
        src = _read("app.py")
        for marker in (
                "import activity as activity_mod",
                "activity_mod.ActivityStore()",
                "📊 Hôm nay",
                "dash_alerts_text",
                "dash_sleep_text",
                "dash_uptime_text",
                "_refresh_dashboard",
                "_activity_tick",
                "_sample_activity_tracks",
                "_sample_activity_single",
                "send_weekly_digest_now",
                "_maybe_send_weekly_digest",
                "build_weekly_digest",
                "weekly_digest_enabled",
                "last_weekly_digest_date",
                "count=False",
                "Gửi báo cáo tuần"):
            self.assertIn(marker, src, marker)

    def test_version_16_everywhere(self):
        self.assertEqual(_read("VERSION.txt").strip(), version.VERSION)
        iss = _read(os.path.join("installer", "CameraAI.iss"))
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)
        self.assertEqual(len(version.VERSION.split(".")), 3)

    def test_config_example_has_weekly_keys(self):
        cfg = json.loads(_read("config.example.json"))
        self.assertIn("weekly_digest_enabled", cfg)
        self.assertIn("last_weekly_digest_date", cfg)
        self.assertTrue(cfg["weekly_digest_enabled"])

    def test_settings_backup_knows_weekly_keys(self):
        self.assertIn("weekly_digest_enabled",
                      settings_backup.KNOWN_KEYS)
        self.assertIn("last_weekly_digest_date",
                      settings_backup.KNOWN_KEYS)

    def test_no_config_json_in_workspace(self):
        # Khong bao gio tao config.json (chua token) trong workspace.
        self.assertFalse(os.path.exists(
            os.path.join(ROOT, "config.json")))


if __name__ == "__main__":
    unittest.main()
