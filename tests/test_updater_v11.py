# tests/test_updater_v11.py — Test kiem tra ban moi + bo cai dat (v11).
# Headless, khong can camera / Telegram / mang that (ham fetch duoc
# truyen gia). Chi test logic thuan tuy trong updater.py + version.py
# va cac dau hieu tich hop trong app.py / file dong goi.
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import updater
import version

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class TestParseVersion(unittest.TestCase):
    def test_valid_forms(self):
        self.assertEqual(updater.parse_version("11.0.0"), (11, 0, 0))
        self.assertEqual(updater.parse_version("v11.0.0"), (11, 0, 0))
        self.assertEqual(updater.parse_version(" 11.0.0\n"), (11, 0, 0))
        self.assertEqual(updater.parse_version("11.0"), (11, 0, 0))
        self.assertEqual(updater.parse_version("9"), (9, 0, 0))

    def test_malformed_returns_none(self):
        for bad in ("", "abc", "11.x", "11.0.0.1", "11..0",
                    "11.0.0-rc1", None, "v", "1.2.3.4"):
            self.assertIsNone(updater.parse_version(bad), bad)


class TestCompareVersions(unittest.TestCase):
    def test_ordering(self):
        self.assertEqual(updater.compare_versions("11.0.0", "10.0.0"), 1)
        self.assertEqual(updater.compare_versions("11.0.1", "11.0.0"), 1)
        self.assertEqual(updater.compare_versions("11.0.0", "11.0.0"), 0)
        self.assertEqual(updater.compare_versions("10.9.9", "11.0.0"), -1)
        self.assertEqual(updater.compare_versions("11.0", "11.0.0"), 0)
        self.assertEqual(updater.compare_versions("9.9.9", "10.0.0"), -1)


class TestCheckForUpdate(unittest.TestCase):
    def test_newer_available(self):
        ok, latest, url = updater.check_for_update(
            "11.0.0", fetch_text_fn=lambda: "11.0.1")
        self.assertTrue(ok)
        self.assertEqual(latest, "11.0.1")
        self.assertEqual(url, updater.REPO_URL)
        self.assertIn("github.com/NguyenTienAnh134/camera-ai", url)

    def test_same_version_no_update(self):
        ok, latest, url = updater.check_for_update(
            "11.0.0", fetch_text_fn=lambda: "11.0.0")
        self.assertFalse(ok)
        self.assertEqual(latest, "11.0.0")
        self.assertIsNone(url)

    def test_older_version_no_update(self):
        ok, latest, url = updater.check_for_update(
            "11.0.0", fetch_text_fn=lambda: "10.0.0")
        self.assertFalse(ok)
        self.assertEqual(latest, "10.0.0")
        self.assertIsNone(url)

    def test_network_error_returns_no_update(self):
        def _boom():
            raise ConnectionError("mat mang")

        ok, latest, url = updater.check_for_update("11.0.0", fetch_text_fn=_boom)
        self.assertFalse(ok)
        self.assertIsNone(latest)
        self.assertIsNone(url)

    def test_malformed_version_file(self):
        ok, latest, url = updater.check_for_update(
            "11.0.0", fetch_text_fn=lambda: "hello world")
        self.assertFalse(ok)
        self.assertIsNone(latest)
        self.assertIsNone(url)

    def test_empty_version_file(self):
        ok, latest, url = updater.check_for_update(
            "11.0.0", fetch_text_fn=lambda: "")
        self.assertFalse(ok)
        self.assertIsNone(latest)

    def test_v_prefix_and_whitespace(self):
        ok, latest, url = updater.check_for_update(
            "11.0.0", fetch_text_fn=lambda: "  v11.0.2\n")
        self.assertTrue(ok)
        self.assertEqual(latest, "11.0.2")


class TestVersionAgreement(unittest.TestCase):
    def test_current_version_matches_version_py(self):
        self.assertEqual(updater.current_version(), version.VERSION)
        # Phien ban hien tai phai la semver hop le (doi theo tung vong,
        # khong cung so co dinh o day).
        self.assertEqual(len(updater.parse_version(version.VERSION)), 3)

    def test_version_txt_agrees_with_version_py(self):
        with open(os.path.join(ROOT, "VERSION.txt"),
                  encoding="utf-8") as f:
            txt = f.read().strip()
        self.assertEqual(txt, version.VERSION)
        self.assertEqual(updater.parse_version(txt),
                         updater.parse_version(version.VERSION))

    def test_iss_version_agrees(self):
        # Script Inno Setup phai cung so phien ban (doi tay khi
        # ra ban moi — xem version.py). Test nay bat neu quen doi.
        iss = _read(os.path.join("installer", "CameraAI.iss"))
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)


