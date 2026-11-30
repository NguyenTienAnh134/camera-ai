import cv2
import time
import os
from ultralytics import YOLO

try:
    import winsound
    def beep():
        winsound.Beep(1000, 500)
except:
    def beep():
        print("\a")

os.makedirs("alerts", exist_ok=True)

model = YOLO("yolov8n.pt")
cap = cv2.VideoCapture(0)

ASPECT_THRESHOLD = 1.0
FALL_TIME = 3.0

lying_start_time = None
last_alert_time = 0

while True:
    ret, frame = cap.read()
    if not ret:
        break

    results = model(frame, verbose=False)
    is_lying_now = False

    for r in results:
        for box in r.boxes:
            cls = int(box.cls[0])
            if cls != 0:
                continue
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            w = x2 - x1
            h = y2 - y1
            if h == 0:
                continue
            aspect = w / h

            if aspect > ASPECT_THRESHOLD:
                is_lying_now = True
                color = (0, 0, 255)
                label = f"NAM - {aspect:.2f}"
            else:
                color = (0, 255, 0)
                label = f"DUNG - {aspect:.2f}"

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(frame, label, (x1, y1 - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

    now = time.time()
    if is_lying_now:
        if lying_start_time is None:
            lying_start_time = now
        elif now - lying_start_time >= FALL_TIME:
            cv2.putText(frame, "CANH BAO: TE NGA!", (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 3)
            if now - last_alert_time > 10:
                last_alert_time = now
                filename = time.strftime("alerts/fall_%Y%m%d_%H%M%S.jpg")
                cv2.imwrite(filename, frame)
                print(f"TE NGA! Da luu anh: {filename}")
                beep()
    else:
        lying_start_time = None

    cv2.imshow("Fall Detection - Camera AI", frame)
    if cv2.waitKey(1) == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()