# safe_zone.py — Demo vung an toan (ban goc, chay doc lap).
#
# File nay CHI la script demo chay truc tiep (python safe_zone.py).
# Toan bo code demo (nap YOLO, mo webcam, vong lap while True) phai
# nam trong main() duoi `if __name__ == "__main__":` — import file
# nay khong duoc mo webcam hay tai model (giong fall_detection.py
# da sua o v14, xem TEST_REPORT_v15.md).
import time
import os

SAFE_ZONE = (0.15, 0.20, 0.85, 0.95)
OUT_TIME = 5.0


def main():
    """Demo goc: mo webcam, ve vung an toan, bao khi ra khoi vung.
    Chi chay khi go truc tiep `python safe_zone.py`."""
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

    outside_start_time = None
    last_alert_time = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        h_frame, w_frame = frame.shape[:2]
        zx1 = int(w_frame * SAFE_ZONE[0])
        zy1 = int(h_frame * SAFE_ZONE[1])
        zx2 = int(w_frame * SAFE_ZONE[2])
        zy2 = int(h_frame * SAFE_ZONE[3])

        results = model(frame, verbose=False)
        is_outside_now = False

        for r in results:
            for box in r.boxes:
                cls = int(box.cls[0])
                if cls != 0:
                    continue
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                cx = (x1 + x2) // 2
                cy = (y1 + y2) // 2
                inside = zx1 <= cx <= zx2 and zy1 <= cy <= zy2

                if inside:
                    color = (0, 255, 0)
                    label = "TRONG VUNG AN TOAN"
                else:
                    is_outside_now = True
                    color = (0, 0, 255)
                    label = "NGOAI VUNG AN TOAN"

                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(frame, label, (x1, y1 - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
                cv2.circle(frame, (cx, cy), 5, color, -1)

        zone_color = (0, 255, 0)
        if is_outside_now:
            zone_color = (0, 0, 255)
        cv2.rectangle(frame, (zx1, zy1), (zx2, zy2), zone_color, 2)
        cv2.putText(frame, "VUNG AN TOAN", (zx1 + 10, zy1 + 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, zone_color, 2)

        now = time.time()
        if is_outside_now:
            if outside_start_time is None:
                outside_start_time = now
            elif now - outside_start_time >= OUT_TIME:
                cv2.putText(frame, "CANH BAO: ROI KHOI VUNG AN TOAN!", (30, 50),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
                if now - last_alert_time > 10:
                    last_alert_time = now
                    filename = time.strftime("alerts/zone_%Y%m%d_%H%M%S.jpg")
                    cv2.imwrite(filename, frame)
                    print(f"ROI KHOI VUNG AN TOAN! Da luu anh: {filename}")
                    beep()
        else:
            outside_start_time = None

        cv2.imshow("Safe Zone - Camera AI", frame)
        if cv2.waitKey(1) == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
