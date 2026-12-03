# main.py — Camera AI v4, ban chay khong giao dien (headless).
# Dung khi muon chay tren laptop cu, hoac chay ngam, hoac test nhanh.
# App Windows co giao dien: chay app.py thay vi file nay.
#
# Chay:  python main.py
# Dung:  bam vao cua so camera roi bam phim q
#
# v3: YOLO moi 3 frame (frame_skip), hop nguoi lon nhat, ghi clip video
# 10 giay khi co canh bao, lich su vao alerts/history.json, mat camera
# thi thu mo lai thay vi dung ngay.
# v4: nam lau sau te = bao KHAN (90 giay, gui ca nguoi thu 2), leo thang
# 2 nguoi sau 5 phut khong xac nhan, vung polygon + ban dem (bao nhanh
# 2 giay, tang sang frame), van toc roi + vung giuong, am thanh YAMNet
# tuy chon (tat mac dinh, xem audio_alert.py).
# v10: nhieu camera — main.py chi giam sat CAMERA DAU TIEN dang bat
# trong danh sach "cameras" (xem cameras.py); muon doi camera thi
# dung app.py. Vung an toan lay theo camera do.
#
# Cai dat Telegram: copy telegram_config.example.py thanh telegram_config.py
# va dien TOKEN / CHAT_ID, hoac dien vao config.json (xem config.example.json).
# Neu chua cau hinh Telegram, app van chay, chi keu bip va luu anh vao alerts/.
"""Headless monitor v4: fall + safe zone + inactivity, Telegram 3x / 5 min, ack."""
import os
import time

import cv2

from camera_ai_core import (
    ALERT_COOLDOWN, ALERT_INTERVAL, ALERT_REPEAT, AlertHistory,
    AlertManager, DetectorState, VideoClipRecorder, enhance_dark_frame,
    is_night_time, is_valid_person_box, should_run_detection,
)

# v7: watchdog suc khoe he thong (xem system_health.py). Thieu module
# thi main.py van chay nhu cu, chi khong co canh bao he thong.
try:
    import system_health as system_health_mod
except Exception:
    system_health_mod = None

# v10: nhieu camera (xem cameras.py). main.py chi giam sat camera dau
# tien dang bat; app.py moi co chuyen camera.
try:
    import cameras as cameras_mod
except Exception:
    cameras_mod = None


def _beep():
    try:
        import winsound
        winsound.Beep(1000, 500)
    except Exception:
        print("\a")


