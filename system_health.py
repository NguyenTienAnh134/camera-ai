# system_health.py — Giam sat suc khoe he thong (v7, NEXT_LOOP.md §4.3).
#
# Van de: truoc v7, mat camera / mat Telegram / hong mic deu IM LANG.
# - app.py: mat camera > 30 frame thi thu mo lai, mo khong duoc thi
#   dung app, chi hien loi tren man hinh (nguoi o xa khong biet).
# - main.py: tuong tu, chi in ra console roi dung.
# - Telegram gui loi chi in log, khong ai bao cho gia dinh.
# Mat camera ma im lang con nguy hiem hon bao nham (NEXT_LOOP.md §4.3),
# vi gia dinh tuong app van dang giam sat trong khi that ra khong.
#
# Module nay HOAN TOAN thuan tuy (khong cv2 / Tkinter / requests):
# - HealthMonitor theo doi tung nguon (camera / Telegram / am thanh).
# - Chi bao khi loi keo dai >= nguong (mac dinh 60 giay) - tranh bao
#   vi 1 frame sot / 1 lan gui loi thoang qua.
# - Moi loai loi chi bao 1 lan, roi cooldown 30 phut moi bao lai.
# - Khi nguon hoat dong lai sau khi da bao loi thi bao "da khoi phuc".
# - Telegram: neu 6 gio khong co tin gui thanh cong nao thi bao
#   "can ping" de app gui 1 tin kiem tra (ping), chung minh duong
#   Telegram van song, thay vi doi den luc co te nga moi biet la chet.
#
# Cach dung (app.py / main.py): goi update(source, ok, now) moi khi
# biet trang thai nguon; lay danh sach su kien tra ve de gui canh bao.
# Canh bao he thong GUI RIENG, KHONG dung AlertManager 3 lan / 5 phut
# cua canh bao te nga, va KHONG dung nut ack - vi day la loi he thong,
# khong phai su kien nguy hiem can xac nhan.
"""System-health watchdog: camera / Telegram / audio down detection.

Pure logic, no hardware or network imports, so it is testable headless
with a fake clock. See NEXT_LOOP.md section 4.3 for the design.
"""
import time

# Bao khi 1 nguon loi lien tuc >= 60 giay (NEXT_LOOP.md §4.3).
CAMERA_DOWN_SECONDS = 60.0
TELEGRAM_DOWN_SECONDS = 60.0
AUDIO_DOWN_SECONDS = 60.0
# Moi loai loi chi bao lai sau 30 phut (tranh spam khi loi keo dai).
HEALTH_COOLDOWN_SECONDS = 1800.0
# Telegram: 6 gio khong co tin gui thanh cong thi gui 1 tin ping.
TELEGRAM_PING_SECONDS = 21600.0
# App kiem tra suc khoe dinh ky moi 30 giay (app.py _poll_display).
HEALTH_CHECK_SECONDS = 30.0

SOURCES = ("camera", "telegram", "audio")
SOURCE_LABELS = {
    "camera": "camera",
    "telegram": "Telegram",
    "audio": "âm thanh",
}
DOWN_THRESHOLDS = {
    "camera": CAMERA_DOWN_SECONDS,
    "telegram": TELEGRAM_DOWN_SECONDS,
    "audio": AUDIO_DOWN_SECONDS,
}


def _label(source):
    return SOURCE_LABELS.get(source, source)


