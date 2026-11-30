import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import cv2
import time
import os
import math
import json
import threading
from PIL import Image, ImageTk
from ultralytics import YOLO

try:
    import winsound
    def beep():
        winsound.Beep(1000, 500)
except:
    def beep():
        print("\a")

CONFIG_FILE = "config.json"
DEFAULT_CONFIG = {
    "fall_time": 3.0,
    "out_time": 5.0,
    "inactivity_time": 300.0,
    "telegram_token": "",
    "telegram_chat_id": ""
}

BG = "#F5F7FA"
CARD = "#FFFFFF"
TEXT = "#111827"
MUTED = "#6B7280"
GREEN = "#16A34A"
GREEN_DARK = "#15803D"
RED = "#DC2626"

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                for k, v in DEFAULT_CONFIG.items():
                    if k not in cfg:
                        cfg[k] = v
                return cfg
        except:
            pass
    return DEFAULT_CONFIG.copy()

def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

class CameraApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Camera AI  -  Giam sat tre em va nguoi gia")
        self.root.geometry("1120x680")
        self.root.configure(bg=BG)
        self.config = load_config()
        self.running = False
        self.cap = None
        self.model = None
        self.thread = None
        self.photo = None
        self.status_text = tk.StringVar(value="Chua chay")
        self.lying_start = None
        self.outside_start = None
        self.last_center = None
        self.last_move_time = None
        self.last_alert = {"fall": 0, "zone": 0, "inactive": 0}
        os.makedirs("alerts", exist_ok=True)
        self._style()
        self.build_ui()

    def _style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except:
            pass
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=CARD, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 16, "bold"))
        style.configure("Sub.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 10))
        style.configure("Section.TLabel", background=CARD, foreground=TEXT, font=("Segoe UI", 11, "bold"))
        style.configure("TEntry", padding=6)
        style.configure("TButton", padding=8, font=("Segoe UI", 10))

    def _card(self, parent):
        f = ttk.Frame(parent, style="Card.TFrame", padding=12)
        return f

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
        ttk.Label(header, text="  Giam sat tre em va nguoi gia  •  Video chi xu ly tren may", style="Sub.TLabel").pack(side="left", pady=6)

        body = ttk.Frame(main)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))

        video_card = self._card(left)
        video_card.pack(fill="both", expand=True)
        # Canvas is the fix: fixed 640x480 pixels, never a Label with small size
        self.canvas = tk.Canvas(video_card, width=640, height=480, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(320, 240, text="Camera chua chay\nBam Bat dau giam sat de mo camera", fill="white", font=("Segoe UI", 13), justify="center")

        status_row = ttk.Frame(left)
        status_row.pack(fill="x", pady=10)
        self.status_pill = tk.Label(status_row, textvariable=self.status_text, font=("Segoe UI", 12, "bold"), bg="#E5E7EB", fg=TEXT, padx=14, pady=8)
        self.status_pill.pack(side="left")
        ttk.Label(status_row, text="Dat camera cach 2-3m, thay toan than de tranh bao nham.", style="Sub.TLabel").pack(side="left", padx=10)

        right = ttk.Frame(body, width=330)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        ctrl = self._card(right)
        ctrl.pack(fill="x", pady=(0, 10))
        ttk.Label(ctrl, text="Dieu khien", style="Section.TLabel").pack(anchor="w")
        self.btn_start = tk.Button(ctrl, text="▶  Bat dau giam sat", bg=GREEN, fg="white", activebackground=GREEN_DARK, font=("Segoe UI", 11, "bold"), relief="flat", padx=10, pady=10, command=self.start)
        self.btn_start.pack(fill="x", pady=(8, 6))
        self.btn_stop = tk.Button(ctrl, text="■  Dung", bg=RED, fg="white", font=("Segoe UI", 11, "bold"), relief="flat", padx=10, pady=10, command=self.stop, state="disabled")
        self.btn_stop.pack(fill="x")

        settings = self._card(right)
        settings.pack(fill="x", pady=(0, 10))
        ttk.Label(settings, text="Cai dat  (giay)", style="Section.TLabel").pack(anchor="w", pady=(0, 4))
        self.entry_fall = self._entry_row(settings, "Te nga sau:", str(self.config["fall_time"]))
        self.entry_out = self._entry_row(settings, "Ra khoi vung sau:", str(self.config["out_time"]))
        self.entry_inactive = self._entry_row(settings, "Khong cu dong sau:", str(self.config["inactivity_time"]))
        ttk.Label(settings, text="Mac dinh dung that: khong cu dong 300 giay = 5 phut.", style="Card.TLabel", foreground=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=4)

        tele = self._card(right)
        tele.pack(fill="x", pady=(0, 10))
        ttk.Label(tele, text="Telegram", style="Section.TLabel").pack(anchor="w", pady=(0, 4))
        self.entry_token = self._entry_row(tele, "Token:", self.config["telegram_token"], show="*")
        self.entry_chat = self._entry_row(tele, "Chat ID:", self.config["telegram_chat_id"])
        btn_row = ttk.Frame(tele, style="Card.TFrame")
        btn_row.pack(fill="x", pady=6)
        ttk.Button(btn_row, text="Luu cai dat", command=self.save_settings).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(btn_row, text="Test Telegram", command=self.test_telegram).pack(side="left", fill="x", expand=True, padx=(4, 0))

        hist = self._card(right)
        hist.pack(fill="both", expand=True)
        ttk.Label(hist, text="Lich su canh bao", style="Section.TLabel").pack(anchor="w")
        self.log_box = scrolledtext.ScrolledText(hist, width=38, height=9, font=("Segoe UI", 9), bg="#F9FAFB", relief="flat", borderwidth=1)
        self.log_box.pack(fill="both", expand=True, pady=6)

    def log(self, text):
        t = time.strftime("%H:%M:%S")
        self.log_box.insert("end", f"[{t}] {text}\n")
        self.log_box.see("end")

    def save_settings(self):
        try:
            self.config["fall_time"] = float(self.entry_fall.get())
            self.config["out_time"] = float(self.entry_out.get())
            self.config["inactivity_time"] = float(self.entry_inactive.get())
            self.config["telegram_token"] = self.entry_token.get().strip()
            self.config["telegram_chat_id"] = self.entry_chat.get().strip()
            save_config(self.config)
            messagebox.showinfo("Thanh cong", "Da luu cai dat!")
            self.log("Da luu cai dat")
        except:
            messagebox.showerror("Loi", "Vui long nhap so dung cho thoi gian!")

    def test_telegram(self):
        self.save_settings()
        try:
            import requests
            token = self.config["telegram_token"]
            chat_id = self.config["telegram_chat_id"]
            if not token or not chat_id:
                messagebox.showerror("Loi", "Chua nhap Token hoac Chat ID!")
                return
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            requests.post(url, data={"chat_id": chat_id, "text": "Test tu Camera AI Windows: ket noi thanh cong!"}, timeout=10)
            messagebox.showinfo("Thanh cong", "Da gui test Telegram, kiem tra dien thoai!")
            self.log("Test Telegram thanh cong")
        except Exception as e:
            messagebox.showerror("Loi", f"Loi gui Telegram: {e}")

    def start(self):
        if self.running:
            return
        self.save_settings()
        try:
            self.model = YOLO("yolov8n.pt")
        except Exception as e:
            messagebox.showerror("Loi", f"Khong load duoc YOLO: {e}")
            return
        self.cap = cv2.VideoCapture(0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        if not self.cap.isOpened():
            messagebox.showerror("Loi", "Khong mo duoc camera!")
            return
        self.running = True
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        self.status_text.set("Dang giam sat...")
        self.status_pill.config(bg="#DCFCE7", fg=GREEN_DARK)
        self.log("Bat dau giam sat")
        self.thread = threading.Thread(target=self.camera_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.cap:
            self.cap.release()
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")
        self.status_text.set("Da dung")
        self.status_pill.config(bg="#E5E7EB", fg=TEXT)
        self.log("Da dung giam sat")

    def send_telegram(self, text, photo_path=None):
        token = self.config["telegram_token"]
        chat_id = self.config["telegram_chat_id"]
        if not token or not chat_id:
            return
        try:
            import requests
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            requests.post(url, data={"chat_id": chat_id, "text": text}, timeout=10)
            if photo_path and os.path.exists(photo_path):
                url2 = f"https://api.telegram.org/bot{token}/sendPhoto"
                with open(photo_path, "rb") as f:
                    requests.post(url2, data={"chat_id": chat_id, "caption": text}, files={"photo": f}, timeout=15)
        except Exception as e:
            print("Loi Telegram:", e)

    def trigger_alert(self, kind, text, frame):
        now = time.time()
        if now - self.last_alert[kind] < 300:
            return
        self.last_alert[kind] = now
        filename = time.strftime(f"alerts/{kind}_%Y%m%d_%H%M%S.jpg")
        cv2.imwrite(filename, frame)
        self.log(f"{text} - Da luu {filename}")
        beep()
        threading.Thread(target=self.send_telegram, args=(text, filename), daemon=True).start()

    def camera_loop(self):
        SAFE_ZONE = (0.15, 0.20, 0.85, 0.95)
        while self.running:
            ret, frame = self.cap.read()
            if not ret:
                continue
            frame = cv2.resize(frame, (640, 480))
            h_frame, w_frame = frame.shape[:2]
            zx1 = int(w_frame * SAFE_ZONE[0])
            zy1 = int(h_frame * SAFE_ZONE[1])
            zx2 = int(w_frame * SAFE_ZONE[2])
            zy2 = int(h_frame * SAFE_ZONE[3])
            now = time.time()
            status_list = []
            person_found = False
            results = self.model(frame, verbose=False)
            for r in results:
                for box in r.boxes:
                    if int(box.cls[0]) != 0:
                        continue
                    person_found = True
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    w = x2 - x1
                    h = y2 - y1
                    if h < 120 or w < 50:
                        continue
                    cx = (x1 + x2) // 2
                    cy = (y1 + y2) // 2
                    aspect = w / h if h != 0 else 0
                    inside = zx1 <= cx <= zx2 and zy1 <= cy <= zy2
                    if self.last_center is None:
                        self.last_center = (cx, cy)
                        self.last_move_time = now
                    dist = math.sqrt((cx - self.last_center[0]) ** 2 + (cy - self.last_center[1]) ** 2)
                    if dist > 25:
                        self.last_center = (cx, cy)
                        self.last_move_time = now
                    inactive_time = now - self.last_move_time if self.last_move_time else 0
                    if aspect > 1.2:
                        if self.lying_start is None:
                            self.lying_start = now
                        elif now - self.lying_start >= self.config["fall_time"]:
                            status_list.append("TE NGA!")
                            self.trigger_alert("fall", "CANH BAO: Phat hien te nga!", frame)
                    else:
                        self.lying_start = None
                    if not inside:
                        if self.outside_start is None:
                            self.outside_start = now
                        elif now - self.outside_start >= self.config["out_time"]:
                            status_list.append("ROI VUNG AN TOAN!")
                            self.trigger_alert("zone", "CANH BAO: Roi khoi vung an toan!", frame)
                    else:
                        self.outside_start = None
                    if inactive_time >= self.config["inactivity_time"]:
                        status_list.append("KHONG CU DONG LAU!")
                        self.trigger_alert("inactive", "CANH BAO: Khong cu dong lau!", frame)
                    color = (0, 0, 255) if status_list else (0, 255, 0)
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    cv2.circle(frame, (cx, cy), 5, color, -1)
                    break
                if person_found:
                    break
            if not person_found:
                self.last_center = None
                self.last_move_time = None
                self.lying_start = None
                self.outside_start = None
            cv2.rectangle(frame, (zx1, zy1), (zx2, zy2), (0, 255, 0), 2)
            cv2.putText(frame, "VUNG AN TOAN", (zx1 + 10, zy1 + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            if status_list:
                text = " | ".join(status_list)
                self.root.after(0, lambda t=text: self._set_status(t, True))
                cv2.putText(frame, text, (30, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            else:
                self.root.after(0, lambda: self._set_status("BINH THUONG", False))
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame_rgb)
            imgtk = ImageTk.PhotoImage(image=img)
            self.root.after(0, self._update_video, imgtk)

    def _set_status(self, text, is_alert):
        self.status_text.set(text)
        if is_alert:
            self.status_pill.config(bg="#FEE2E2", fg=RED)
        else:
            self.status_pill.config(bg="#DCFCE7", fg=GREEN_DARK)

    def _update_video(self, imgtk):
        self.photo = imgtk
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=imgtk)

if __name__ == "__main__":
    root = tk.Tk()
    app = CameraApp(root)
    root.mainloop()
