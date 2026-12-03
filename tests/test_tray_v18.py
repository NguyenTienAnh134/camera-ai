# tests/test_tray_v18.py — Test vong cai tien lon v18
# (Always-On: khay he thong + khoi dong cung Windows + watcher
# khoi dong lai khi crash).
# Headless, khong can camera / mic / Telegram / Windows / pystray.
# Test logic thuan tuy trong tray.py, autostart.py, watcher.py,
# config / settings_backup, va cac dau hieu tich hop trong app.py.
# Tray / Registry / watcher that chi test duoc tren Windows.
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import autostart
import settings_backup
import tray
import version
import watcher

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


# --- Fake pystray (lab Linux khong co pystray that) ---
class _FakeIcon:
    def __init__(self, name, icon, title, menu):
        self.name = name
        self.icon = icon
        self.title = title
        self.menu = menu
        self.started = False
        self.stopped = False
        self.menu_updates = 0

    def run_detached(self):
        self.started = True

    def run(self):
        self.started = True

    def update_menu(self):
        self.menu_updates += 1

    def stop(self):
        self.stopped = True


class _FakePystray:
    def __init__(self):
        self.icons = []

    def Icon(self, name, icon, title, menu):
        ic = _FakeIcon(name, icon, title, menu)
        self.icons.append(ic)
        return ic

    def Menu(self, *items):
        return list(items)

    def MenuItem(self, text, action, default=False):
        return (text, action, default)


class _FakeRoot:
    """Gia lap root.after: chay callback ngay (dong bo)."""
    def __init__(self):
        self.calls = []

    def after(self, ms, fn, *args):
        self.calls.append((ms, fn))
        fn(*args)
        return "after-id"


class TestTrayState(unittest.TestCase):
    def test_running_no_error_is_green(self):
        color, tip = tray.tray_state_for(True, False)
        self.assertEqual(color, "green")
        self.assertIn("Đang giám sát", tip)

    def test_running_with_error_is_red(self):
        color, tip = tray.tray_state_for(True, True)
        self.assertEqual(color, "red")
        self.assertIn("Lỗi", tip)

    def test_stopped_is_grey(self):
        color, tip = tray.tray_state_for(False, False)
        self.assertEqual(color, "grey")
        self.assertIn("Đã dừng", tip)

    def test_stopped_with_error_still_grey(self):
        # Da dung thi khong co loi giam sat de bao (xam, khong do).
        color, _tip = tray.tray_state_for(False, True)
        self.assertEqual(color, "grey")


class TestTrayIconImage(unittest.TestCase):
    def test_image_size_and_color(self):
        img = tray.make_tray_icon_image("green", size=64)
        self.assertIsNotNone(img)
        self.assertEqual(img.size, (64, 64))
        # Pixel trong vong tron, xa chu "C" o giua (chu lam tron
        # mau do anti-aliasing) phai dung mau xanh la.
        px = img.getpixel((16, 16))
        self.assertEqual(px[:3], (0x16, 0xA3, 0x4A))

    def test_unknown_color_raises(self):
        with self.assertRaises(ValueError):
            tray.make_tray_icon_image("pink")


