# inactivity_detection.py — Demo khong cu dong (ban goc, chay doc lap).
#
# File nay CHI la script demo chay truc tiep
# (python inactivity_detection.py). Toan bo code demo (nap YOLO,
# mo webcam, vong lap while True) phai nam trong main() duoi
# `if __name__ == "__main__":` — import file nay khong duoc mo
# webcam hay tai model (giong fall_detection.py da sua o v14,
# xem TEST_REPORT_v15.md).
import time
import os
import math

INACTIVITY_TIME = 30.0
MOVE_THRESHOLD = 25


def main():
    """Demo goc: mo webcam, bao khi nguoi khong cu dong lau.
    Chi chay khi go truc tiep `python inactivity_detection.py`."""
    import cv2
    from ultralytics import YOLO

    try:
        import winsound

        def beep():
            winsound.Beep(1000, 500)
    except Exception:
        def beep():
            print("\a")

    os.makedirs("alerts", exist_ok=True)

    model = YOLO("yolov8n.pt")
    cap = cv2.VideoCapture(0)

    last_center = None
    last_move_time = None
    last_alert_time = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        results = model(frame, verbose=False)
        person_found = False
        now = time.time()

        for r in results:
            for box in r.boxes:
                cls = int(box.cls[0])
                if cls != 0:
                    continue
                person_found = True
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                cx = (x1 + x2) // 2
                cy = (y1 + y2) // 2

                if last_center is None:
                    last_center = (cx, cy)
                    last_move_time = now

                dist = math.sqrt((cx - last_center[0]) ** 2 + (cy - last_center[1]) ** 2)
                if dist > MOVE_THRESHOLD:
                    last_center = (cx, cy)
                    last_move_time = now

                inactive_time = 0
                if last_move_time is not None:
                    inactive_time = now - last_move_time

                if inactive_time >= INACTIVITY_TIME:
                    color = (0, 0, 255)
                    label = f"KHONG CU DONG {int(inactive_time)}s"
                elif inactive_time >= INACTIVITY_TIME / 2:
                    color = (0, 255, 255)
                    label = f"DANG IM {int(inactive_time)}s"
                else:
                    color = (0, 255, 0)
                    label = f"DANG CU DONG {int(inactive_time)}s"

                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(frame, label, (x1, y1 - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
                cv2.circle(frame, (cx, cy), 5, color, -1)

                if inactive_time >= INACTIVITY_TIME:
                    cv2.putText(frame, "CANH BAO: KHONG CU DONG LAU!", (30, 50),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
                    if now - last_alert_time > 60:
                        last_alert_time = now
                        filename = time.strftime("alerts/inactive_%Y%m%d_%H%M%S.jpg")
                        cv2.imwrite(filename, frame)
                        print(f"KHONG CU DONG LAU! Da luu anh: {filename}")
                        beep()
                break
            if person_found:
                break

        if not person_found:
            last_center = None
            last_move_time = None
            cv2.putText(frame, "KHONG THAY NGUOI", (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)

        cv2.imshow("Inactivity Detection - Camera AI", frame)
        if cv2.waitKey(1) == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
