# app.py — Camera AI v3 (Windows, Tkinter)
# Giam sat tre em va nguoi gia: te nga + ra khoi vung an toan + khong cu dong.
#
# v3 cai tien so voi v2 (da len GitHub commit daaa62e):
# 1. Chinh xac: MediaPipe Pose lam tin hieu thu 2 cho te nga (goc than
#    vai-hong) + loc phieu 5 frame + theo doi nguoi (tracking, giu dong ho
#    khi mat dau <=15 frame). Khong co MediaPipe thi tu dong ve box-only.
# 2. Hieu nang: YOLO chi chay moi 3 frame (frame_skip, chinh duoc), giu
#    lai hop o frame giua; vong doc camera + YOLO chay o thread rieng,
#    giao dien chi ve anh -> khong giat tren laptop i5-6440HQ.
# 3. Tinh nang moi: quay clip video 10 giay khi co canh bao (alerts/*.mp4),
#    lich su canh bao (alerts/history.json + bang lich su trong app),
#    ve vung an toan bang cach keo chuot ngay tren video, bat/tat am bao,
#    nut "Test canh bao".
# 4. Giao dien: cua so doi kich thuoc duoc, video tu co gian theo cua so,
#    chuyen sang/toi, tieng Viet, hien FPS.
# 5. Thuong mai: dung thu 7 ngay tu lan chay dau (luu trong config.json),
#    nhap ma ban quyen (dang CAMERA-AI-...) de mo khoa - xem license.py.
# 6. An toan: mat ket noi camera thi tu mo lai, khong crash; loi ghi vao
#    app.log; khong bao gio ghi token Telegram vao log.
#
# Chay:  python app.py   (venv da cai requirements.txt, Python 3.11)
import json
import logging
import os
import queue
import threading
import time

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

# --- Import nang: bao ve de app van py_compile / import duoc khi thieu ---
try:
    import cv2
except Exception:
    cv2 = None

try:
    import numpy as np
except Exception:
    np = None

try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None

try:
    from ultralytics import YOLO
except Exception:
    YOLO = None

try:
    import license as license_mod
except Exception:
    license_mod = None

try:
    import telegram_alert
except Exception:
    telegram_alert = None

from camera_ai_core import (
    ALERT_COOLDOWN, ALERT_INTERVAL, ALERT_REPEAT, AlertHistory,
    AlertManager, DetectorState, VideoClipRecorder, is_valid_person_box,
    pose_is_lying, should_run_detection,
)

