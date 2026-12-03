# tests/test_polish_v13.py — Test vong cai tien lon v13 (thuong mai).
# Headless, khong can camera / Telegram / mang. Test logic thuan tuy
# trong settings_backup.py, history_tools.py, license.py (checksum +
# ngay het dung thu), icon assets, va cac dau hieu tich hop trong
# app.py / file dong goi (spec, .iss, config.example.json).
import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import history_tools
import license as lic
import settings_backup
import version

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _sample_config():
    return {
        "telegram_token": "SECRET-TOKEN",
        "telegram_chat_id": "5722224456",
        "second_chat_id": "111",
        "license_key": "CAMERA-AI-DEMO-2026-XXXX",
        "fall_time": 3.0,
        "out_time": 5.0,
        "safe_zone": [0.15, 0.2, 0.85, 0.95],
        "theme": "light",
        "detector_backend": "torch",
        "first_run_date": "2026-12-03",
        "trial_end_date": "2026-12-09",
        "unknown_key": 123,
    }


class TestSettingsBackupExport(unittest.TestCase):
    def test_export_strips_all_secrets(self):
        data = settings_backup.export_settings(_sample_config())
        settings = data["settings"]
        for key in settings_backup.SECRET_KEYS:
            self.assertNotIn(key, settings, key)
        self.assertNotIn("SECRET-TOKEN", str(data))
        self.assertNotIn("5722224456", str(data))

    def test_export_keeps_safe_settings(self):
        settings = settings_backup.export_settings(_sample_config())["settings"]
        self.assertEqual(settings["fall_time"], 3.0)
        self.assertEqual(settings["safe_zone"], [0.15, 0.2, 0.85, 0.95])
        self.assertEqual(settings["theme"], "light")
        self.assertEqual(settings["trial_end_date"], "2026-12-09")

    def test_export_does_not_mutate_input(self):
        cfg = _sample_config()
        settings_backup.export_settings(cfg)
        self.assertEqual(cfg["telegram_token"], "SECRET-TOKEN")
        self.assertIn("unknown_key", cfg)

    def test_export_format_marker(self):
        data = settings_backup.export_settings(_sample_config())
        self.assertEqual(data["format"], "camera-ai-backup")
        self.assertEqual(data["version"], 1)


class TestSettingsBackupImport(unittest.TestCase):
    def test_import_preserves_current_secrets(self):
        current = {"telegram_token": "MY-TOKEN", "telegram_chat_id": "555",
                   "license_key": "MY-KEY", "fall_time": 5.0}
        backup = {"settings": {"fall_time": 2.0, "telegram_token": "EVIL",
                               "telegram_chat_id": "EVIL2",
                               "license_key": "EVIL-KEY"}}
        out = settings_backup.import_settings(backup, current)
        self.assertEqual(out["telegram_token"], "MY-TOKEN")
        self.assertEqual(out["telegram_chat_id"], "555")
        self.assertEqual(out["license_key"], "MY-KEY")
        self.assertEqual(out["fall_time"], 2.0)

    def test_import_ignores_unknown_keys(self):
        out = settings_backup.import_settings(
            {"settings": {"fall_time": 2.0, "unknown_key": 9,
                          "khong_co_key_nay": "x"}},
            {"fall_time": 5.0})
        self.assertEqual(out["fall_time"], 2.0)
        self.assertNotIn("unknown_key", out)
        self.assertNotIn("khong_co_key_nay", out)

    def test_import_accepts_flat_backup(self):
        out = settings_backup.import_settings(
            {"fall_time": 1.5, "theme": "dark"}, {"fall_time": 5.0})
        self.assertEqual(out["fall_time"], 1.5)
        self.assertEqual(out["theme"], "dark")

    def test_import_bad_backup_returns_current(self):
        current = {"fall_time": 5.0}
        self.assertEqual(settings_backup.import_settings(None, current),
                         current)
        self.assertEqual(settings_backup.import_settings("khong phai dict",
                                                         current), current)
        self.assertEqual(settings_backup.import_settings(
            {"settings": "khong phai dict"}, current), current)


class TestLicenseChecksum(unittest.TestCase):
    def test_generated_key_validates(self):
        key = lic.make_license_key()
        self.assertTrue(lic.validate_license_key(key))
        self.assertTrue(key.startswith("CAMERA-AI-"))
        # "CAMERA-AI-" + 4 nhom (moi nhom 4 ky tu) = 6 phan khi
        # tach bang "-".
        parts = key.split("-")
        self.assertEqual(parts[:2], ["CAMERA", "AI"])
        self.assertEqual(len(parts[2:]), 4)
        self.assertTrue(all(len(p) == 4 for p in parts[2:]))

    def test_tampered_key_rejected(self):
        key = lic.make_license_key()
        for i, ch in enumerate(key):
            if ch in "-":
                continue
            bad = key[:i] + ("A" if ch != "A" else "B") + key[i + 1:]
            self.assertFalse(lic.validate_license_key(bad),
                             f"sua ky tu {i} ({ch}) phai hong key: {bad}")
            break
        # Sua rieng nhom checksum (ky tu cuoi) cung phai hong.
        bad = key[:-1] + ("A" if key[-1] != "A" else "B")
        self.assertFalse(lic.validate_license_key(bad))

    def test_legacy_demo_keys_still_valid(self):
        self.assertTrue(lic.validate_license_key("CAMERA-AI-DEMO-2026-XXXX"))
        self.assertTrue(lic.validate_license_key("camera-ai-abcdefgh"))
        self.assertTrue(lic.validate_license_key("CAMERA-AI-12345678"))

    def test_garbage_keys_rejected(self):
        for bad in ("", None, "CAMERA-AI-ABC", "CAMERA-12345678",
                    "CAMERA-AI-AAAA-BBBB-CCCC-DDDD", 123):
            self.assertFalse(lic.validate_license_key(bad), bad)


