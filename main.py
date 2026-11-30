import cv2
import time
import os
import math
import threading
from ultralytics import YOLO

try:
    import winsound
    def beep():
        winsound.Beep(1000, 500)
except:
    def beep():
        print("\a")
try:
    from telegram_alert import send_alert_async, start_ack_listener, is_acknowledged, clear_ack
    HAS_TELEGRAM = True
    start_ack_listener()
except:
    HAS_TELEGRAM = False
    def send_alert_async(text, photo_path=None):
        print("Chua cau hinh Telegram, chi bao dong tai cho:", text)

os.makedirs("alerts", exist_ok=True)

model = YOLO("yolov8n.pt")
cap = cv2.VideoCapture(0)

SAFE_ZONE = (0.15, 0.20, 0.85, 0.95)
FALL_ASPECT = 1.0
FALL_TIME = 3.0
OUT_TIME = 5.0
INACTIVITY_TIME = 30.0
MOVE_THRESHOLD = 25

lying_start = None
outside_start = None
last_center = None
last_move_time = None
last_alert = {"fall": 0, "zone": 0, "inactive": 0}
ALERT_REPEAT = 3
ALERT_INTERVAL = 10
ALERT_COOLDOWN = 300
def trigger_alert(kind, text, frame):
    now = time.time()
    if now - last_alert[kind] < ALERT_COOLDOWN:
        return
    last_alert[kind] = now
    filename = time.strftime(f"alerts/{kind}_%Y%m%d_%H%M%S.jpg")
    cv2.imwrite(filename, frame)
    print(f"{text} Da luu anh: {filename}")

    def _repeat():
        for i in range(1, ALERT_REPEAT + 1):
            print(f"Gui canh bao {kind} lan {i}/{ALERT_REPEAT}")
            beep()
            if is_acknowledged(kind):
                print(f"Da xac nhan {kind}, dung gui canh bao")
                break
            if HAS_TELEGRAM:
                send_alert_async(f"{text} (lan {i}/{ALERT_REPEAT})", filename, kind=kind)
            else:
                print(f"Canh bao lan {i}/{ALERT_REPEAT}: {text}")
            if i < ALERT_REPEAT:
                time.sleep(ALERT_INTERVAL)

    threading.Thread(target=_repeat, daemon=True).start()

while True:
    ret, frame = cap.read()
    if not ret:
        break
    h_frame, w_frame = frame.shape[:2]
    zx1 = int(w_frame * SAFE_ZONE[0])
    zy1 = int(h_frame * SAFE_ZONE[1])
    zx2 = int(w_frame * SAFE_ZONE[2])
    zy2 = int(h_frame * SAFE_ZONE[3])
    now = time.time()
    status_list = []
    person_found = False

    results = model(frame, verbose=False)
    for r in results:
        for box in r.boxes:
            cls = int(box.cls[0])
            if cls != 0:
                continue
            person_found = True
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            w = x2 - x1
            h = y2 - y1
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            aspect = w / h if h != 0 else 0
            inside = zx1 <= cx <= zx2 and zy1 <= cy <= zy2

            if last_center is None:
                last_center = (cx, cy)
                last_move_time = now
            dist = math.sqrt((cx - last_center[0]) ** 2 + (cy - last_center[1]) ** 2)
            if dist > MOVE_THRESHOLD:
                last_center = (cx, cy)
                last_move_time = now
            inactive_time = now - last_move_time if last_move_time else 0

            is_lying = aspect > FALL_ASPECT
            is_outside = not inside
            is_inactive = inactive_time >= INACTIVITY_TIME

            if is_lying:
                if lying_start is None:
                    clear_ack("fall")
                    lying_start = now
                elif now - lying_start >= FALL_TIME:
                    status_list.append("TE NGA!")
                    trigger_alert("fall", "CANH BAO: Phat hien te nga!", frame)
            else:
                lying_start = None

            if is_outside:
                if outside_start is None:
                    outside_start = now
                elif now - outside_start >= OUT_TIME:
                    status_list.append("ROI VUNG AN TOAN!")
                    trigger_alert("zone", "CANH BAO: Roi khoi vung an toan!", frame)
            else:
                outside_start = None
                clear_ack("zone")

            if is_inactive:
                status_list.append("KHONG CU DONG LAU!")
                trigger_alert("inactive", "CANH BAO: Khong cu dong lau!", frame)

            color = (0, 0, 255) if (is_lying or is_outside or is_inactive) else (0, 255, 0)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.circle(frame, (cx, cy), 5, color, -1)
            break
        if person_found:
            break

    if not person_found:
        last_center = None
        last_move_time = None
        lying_start = None
        outside_start = None

    cv2.rectangle(frame, (zx1, zy1), (zx2, zy2), (0, 255, 0), 2)
    cv2.putText(frame, "VUNG AN TOAN", (zx1 + 10, zy1 + 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

    if status_list:
        text = " | ".join(status_list)
        cv2.putText(frame, text, (30, 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
    else:
        cv2.putText(frame, "BINH THUONG", (30, 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)

    cv2.imshow("Camera AI - Giam sat tre em va nguoi gia", frame)
    if cv2.waitKey(1) == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()