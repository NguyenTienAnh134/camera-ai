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
    "inactivity_time": 30.0,
    "telegram_token": "",
    "telegram_chat_id": ""
}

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
        self.root.title("Camera AI - Giam sat tre em va nguoi gia")
        self.root.geometry("1100x650")
        self.config = load_config()
        self.running = False
        self.cap = None
        self.model = None
        self.thread = None
        self.frame_img = None
        self.status_text = tk.StringVar(value="Chua chay")
        self.build_ui()
        self.lying_start = None
        self.outside_start = None
        self.last_center = None
        self.last_move_time = None
        self.last_alert = {"fall": 0, "zone": 0, "inactive": 0}
        os.makedirs("alerts", exist_ok=True)

    def build_ui(self):
        left = tk.Frame(self.root)
        left.pack(side="left", padx=10, pady=10)
        self.video_label = tk.Label(left, text="Camera chua chay\nBam Bat dau de mo camera", width=80, height=30, bg="black", fg="white")
        self.video_label.pack()
        self.status_label = tk.Label(left, textvariable=self.status_text, font=("Arial", 14, "bold"), fg="green")
        self.status_label.pack(pady=5)

        right = tk.Frame(self.root)
        right.pack(side="right", padx=10, pady=10, fill="y")

        tk.Label(right, text="Dieu khien", font=("Arial", 12, "bold")).pack()
        self.btn_start = tk.Button(right, text="▶ Bat dau giam sat", bg="#4CAF50", fg="white", font=("Arial", 11, "bold"), width=25, command=self.start)
        self.btn_start.pack(pady=5)
        self.btn_stop = tk.Button(right, text="■ Dung", bg="#f44336", fg="white", font=("Arial", 11, "bold"), width=25, command=self.stop, state="disabled")
        self.btn_stop.pack(pady=5)

        tk.Label(right, text="Cai dat (giay)", font=("Arial", 11, "bold")).pack(pady=(10, 0))
        self.entry_fall = self._entry(right, "Te nga sau:", str(self.config["fall_time"]))
        self.entry_out = self._entry(right, "Ra khoi vung sau:", str(self.config["out_time"]))
        self.entry_inactive = self._entry(right, "Khong cu dong sau:", str(self.config["inactivity_time"]))

        tk.Label(right, text="Telegram", font=("Arial", 11, "bold")).pack(pady=(10, 0))
        self.entry_token = self._entry(right, "Token:", self.config["telegram_token"])
        self.entry_chat = self._entry(right, "Chat ID:", self.config["telegram_chat_id"])

        tk.Button(right, text="Luu cai dat", command=self.save_settings, width=25).pack(pady=5)
        tk.Button(right, text="Test Telegram", command=self.test_telegram, width=25).pack(pady=5)

        tk.Label(right, text="Lich su canh bao", font=("Arial", 11, "bold")).pack(pady=(10, 0))
        self.log_box = scrolledtext.ScrolledText(right, width=40, height=12)
        self.log_box.pack()

    def _entry(self, parent, label, value):
        f = tk.Frame(parent)
        f.pack(fill="x", pady=2)
        tk.Label(f, text=label, width=18, anchor="w").pack(side="left")
        e = tk.Entry(f, width=22)
        e.insert(0, value)
        e.pack(side="left")
        return e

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
        if not self.cap.isOpened():
            messagebox.showerror("Loi", "Khong mo duoc camera!")
            return
        self.running = True
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        self.status_text.set("Dang giam sat...")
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
                    if aspect > 1.0:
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
                self.root.after(0, lambda t=text: self.status_text.set(t))
                self.status_label.config(fg="red")
                cv2.putText(frame, text, (30, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            else:
                self.root.after(0, lambda: self.status_text.set("BINH THUONG"))
                self.status_label.config(fg="green")
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame_rgb)
            img = img.resize((640, 480))
            imgtk = ImageTk.PhotoImage(image=img)
            self.root.after(0, self._update_video, imgtk)

    def _update_video(self, imgtk):
        self.frame_img = imgtk
        self.video_label.config(image=imgtk)

if __name__ == "__main__":
    root = tk.Tk()
    app = CameraApp(root)
    root.mainloop()