class TestTrayController(unittest.TestCase):
    def _controller(self, root=None):
        fake = _FakePystray()
        calls = []
        ctl = tray.TrayController(
            on_show=lambda: calls.append("show"),
            on_toggle=lambda: calls.append("toggle"),
            on_quit=lambda: calls.append("quit"),
            root=root, pystray_mod=fake)
        return fake, calls, ctl

    def test_unavailable_without_pystray(self):
        ctl = tray.TrayController(lambda: None, lambda: None,
                                  lambda: None, pystray_mod=None)
        self.assertFalse(ctl.available)
        self.assertFalse(ctl.show(True))
        self.assertFalse(ctl.update(True))
        ctl.hide()  # khong raise khi chua hien

    def test_unavailable_when_image_fn_returns_none(self):
        fake = _FakePystray()
        ctl = tray.TrayController(lambda: None, lambda: None,
                                  lambda: None, pystray_mod=fake,
                                  image_fn=lambda c: None)
        self.assertFalse(ctl.available)

    def test_show_creates_icon_and_starts(self):
        fake, _calls, ctl = self._controller()
        self.assertTrue(ctl.available)
        self.assertTrue(ctl.show(True))
        self.assertEqual(len(fake.icons), 1)
        icon = fake.icons[0]
        self.assertTrue(icon.started)
        self.assertEqual(icon.title, tray.TOOLTIP_RUNNING)

    def test_update_same_state_does_not_recreate(self):
        fake, _calls, ctl = self._controller()
        ctl.show(True)
        icon = fake.icons[0]
        self.assertTrue(ctl.update(True))
        self.assertEqual(len(fake.icons), 1)
        self.assertIs(ctl._icon, icon)

    def test_update_changes_color_title_and_menu(self):
        fake, _calls, ctl = self._controller()
        ctl.show(False)  # xam, "Bắt đầu giám sát"
        self.assertTrue(ctl.update(True))  # xanh la, "Dừng giám sát"
        icon = fake.icons[0]
        self.assertEqual(icon.title, tray.TOOLTIP_RUNNING)
        labels = [item[0] for item in icon.menu]
        self.assertIn("Dừng giám sát", labels)
        self.assertGreaterEqual(icon.menu_updates, 1)

    def test_update_before_show_returns_false(self):
        _fake, _calls, ctl = self._controller()
        self.assertFalse(ctl.update(True))

    def test_hide_stops_icon(self):
        fake, _calls, ctl = self._controller()
        ctl.show(True)
        ctl.hide()
        self.assertTrue(fake.icons[0].stopped)
        self.assertFalse(ctl.update(True))

    def test_menu_callbacks_call_handlers(self):
        fake, calls, ctl = self._controller()
        ctl.show(False)
        icon = fake.icons[0]
        # Menu: [Mo app, Bat dau/Dung giam sat, Thoat]
        for item in icon.menu:
            item[1]()  # goi action (pystray truyen icon/item, lambda nhan *a)
        self.assertEqual(calls, ["show", "toggle", "quit"])

    def test_callbacks_go_through_root_after(self):
        root = _FakeRoot()
        fake, calls, ctl = self._controller(root=root)
        ctl.show(False)
        icon = fake.icons[0]
        icon.menu[0][1]()
        self.assertEqual(calls, ["show"])
        self.assertEqual(len(root.calls), 1)
        self.assertEqual(root.calls[0][0], 0)


class TestAutostart(unittest.TestCase):
    def test_dict_backend_set_get_delete(self):
        be = autostart.DictBackend()
        self.assertIsNone(be.get_value(autostart.VALUE_NAME))
        self.assertTrue(be.set_value(autostart.VALUE_NAME, "cmd"))
        self.assertEqual(be.get_value(autostart.VALUE_NAME), "cmd")
        self.assertTrue(be.delete_value(autostart.VALUE_NAME))
        self.assertIsNone(be.get_value(autostart.VALUE_NAME))
        # Xoa lan nua (da khong co) van ok — tat toggle 2 lan.
        self.assertTrue(be.delete_value(autostart.VALUE_NAME))

    def test_set_and_is_enabled_with_mock_backend(self):
        be = autostart.DictBackend()
        self.assertFalse(autostart.is_autostart_enabled(be))
        self.assertTrue(autostart.set_autostart(True, "my-cmd", be))
        self.assertTrue(autostart.is_autostart_enabled(be))
        self.assertEqual(be.get_value(autostart.VALUE_NAME), "my-cmd")
        self.assertTrue(autostart.set_autostart(False, backend=be))
        self.assertFalse(autostart.is_autostart_enabled(be))

    def test_no_winreg_on_linux_returns_false(self):
        # Lab Linux khong co winreg: khong raise, chi tra False.
        self.assertFalse(autostart.WinRegBackend.available())
        self.assertFalse(autostart.is_autostart_enabled())
        self.assertFalse(autostart.set_autostart(True))
        self.assertFalse(autostart.set_autostart(False))

    def test_default_command_points_at_app(self):
        # Lab khong co CameraAI.exe -> lenh pythonw/python + app.py.
        cmd = autostart.default_command()
        self.assertIn("app.py", cmd)

    def test_run_key_path_and_value_name(self):
        self.assertEqual(
            autostart.RUN_KEY_PATH,
            r"Software\Microsoft\Windows\CurrentVersion\Run")
        self.assertEqual(autostart.VALUE_NAME, "CameraAI")


