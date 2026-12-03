# tray.py — Icon khay he thong (system tray) cho Camera AI (v18).
#
# Khi user dong cua so (nut X), app khong thoat ma an xuong khay
# he thong va VAN giam sat (xem app.py _on_close). Icon doi mau
# theo trang thai: xanh la = dang giam sat binh thuong, do = loi /
# mat camera, xam = da dung giam sat.
#
# pystray chay tren thread rieng; moi callback menu deu duoc dua ve
# thread Tk qua root.after(0, ...) nen app.py goi start()/stop()
# an toan. Neu thieu pystray hoac Pillow, TrayController.available
# = False va app dung fallback Tkinter (cua so khoi phuc nho, xem
# app.py _show_restore_window) — app KHONG BAO GIO crash vi thieu
# thu vien khay. pystray co the truyen vao (fake) de test headless.
import threading

try:
    from PIL import Image, ImageDraw
except Exception:
    Image = None
    ImageDraw = None

# Mau icon khay theo trang thai (giong mau nut trong app).
COLORS = {
    "green": "#16A34A",  # dang giam sat binh thuong
    "red": "#DC2626",    # loi / mat camera
    "grey": "#6B7280",   # da dung giam sat
}

TOOLTIP_RUNNING = "Camera AI — Đang giám sát"
TOOLTIP_ERROR = "Camera AI — Lỗi! Bấm để mở app"
TOOLTIP_STOPPED = "Camera AI — Đã dừng giám sát"


def tray_state_for(running, has_error=False):
    """(running, has_error) -> (mau, tooltip).
    green = giam sat OK, red = giam sat nhung co loi, grey = da dung."""
    if running and has_error:
        return "red", TOOLTIP_ERROR
    if running:
        return "green", TOOLTIP_RUNNING
    return "grey", TOOLTIP_STOPPED


def make_tray_icon_image(color, size=64):
    """Ve icon tron mau + chu C trang. Tra None neu thieu Pillow
    (luc do app dung fallback Tkinter, khong crash).
    Mau la phai nam trong COLORS, sai thi ValueError."""
    if Image is None or ImageDraw is None:
        return None
    if color not in COLORS:
        raise ValueError("Mau tray khong hop le: %r" % (color,))
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([2, 2, size - 2, size - 2], fill=COLORS[color])
    try:
        draw.text((size // 2, size // 2 - 1), "C", fill="white",
                  anchor="mm")
    except Exception:
        pass
    return img


class TrayController:
    """Quan ly icon khay he thong qua pystray (neu co).
    pystray_mod: module pystray that, fake de test, hoac "auto"
    (mac dinh: tu import, loi thi None). image_fn: ham ve icon
    (mac dinh make_tray_icon_image), truyen vao de test."""

    def __init__(self, on_show, on_toggle, on_quit, root=None,
                 pystray_mod="auto", image_fn=None):
        self._on_show = on_show
        self._on_toggle = on_toggle
        self._on_quit = on_quit
        self._root = root
        self._image_fn = image_fn or make_tray_icon_image
        self._pystray = self._load_pystray(pystray_mod)
        self._icon = None
        self._state = None  # (mau, tooltip) dang hien
        self._monitoring = False
        self._shown = False

    @staticmethod
    def _load_pystray(pystray_mod):
        if pystray_mod != "auto":
            return pystray_mod
        try:
            import pystray
            return pystray
        except Exception:
            return None

    @property
    def available(self):
        """True neu co pystray + ve duoc icon (Pillow)."""
        if self._pystray is None:
            return False
        try:
            return self._image_fn("grey") is not None
        except Exception:
            return False

    def _call(self, fn):
        """Chay callback tren thread Tk neu co root, khong thi chay
        luon (headless / test). pystray goi menu callback tu thread
        cua no — goi start()/stop() truc tiep tu do se lam Tk crash
        nen phai dua ve qua root.after."""
        if self._root is not None:
            try:
                self._root.after(0, fn)
                return
            except Exception:
                pass
        fn()

    def _menu(self):
        # pystray goi callback menu voi (icon, item) — lambda nhan
        # *a de khong loi so luong doi so.
        ps = self._pystray
        toggle_label = ("Dừng giám sát" if self._monitoring
                        else "Bắt đầu giám sát")
        return ps.Menu(
            ps.MenuItem("Mở Camera AI",
                        lambda *a: self._call(self._on_show),
                        default=True),
            ps.MenuItem(toggle_label,
                        lambda *a: self._call(self._on_toggle)),
            ps.MenuItem("Thoát",
                        lambda *a: self._call(self._on_quit)),
        )

    def show(self, running, has_error=False):
        """Hien icon khay (neu chua hien). Tra False neu khong co
        pystray/Pillow — app se dung fallback Tkinter."""
        if not self.available:
            return False
        self._monitoring = bool(running)
        self._state = tray_state_for(running, has_error)
        color, tooltip = self._state
        try:
            self._icon = self._pystray.Icon(
                "Camera AI", self._image_fn(color), tooltip, self._menu())
        except Exception:
            self._icon = None
            return False
        try:
            run_detached = getattr(self._icon, "run_detached", None)
            if callable(run_detached):
                run_detached()
            else:
                t = threading.Thread(target=self._icon.run, daemon=True)
                t.start()
        except Exception:
            self._icon = None
            return False
        self._shown = True
        return True

    def update(self, running, has_error=False):
        """Cap nhat mau + tooltip + nhan nut menu theo trang thai
        moi. Chi doi icon khi trang thai that su doi (tranh nhap
        nhay). Tra False neu icon chua hien."""
        if not self._shown or self._icon is None:
            return False
        state = tray_state_for(running, has_error)
        if state == self._state and bool(running) == self._monitoring:
            return True
        self._monitoring = bool(running)
        self._state = state
        color, tooltip = state
        try:
            self._icon.icon = self._image_fn(color)
        except Exception:
            pass
        try:
            self._icon.title = tooltip
        except Exception:
            pass
        try:
            self._icon.menu = self._menu()
            update_menu = getattr(self._icon, "update_menu", None)
            if callable(update_menu):
                update_menu()
        except Exception:
            pass
        return True

    def hide(self):
        """An icon khay (khi thoat app that)."""
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
        self._shown = False
        self._state = None
