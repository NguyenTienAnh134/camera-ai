# tests/test_ui_v9.py
# Hoi quy v9 — the Lich su co lai tren cua so KHONG phong to.
#
# Loi goc: cot trai xin 993 px (video 480 + nut MO CAMERA + trang
# thai + 3 chip + Lich su 248 + nut Nhat ky) trong khi cua so
# 1280x688 (man 1366x768) chi co ~610 px cho cot trai. Tk packer
# cat bot widget pack sau cung: the Lich su co ve 1x1 px, nut
# "Lam moi" / "Mo thu muc alerts" / "Gui bao cao hom nay" khong
# bam duoc (tai hien o /tmp/repro_v9.py truoc khi sua: hist 1x1,
# canvas 840x480). Tren cua so phong to 1920x1080 thi hien du.
#
# Cach sua (app.py): _fit_video_height() tinh chieu cao video theo
# chieu cao that cua cot trai (do bang winfo_height), giam so dong
# Lich su tu 6 xuong toi thieu 2 dong khi chat cho; goi khi resize
# cua so (after_idle), khi mo/an banner suc khoe va khi an/hien
# cau huong dan. Toa do vung an toan la chuan hoa (event.x /
# canvas_w) nen doi chieu cao canvas khong lech vung da ve.
#
# Test nay:
#  1. Headless: app.py co _fit_video_height, canvas/listbox duoc
#     chinh chieu cao theo cua so, build_ui luu du ref can thiet.
#  2. Xvfb + CustomTkinter (neu co), man 1366x768: CameraApp that,
#     the Lich su >= 100 px, 3 nut trong the deu viewable, canvas
#     > 200 px, nut MO CAMERA viewable.
#  3. Xvfb + CustomTkinter: ve vung bang chuot tren canvas da co
#     lai van cho dung toa do chuan hoa (polygon + keo chu nhat).
#  4. Xvfb + CustomTkinter, man hinh cao >= 1000 px: phong to cua
#     so len thi video cao tro lai va Lich su du 6 dong; thu nho
#     lai thi the Lich su van hien du.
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