class TestWatcher(unittest.TestCase):
    def _runner(self, codes):
        """runner gia: tra ma thoat theo danh sach, het thi tra 0."""
        calls = []

        def run(cmd):
            calls.append(list(cmd))
            return codes.pop(0) if codes else 0

        run.calls = calls
        return run

    def test_clean_exit_no_restart(self):
        sleeps = []
        code = watcher.run_watcher(
            ["app"], runner=self._runner([0]),
            sleep=sleeps.append, log_fn=lambda m: None)
        self.assertEqual(code, 0)
        self.assertEqual(sleeps, [])

    def test_crash_then_clean_exit_restarts(self):
        sleeps = []
        runner = self._runner([1, 1, 0])
        code = watcher.run_watcher(
            ["app"], runner=runner, sleep=sleeps.append,
            log_fn=lambda m: None)
        self.assertEqual(code, 0)
        self.assertEqual(len(runner.calls), 3)
        self.assertEqual(sleeps, [10, 10])

    def test_gives_up_after_max_restarts(self):
        sleeps = []
        runner = self._runner([1] * 10)
        code = watcher.run_watcher(
            ["app"], max_restarts=2, backoff_seconds=5,
            runner=runner, sleep=sleeps.append, log_fn=lambda m: None)
        self.assertEqual(code, 1)
        self.assertEqual(len(runner.calls), 3)  # 1 chay dau + 2 khoi dong lai
        self.assertEqual(sleeps, [5, 5])

    def test_runner_exception_counts_as_crash(self):
        def bad_runner(cmd):
            raise OSError("khong chay duoc")

        code = watcher.run_watcher(
            ["app"], max_restarts=0, runner=bad_runner,
            sleep=lambda s: None, log_fn=lambda m: None)
        self.assertEqual(code, 1)

    def test_choose_target_prefers_exe(self):
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "CameraAI.exe"), "w").close()
            self.assertEqual(
                watcher.choose_target(tmp),
                ("exe", os.path.join(tmp, "CameraAI.exe")))

    def test_choose_target_falls_back_to_app_py(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                watcher.choose_target(tmp),
                ("py", os.path.join(tmp, "app.py")))

    def test_target_command(self):
        self.assertEqual(watcher.target_command("exe", "C:\\x\\CameraAI.exe"),
                         ["C:\\x\\CameraAI.exe"])
        cmd = watcher.target_command("py", "/tmp/app.py")
        self.assertEqual(cmd[1], "/tmp/app.py")
        self.assertEqual(cmd[0], sys.executable)

    def test_main_clean_exit_via_cli(self):
        # Script .py thoat ma 0 -> watcher tra 0, khong khoi dong lai.
        # (Luu y: --target .py duoc chay bang python hien tai.)
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "ok.py")
            with open(script, "w", encoding="utf-8") as f:
                f.write("import sys\nsys.exit(0)\n")
            logf = os.path.join(tmp, "watcher.log")
            code = watcher.main(["--target", script,
                                 "--log", logf])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(logf))

    def test_main_gives_up_via_cli(self):
        # Script .py crash lien tuc, backoff 0 de test nhanh.
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "fail.py")
            with open(script, "w", encoding="utf-8") as f:
                f.write("import sys\nsys.exit(1)\n")
            logf = os.path.join(tmp, "watcher.log")
            code = watcher.main(["--target", script,
                                 "--max-restarts", "1", "--backoff", "0",
                                 "--log", logf])
            self.assertEqual(code, 1)
            with open(logf, encoding="utf-8") as f:
                self.assertIn("khoi dong lai 1 lan", f.read())