class TestTrialEndDate(unittest.TestCase):
    def test_end_date_math(self):
        # Chay dau 03/12 -> dung thu den het 09/12 (7 ngay: 03..09).
        self.assertEqual(lic.trial_end_date_for(
            {"first_run_date": "2026-12-03"}), "2026-12-09")
        self.assertEqual(lic.trial_days_left(
            "2026-12-03", today="2026-12-03",
            trial_end_date="2026-12-09"), 7)
        self.assertEqual(lic.trial_days_left(
            "2026-12-03", today="2026-12-09",
            trial_end_date="2026-12-09"), 1)
        self.assertEqual(lic.trial_days_left(
            "2026-12-03", today="2026-12-10",
            trial_end_date="2026-12-09"), 0)

    def test_end_date_matches_old_formula(self):
        # Cung ngay thi 2 cach tinh phai cho cung so ngay con lai.
        for day in ("2026-12-01", "2026-12-03", "2026-12-07", "2026-12-08"):
            old = lic.trial_days_left("2026-12-01", today=day)
            new = lic.trial_days_left("2026-12-01", today=day,
                                      trial_end_date="2026-12-07")
            self.assertEqual(new, old, day)

    def test_ensure_first_run_sets_end_date(self):
        cfg, changed = lic.ensure_first_run({})
        self.assertTrue(changed)
        self.assertEqual(cfg["trial_end_date"], "2026-12-09"
                         if cfg["first_run_date"] == "2026-12-03"
                         else lic.trial_end_date_for(cfg))
        # Config cu (da co first_run_date) khong bi doi.
        cfg2, changed2 = lic.ensure_first_run(
            {"first_run_date": "2026-12-01"})
        self.assertFalse(changed2)
        self.assertEqual(cfg2["first_run_date"], "2026-12-01")

    def test_status_carries_end_date_and_label(self):
        st = lic.license_status(
            {"first_run_date": "2026-12-03", "license_key": ""},
            today="2026-12-03")
        self.assertEqual(st["status"], "trial")
        self.assertEqual(st["trial_end_date"], "2026-12-09")
        self.assertEqual(lic.trial_end_label(
            {"first_run_date": "2026-12-03", "license_key": ""}),
            "Dùng thử đến hết ngày 09/12/2026")
        # Da co key thi khong hien ngay het thu.
        self.assertEqual(lic.trial_end_label(
            {"first_run_date": "2026-12-03",
             "license_key": "CAMERA-AI-DEMO-2026-XXXX"}), "")


class TestHistoryFilter(unittest.TestCase):
    ENTRIES = [
        {"time": "2026-12-03 10:00:01", "kind": "fall",
         "text": "[Phòng ngủ] CANH BAO: Phat hien te nga!"},
        {"time": "2026-12-03 10:01:00", "kind": "urgent",
         "text": "KHAN: nam yen 90 giay"},
        {"time": "2026-12-03 10:02:00", "kind": "zone",
         "text": "CANH BAO: Roi khoi vung an toan!"},
        {"time": "2026-12-03 10:03:00", "kind": "inactive",
         "text": "CANH BAO: Khong cu dong lau!"},
        {"time": "2026-12-03 10:04:00", "kind": "system",
         "text": "Camera mat ket noi"},
        {"time": "2026-12-03 10:05:00", "kind": "cry",
         "text": "Phat hien tieng khoc!"},
    ]

    def test_fall_filter_includes_urgent(self):
        kinds = [e["kind"] for e in history_tools.filter_history(
            self.ENTRIES, "fall")]
        self.assertEqual(kinds, ["fall", "urgent"])

    def test_other_filters(self):
        self.assertEqual(
            [e["kind"] for e in history_tools.filter_history(
                self.ENTRIES, "zone")], ["zone"])
        self.assertEqual(
            [e["kind"] for e in history_tools.filter_history(
                self.ENTRIES, "inactive")], ["inactive"])
        self.assertEqual(
            [e["kind"] for e in history_tools.filter_history(
                self.ENTRIES, "system")], ["system"])

    def test_all_shows_everything_including_cry(self):
        self.assertEqual(len(history_tools.filter_history(
            self.ENTRIES, "all")), 6)

    def test_unknown_filter_shows_everything(self):
        self.assertEqual(len(history_tools.filter_history(
            self.ENTRIES, "khong_co")), 6)


