# main.py — Camera AI v3, ban chay khong giao dien (headless).
# Dung khi muon chay tren laptop cu, hoac chay ngam, hoac test nhanh.
# App Windows co giao dien: chay app.py thay vi file nay.
#
# Chay:  python main.py
# Dung:  bam vao cua so camera roi bam phim q
#
# v3: YOLO moi 3 frame (frame_skip), hop nguoi lon nhat, ghi clip video
# 10 giay khi co canh bao, lich su vao alerts/history.json, mat camera
# thi thu mo lai thay vi dung ngay.
#
# Cai dat Telegram: copy telegram_config.example.py thanh telegram_config.py
# va dien TOKEN / CHAT_ID, hoac dien vao config.json (xem config.example.json).
# Neu chua cau hinh Telegram, app van chay, chi keu bip va luu anh vao alerts/.
"""Headless monitor v3: fall + safe zone + inactivity, Telegram 3x / 5 min, ack."""
import os
import time

import cv2

from camera_ai_core import (
    ALERT_COOLDOWN, ALERT_INTERVAL, ALERT_REPEAT, AlertHistory,
    AlertManager, DetectorState, VideoClipRecorder, is_valid_person_box,
    should_run_detection,
)


def _beep():
    try:
        import winsound
        winsound.Beep(1000, 500)
    except Exception:
        print("\a")


def _load_config():
    cfg = {"fall_time": 3.0, "out_time": 5.0, "inactivity_time": 30.0,
           "frame_skip": 3, "safe_zone": [0.15, 0.20, 0.85, 0.95],
           "alarm_sound": True, "record_video": True}
    try:
        import json
        if os.path.exists("config.json"):
            with open("config.json", "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def _open_camera():
    cap = cv2.VideoCapture(0)
    cap.set(3, 640)
    cap.set(4, 480)
    return cap if cap.isOpened() else None


def main():
    cfg = _load_config()
    os.makedirs("alerts", exist_ok=True)
    zone = tuple(cfg.get("safe_zone", [0.15, 0.20, 0.85, 0.95]))
    frame_skip = max(1, int(cfg.get("frame_skip", 3)))

    from ultralytics import YOLO
    model = YOLO("yolov8n.pt")  # lan dau chay se tu tai ve (~6 MB)
    cap = _open_camera()
    if cap is None:
        print("Khong mo duoc camera (VideoCapture 0). Kiem tra webcam.")
        return

    has_telegram = False
    sender = None
    ack_check = None
    clear_ack_fn = None
    try:
        import telegram_alert
        telegram_alert.start_ack_listener()
        has_telegram = True

        def sender(text, photo_path, kind):
            telegram_alert.send_alert_async(text, photo_path, kind=kind)

        ack_check = telegram_alert.is_acknowledged
        clear_ack_fn = telegram_alert.clear_ack
    except Exception as e:
        print("Chua cau hinh Telegram, chi bao dong tai cho:", e)

    last_photo = {}

    def saver(frame, path):
        cv2.imwrite(path, frame)
        last_photo["path"] = path

    def beeper():
        if cfg.get("alarm_sound", True):
            _beep()

    manager = AlertManager(
        repeat=ALERT_REPEAT, interval=ALERT_INTERVAL, cooldown=ALERT_COOLDOWN,
        sender=sender, ack_check=ack_check, saver=saver, beeper=beeper,
    )
    detector = DetectorState(
        fall_time=float(cfg["fall_time"]),
        out_time=float(cfg["out_time"]),
        inactivity_time=float(cfg["inactivity_time"]),
    )
    history = AlertHistory()
    recorder = VideoClipRecorder()
    print("Camera AI dang chay. Bam q de dung.")
    print(f"Telegram: {'bat' if has_telegram else 'tat (chua cau hinh)'}")
    print(f"YOLO moi {frame_skip} frame, vung an toan: {zone}")

    frame_index = 0
    last_box = None
    fail_count = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            fail_count += 1
            if fail_count > 30:
                print("Mat ket noi camera, dang thu mo lai...")
                cap.release()
                time.sleep(2)
                cap = _open_camera()
                if cap is None:
                    print("Khong mo lai duoc camera, dung.")
                    break
                fail_count = 0
            time.sleep(0.05)
            continue
        fail_count = 0
        frame = cv2.resize(frame, (640, 480))
        if cfg.get("record_video", True):
            recorder.add_frame(frame)
        h_frame, w_frame = frame.shape[:2]
        zx1 = int(w_frame * zone[0])
        zy1 = int(h_frame * zone[1])
        zx2 = int(w_frame * zone[2])
        zy2 = int(h_frame * zone[3])
        now = time.time()

        if should_run_detection(frame_index, frame_skip):
            box = None
            best_area = 0
            results = model(frame, verbose=False)
            for r in results:
                for b in r.boxes:
                    if int(b.cls[0]) == 0:  # person
                        x1, y1, x2, y2 = map(int, b.xyxy[0])
                        if not is_valid_person_box(x1, y1, x2, y2):
                            continue
                        area = (x2 - x1) * (y2 - y1)
                        if area > best_area:
                            best_area = area
                            box = (x1, y1, x2, y2)
            last_box = box
        else:
            box = last_box
        frame_index += 1

        st = detector.update(box, w_frame, h_frame, now)
        status_list = []

        def _after_trigger(kind, text):
            video_path = None
            if cfg.get("record_video", True):
                stamp = time.strftime("%Y%m%d_%H%M%S")
                video_path = os.path.join("alerts", f"{kind}_{stamp}.mp4")
                if not recorder.save_clip(video_path):
                    video_path = None
            history.append(kind, text, photo_path=last_photo.get("path"),
                           video_path=video_path)
            if video_path and has_telegram:
                import telegram_alert as _ta
                _ta.send_telegram_video(video_path, caption=text, kind=kind)

        if box is not None and st["valid_box"]:
            x1, y1, x2, y2 = box
            if st["lying"]:
                status_list.append("TE NGA!")
                if manager.trigger("fall", "CANH BAO: Phat hien te nga!", frame):
                    _after_trigger("fall", "CANH BAO: Phat hien te nga!")
            elif st["fall_seconds"] == 0 and clear_ack_fn:
                clear_ack_fn("fall")
            if st["outside"]:
                status_list.append("ROI VUNG AN TOAN!")
                if manager.trigger("zone", "CANH BAO: Roi khoi vung an toan!", frame):
                    _after_trigger("zone", "CANH BAO: Roi khoi vung an toan!")
            elif st["outside_seconds"] == 0 and clear_ack_fn:
                clear_ack_fn("zone")
            if st["inactive"]:
                status_list.append("KHONG CU DONG LAU!")
                if manager.trigger("inactive", "CANH BAO: Khong cu dong lau!", frame):
                    _after_trigger("inactive", "CANH BAO: Khong cu dong lau!")
            elif st["inactive_seconds"] < 1.0 and clear_ack_fn:
                clear_ack_fn("inactive")

            color = (0, 0, 255) if status_list else (0, 255, 0)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            cv2.circle(frame, (cx, cy), 5, color, -1)

        cv2.rectangle(frame, (zx1, zy1), (zx2, zy2), (0, 255, 0), 2)
        cv2.putText(frame, "VUNG AN TOAN", (zx1 + 10, zy1 + 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        text = " | ".join(status_list) if status_list else "BINH THUONG"
        color = (0, 0, 255) if status_list else (0, 255, 0)
        cv2.putText(frame, text, (30, 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        cv2.imshow("Camera AI - Giam sat tre em va nguoi gia", frame)
        if cv2.waitKey(1) == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
