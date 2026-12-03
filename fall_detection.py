# fall_detection.py — Demo phat hien te nga (ban goc, chay doc lap).
#
# File nay VUA la script demo chay truc tiep (python fall_detection.py)
# VUA la noi chua ham thuan tuy is_animal_overlap() ma app.py dung
# de loc thu vat (v14). Vi vay toan bo code demo (nap YOLO, mo
# webcam, vong lap while True) phai nam trong main() duoi
# `if __name__ == "__main__":` — import file nay khong duoc mo
# webcam hay tai model (truoc day import la treo may vi vong lap
# chay ngay o cap module).
import math
import os
import time

ASPECT_THRESHOLD = 1.0
FALL_TIME = 3.0

# --- v14: loc thu vat (cho, meo, chim) bi nhan nham thanh nguoi ---
# COCO class id: person = 0, bird = 14, cat = 15, dog = 16.
ANIMAL_CLASS_IDS = (14, 15, 16)


def box_iou(a, b):
    """IoU cua 2 hop (x1, y1, x2, y2). Thuan tuy, khong can cv2."""
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    w = max(0.0, x2 - x1)
    h = max(0.0, y2 - y1)
    inter = w * h
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def is_animal_overlap(person_box, animal_boxes, iou_thresh=0.5):
    """True neu hop nguoi trung lap nhieu voi 1 hop thu vat.
    Cho/meo nam tren san hay bi YOLO nhan nham thanh "nguoi nam"
    (hop rong, ti le > 1.0) -> bao te nga nham. Neu hop "nguoi"
    do trung lap > 50% voi hop cho/meo/chim (YOLO nhan dung lop
    thu vat) thi chac chan la thu vat, khong phai nguoi nam.
    person_box: (x1, y1, x2, y2). animal_boxes: list hop thu vat.
    iou_thresh mac dinh 0.5 (giong NMS). Tra False neu khong co
    hop thu vat nao, hoac hop nguoi rong."""
    if not person_box or not animal_boxes:
        return False
    try:
        px1, py1, px2, py2 = (float(v) for v in person_box[:4])
    except Exception:
        return False
    if px2 - px1 <= 0 or py2 - py1 <= 0:
        return False
    for ab in animal_boxes or []:
        try:
            if box_iou((px1, py1, px2, py2), ab) > float(iou_thresh):
                return True
        except Exception:
            continue
    return False


def main():
    """Demo goc: mo webcam, ve hop nguoi, bao te nga khi nam > 3 giay.
    Chi chay khi go truc tiep `python fall_detection.py`."""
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


if __name__ == "__main__":
    main()
