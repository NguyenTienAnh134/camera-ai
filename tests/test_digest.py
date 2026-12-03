# tests/test_digest.py — Test bao cao hanh vi hang ngay (v8).
# Headless, khong can Telegram / camera / mang. Chi test logic thuan
# tuy trong digest.py (xay dung noi dung + dieu kien gui).
import os
import sys
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import digest


def _entry(day, hhmmss, kind, text=""):
    return {"time": f"{day} {hhmmss}", "kind": kind,
            "text": text or kind, "photo": "", "video": ""}


class TestBuildDailyDigest(unittest.TestCase):
    def test_empty_history(self):
        text = digest.build_daily_digest([], "2026-12-03")
        self.assertIn("03/12/2026", text)
        self.assertIn("Không có cảnh báo nào", text)

    def test_empty_history_no_entries_for_day(self):
        # Chi co muc cua ngay khac -> van la "khong co canh bao".
        entries = [_entry("2026-12-02", "10:00:00", "fall")]
        text = digest.build_daily_digest(entries, "2026-12-03")
        self.assertIn("Không có cảnh báo nào", text)
        self.assertNotIn("Té ngã", text)

    def test_mixed_kinds_counting(self):
        day = "2026-12-03"
        entries = [
            _entry(day, "08:00:00", "fall"),
            _entry(day, "09:30:00", "fall"),
            _entry(day, "10:00:00", "zone"),
            _entry(day, "11:00:00", "inactive"),
            _entry(day, "12:00:00", "health"),
            _entry("2026-12-02", "10:00:00", "fall"),  # ngay khac: khong tinh
        ]
        text = digest.build_daily_digest(entries, day)
        self.assertIn("Tổng: 5 cảnh báo", text)
        self.assertIn("Té ngã: 2", text)
        self.assertIn("Ra khỏi vùng: 1", text)
        self.assertIn("Không cử động: 1", text)
        self.assertIn("Hệ thống: 1", text)
        self.assertIn("Đầu tiên: 08:00", text)
        self.assertIn("Cuối cùng: 12:00", text)

    def test_urgent_long_lying_line(self):
        day = "2026-12-03"
        entries = [
            _entry(day, "08:00:00", "fall"),
            _entry(day, "08:01:30", "urgent",
                   "🚨 KHẨN: Người bị ngã đã nằm yên 95 giây mà chưa tự dậy được!"),
            _entry(day, "09:00:00", "urgent",
                   "🚨 KHẨN: Người bị ngã đã nằm yên 150 giây mà chưa tự dậy được!"),
        ]
        text = digest.build_daily_digest(entries, day)
        # Lay so giay lon nhat (150s = 2 phut 30 giay).
        self.assertIn("Nằm lâu nhất sau té ngã: 2 phút 30 giây", text)
        self.assertIn("Khẩn cấp", text)

    def test_urgent_without_seconds_still_noted(self):
        entries = [_entry("2026-12-03", "08:00:00", "urgent",
                          "KHẨN: nằm lâu sau té ngã")]
        text = digest.build_daily_digest(entries, "2026-12-03")
        self.assertIn("cảnh báo khẩn cấp", text)

    def test_date_handling(self):
        entries = [_entry("2026-12-03", "08:00:00", "fall")]
        # day dang date / datetime deu duoc.
        self.assertIn("Tổng: 1 cảnh báo",
                      digest.build_daily_digest(entries, date(2026, 12, 3)))
        self.assertIn("Tổng: 1 cảnh báo",
                      digest.build_daily_digest(
                          entries, datetime(2026, 12, 3, 10, 0)))
        # Muc thieu time / kind khong lam crash.
        weird = [{"text": "x"}, {}, None, "chuoi"]
        text = digest.build_daily_digest(weird, "2026-12-03")
        self.assertIn("Không có cảnh báo nào", text)

    def test_digest_capped_at_800_chars(self):
        day = "2026-12-03"
        entries = [_entry(day, f"{h:02d}:00:00", "fall")
                   for h in range(24) for _ in range(10)]
        text = digest.build_daily_digest(entries, day)
        self.assertLessEqual(len(text), digest.MAX_DIGEST_CHARS)
        self.assertIn("Tổng: 240 cảnh báo", text)


class TestShouldSendDigest(unittest.TestCase):
    def test_send_after_hour_not_sent_yet(self):
        now = datetime(2026, 12, 3, 21, 5)
        self.assertTrue(digest.should_send_digest(now, "", 21, True))
        self.assertTrue(digest.should_send_digest(now, "2026-12-02", 21, True))

    def test_already_sent_today_guard(self):
        now = datetime(2026, 12, 3, 22, 30)
        self.assertFalse(
            digest.should_send_digest(now, "2026-12-03", 21, True))

    def test_before_hour_no_send(self):
        now = datetime(2026, 12, 3, 20, 59)
        self.assertFalse(digest.should_send_digest(now, "", 21, True))
        # Dung gio thi gui.
        self.assertTrue(
            digest.should_send_digest(datetime(2026, 12, 3, 21, 0),
                                      "", 21, True))

    def test_disabled_never_sends(self):
        now = datetime(2026, 12, 3, 23, 0)
        self.assertFalse(digest.should_send_digest(now, "", 21, False))

    def test_custom_hour(self):
        self.assertTrue(
            digest.should_send_digest(datetime(2026, 12, 3, 8, 0), "", 8, True))
        self.assertFalse(
            digest.should_send_digest(datetime(2026, 12, 3, 7, 59), "", 8, True))


if __name__ == "__main__":
    unittest.main()