class TestAppIntegrationMarkers(unittest.TestCase):
    def test_app_v11_markers(self):
        src = _read("app.py")
        for marker in ("version_mod", "updater_mod", "version_text",
                       "Kiểm tra cập nhật", "check_update_now",
                       "_auto_update_check", "_show_update_banner",
                       "_hide_update_banner", "update_check_enabled",
                       "last_update_check_date", "_open_update_page"):
            self.assertIn(marker, src)

    def test_poll_display_error_has_no_modal(self):
        # v11 (3a): loi tu luong worker (mo camera / mo lai / load
        # YOLO) khong duoc dung hop thoai modal nua — chi banner +
        # trang thai + log. Hop thoai chi con o loi dong bo trong
        # start() (thieu thu vien / het han) khi user vua bam nut.
        src = _read("app.py")
        start = src.find("def _poll_display")
        self.assertNotEqual(start, -1)
        end = src.find("\n    def _draw_frame", start)
        body = src[start:end]
        self.assertIn('"error"', body)
        self.assertNotIn("messagebox.showerror", body)
        self.assertIn("_show_health_banner", body)
        self.assertIn("_set_status", body)

    def test_start_still_shows_modal_for_manual_errors(self):
        src = _read("app.py")
        start = src.find("def start(self)")
        self.assertNotEqual(start, -1)
        end = src.find("\n    def stop(self)", start)
        body = src[start:end]
        # Thieu thu vien / het han dung thu: user vua bam nut nen
        # hop thoai duoc (loi dong bo, khong phai tu luong worker).
        self.assertIn("messagebox.showerror", body)

    def test_config_example_has_v11_keys(self):
        import json
        with open(os.path.join(ROOT, "config.example.json"),
                  encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertIn("update_check_enabled", cfg)
        self.assertIn("last_update_check_date", cfg)
        self.assertEqual(cfg["update_check_enabled"], True)
        self.assertEqual(cfg["last_update_check_date"], "")

    def test_packaging_files_exist_and_mention_spec(self):
        for name in ("CameraAI.spec", "VERSION.txt",
                     os.path.join("installer", "CameraAI.iss")):
            self.assertTrue(os.path.exists(os.path.join(ROOT, name)), name)
        spec = _read("CameraAI.spec")
        for marker in ("collect_all(\"customtkinter\")",
                       "collect_all(\"mediapipe\")",
                       "collect_all(\"ultralytics\")",
                       "\"tensorflow\"", "console=False",
                       "name=\"CameraAI\""):
            self.assertIn(marker, spec)
        iss = _read(os.path.join("installer", "CameraAI.iss"))
        for marker in ("CameraAI.exe", "yolov8n.pt", "OutputBaseFilename",
                       "UninstallDelete", "config.json"):
            self.assertIn(marker, iss)
        build = _read("BUILD_WINDOWS.md")
        for marker in ("pyinstaller CameraAI.spec",
                       "installer\\CameraAI.iss",
                       f"CameraAI-Setup-{version.VERSION}.exe"):
            self.assertIn(marker, build)

    def test_status_row_cannot_squeeze_right_column(self):
        # Hoi quy v11 (tim thay o smoke v11): loi mo camera dai di
        # vao pill trang thai lam hang trang thai xin rong hon cot
        # trai, packer bo cot phai lai tu 376 xuong 233 px, nhan
        # vang trong the Dieu khien bi cat trai. Sua bang wraplength
        # o pill + cau huong dan va cat ngan text hien thi o
        # _set_status (banner do + log giu ban day du).
        src = _read("app.py")
        self.assertIn("wraplength=300", src)
        self.assertIn("wraplength=420", src)
        start = src.find("def _set_status")
        self.assertNotEqual(start, -1)
        end = src.find("\n    def _update_license_label", start)
        body = src[start:end]
        self.assertIn("text[:77]", body)
        self.assertIn("self.last_status = text", body)


try:
    import customtkinter  # noqa: F401
    _HAS_CTK = True
except Exception:
    _HAS_CTK = False


def _can_open_display():
    if not _HAS_CTK:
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


@unittest.skipUnless(_can_open_display(),
                     "can CustomTkinter + DISPLAY (Xvfb) de test GUI")
class TestV11LongErrorKeepsRightColumn(unittest.TestCase):
    """Loi dai tu luong worker khong duoc bo cot phai lai."""

    def _make_app(self):
        import tempfile
        import ui_kit
        import app as app_mod

        self._tmp = tempfile.TemporaryDirectory()
        self._old_cwd = os.getcwd()
        os.chdir(self._tmp.name)
        # Chan kiem tra cap nhat that (khong can mang trong test).
        updater.check_for_update = lambda cur: (False, "11.0.0", None)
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

    def _right_column_width(self):
        body = self.app._left_frame.master
        kids = body.winfo_children()
        self.assertEqual(len(kids), 2, f"body phai co 2 cot, thay {len(kids)}")
        return kids[1].winfo_width()

    def test_long_camera_error_does_not_squeeze_right_column(self):
        self._make_app()
        before = self._right_column_width()
        self.assertGreaterEqual(before, 350, f"cot phai hep ngay tu dau: {before}")
        long_msg = ("Khong mo duoc camera 'Phòng ngủ'! Kiem tra URL RTSP, "
                    "tai khoan/mat khau va mang LAN.")
        self.app.frame_queue.put(("error", long_msg))
        # _poll_display chay moi 30 ms qua mainloop — doi banner do
        # hien (toi da ~2 giay) thay vi goi update() vai lan lien
        # (after(30) chua toi gio thi muc loi van nam trong queue).
        import time
        for _ in range(40):
            self.root.update()
            if self.app._health_banner_visible:
                break
            time.sleep(0.05)
        self.assertTrue(self.app._health_banner_visible,
                        "loi dai phai hien banner do day du")
        self.assertGreaterEqual(
            self._right_column_width(), 350,
            "loi dai lam cot phai bi co lai (xem TEST_REPORT_v11.md)")
        # Text hien thi bi cat ngan, ban day du van con o log.
        self.assertLessEqual(len(self.app.status_text.get()), 83)
        self.assertIn("Khong mo duoc camera", self.app.status_text.get())
        self.assertIn(long_msg, self.app.health_banner.cget("text"))
        self.assertTrue(self.app._hint_label.winfo_viewable(),
                        "nhan huong dan bi an sau loi dai")


if __name__ == "__main__":
    unittest.main()