class TestHistoryCsv(unittest.TestCase):
    def test_parse_camera_prefix(self):
        cam, note = history_tools.parse_camera_from_text(
            "[Phòng ngủ] CANH BAO: Phat hien te nga!")
        self.assertEqual(cam, "Phòng ngủ")
        self.assertEqual(note, "CANH BAO: Phat hien te nga!")
        cam, note = history_tools.parse_camera_from_text(
            "CANH BAO: Roi khoi vung!")
        self.assertEqual(cam, "")
        self.assertEqual(note, "CANH BAO: Roi khoi vung!")

    def test_csv_rows(self):
        rows = history_tools.history_to_csv_rows([
            {"time": "2026-12-03 10:00:01", "kind": "fall",
             "text": "[Phòng ngủ] CANH BAO: Phat hien te nga!"},
            {"time": "2026-12-03 10:01:00", "kind": "zone",
             "text": "CANH BAO: Roi khoi vung!"},
        ])
        self.assertEqual(rows[0], ["2026-12-03 10:00:01", "Phòng ngủ",
                                   "Té ngã", "CANH BAO: Phat hien te nga!"])
        self.assertEqual(rows[1][1], "")
        self.assertEqual(rows[1][2], "Ra khỏi vùng")

    def test_export_csv_file(self):
        entries = [
            {"time": "2026-12-03 10:00:01", "kind": "fall",
             "text": "[Phòng ngủ] CANH BAO: Phat hien te nga!"},
        ]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "lich-su.csv")
            n = history_tools.export_history_csv(entries, path)
            self.assertEqual(n, 1)
            with open(path, encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[0], history_tools.CSV_HEADER)
            self.assertEqual(rows[1][0], "2026-12-03 10:00:01")
            self.assertEqual(rows[1][1], "Phòng ngủ")


class TestIconAssets(unittest.TestCase):
    def test_icon_png_loads(self):
        from PIL import Image
        im = Image.open(os.path.join(ROOT, "assets", "icon.png"))
        self.assertEqual(im.size, (512, 512))
        self.assertEqual(im.mode, "RGBA")

    def test_icon_ico_loads(self):
        from PIL import Image
        im = Image.open(os.path.join(ROOT, "assets", "icon.ico"))
        im.load()
        self.assertTrue(im.size[0] >= 16)

    def test_wizard_bmp_size(self):
        from PIL import Image
        im = Image.open(os.path.join(ROOT, "assets", "wizard.bmp"))
        self.assertEqual(im.size, (164, 314))


class TestV13IntegrationMarkers(unittest.TestCase):
    def test_app_v13_markers(self):
        src = _read("app.py")
        for marker in ("settings_backup_mod", "history_tools_mod",
                       "_backup_settings", "_restore_settings",
                       "_refresh_settings_entries", "Sao lưu cài đặt",
                       "Khôi phục cài đặt", "_set_history_filter",
                       "_history_segmented", "_export_history_csv",
                       "Xuất CSV", "_set_window_icon",
                       "_load_header_icon", "trial_end_text",
                       "trial_end_date", "_history_visible",
                       "_asset_path"):
            self.assertIn(marker, src, marker)

    def test_spec_and_iss_use_icon(self):
        spec = _read("CameraAI.spec")
        self.assertIn('icon="assets/icon.ico"', spec)
        self.assertIn('("assets/icon.png", "assets")', spec)
        iss = _read(os.path.join("installer", "CameraAI.iss"))
        self.assertIn("SetupIconFile=..\\assets\\icon.ico", iss)
        self.assertIn("WizardImageFile=..\\assets\\wizard.bmp", iss)
        self.assertIn('Source: "..\\assets\\icon.ico"', iss)
        self.assertIn('Source: "..\\assets\\icon.png"', iss)

    def test_version_13_everywhere(self):
        # So phien ban hien tai phai dong nhat o 3 cho (doi theo
        # tung vong, khong cung so co dinh o day).
        self.assertEqual(_read("VERSION.txt").strip(), version.VERSION)
        iss = _read(os.path.join("installer", "CameraAI.iss"))
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)
        self.assertEqual(len(version.VERSION.split(".")), 3)

    def test_config_example_has_trial_end_date(self):
        import json
        cfg = json.loads(_read("config.example.json"))
        self.assertIn("trial_end_date", cfg)
        self.assertEqual(cfg["trial_end_date"], "")

    def test_backup_keys_match_default_config(self):
        # Khoa sao luu duoc phai khop DEFAULT_CONFIG cua app.py
        # (tru bi mat) — quen them khoa moi vao KNOWN_KEYS thi
        # test nay bao ngay.
        import ast
        tree = ast.parse(_read("app.py"))
        defaults = None
        for node in ast.walk(tree):
            if (isinstance(node, ast.Assign)
                    and getattr(node.targets[0], "id", "") == "DEFAULT_CONFIG"):
                defaults = ast.literal_eval(node.value)
        self.assertIsNotNone(defaults)
        expected = set(defaults) - settings_backup.SECRET_KEYS
        self.assertEqual(settings_backup.KNOWN_KEYS, expected)


if __name__ == "__main__":
    unittest.main()