class HealthMonitor:
    """Theo doi suc khoe 3 nguon. clock: ham tra timestamp (mac dinh
    time.time); truyen clock gia de test ma khong phai cho that."""

    def __init__(self, camera_down_seconds=CAMERA_DOWN_SECONDS,
                 telegram_down_seconds=TELEGRAM_DOWN_SECONDS,
                 audio_down_seconds=AUDIO_DOWN_SECONDS,
                 cooldown_seconds=HEALTH_COOLDOWN_SECONDS,
                 ping_seconds=TELEGRAM_PING_SECONDS,
                 telegram_configured=True, clock=None):
        self.thresholds = {
            "camera": float(camera_down_seconds),
            "telegram": float(telegram_down_seconds),
            "audio": float(audio_down_seconds),
        }
        self.cooldown_seconds = float(cooldown_seconds)
        self.ping_seconds = float(ping_seconds)
        self.telegram_configured = bool(telegram_configured)
        self.clock = clock or time.time
        # Moi nguon: down_since (None = dang tot), alerted, last_alert.
        self._state = {
            s: {"down_since": None, "alerted": False, "last_alert": None}
            for s in SOURCES
        }
        # Telegram: lan gui thanh cong gan nhat (de tinh ping 6 gio).
        self._last_telegram_ok = None
        self._last_ping_sent = None

    # --- API chinh ---
    def update(self, source, ok, now=None):
        """Cap nhat trang thai 1 nguon. Tra danh sach su kien (co the
        rong): moi su kien la dict {source, kind, text, down_seconds}.
        kind: "down" (loi du nguong) hoac "recovered" (da khoi phuc
        sau khi da bao loi)."""
        if source not in SOURCES:
            return []
        now = self.clock() if now is None else now
        st = self._state[source]
        if ok:
            if st["down_since"] is None:
                return []
            down_seconds = now - st["down_since"]
            was_alerted = st["alerted"]
            st["down_since"] = None
            st["alerted"] = False
            if not was_alerted:
                return []
            return [{
                "source": source, "kind": "recovered",
                "down_seconds": down_seconds,
                "text": (f"✅ {_label(source)} đã hoạt động lại sau "
                         f"{int(down_seconds)} giây bị lỗi."),
            }]
        # ok == False: bat dau / tiep tuc tinh thoi gian loi.
        if st["down_since"] is None:
            st["down_since"] = now
            return []
        down_seconds = now - st["down_since"]
        if down_seconds < self.thresholds[source]:
            return []
        if st["alerted"]:
            # Da bao roi: chi bao lai khi het cooldown (loi van tiep tuc).
            if (st["last_alert"] is not None
                    and now - st["last_alert"] < self.cooldown_seconds):
                return []
        st["alerted"] = True
        st["last_alert"] = now
        return [{
            "source": source, "kind": "down",
            "down_seconds": down_seconds,
            "text": (f"⚠️ CẢNH BÁO HỆ THỐNG: {_label(source)} đã lỗi "
                     f"{int(down_seconds)} giây! Kiểm tra ngay — app có "
                     f"thể đang không giám sát được."),
        }]

    def record_telegram_send(self, ok, now=None):
        """Ghi ket qua 1 lan gui Telegram (gui canh bao / ping / test).
        Gui thanh cong = duong Telegram song (dong thoi xoa trang thai
        loi Telegram); gui loi = cap nhat Telegram dang loi."""
        now = self.clock() if now is None else now
        if ok:
            self._last_telegram_ok = now
            return self.update("telegram", True, now)
        return self.update("telegram", False, now)

    def ping_due(self, now=None):
        """True neu da qua ping_seconds ke tu lan gui Telegram thanh
        cong gan nhat (hoac chua bao gio gui duoc) va Telegram da duoc
        cau hinh. App goi ham nay moi 30 giay; khi True thi gui 1 tin
        ping roi goi mark_ping_sent()."""
        if not self.telegram_configured:
            return False
        now = self.clock() if now is None else now
        if self._last_ping_sent is not None:
            if now - self._last_ping_sent < self.ping_seconds:
                return False
        if self._last_telegram_ok is None:
            return True
        return now - self._last_telegram_ok >= self.ping_seconds

    def mark_ping_sent(self, now=None):
        now = self.clock() if now is None else now
        self._last_ping_sent = now

    # --- Trang thai de UI hien thi ---
    def status(self, source, now=None):
        """Dict {ok, down_seconds, alerted} cho 1 nguon."""
        if source not in SOURCES:
            return {"ok": True, "down_seconds": 0.0, "alerted": False}
        now = self.clock() if now is None else now
        st = self._state[source]
        down_seconds = (
            now - st["down_since"] if st["down_since"] is not None else 0.0)
        return {"ok": st["down_since"] is None,
                "down_seconds": down_seconds, "alerted": st["alerted"]}

    def summary(self, now=None):
        """Trang thai tat ca nguon: {source: status(...)}."""
        return {s: self.status(s, now) for s in SOURCES}

    def any_down(self, now=None):
        """True neu co it nhat 1 nguon dang loi (du chua du nguong bao)."""
        return any(not self.status(s, now)["ok"] for s in SOURCES)

    def any_alerted(self):
        """True neu co it nhat 1 nguon da bao loi (can hien banner do)."""
        return any(self._state[s]["alerted"] for s in SOURCES)

    def down_text(self):
        """Chu ngan cho banner do: 'Mất camera • Lỗi Telegram'."""
        parts = []
        for s in SOURCES:
            if self._state[s]["alerted"]:
                parts.append(f"Lỗi {_label(s)}")
        return " • ".join(parts)
