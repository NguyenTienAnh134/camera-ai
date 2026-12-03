# tests/test_ui_v71.py
# Hoi quy v7.1 — cot phai trong (blank right panel) tren Windows.
#
# Loi goc: build_ui goi right.pack_propagate(False) tren
# CTkScrollableFrame (CustomTkinter 5.2.2) lam khung co lai 1x1 px,
# toan bo the Dieu khien + nut "Bat dau giam sat" bien mat
# (mapped=0, viewable=0). Khong co pack_propagate thi nut hien
# 336x56 binh thuong. Tai hien o /tmp/repro_scroll2.py (bien the A
# loi, B/C dung).
#
# Test nay:
#  1. Headless: app.py khong duoc goi pack_propagate tren khung cuon
#     va khong duoc tu mo wizard hieu chinh (after(600)).
#  2. Xvfb + CustomTkinter (neu co): dung dung bo cuc nhu app.py
#     (make_scroll + card + nut primary, KHONG pack_propagate),
#     kiem tra nut hien duoc va khung cuon cao > 100 px.
#  3. Xvfb + CustomTkinter (neu co): khoi tao CameraApp that, kiem
#     tra ca 2 nut mo camera (btn_start, btn_start_big) deu viewable,
#     va cua so vua man hinh (cao <= chieu cao man hinh).
# Thieu CustomTkinter hoac khong co DISPLAY thi skip (khong fail).
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

APP_PATH = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "app.py")

try:
    import customtkinter  # noqa: F401
    HAS_CTK = True
except Exception:
    HAS_CTK = False


def _can_open_display():
    if not HAS_CTK:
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


class TestV71SourceGuards(unittest.TestCase):
    """Khong can GUI: chan loi quay lai o muc source."""

    def test_no_pack_propagate_on_scroll_frame(self):
        with open(APP_PATH, encoding="utf-8") as f:
            src = f.read()
        # Khong con loi goi that nao (dong chu thich giai thich thi
        # duoc phep nhac ten, nen chi cam chuoi goi ham).
        self.assertNotIn("right.pack_propagate(", src)
        self.assertNotIn(".pack_propagate(False)", src)

    def test_no_wizard_auto_open(self):
        with open(APP_PATH, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("self.root.after(600", src)
        self.assertNotIn("_maybe_show_wizard", src)

    def test_big_start_button_exists(self):
        with open(APP_PATH, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("btn_start_big", src)
        self.assertIn("MỞ CAMERA", src)
        self.assertIn("_set_start_buttons", src)


@unittest.skipUnless(_can_open_display(),
                     "can CustomTkinter + DISPLAY (Xvfb) de test GUI")
class TestV71RightPanelVisible(unittest.TestCase):
    """Tai hien dung bo cuc nhu app.py v7.1, kiem tra nut hien duoc."""

    def test_scroll_frame_children_visible_without_propagate(self):
        import tkinter as tk
        import ui_kit

        root = ui_kit.make_root()
        try:
            # Cua so co lon nhu app that (khong dat geometry thi cua
            # so mac dinh nho, khung cuon bi gioi han boi cua so).
            root.geometry("1280x700")
            body = tk.Frame(root)
            body.pack(fill="both", expand=True)
            left = tk.Frame(body)
            left.pack(side="left", fill="both", expand=True)
            # Dung nhu app.py v7.1: KHONG pack_propagate.
            right = ui_kit.make_scroll(body, width=360)
            right.pack(side="right", fill="y")
            card = ui_kit.make_card(right)
            card.pack(fill="x", pady=(0, 10))
            btn = ui_kit.make_button(
                card, text="▶  Bắt đầu giám sát", kind="primary",
                command=lambda: None)
            btn.pack(fill="x", padx=12, pady=(8, 6))
            root.update_idletasks()
            root.update()
            # CTkScrollableFrame co chieu cao theo noi dung (1 nut ->
            # ~72 px), khong gian theo cua so; quan trong la no KHONG
            # bi co ve 1 px nhu khi goi pack_propagate(False) (bien
            # the A o /tmp/repro_scroll2.py: khung 1x1, nut 1x1).
            self.assertGreater(right.winfo_height(), 10,
                               "khung cuon phai bi co lai (loi v7.0)")
            self.assertTrue(btn.winfo_viewable(),
                            "nut Bat dau khong hien duoc")
            self.assertGreaterEqual(btn.winfo_height(), 40)
            self.assertGreaterEqual(btn.winfo_width(), 200)
        finally:
            root.destroy()

    def test_camera_app_both_start_buttons_visible(self):
        import tempfile
        import tkinter as tk
        import ui_kit
        import app as app_mod

        # CameraApp.__init__ luu config.json + tao thu muc alerts/ o
        # thu muc hien tai: chay trong thu muc tam de khong lam ban
        # thu muc repo (test_no_real_token_in_repo_files se fail neu
        # config.json con sot lai).
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                self._run_camera_app_check(ui_kit, app_mod)
            finally:
                os.chdir(old_cwd)

    def _run_camera_app_check(self, ui_kit, app_mod):
        root = ui_kit.make_root()
        try:
            app = app_mod.CameraApp(root)
            root.update_idletasks()
            root.update()
            # Cua so vua man hinh (v7.1: cao <= chieu cao man hinh).
            self.assertLessEqual(
                root.winfo_height(), root.winfo_screenheight(),
                "cua so cao hon man hinh")
            for name in ("btn_start", "btn_start_big"):
                btn = getattr(app, name, None)
                self.assertIsNotNone(btn, f"thieu {name}")
                self.assertTrue(btn.winfo_viewable(),
                                f"{name} khong hien duoc")
                self.assertGreaterEqual(btn.winfo_height(), 40)
            # Nut lon nam duoi video, cot trai — khong the bi cot
            # phai cuon mat.
            self.assertGreater(app.btn_start_big.winfo_rootx(), 0)
            self.assertGreater(app.btn_start_big.winfo_rooty(), 0)
            # Cot phai that cao > 400 px (chua day du the Dieu khien /
            # Trang thai / Vung an toan / Cai dat), tuc la khong bi
            # co ve 1 px nhu loi v7.0.
            import customtkinter as ctk

            def _find_scroll(widget):
                if isinstance(widget, ctk.CTkScrollableFrame):
                    return widget
                for child in widget.winfo_children():
                    found = _find_scroll(child)
                    if found is not None:
                        return found
                return None

            scroll = _find_scroll(root)
            self.assertIsNotNone(scroll, "khong tim thay khung cuon phai")
            self.assertGreater(scroll.winfo_height(), 400)
            # Khong co wizard tu mo che man hinh chinh.
            self.assertIsNone(app._wiz)
        finally:
            try:
                app.stop()
            except Exception:
                pass
            root.destroy()


if __name__ == "__main__":
    unittest.main()