logging.basicConfig(
    filename="app.log", level=logging.INFO, encoding="utf-8",
    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("camera-ai")

try:
    import winsound

    def beep():
        winsound.Beep(1000, 500)
except Exception:
    def beep():
        print("\a")

CONFIG_FILE = "config.json"
DEFAULT_CONFIG = {
    "fall_time": 3.0,
    "out_time": 5.0,
    "inactivity_time": 300.0,
    "frame_skip": 3,
    "alarm_sound": True,
    "record_video": True,
    "theme": "light",
    "safe_zone": [0.15, 0.20, 0.85, 0.95],
    "telegram_token": "",
    "telegram_chat_id": "",
    "license_key": "",
    "first_run_date": "",
}

THEMES = {
    "light": {
        "bg": "#F5F7FA", "card": "#FFFFFF", "text": "#111827",
        "muted": "#6B7280", "input_bg": "#FFFFFF", "list_bg": "#F9FAFB",
        "pill_bg": "#E5E7EB", "ok_bg": "#DCFCE7", "alert_bg": "#FEE2E2",
    },
    "dark": {
        "bg": "#111827", "card": "#1F2937", "text": "#F9FAFB",
        "muted": "#9CA3AF", "input_bg": "#374151", "list_bg": "#111827",
        "pill_bg": "#374151", "ok_bg": "#14532D", "alert_bg": "#7F1D1D",
    },
}
GREEN = "#16A34A"
GREEN_DARK = "#15803D"
RED = "#DC2626"


def load_config():
    cfg = DEFAULT_CONFIG.copy()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except Exception as e:
            log.warning("Khong doc duoc config.json, dung mac dinh: %s", e)
    # Hop nhat: thieu khoa moi thi them mac dinh, zone phai du 4 so.
    for k, v in DEFAULT_CONFIG.items():
        if k not in cfg:
            cfg[k] = v
    try:
        z = [float(x) for x in cfg.get("safe_zone", [])]
        cfg["safe_zone"] = z if len(z) == 4 else list(DEFAULT_CONFIG["safe_zone"])
    except Exception:
        cfg["safe_zone"] = list(DEFAULT_CONFIG["safe_zone"])
    if license_mod is not None:
        cfg, _changed = license_mod.ensure_first_run(cfg)
    return cfg


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


class CameraApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Camera AI  -  Giam sat tre em va nguoi gia")
        self.root.geometry("1240x780")
        self.root.minsize(1000, 650)
        self.config = load_config()
        try:
            save_config(self.config)  # luu first_run_date lan dau chay
        except Exception:
            pass
        self.theme_name = self.config.get("theme", "light")
        if self.theme_name not in THEMES:
            self.theme_name = "light"
        self.theme = THEMES[self.theme_name]

        self.running = False
        self.cap = None
        self.model = None
        self.pose = None
        self.worker = None
        self.frame_queue = queue.Queue(maxsize=2)
        self.photo = None
        self.canvas_w, self.canvas_h = 640, 480
        self.last_frame = None
        self.last_status = "Chua chay"
        self.fps = 0.0
        self.detector = None
        self.manager = None
        self.history = AlertHistory()
        self.recorder = VideoClipRecorder()
        self._last_photo_path = None
        self._drag_start = None
        self._drag_current = None
        self._zone = tuple(self.config["safe_zone"])
        self.status_text = tk.StringVar(value="Chua chay")
        self.fps_text = tk.StringVar(value="FPS: --")
        self.license_text = tk.StringVar(value="")
        self.alarm_var = tk.BooleanVar(value=bool(self.config.get("alarm_sound", True)))
        self.record_var = tk.BooleanVar(value=bool(self.config.get("record_video", True)))
        os.makedirs("alerts", exist_ok=True)
        self._style()
        self.build_ui()
        self._apply_theme()
        self._update_license_label()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(30, self._poll_display)

    # ---------- Giao dien ----------
    def _style(self):
        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except Exception:
            pass

    def _apply_theme(self):
        t = self.theme
        self.root.configure(bg=t["bg"])
        s = self.style
        s.configure("TFrame", background=t["bg"])
        s.configure("Card.TFrame", background=t["card"])
        s.configure("TLabel", background=t["bg"], foreground=t["text"],
                    font=("Segoe UI", 10))
        s.configure("Card.TLabel", background=t["card"], foreground=t["text"],
                    font=("Segoe UI", 10))
        s.configure("Muted.TLabel", background=t["card"], foreground=t["muted"],
                    font=("Segoe UI", 9))
        s.configure("Title.TLabel", background=t["bg"], foreground=t["text"],
                    font=("Segoe UI", 16, "bold"))
        s.configure("Sub.TLabel", background=t["bg"], foreground=t["muted"],
                    font=("Segoe UI", 10))
        s.configure("Section.TLabel", background=t["card"], foreground=t["text"],
                    font=("Segoe UI", 11, "bold"))
        s.configure("TEntry", padding=6)
        s.configure("TButton", padding=8, font=("Segoe UI", 10))
        s.configure("TCheckbutton", background=t["card"], foreground=t["text"],
                    font=("Segoe UI", 10))
        self.canvas.configure(bg="black")
        self.log_box.configure(bg=t["list_bg"], fg=t["text"],
                               insertbackground=t["text"])
        self.history_list.configure(bg=t["list_bg"], fg=t["text"])
        self.status_pill.configure(bg=t["pill_bg"], fg=t["text"])
        self.license_pill.configure(bg=t["pill_bg"], fg=t["text"])
        self._refresh_status_pill()

    def _toggle_theme(self):
        self.theme_name = "dark" if self.theme_name == "light" else "light"
        self.theme = THEMES[self.theme_name]
        self.config["theme"] = self.theme_name
        try:
            save_config(self.config)
        except Exception:
            pass
        self._apply_theme()
        self.theme_btn.configure(
            text="Giao diện: Tối" if self.theme_name == "dark" else "Giao diện: Sáng")

    def _card(self, parent):
        return ttk.Frame(parent, style="Card.TFrame", padding=12)

    def _entry_row(self, parent, label, value, show=None):
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, style="Card.TLabel", width=18).pack(side="left")
        e = ttk.Entry(row, width=24, show=show)
        e.insert(0, value)
        e.pack(side="left", fill="x", expand=True)
        return e

    def build_ui(self):
        main = ttk.Frame(self.root, padding=14)
        main.pack(fill="both", expand=True)

        header = ttk.Frame(main)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="Camera AI", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="  Giam sat tre em va nguoi gia  •  Video chi xu ly tren may",
                  style="Sub.TLabel").pack(side="left", pady=6)
        self.license_pill = tk.Label(header, textvariable=self.license_text,
                                     font=("Segoe UI", 10, "bold"), padx=10, pady=5)
        self.license_pill.pack(side="right", padx=(8, 0))
        self.theme_btn = ttk.Button(
            header, text="Giao diện: Tối" if self.theme_name == "dark" else "Giao diện: Sáng",
            command=self._toggle_theme)
        self.theme_btn.pack(side="right")

        body = ttk.Frame(main)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))

        video_card = self._card(left)
        video_card.pack(fill="both", expand=True)
        # Canvas 640x480 co dinh luc dau, sau do tu co gian theo cua so.
        self.canvas = tk.Canvas(video_card, width=640, height=480, bg="black",
                                highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(320, 240,
                                text="Camera chua chay\nBam Bat dau giam sat de mo camera",
                                fill="white", font=("Segoe UI", 13), justify="center")
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind("<ButtonPress-1>", self._zone_press)
        self.canvas.bind("<B1-Motion>", self._zone_drag)
        self.canvas.bind("<ButtonRelease-1>", self._zone_release)

        status_row = ttk.Frame(left)
        status_row.pack(fill="x", pady=10)
        self.status_pill = tk.Label(status_row, textvariable=self.status_text,
                                    font=("Segoe UI", 12, "bold"), padx=14, pady=8)
        self.status_pill.pack(side="left")
        ttk.Label(status_row, textvariable=self.fps_text, style="TLabel").pack(
            side="left", padx=10)
        ttk.Label(status_row,
                  text="Dat camera cach 2-3m, thay toan than. Keo chuot tren video de ve vung an toan.",
                  style="Sub.TLabel").pack(side="left", padx=10)

        right = ttk.Frame(body, width=340)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        ctrl = self._card(right)
        ctrl.pack(fill="x", pady=(0, 10))
        ttk.Label(ctrl, text="Dieu khien", style="Section.TLabel").pack(anchor="w")
        self.btn_start = tk.Button(ctrl, text="▶  Bat dau giam sat", bg=GREEN,
                                   fg="white", activebackground=GREEN_DARK,
                                   font=("Segoe UI", 11, "bold"), relief="flat",
                                   padx=10, pady=10, command=self.start)
        self.btn_start.pack(fill="x", pady=(8, 6))
        self.btn_stop = tk.Button(ctrl, text="■  Dung", bg=RED, fg="white",
                                  font=("Segoe UI", 11, "bold"), relief="flat",
                                  padx=10, pady=10, command=self.stop, state="disabled")
        self.btn_stop.pack(fill="x", pady=(0, 6))
        ttk.Button(ctrl, text="Test canh bao (gui 1 dot te nga gia)",
                   command=self.test_alert).pack(fill="x", pady=2)
        ttk.Checkbutton(ctrl, text="Am bao khi co canh bao",
                        variable=self.alarm_var).pack(anchor="w", pady=2)
        ttk.Checkbutton(ctrl, text="Quay clip video 10 giay khi co canh bao",
                        variable=self.record_var).pack(anchor="w", pady=2)

        settings = self._card(right)
        settings.pack(fill="x", pady=(0, 10))
        ttk.Label(settings, text="Cai dat  (giay)", style="Section.TLabel").pack(
            anchor="w", pady=(0, 4))
        self.entry_fall = self._entry_row(settings, "Te nga sau:", str(self.config["fall_time"]))
        self.entry_out = self._entry_row(settings, "Ra khoi vung sau:", str(self.config["out_time"]))
        self.entry_inactive = self._entry_row(settings, "Khong cu dong sau:", str(self.config["inactivity_time"]))
        self.entry_skip = self._entry_row(settings, "YOLO moi N frame:", str(self.config["frame_skip"]))
        ttk.Label(settings,
                  text="Khong cu dong mac dinh 300 giay = 5 phut. YOLO moi 3 frame thi nhe CPU.",
                  style="Muted.TLabel").pack(anchor="w", pady=4)

        zone_card = self._card(right)
        zone_card.pack(fill="x", pady=(0, 10))
        ttk.Label(zone_card, text="Vung an toan", style="Section.TLabel").pack(anchor="w")
        self.zone_text = tk.StringVar(value=self._zone_label())
        ttk.Label(zone_card, textvariable=self.zone_text, style="Card.TLabel").pack(anchor="w")
        ttk.Button(zone_card, text="Dat lai vung mac dinh",
                   command=self._reset_zone).pack(fill="x", pady=4)

        tele = self._card(right)
        tele.pack(fill="x", pady=(0, 10))
        ttk.Label(tele, text="Telegram", style="Section.TLabel").pack(anchor="w", pady=(0, 4))
        self.entry_token = self._entry_row(tele, "Token:", self.config["telegram_token"], show="*")
        self.entry_chat = self._entry_row(tele, "Chat ID:", self.config["telegram_chat_id"])
        btn_row = ttk.Frame(tele, style="Card.TFrame")
        btn_row.pack(fill="x", pady=6)
        ttk.Button(btn_row, text="Luu cai dat", command=self.save_settings).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(btn_row, text="Test Telegram", command=self.test_telegram).pack(
            side="left", fill="x", expand=True, padx=(4, 0))

        lic = self._card(right)
        lic.pack(fill="x", pady=(0, 10))
        ttk.Label(lic, text="Ban quyen", style="Section.TLabel").pack(anchor="w", pady=(0, 4))
        self.entry_license = self._entry_row(lic, "Ma ban quyen:", self.config.get("license_key", ""))
        ttk.Button(lic, text="Kich hoat ma", command=self.activate_license).pack(fill="x", pady=4)
        ttk.Label(lic, text="Dung thu 7 ngay tu lan chay dau. Ma demo bat dau bang CAMERA-AI-.",
                  style="Muted.TLabel").pack(anchor="w")

        hist = self._card(right)
        hist.pack(fill="both", expand=True)
        ttk.Label(hist, text="Lich su canh bao", style="Section.TLabel").pack(anchor="w")
        self.history_list = tk.Listbox(hist, height=7, font=("Segoe UI", 9),
                                       relief="flat", borderwidth=1)
        self.history_list.pack(fill="both", expand=True, pady=6)
        hist_row = ttk.Frame(hist, style="Card.TFrame")
        hist_row.pack(fill="x")
        ttk.Button(hist_row, text="Lam moi", command=self.refresh_history).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(hist_row, text="Mo thu muc alerts", command=self.open_alerts_folder).pack(
            side="left", fill="x", expand=True, padx=(4, 0))
        self.refresh_history()

        log_card = self._card(left)
        log_card.pack(fill="x", pady=(10, 0))
        ttk.Label(log_card, text="Nhat ky", style="Section.TLabel").pack(anchor="w")
        self.log_box = scrolledtext.ScrolledText(log_card, width=80, height=5,
                                                 font=("Segoe UI", 9), relief="flat",
                                                 borderwidth=1)
        self.log_box.pack(fill="both", expand=True, pady=6)

    def _zone_label(self):
        z = self._zone
        return f"Vung hien tai: x {z[0]:.2f}-{z[2]:.2f}, y {z[1]:.2f}-{z[3]:.2f}"

    def _reset_zone(self):
        self._zone = tuple(DEFAULT_CONFIG["safe_zone"])
        self.config["safe_zone"] = list(self._zone)
        self.zone_text.set(self._zone_label())
        try:
            save_config(self.config)
        except Exception:
            pass
        self.log("Da dat lai vung an toan mac dinh")

    # ---------- Ve vung an toan bang chuot ----------
    def _on_canvas_resize(self, event):
        if event.width > 10 and event.height > 10:
            self.canvas_w, self.canvas_h = event.width, event.height

    def _zone_press(self, event):
        self._drag_start = (event.x, event.y)
        self._drag_current = (event.x, event.y)

    def _zone_drag(self, event):
        self._drag_current = (event.x, event.y)

    def _zone_release(self, event):
        if not self._drag_start:
            return
        x1, y1 = self._drag_start
        x2, y2 = event.x, event.y
        self._drag_start = None
        self._drag_current = None
        if abs(x2 - x1) < 20 or abs(y2 - y1) < 20:
            return  # keo qua ngan -> bo qua, tranh vo tinh doi vung
        rx1 = min(x1, x2) / max(1, self.canvas_w)
        ry1 = min(y1, y2) / max(1, self.canvas_h)
        rx2 = max(x1, x2) / max(1, self.canvas_w)
        ry2 = max(y1, y2) / max(1, self.canvas_h)
        self._zone = (max(0.0, rx1), max(0.0, ry1), min(1.0, rx2), min(1.0, ry2))
        self.config["safe_zone"] = list(self._zone)
        self.zone_text.set(self._zone_label())
        try:
            save_config(self.config)
        except Exception as e:
            log.warning("Khong luu duoc vung an toan: %s", e)
        self.log(f"Da ve vung an toan moi: {self._zone_label()}")

    # ---------- Log / trang thai ----------
    def log(self, text):
        t = time.strftime("%H:%M:%S")
        try:
            self.log_box.insert("end", f"[{t}] {text}\n")
            self.log_box.see("end")
        except Exception:
            pass
        log.info(text)

    def _refresh_status_pill(self):
        is_alert = self.last_status not in ("Chua chay", "Da dung", "BINH THUONG",
                                            "Dang giam sat...")
        if is_alert:
            self.status_pill.configure(bg=self.theme["alert_bg"], fg=RED)
        elif self.running:
            self.status_pill.configure(bg=self.theme["ok_bg"], fg=GREEN_DARK)
        else:
            self.status_pill.configure(bg=self.theme["pill_bg"], fg=self.theme["text"])

    def _set_status(self, text, is_alert=False):
        self.last_status = text
        self.status_text.set(text)
        self._refresh_status_pill()

    def _update_license_label(self):
        if license_mod is None:
            self.license_text.set("")
            return
        self.license_text.set(license_mod.license_label(self.config))

    def refresh_history(self):
        try:
            self.history_list.delete(0, "end")
            for e in self.history.recent(20):
                self.history_list.insert(
                    "end", f"{e.get('time', '')}  {e.get('kind', '')}: {e.get('text', '')}")
        except Exception as e:
            log.warning("Khong doc duoc lich su: %s", e)

    def open_alerts_folder(self):
        path = os.path.abspath("alerts")
        try:
            os.startfile(path)  # Windows
        except Exception:
            messagebox.showinfo("Thu muc alerts", f"Anh/video canh bao luu o:\n{path}")

    # ---------- Cai dat / ban quyen / Telegram ----------
    def save_settings(self):
        try:
            self.config["fall_time"] = float(self.entry_fall.get())
            self.config["out_time"] = float(self.entry_out.get())
            self.config["inactivity_time"] = float(self.entry_inactive.get())
            skip = int(self.entry_skip.get())
            self.config["frame_skip"] = max(1, min(10, skip))
            self.config["alarm_sound"] = bool(self.alarm_var.get())
            self.config["record_video"] = bool(self.record_var.get())
            self.config["telegram_token"] = self.entry_token.get().strip()
            self.config["telegram_chat_id"] = self.entry_chat.get().strip()
            self.config["license_key"] = self.entry_license.get().strip()
            save_config(self.config)
            self._update_license_label()
            messagebox.showinfo("Thanh cong", "Da luu cai dat!")
            self.log("Da luu cai dat")
            return True
        except ValueError:
            messagebox.showerror("Loi", "Vui long nhap so dung cho thoi gian / frame_skip!")
            return False
        except Exception as e:
            log.warning("Loi luu cai dat: %s", e)
            messagebox.showerror("Loi", f"Khong luu duoc cai dat: {e}")
            return False

    def activate_license(self):
        key = self.entry_license.get().strip()
        if license_mod is None:
            messagebox.showerror("Loi", "Khong tai duoc module ban quyen.")
            return
        if not license_mod.validate_license_key(key):
            messagebox.showerror(
                "Ma khong hop le",
                "Ma ban quyen phai bat dau bang CAMERA-AI- va co it nhat 8 ky tu sau do.\n"
                "Vi du: CAMERA-AI-DEMO-2026-XXXX")
            return
        self.config["license_key"] = key
        try:
            save_config(self.config)
        except Exception:
            pass
        self._update_license_label()
        messagebox.showinfo("Thanh cong", "Da kich hoat ban quyen!")
        self.log("Da kich hoat ban quyen")

    def test_telegram(self):
        if not self.save_settings():
            return
        if telegram_alert is None:
            messagebox.showerror("Loi", "Khong tai duoc module Telegram.")
            return
        ok = telegram_alert.send_telegram_message(
            "Test tu Camera AI Windows: ket noi thanh cong!", kind=None)
        if ok:
            messagebox.showinfo("Thanh cong", "Da gui test Telegram, kiem tra dien thoai!")
            self.log("Test Telegram thanh cong")
        else:
            messagebox.showerror("Loi", "Chua gui duoc. Kiem tra Token / Chat ID va mang.")
            self.log("Test Telegram that bai (thieu token/chat_id hoac loi mang)")

    # ---------- Bat / dung ----------
    def start(self):
        if self.running:
            return
        if cv2 is None or YOLO is None or Image is None:
            messagebox.showerror(
                "Loi", "Thieu thu vien (opencv / ultralytics / Pillow).\n"
                "Chay: pip install -r requirements.txt")
            return
        if license_mod is not None:
            st = license_mod.license_status(self.config)
            if st["status"] == "expired":
                messagebox.showerror(
                    "Het han dung thu",
                    "Ban dung thu 7 ngay da het han.\n"
                    "Nhap ma ban quyen (bat dau CAMERA-AI-) roi bam Kich hoat ma.")
                self._update_license_label()
                return
        if not self.save_settings():
            return
        self.detector = DetectorState(
            fall_time=float(self.config["fall_time"]),
            out_time=float(self.config["out_time"]),
            inactivity_time=float(self.config["inactivity_time"]))
        self.manager = AlertManager(
            repeat=ALERT_REPEAT, interval=ALERT_INTERVAL, cooldown=ALERT_COOLDOWN,
            sender=self._telegram_sender,
            ack_check=(telegram_alert.is_acknowledged if telegram_alert else None),
            saver=self._save_photo, beeper=self._beep_if_enabled)
        if telegram_alert is not None:
            try:
                telegram_alert.start_ack_listener()
            except Exception as e:
                log.warning("Khong khoi dong duoc ack listener: %s", e)
        self.running = True
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        self._set_status("Dang giam sat...")
        self.log("Bat dau giam sat")
        self.worker = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker.start()

    def stop(self):
        self.running = False
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")
        self._set_status("Da dung")
        self.log("Da dung giam sat")

    def _on_close(self):
        self.stop()
        self.root.destroy()

    # ---------- Gui canh bao ----------
    def _beep_if_enabled(self):
        if self.config.get("alarm_sound", True):
            beep()

    def _save_photo(self, frame, path):
        """Saver cho AlertManager: luu anh + nho duong dan de ghi lich su."""
        try:
            if cv2 is not None:
                cv2.imwrite(path, frame)
                self._last_photo_path = path
        except Exception as e:
            log.warning("Khong luu duoc anh canh bao %s: %s", path, e)

    def _telegram_sender(self, text, photo_path, kind):
        if telegram_alert is None:
            return
        telegram_alert.send_alert_async(text, photo_path, kind=kind)

    def _trigger_alert(self, kind, text, frame):
        """Gui 1 dot canh bao qua AlertManager; neu gui duoc thi ghi them
        clip video + lich su + gui video qua Telegram (1 lan)."""
        if self.manager is None:
            return False
        ok = self.manager.trigger(kind, text, frame)
        if not ok:
            return False
        video_path = None
        if self.config.get("record_video", True):
            stamp = time.strftime("%Y%m%d_%H%M%S")
            video_path = os.path.join("alerts", f"{kind}_{stamp}.mp4")
            if self.recorder.save_clip(video_path):
                log.info("Da luu clip canh bao: %s", video_path)
            else:
                video_path = None
        self.history.append(kind, text, photo_path=self._last_photo_path,
                            video_path=video_path)
        self.refresh_history()
        if video_path and telegram_alert is not None:
            threading.Thread(
                target=telegram_alert.send_telegram_video,
                args=(video_path, text, kind), daemon=True).start()
        return True

    def test_alert(self):
        if not self.running or self.manager is None:
            messagebox.showinfo("Test canh bao",
                                "Hay bam Bat dau giam sat truoc, roi moi test.")
            return
        frame = self.last_frame
        if frame is None:
            messagebox.showinfo("Test canh bao", "Chua co khung hinh nao tu camera.")
            return
        ok = self._trigger_alert("fall", "CANH BAO TEST: Phat hien te nga!", frame)
        if ok:
            self.log("Da gui canh bao test (te nga)")
        else:
            self.log("Canh bao test bi chan (dang trong 5 phut cooldown hoac da xac nhan)")

    # ---------- Vong lap camera (thread rieng, khong cham Tkinter) ----------
    def _worker_loop(self):
        try:
            self.model = YOLO("yolov8n.pt")  # lan dau chay tu tai ve (~6 MB)
        except Exception as e:
            log.warning("Khong load duoc YOLO: %s", e)
            self._put_queue(("error", f"Khong load duoc YOLO: {e}\n"
                                      "Kiem tra mang (lan dau tai model) hoac cai lai ultralytics."))
            self.root.after(0, self.stop)
            return

        # MediaPipe Pose: tin hieu thu 2 cho te nga. Loi/thieu thi ve box-only.
        self.pose = None
        try:
            import mediapipe as mp
            self.pose = mp.solutions.pose.Pose(
                static_image_mode=False, model_complexity=0,
                min_detection_confidence=0.5, min_tracking_confidence=0.5)
            log.info("MediaPipe Pose da bat")
        except Exception as e:
            log.warning("Khong dung duoc MediaPipe Pose, dung box-only: %s", e)
            self.pose = None

        if not self._open_camera():
            self.root.after(0, self.stop)
            return

        frame_skip = max(1, int(self.config.get("frame_skip", 3)))
        last_box = None
        last_detect_frame = -10 ** 9
        frame_index = 0
        fail_count = 0
        last_time = time.time()
        zone = tuple(self.config["safe_zone"])

        while self.running:
            ret, frame = self.cap.read() if self.cap is not None else (False, None)
            if not ret or frame is None:
                fail_count += 1
                if fail_count > 30:
                    log.warning("Mat ket noi camera, dang thu mo lai...")
                    self._put_queue(("status", "Mat ket noi camera - dang thu mo lai...", True))
                    if not self._open_camera():
                        self._put_queue(("error", "Khong mo lai duoc camera. "
                                                 "Kiem tra webcam roi bam Bat dau lai."))
                        self.root.after(0, self.stop)
                        return
                    fail_count = 0
                time.sleep(0.05)
                continue
            fail_count = 0
            frame = cv2.resize(frame, (640, 480))
            self.last_frame = frame
            if self.config.get("record_video", True):
                self.recorder.add_frame(frame)

            now = time.time()
            dt = now - last_time
            last_time = now
            if dt > 0:
                self.fps = self.fps * 0.8 + (1.0 / dt) * 0.2 if self.fps else 1.0 / dt

            status_list = []
            pose_lying = None
            box = last_box
            if should_run_detection(frame_index, frame_skip):
                try:
                    results = self.model(frame, verbose=False)
                    box = self._largest_person_box(results)
                    last_box = box
                    last_detect_frame = frame_index
                    if box is not None and self.pose is not None:
                        pose_lying = self._pose_lying(frame)
                except Exception as e:
                    log.warning("Loi YOLO frame %s: %s", frame_index, e)
                    box = last_box
            frame_index += 1
            # Hop cu qua 10 frame thi bo (nguoi da di khoi tu lau).
            if box is not None and frame_index - last_detect_frame > 10:
                box = None
                last_box = None

            st = None
            if self.detector is not None:
                zone = tuple(self.config["safe_zone"])
                st = self.detector.update(box, 640, 480, now, pose_lying=pose_lying)
                if st["person_found"] and st["valid_box"]:
                    if st["lying"]:
                        status_list.append("TE NGA!")
                        self._trigger_alert("fall", "CANH BAO: Phat hien te nga!", frame)
                    elif st["fall_seconds"] == 0 and telegram_alert is not None:
                        telegram_alert.clear_ack("fall")
                    if st["outside"]:
                        status_list.append("ROI VUNG AN TOAN!")
                        self._trigger_alert("zone", "CANH BAO: Roi khoi vung an toan!", frame)
                    elif st["outside_seconds"] == 0 and telegram_alert is not None:
                        telegram_alert.clear_ack("zone")
                    if st["inactive"]:
                        status_list.append("KHONG CU DONG LAU!")
                        self._trigger_alert("inactive", "CANH BAO: Khong cu dong lau!", frame)
                    elif st["inactive_seconds"] < 1.0 and telegram_alert is not None:
                        telegram_alert.clear_ack("inactive")

            annotated = self._annotate(frame, box, zone, status_list)
            self._put_queue(("frame", annotated, " | ".join(status_list)
                             if status_list else "BINH THUONG",
                             bool(status_list)))

        if self.pose is not None:
            try:
                self.pose.close()
            except Exception:
                pass
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

    def _open_camera(self):
        try:
            if self.cap is not None:
                self.cap.release()
        except Exception:
            pass
        self.cap = cv2.VideoCapture(0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        if not self.cap.isOpened():
            self._put_queue(("error", "Khong mo duoc camera! Kiem tra webcam / camera USB."))
            return False
        return True

    def _largest_person_box(self, results):
        """Hop nguoi co dien tich lon nhat (nguoi gan camera nhat)."""
        best = None
        best_area = 0
        for r in results:
            for b in r.boxes:
                if int(b.cls[0]) != 0:
                    continue
                x1, y1, x2, y2 = map(int, b.xyxy[0])
                if not is_valid_person_box(x1, y1, x2, y2):
                    continue
                area = (x2 - x1) * (y2 - y1)
                if area > best_area:
                    best_area = area
                    best = (x1, y1, x2, y2)
        return best

    def _pose_lying(self, frame):
        """Chay MediaPipe Pose tren frame, tra True/False/None.
        Diem vai = trung binh landmark 11+12, hong = 23+24."""
        if self.pose is None or cv2 is None:
            return None
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            res = self.pose.process(rgb)
            if not res.pose_landmarks:
                return None
            lm = res.pose_landmarks.landmark
            h, w = frame.shape[:2]
            shoulder = ((lm[11].x + lm[12].x) / 2 * w,
                        (lm[11].y + lm[12].y) / 2 * h)
            hip = ((lm[23].x + lm[24].x) / 2 * w,
                   (lm[23].y + lm[24].y) / 2 * h)
            return pose_is_lying(shoulder, hip)
        except Exception as e:
            log.warning("Loi MediaPipe Pose: %s", e)
            return None

    def _annotate(self, frame, box, zone, status_list):
        zx1 = int(640 * zone[0])
        zy1 = int(480 * zone[1])
        zx2 = int(640 * zone[2])
        zy2 = int(480 * zone[3])
        cv2.rectangle(frame, (zx1, zy1), (zx2, zy2), (0, 255, 0), 2)
        cv2.putText(frame, "VUNG AN TOAN", (zx1 + 10, zy1 + 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        if box is not None:
            x1, y1, x2, y2 = box
            color = (0, 0, 255) if status_list else (0, 255, 0)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.circle(frame, ((x1 + x2) // 2, (y1 + y2) // 2), 5, color, -1)
        if status_list:
            cv2.putText(frame, " | ".join(status_list), (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        return frame

    def _put_queue(self, item):
        try:
            self.frame_queue.put_nowait(item)
        except queue.Full:
            try:
                self.frame_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self.frame_queue.put_nowait(item)
            except queue.Full:
                pass

    # ---------- Ve anh len Canvas (chi chay o main thread) ----------
    def _poll_display(self):
        item = None
        try:
            while True:
                item = self.frame_queue.get_nowait()
        except queue.Empty:
            pass
        if item is not None:
            kind = item[0]
            if kind == "frame":
                _, frame, status, is_alert = item
                self._draw_frame(frame)
                self._set_status(status, is_alert)
                self.fps_text.set(f"FPS: {self.fps:.0f}  •  YOLO moi "
                                  f"{self.config.get('frame_skip', 3)} frame")
            elif kind == "status":
                _, text, is_alert = item
                self._set_status(text, is_alert)
            elif kind == "error":
                _, msg = item
                messagebox.showerror("Loi", msg)
                self.log(msg)
        self.root.after(30, self._poll_display)

    def _draw_frame(self, frame):
        if Image is None or ImageTk is None or cv2 is None:
            return
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            if (self.canvas_w, self.canvas_h) != (640, 480):
                img = img.resize((self.canvas_w, self.canvas_h), Image.LANCZOS)
            imgtk = ImageTk.PhotoImage(image=img)
            self.photo = imgtk
            self.canvas.delete("all")
            self.canvas.create_image(0, 0, anchor="nw", image=imgtk)
            # Ve lai vung an toan theo ti le canvas (khop voi anh da co gian).
            z = self._zone
            self.canvas.create_rectangle(
                z[0] * self.canvas_w, z[1] * self.canvas_h,
                z[2] * self.canvas_w, z[3] * self.canvas_h,
                outline="#22C55E", width=2)
            if self._drag_start and self._drag_current:
                x1, y1 = self._drag_start
                x2, y2 = self._drag_current
                self.canvas.create_rectangle(x1, y1, x2, y2,
                                             outline="#FACC15", width=2, dash=(4, 2))
        except Exception as e:
            log.warning("Loi ve frame: %s", e)


if __name__ == "__main__":
    root = tk.Tk()
    app = CameraApp(root)
    root.mainloop()
