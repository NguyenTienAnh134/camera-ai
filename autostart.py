# autostart.py — Khoi dong Camera AI cung Windows (v18).
#
# Ghi / xoa khoa Run trong Registry:
#   HKCU\Software\Microsoft\Windows\CurrentVersion\Run\CameraAI
# Gia tri la lenh chay app: file .exe da dong goi (neu co) hoac
# pythonw.exe + app.py (khi chay tu source, pythonw de khong hien
# cua so den console).
#
# Ham thuan tuy + backend co the truyen vao -> test duoc headless
# tren Linux (DictBackend). Tren may khong co winreg (Linux /
# macOS) thi moi thao tac tra False, khong crash — app chi log
# warning va hien ghi chu o Cai dat (xem app.py _apply_autostart).
# Toggle o Cai dat goi set_autostart(); tat toggle thi xoa khoa.
# Khoa con sot lai sau khi go cai dat: xem ghi chu o
# installer/CameraAI.iss (muc [UninstallDelete]).
import os
import sys

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "CameraAI"


class WinRegBackend:
    """Backend that tren Windows (winreg). available() = False khi
    khong co winreg (Linux/macOS) hoac import loi."""

    @staticmethod
    def available():
        try:
            import winreg
            return True
        except Exception:
            return False

    def __init__(self):
        import winreg
        self._winreg = winreg

    def get_value(self, name):
        try:
            key = self._winreg.OpenKey(
                self._winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0,
                self._winreg.KEY_QUERY_VALUE)
            try:
                value, _kind = self._winreg.QueryValueEx(key, name)
                return value
            finally:
                self._winreg.CloseKey(key)
        except Exception:
            return None

    def set_value(self, name, value):
        try:
            key = self._winreg.OpenKey(
                self._winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0,
                self._winreg.KEY_SET_VALUE)
            try:
                self._winreg.SetValueEx(key, name, 0,
                                        self._winreg.REG_SZ, value)
            finally:
                self._winreg.CloseKey(key)
            return True
        except Exception:
            return False

    def delete_value(self, name):
        try:
            key = self._winreg.OpenKey(
                self._winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0,
                self._winreg.KEY_SET_VALUE)
            try:
                self._winreg.DeleteValue(key, name)
            finally:
                self._winreg.CloseKey(key)
            return True
        except FileNotFoundError:
            return True  # da khong co khoa -> coi nhu xong
        except Exception:
            return False


class DictBackend:
    """Backend trong bo nho — de test + mo phong tren Linux.
    Khong ghi Registry that."""

    def __init__(self, store=None):
        self.store = store if store is not None else {}

    def get_value(self, name):
        return self.store.get(name)

    def set_value(self, name, value):
        self.store[name] = value
        return True

    def delete_value(self, name):
        self.store.pop(name, None)
        return True


def _default_backend():
    if WinRegBackend.available():
        try:
            return WinRegBackend()
        except Exception:
            return None
    return None


def default_command():
    """Lenh khoi dong app: file .exe da dong goi (neu co) hoac
    pythonw.exe + app.py (khi chay tu source)."""
    here = os.path.dirname(os.path.abspath(__file__))
    exe = os.path.join(here, "CameraAI.exe")
    if os.path.exists(exe):
        return '"%s"' % exe
    app_py = os.path.join(here, "app.py")
    pythonw = sys.executable
    if pythonw.lower().endswith("python.exe"):
        pythonw = pythonw[:-len("python.exe")] + "pythonw.exe"
    return '"%s" "%s"' % (pythonw, app_py)


def is_autostart_enabled(backend=None):
    """True neu khoa Run CameraAI dang ton tai."""
    be = backend if backend is not None else _default_backend()
    if be is None:
        return False
    try:
        return be.get_value(VALUE_NAME) is not None
    except Exception:
        return False


def set_autostart(enabled, command=None, backend=None):
    """Bat/tat khoi dong cung Windows. Tra True neu ghi/xoa
    Registry duoc, False neu khong co winreg hoac loi (app chi
    log warning, khong crash)."""
    be = backend if backend is not None else _default_backend()
    if be is None:
        return False
    try:
        if enabled:
            return bool(be.set_value(VALUE_NAME,
                                     command or default_command()))
        return bool(be.delete_value(VALUE_NAME))
    except Exception:
        return False