def _load_config():
    cfg = {"fall_time": 3.0, "out_time": 5.0, "inactivity_time": 30.0,
           "frame_skip": 3, "safe_zone": [0.15, 0.20, 0.85, 0.95],
           "alarm_sound": True, "record_video": True,
           # v6: imgsz/conf (NEXT_LOOP.md §3) — mac dinh nhu app.py.
           "imgsz": 640, "conf": 0.25,
           # v4
           "long_lying_time": 90.0, "escalation_minutes": 5.0,
           "second_chat_id": "", "audio_enabled": False,
           "audio_threshold": 0.08, "night_start": 22, "night_end": 5,
           "night_out_time": 2.0, "safe_zone_polygon": [], "bed_zone": [],
           # v4.1: che do test (khong cu dong 30s thay vi 300s) +
           # bien mat khoi khung hinh bao lau thi tinh la roi vung.
           "test_mode": False, "missing_zone_time": 10.0,
           # v7: watchdog (mat camera / Telegram qua 60 giay moi bao).
           "health_enabled": True, "health_camera_down_seconds": 60.0,
           "health_cooldown_minutes": 30.0, "health_ping_hours": 6.0}
    try:
        import json
        if os.path.exists("config.json"):
            with open("config.json", "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def _first_enabled_camera(cfg):
    """v10: camera dau tien dang bat trong danh sach 'cameras'
    (chuyen tu cau hinh cu neu chua co danh sach)."""
    if cameras_mod is not None:
        cams = cameras_mod.normalize_cameras(cfg.get("cameras"), cfg)
        for cam in cams:
            if cam.get("enabled", True):
                return cam
        return cams[0]
    return {"name": "Camera 1", "type": "usb", "source": 0,
            "enabled": True,
            "safe_zone": list(cfg.get("safe_zone", [0.15, 0.20, 0.85, 0.95])),
            "safe_zone_polygon": list(cfg.get("safe_zone_polygon", [])),
            "bed_zone": list(cfg.get("bed_zone", []))}


def _open_camera(cam):
    """v10: mo theo loai camera (USB index hoac URL RTSP)."""
    if (cam or {}).get("type") == "rtsp":
        cap = cv2.VideoCapture(str(cam.get("source", "")))
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
        return cap if cap.isOpened() else None
    cap = cv2.VideoCapture(int(cam.get("source", 0)))
    cap.set(3, 640)
    cap.set(4, 480)
    return cap if cap.isOpened() else None


def main():
    cfg = _load_config()
    os.makedirs("alerts", exist_ok=True)
    # v10: vung an toan theo camera dang giam sat (camera dau tien).
    cam = _first_enabled_camera(cfg)
    print(f"Camera: {cam.get('name', '')} "
          f"({cam.get('type')}, {cam.get('source')})")
    zone = tuple(cam.get("safe_zone", [0.15, 0.20, 0.85, 0.95]))
    frame_skip = max(1, int(cfg.get("frame_skip", 3)))

    from ultralytics import YOLO
    model = YOLO("yolov8n.pt")  # lan dau chay se tu tai ve (~6 MB)
    cap = _open_camera(cam)
    if cap is None:
        print(f"Khong mo duoc camera {cam.get('name', '')} "
              f"({cam.get('type')}, {cam.get('source')}). Kiem tra webcam / URL RTSP.")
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
        # v4: leo thang cho nguoi thu 2
        escalation_sender=(lambda t, p, k: telegram_alert.send_to_second_chat(
            f"{t}\n(Lưu ý: đã {cfg.get('escalation_minutes', 5)} phút mà chưa ai xác nhận)",
            p, kind=k)) if has_telegram else None,
        escalation_minutes=float(cfg.get("escalation_minutes", 5.0)),
    )
    detector = DetectorState(
        fall_time=float(cfg["fall_time"]),
        out_time=(5.0 if cfg.get("test_mode") else float(cfg["out_time"])),
        inactivity_time=(
            30.0 if cfg.get("test_mode") else float(cfg["inactivity_time"])),
        # v4
        long_lying_time=float(cfg.get("long_lying_time", 90.0)),
        bed_zone=list(cam.get("bed_zone", [])),
        safe_polygon=list(cam.get("safe_zone_polygon", [])),
        safe_zone=tuple(cam.get("safe_zone", [0.15, 0.20, 0.85, 0.95])),
        night_start=int(cfg.get("night_start", 22)),
        night_end=int(cfg.get("night_end", 5)),
        night_out_time=float(cfg.get("night_out_time", 2.0)),
        # v4.1
        missing_zone_time=float(cfg.get("missing_zone_time", 10.0)),
    )
    if cfg.get("test_mode"):
        print("Che do test: khong cu dong 30s, ra khoi vung 5s")
    history = AlertHistory()
    recorder = VideoClipRecorder()
    print("Camera AI dang chay. Bam q de dung.")
    print(f"Telegram: {'bat' if has_telegram else 'tat (chua cau hinh)'}")
    print(f"YOLO moi {frame_skip} frame, vung an toan: {zone}")

    # v4: am thanh YAMNet tuy chon, tat mac dinh.
    audio_monitor = None
    if cfg.get("audio_enabled", False):
        try:
            import audio_alert
            audio_monitor = audio_alert.AudioMonitor(
                on_cry=lambda s: print(
                    f"CANH BAO: Phat hien tieng khoc / keu cuu (diem {s:.2f})"),
                threshold=float(cfg.get("audio_threshold", 0.08)))
            if audio_monitor.start():
                print("Am thanh YAMNet: dang nghe")
            else:
                print(f"Am thanh: tat ({audio_monitor.status})")
                audio_monitor = None
        except Exception as e:
            print(f"Am thanh: tat ({e})")

    last_alert_text = {}
    last_alert_photo = {}
    last_escalation_check = 0.0
    last_timer_print = 0.0  # v4.1: in dong ho dem nguoc moi 5 giay

    # v7: watchdog suc khoe he thong (chi camera o ban headless).
    health = None
    if system_health_mod is not None and cfg.get("health_enabled", True):
        health = system_health_mod.HealthMonitor(
            camera_down_seconds=float(
                cfg.get("health_camera_down_seconds", 60.0)),
            cooldown_seconds=float(
                cfg.get("health_cooldown_minutes", 30.0)) * 60.0,
            ping_seconds=float(
                cfg.get("health_ping_hours", 6.0)) * 3600.0,
            telegram_configured=has_telegram)

    def _handle_health_events(events):
        for ev in events or []:
            print(ev.get("text", ""))
            if has_telegram:
                try:
                    import telegram_alert as _ta
                    _ta.send_telegram_message(ev.get("text", ""))
                except Exception:
                    pass

    frame_index = 0
    last_box = None
    fail_count = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            fail_count += 1
            # v7: bao khi camera loi keo dai du 60 giay.
            if health is not None:
                _handle_health_events(
                    health.update("camera", False, time.time()))
            if fail_count > 30:
                print("Mat ket noi camera, dang thu mo lai...")
                cap.release()
                time.sleep(2)
                cap = _open_camera(cam)
                if cap is None:
                    # v7: truoc v7 chi in ra console roi dung (im lang
                    # voi gia dinh). Gio gui canh bao he thong truoc.
                    msg = ("⚠️ CẢNH BÁO HỆ THỐNG: Mất camera, không mở "
                           "lại được! App đã dừng giám sát.")
                    print(msg)
                    if has_telegram:
                        try:
                            import telegram_alert as _ta
                            _ta.send_telegram_message(msg)
                        except Exception:
                            pass
                    break
                fail_count = 0
            time.sleep(0.05)
            continue
        fail_count = 0
        # v7: doc duoc frame tro lai -> camera khoi phuc.
        if health is not None:
            _handle_health_events(
                health.update("camera", True, time.time()))
        frame = cv2.resize(frame, (640, 480))
        if cfg.get("record_video", True):
            recorder.add_frame(frame)
        h_frame, w_frame = frame.shape[:2]
        zx1 = int(w_frame * zone[0])
        zy1 = int(h_frame * zone[1])
        zx2 = int(w_frame * zone[2])
        zy2 = int(h_frame * zone[3])
        now = time.time()
        # v4: ban dem + frame toi thi tang sang truoc khi detect.
        try:
            import numpy as np
            if is_night_time(now, int(cfg.get("night_start", 22)),
                             int(cfg.get("night_end", 5))) and float(np.mean(frame)) < 60:
                frame = enhance_dark_frame(frame)
        except Exception:
            pass

        if should_run_detection(frame_index, frame_skip):
            box = None
            best_area = 0
            results = model(frame,
                            imgsz=int(cfg.get("imgsz", 640)),
                            conf=float(cfg.get("conf", 0.25)),
                            verbose=False)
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
            # v4: nho lai de leo thang cho nguoi thu 2.
            last_alert_text[kind] = text
            last_alert_photo[kind] = last_photo.get("path")

        if box is not None and st["valid_box"]:
            x1, y1, x2, y2 = box
            if st["lying"]:
                status_list.append("TE NGA!")
                if manager.trigger("fall", "CANH BAO: Phat hien te nga!", frame):
                    _after_trigger("fall", "CANH BAO: Phat hien te nga!")
            elif st["fall_seconds"] == 0 and clear_ack_fn:
                clear_ack_fn("fall")
            # v4: nam lau sau te -> bao KHAN (1 lan / su kien) + nguoi thu 2.
            if st.get("urgent_due"):
                status_list.append("KHAN: NAM LAU SAU TE!")
                urgent_text = (f"🚨 KHẨN: Người bị ngã đã nằm yên "
                               f"{int(st['fall_seconds'])} giây mà chưa tự dậy được! "
                               f"Hãy kiểm tra ngay.")
                if manager.trigger("urgent", urgent_text, frame):
                    detector.mark_urgent_sent()
                    _after_trigger("urgent", urgent_text)
                    if has_telegram:
                        import telegram_alert as _ta
                        _ta.send_to_second_chat(
                            urgent_text + "\n(Báo KHẨN - nằm lâu sau té ngã)",
                            last_photo.get("path"), kind="urgent")
            if st["inactive"]:
                status_list.append("KHONG CU DONG LAU!")
                if manager.trigger("inactive", "CANH BAO: Khong cu dong lau!", frame):
                    _after_trigger("inactive", "CANH BAO: Khong cu dong lau!")
            elif st["inactive_seconds"] < 1.0 and clear_ack_fn:
                clear_ack_fn("inactive")

        # v4.1: roi vung phai bao CA KHI khong thay nguoi nua (di khoi
        # khung hinh / di ra khoi phong). Truoc day khoi nay chi chay
        # khi box is not None nen di khoi khung hinh la mat canh bao.
        if st["outside"]:
            if box is not None:
                status_list.append("ROI VUNG AN TOAN!")
                if manager.trigger("zone", "CANH BAO: Roi khoi vung an toan!", frame):
                    _after_trigger("zone", "CANH BAO: Roi khoi vung an toan!")
            else:
                status_list.append("KHONG THAY NGUOI - ROI VUNG AN TOAN!")
                if manager.trigger(
                        "zone",
                        "CANH BAO: Khong thay nguoi trong vung an toan "
                        "(co the da roi khoi phong)!", frame):
                    _after_trigger(
                        "zone",
                        "CANH BAO: Khong thay nguoi trong vung an toan!")
        elif st["outside_seconds"] == 0 and clear_ack_fn:
            clear_ack_fn("zone")
        if not st.get("person_found") and st.get("missing_seconds", 0.0) >= 2.0:
            status_list.append("KHONG THAY NGUOI")

        # v4.1: in dong ho dem nguoc moi 5 giay de thay tinh nang dang chay.
        if now - last_timer_print >= 5.0:
            last_timer_print = now
            print(f"Khong cu dong: {st['inactive_seconds']:.0f}s / "
                  f"{detector.inactivity_time:.0f}s  •  Ngoai vung: "
                  f"{st['outside_seconds']:.0f}s / "
                  f"{st.get('out_time_effective', detector.out_time):.0f}s"
                  + (f"  •  KHONG THAY NGUOI {st.get('missing_seconds', 0.0):.0f}s"
                     if st.get("missing_seconds", 0.0) >= 2.0 else ""))

        if box is not None and st["valid_box"]:
            x1, y1, x2, y2 = box
            color = (0, 0, 255) if status_list else (0, 255, 0)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            cv2.circle(frame, (cx, cy), 5, color, -1)

        # v4: kiem tra leo thang moi 5 giay.
        if now - last_escalation_check >= 5.0:
            last_escalation_check = now
            for _kind, _text in list(last_alert_text.items()):
                if manager.check_escalation(_kind, _text,
                                            last_alert_photo.get(_kind)):
                    print(f"Da leo thang canh bao {_kind} cho nguoi thu 2")

        # v4: ve vung polygon / giuong thay vi chi chu nhat (theo camera).
        poly = list(cam.get("safe_zone_polygon", []))
        if poly and len(poly) >= 3:
            import numpy as np
            pts = np.array([[(int(p[0] * w_frame), int(p[1] * h_frame))]
                            for p in poly], dtype=np.int32)
            cv2.polylines(frame, [pts], True, (0, 255, 0), 2)
        else:
            cv2.rectangle(frame, (zx1, zy1), (zx2, zy2), (0, 255, 0), 2)
        bed = list(cam.get("bed_zone", []))
        if bed and len(bed) == 4 and all(isinstance(v, (int, float)) for v in bed):
            cv2.rectangle(frame, (int(bed[0] * w_frame), int(bed[1] * h_frame)),
                          (int(bed[2] * w_frame), int(bed[3] * h_frame)),
                          (255, 0, 0), 2)
        cv2.putText(frame, "VUNG AN TOAN", (zx1 + 10, zy1 + 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        text = " | ".join(status_list) if status_list else "BINH THUONG"
        color = (0, 0, 255) if status_list else (0, 255, 0)
        cv2.putText(frame, text, (30, 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        cv2.imshow("Camera AI - Giam sat tre em va nguoi gia", frame)
        if cv2.waitKey(1) == ord("q"):
            break

    if audio_monitor is not None:
        try:
            audio_monitor.stop()
        except Exception:
            pass
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