class TestV9SourceGuards(unittest.TestCase):
    """Khong can GUI: chan loi quay lai o muc source."""

    def test_fit_video_height_exists(self):
        with open(APP_PATH, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("def _fit_video_height", src)
        self.assertIn("self.canvas.configure(height=canvas_h)", src)
        self.assertIn('self.history_list.configure(height=rows)', src)

    def test_left_column_refs_stored(self):
        with open(APP_PATH, encoding="utf-8") as f:
            src = f.read()
        for ref in ("self._left_frame", "self._status_row",
                    "self._chips_row", "self._hist_card", "self._btn_log"):
            self.assertIn(ref, src)

    def test_refit_hooks(self):
        with open(APP_PATH, encoding="utf-8") as f:
            src = f.read()
        # Resize cua so + mo/an banner + an/hien cau huong dan deu
        # tinh lai chieu cao video.
        self.assertIn('self.root.bind("<Configure>"', src)
        self.assertIn("self.root.after_idle(self._fit_video_height)", src)
        self.assertGreater(
            src.count("after_idle(self._fit_video_height)"), 2,
            "thieu hook tinh lai video khi banner/huong dan doi")


def _hist_buttons(app):
    """Tra ve dict ten nut -> widget trong the Lich su."""
    found = {}
    hist_row = None
    for child in app._hist_card.winfo_children():
        if child is app.history_list:
            continue
        # hist_row la Frame chua 3 nut; nhan the la CTkLabel.
        try:
            if child.winfo_children():
                hist_row = child
        except Exception:
            pass
    if hist_row is not None:
        for btn in hist_row.winfo_children():
            try:
                found[btn.cget("text")] = btn
            except Exception:
                pass
    return found


@unittest.skipUnless(_can_open_display(),
                     "can CustomTkinter + DISPLAY (Xvfb) de test GUI")
class TestV9HistoryVisible(unittest.TestCase):
    """CameraApp that o man 1366x768 khong phong to."""

    def _make_app(self):
        import tempfile
        import ui_kit
        import app as app_mod

        self._tmp = tempfile.TemporaryDirectory()
        self._old_cwd = os.getcwd()
        os.chdir(self._tmp.name)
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

    def test_history_card_visible_at_1366x768(self):
        self._make_app()
        hist = self.app._hist_card
        self.assertGreaterEqual(
            hist.winfo_height(), 100,
            f"the Lich su bi co lai: cao {hist.winfo_height()} px")
        self.assertTrue(hist.winfo_viewable(), "the Lich su khong hien")
        self.assertGreater(
            self.app.canvas.winfo_height(), 200,
            f"video qua thap: {self.app.canvas.winfo_height()} px")
        self.assertTrue(self.app.btn_start_big.winfo_viewable(),
                        "nut MO CAMERA khong hien")
        buttons = _hist_buttons(self.app)
        for name in ("Làm mới", "Mở thư mục alerts",
                     "📊  Gửi báo cáo hôm nay"):
            self.assertIn(name, buttons, f"thieu nut {name!r} trong the Lich su")
            btn = buttons[name]
            self.assertTrue(btn.winfo_viewable(), f"nut {name!r} khong hien")
            self.assertGreaterEqual(btn.winfo_height(), 30,
                                    f"nut {name!r} bi cat chieu cao")

    def test_zone_draw_maps_correctly_after_shrink(self):
        self._make_app()
        app = self.app
        cw, ch = app.canvas_w, app.canvas_h
        self.assertGreater(cw, 100, "canvas chua co kich thuoc that")
        self.assertGreater(ch, 100, "canvas chua co kich thuoc that")
        # 1. Che do polygon: bam 1 diem -> toa do chuan hoa dung.
        app._set_draw_mode("polygon")
        x, y = int(cw * 0.25), int(ch * 0.5)
        app.canvas.event_generate("<ButtonPress-1>", x=x, y=y)
        self.root.update()
        self.assertTrue(app._polygon_points, "bam polygon khong them diem")
        rx, ry = app._polygon_points[-1]
        self.assertAlmostEqual(rx, 0.25, delta=0.02)
        self.assertAlmostEqual(ry, 0.5, delta=0.02)
        # 2. Che do chu nhat: keo tu (0.2, 0.2) toi (0.6, 0.6).
        app._set_draw_mode("rect")
        app.canvas.event_generate("<ButtonPress-1>",
                                  x=int(cw * 0.2), y=int(ch * 0.2))
        app.canvas.event_generate("<ButtonRelease-1>",
                                  x=int(cw * 0.6), y=int(ch * 0.6))
        self.root.update()
        z = app._zone
        for got, want in zip(z, (0.2, 0.2, 0.6, 0.6)):
            self.assertAlmostEqual(got, want, delta=0.02,
                                   msg=f"vung an toan lech: {z}")

    def test_shrink_back_after_big_window(self):
        self._make_app()
        # Phong to het man hinh that (neu man hinh du cao) roi thu
        # nho lai ve co 1366x768: the Lich su phai van hien du.
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        if sh < 1000:
            self.skipTest("man hinh thap, khong test phong to")
        self.root.geometry(f"{sw}x{sh - 40}")
        self.root.update_idletasks()
        self.root.update()
        self.assertGreaterEqual(self.app.canvas.winfo_height(), 400,
                                "phong to roi ma video van thap")
        self.assertEqual(int(self.app.history_list["height"]), 6,
                         "phong to roi ma Lich su khong du 6 dong")
        self.root.geometry("1280x688")
        self.root.update_idletasks()
        self.root.update()
        self.assertGreaterEqual(self.app._hist_card.winfo_height(), 100,
                                "thu nho lai thi the Lich su lai co")
        self.assertTrue(self.app.btn_digest.winfo_viewable(),
                        "thu nho lai thi nut bao cao trong Lich su mat")


if __name__ == "__main__":
    unittest.main()