class TestV18Config(unittest.TestCase):
    def test_default_config_has_new_keys(self):
        import app
        self.assertTrue(app.DEFAULT_CONFIG["minimize_to_tray"])
        self.assertFalse(app.DEFAULT_CONFIG["autostart"])

    def test_load_config_normalizes_new_keys(self):
        import app
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"minimize_to_tray": "yes",
                           "autostart": 1}, f)
            old = app.CONFIG_FILE
            try:
                app.CONFIG_FILE = cfg_path
                cfg = app.load_config()
            finally:
                app.CONFIG_FILE = old
        # bool("yes") = True, bool(1) = True — chuan hoa ve bool.
        self.assertIs(cfg["minimize_to_tray"], True)
        self.assertIs(cfg["autostart"], True)

    def test_backup_keys_include_new_keys(self):
        self.assertIn("minimize_to_tray", settings_backup.KNOWN_KEYS)
        self.assertIn("autostart", settings_backup.KNOWN_KEYS)
        # 2 khoa moi khong phai bi mat (duoc sao luu binh thuong).
        self.assertNotIn("minimize_to_tray", settings_backup.SECRET_KEYS)
        self.assertNotIn("autostart", settings_backup.SECRET_KEYS)

    def test_config_example_has_new_keys(self):
        with open(os.path.join(ROOT, "config.example.json"),
                  encoding="utf-8") as f:
            example = json.load(f)
        self.assertIs(example["minimize_to_tray"], True)
        self.assertIs(example["autostart"], False)


class TestAppV18Markers(unittest.TestCase):
    def test_app_tray_markers(self):
        src = _read("app.py")
        for marker in ("import tray as tray_mod",
                       "import autostart as autostart_mod",
                       "_hide_to_tray", "_show_from_tray",
                       "_quit_from_tray", "_quit_app",
                       "_ensure_tray", "_refresh_tray",
                       "_show_restore_window",
                       "_tray_toggle_monitoring",
                       "_apply_autostart",
                       "minimize_to_tray", "autostart_var",
                       "tray_var"):
            self.assertIn(marker, src)

    def test_app_on_close_hides_to_tray_by_default(self):
        src = _read("app.py")
        self.assertIn("def _on_close(self):", src)
        # _on_close phai goi _hide_to_tray khi toggle bat, va
        # _quit_app khi tat toggle / thoat tu khay.
        self.assertIn("self._hide_to_tray()", src)
        self.assertIn("self._quit_app()", src)

    def test_version_18_everywhere(self):
        # So phien ban doi theo tung vong — chi kiem tra 3 cho
        # khop nhau, khong cung so co dinh (xem v12/v15).
        self.assertRegex(version.VERSION, r"^\d+\.\d+\.\d+$")
        with open(os.path.join(ROOT, "VERSION.txt"),
                  encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), version.VERSION)
        iss = _read("installer/CameraAI.iss")
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)
        # Ghi chu ve khoa Run trong .iss (chi ghi chu, khong doi
        # chuc nang go cai dat — xem TEST_REPORT_v18.md).
        self.assertIn("CurrentVersion\\Run\\CameraAI", iss)

    def test_build_docs_mention_watcher(self):
        build = _read("BUILD_WINDOWS.md")
        self.assertIn("watcher.py", build)
        self.assertIn("pystray", _read("requirements.txt"))


if __name__ == "__main__":
    unittest.main()
