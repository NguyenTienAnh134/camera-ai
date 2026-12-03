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
# v15: ngang app.py — PersonTracker (moi nguoi 1 DetectorState),
# loc thu vat, canh bao rieng tung nguoi (3 lan / 5 phut / ack
# theo track), tang sang chi tren ban sao detect (khong ghi de
# frame hien thi / luu clip nhu truoc v14).
# v20: gio yen lang nhu app.py v19 — zone / inactive / cry ban
# dem chi ghi Lich su + hoat dong ngay, KHONG gui Telegram; te
# nga / keu cuu / bao KHAN khong bao gio bi tat. Canh bao that
# dem vao ActivityStore (alerts/activity.json) nhu app.py v16;
# cat tia du lieu cu khi khoi dong (v20).
#
# Cai dat Telegram: copy telegram_config.example.py thanh telegram_config.py
# va dien TOKEN / CHAT_ID, hoac dien vao config.json (xem config.example.json).
# Neu chua cau hinh Telegram, app van chay, chi keu bip va luu anh vao alerts/.
"""Headless monitor v4: fall + safe zone + inactivity, Telegram 3x / 5 min, ack."""
import os
import time
from datetime import datetime

import cv2

from camera_ai_core import (
    ALERT_COOLDOWN, ALERT_INTERVAL, ALERT_REPEAT, AlertHistory,
    AlertManager, DetectorState, VideoClipRecorder, enhance_dark_frame,
    is_alert_muted, is_night_time, is_valid_person_box,
    normalize_quiet_mute_kinds, parse_quiet_time,
    should_enhance_dark, should_run_detection,
)

# v20: kho hoat dong ngay (ghi canh bao that + cat tia du lieu cu).
# Thieu module thi main.py van chay nhu cu, chi khong ghi so lieu.
try:
    from activity import ActivityStore
except Exception:
    ActivityStore = None

# v15: theo doi nhieu nguoi + loc thu vat (ngang app.py v14).
# Thieu module thi main.py van chay ban don (1 DetectorState,
# khong loc thu vat) nhu truoc v14.
try:
    import tracker as tracker_mod
except Exception:
    tracker_mod = None
try:
    from fall_detection import ANIMAL_CLASS_IDS, is_animal_overlap
except Exception:
    ANIMAL_CLASS_IDS = (14, 15, 16)
    is_animal_overlap = None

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
           # v14: tang sang ban dem truoc khi detect (mac dinh bat).
           "night_enhance": True,
           # v19/v20: gio yen lang (mac dinh TAT nhu app.py) —
           # zone / inactive / cry ban dem chi ghi Lich su +
           # hoat dong ngay, khong gui Telegram.
           "quiet_hours_enabled": False, "quiet_start": "22:00",
           "quiet_end": "07:00",
           "quiet_mute_kinds": ["zone", "inactive", "cry"],
           # v20: ve sinh du lieu (giong app.py).
           "activity_keep_days": 30, "alert_media_keep_days": 30,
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
    # v20: chuan hoa gio yen lang + so ngay giu du lieu (giong
    # app.py load_config; sai dinh dang thi ve mac dinh).
    try:
        cfg["quiet_hours_enabled"] = bool(cfg.get("quiet_hours_enabled",
                                                  False))
        for _key, _default in (("quiet_start", "22:00"),
                               ("quiet_end", "07:00")):
            _v = str(cfg.get(_key, _default) or _default).strip()
            cfg[_key] = _v if parse_quiet_time(_v) is not None else _default
        cfg["quiet_mute_kinds"] = normalize_quiet_mute_kinds(
            cfg.get("quiet_mute_kinds"))
        for _key in ("activity_keep_days", "alert_media_keep_days"):
            try:
                _n = int(cfg.get(_key, 30))
            except Exception:
                _n = 30
            cfg[_key] = max(1, min(365, _n))
    except Exception:
        pass
    return cfg


def _is_quiet_muted(kind, cfg, now=None):
    """v20: True neu loai canh bao nay bi tat tieng luc nay trong
    main.py (cung ham is_alert_muted + cung config voi app.py).
    now: datetime / timestamp (de test bang dong ho gia);
    None -> thoi diem hien tai. Te nga / keu cuu / bao KHAN
    khong bao gio bi tat (luat cung o camera_ai_core.py)."""
    try:
        return bool(is_alert_muted(
            kind, now=now,
            quiet_enabled=bool((cfg or {}).get("quiet_hours_enabled",
                                               False)),
            quiet_start=str((cfg or {}).get("quiet_start", "22:00")),
            quiet_end=str((cfg or {}).get("quiet_end", "07:00")),
            quiet_mute_kinds=(cfg or {}).get("quiet_mute_kinds")))
    except Exception:
        return False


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

        # v15: sender nhan them track_id de nut ack tren tin chi
        # dung canh bao cua dung nguoi do.
        def sender(text, photo_path, kind, track_id=None):
            telegram_alert.send_alert_async(
                text, photo_path, kind=kind, track_id=track_id)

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
        # v4: leo thang cho nguoi thu 2 (v15: mang theo track_id).
        escalation_sender=(lambda t, p, k, tid=None: telegram_alert.send_to_second_chat(
            f"{t}\n(Lưu ý: đã {cfg.get('escalation_minutes', 5)} phút mà chưa ai xác nhận)",
            p, kind=k, track_id=tid)) if has_telegram else None,
        escalation_minutes=float(cfg.get("escalation_minutes", 5.0)),
    )
    # v15: moi nguoi 1 DetectorState rieng (PersonTracker) — giong
    # app.py v14. Thieu tracker.py thi ve DetectorState don nhu cu.
    _state_kwargs = dict(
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

    def _make_state():
        return DetectorState(**_state_kwargs)

    tracker = None
    detector = None
    if tracker_mod is not None:
        tracker = tracker_mod.PersonTracker(_make_state)
        tracker.update_zone(
            tuple(cam.get("safe_zone", [0.15, 0.20, 0.85, 0.95])),
            list(cam.get("safe_zone_polygon", [])),
            list(cam.get("bed_zone", [])))
    else:
        detector = _make_state()
    if cfg.get("test_mode"):
        print("Che do test: khong cu dong 30s, ra khoi vung 5s")
    history = AlertHistory()
    # v20: kho hoat dong ngay (giong app.py v16) + cat tia du
    # lieu cu khi khoi dong (chi giu activity_keep_days ngay).
    activity = None
    if ActivityStore is not None:
        try:
            activity = ActivityStore()
            _removed = activity.prune(
                int(cfg.get("activity_keep_days", 30)))
            if _removed:
                print(f"Ve sinh du lieu: da xoa {_removed} ngay "
                      f"hoat dong cu.")
        except Exception as e:
            print(f"Khong mo duoc kho hoat dong: {e}")
            activity = None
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
    # v20: gio yen lang — lan ghi lich su gan nhat / (kind,
    # track) de canh bao bi tat tieng khong spam Lich su moi
    # frame (chi ghi 1 lan / 5 phut nhu dot canh bao that).
    _last_quiet_record = {}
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
    last_person_boxes = []  # v15: hop nguoi frame detect gan nhat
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
        # v15: ban dem + frame toi thi tang sang truoc khi detect.
        # CHI tang sang BAN SAO detect_frame — frame goc (hien thi /
        # luu clip / anh canh bao) giu nguyen mau, khong nhu truoc
        # v14 ghi de ca frame hien thi (xem app.py v14).
        detect_frame = frame
        try:
            import numpy as np
            night_now = is_night_time(now, int(cfg.get("night_start", 22)),
                                      int(cfg.get("night_end", 5)))
            if should_enhance_dark(float(np.mean(frame)), night_now,
                                   cfg.get("night_enhance", True)):
                detect_frame = enhance_dark_frame(frame)
        except Exception:
            detect_frame = frame

        if should_run_detection(frame_index, frame_skip):
            person_boxes = []
            animal_boxes = []
            results = model(detect_frame,
                            imgsz=int(cfg.get("imgsz", 640)),
                            conf=float(cfg.get("conf", 0.25)),
                            classes=[0] + list(ANIMAL_CLASS_IDS),
                            verbose=False)
            for r in results:
                for b in r.boxes:
                    cls = int(b.cls[0])
                    x1, y1, x2, y2 = map(int, b.xyxy[0])
                    if not is_valid_person_box(x1, y1, x2, y2):
                        continue
                    if cls == 0:
                        person_boxes.append((x1, y1, x2, y2))
                    elif cls in ANIMAL_CLASS_IDS:
                        animal_boxes.append((x1, y1, x2, y2))
            # v15: bo hop nguoi trung lap nhieu voi hop thu vat
            # (cho/meo nam san bi nhan nham thanh nguoi nam).
            if animal_boxes and is_animal_overlap is not None:
                person_boxes = [pb for pb in person_boxes
                                if not is_animal_overlap(pb, animal_boxes)]
            last_person_boxes = list(person_boxes)
            last_box = (max(person_boxes,
                            key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
                        if person_boxes else None)
        else:
            person_boxes = list(last_person_boxes)
        frame_index += 1
        box = last_box

        # v15: moi nguoi 1 DetectorState rieng (PersonTracker) —
        # giong app.py v14. Thieu tracker.py thi ve DetectorState
        # don nhu cu (track_id=None, hanh vi giong het ban cu).
        if tracker is not None:
            track_results = tracker.update(
                person_boxes, w_frame, h_frame, now)
        else:
            st = detector.update(box, w_frame, h_frame, now)
            track_results = [{"track_id": None, "box": box, "state": st,
                              "state_obj": detector}]
        status_list = []

        def _after_trigger(kind, text, track_id=None):
            video_path = None
            if cfg.get("record_video", True):
                stamp = time.strftime("%Y%m%d_%H%M%S")
                track_suffix = (f"_t{int(track_id)}"
                                if track_id is not None else "")
                video_path = os.path.join(
                    "alerts", f"{kind}{track_suffix}_{stamp}.mp4")
                if not recorder.save_clip(video_path):
                    video_path = None
            history.append(kind, text, photo_path=last_photo.get("path"),
                           video_path=video_path)
            # v20: dem su kien that vao hoat dong ngay (fall / zone /
            # inactive; record_alert tu bo qua loai khac nhu urgent)
            # — giong app.py v16 (chi dem khi dot that su duoc gui).
            if activity is not None:
                try:
                    activity.record_alert(
                        kind, datetime.now().strftime("%Y-%m-%d"),
                        cam.get("name", "Camera 1"))
                except Exception:
                    pass
            if video_path and has_telegram:
                import telegram_alert as _ta
                _ta.send_telegram_video(video_path, caption=text, kind=kind,
                                        track_id=track_id)
            # v4: nho lai de leo thang cho nguoi thu 2.
            # v15: key theo (kind, track_id) de leo thang rieng tung nguoi.
            last_alert_text[(kind, track_id)] = text
            last_alert_photo[(kind, track_id)] = last_photo.get("path")

        def _maybe_trigger(kind, text, frame, track_id=None):
            """v20: gui 1 dot canh bao — nhung neu dang trong gio
            yen lang va kind bi tat tieng thi KHONG goi
            manager.trigger (khong tieu cooldown / khong can ack),
            chi ghi vao Lich su + dem vao hoat dong ngay (1 lan /
            5 phut / (kind, track)) + in dong log, giong app.py
            v19. Te nga / keu cuu / bao KHAN khong bao gio vao
            nhanh tat tieng (luat cung o camera_ai_core.py).
            Tra True neu dot da duoc gui that (de _after_trigger
            chay), False neu khong."""
            if _is_quiet_muted(kind, cfg):
                now_t = time.time()
                key = (kind, track_id)
                if now_t - _last_quiet_record.get(key, 0.0) < ALERT_COOLDOWN:
                    return False
                _last_quiet_record[key] = now_t
                if activity is not None:
                    try:
                        activity.record_alert(
                            kind, datetime.now().strftime("%Y-%m-%d"),
                            cam.get("name", "Camera 1"))
                    except Exception:
                        pass
                history.append(
                    kind, text + " (giờ yên lặng — chưa gửi Telegram)")
                print(f"Da tat tieng canh bao {kind} (gio yen lang): "
                      f"{text}")
                return False
            return manager.trigger(kind, text, frame, track_id=track_id)

        multi = tracker is not None and tracker.active_count > 1
        for tr in track_results:
            st = tr["state"]
            tid = tr["track_id"]
            tbox = tr["box"]
            name = (tracker.person_label(tid)
                    if tracker is not None else "")
            suffix = f" (Người {tid})" if multi and tid is not None else ""
            if tbox is not None and st["valid_box"]:
                if st["lying"]:
                    status_list.append("TE NGA!" + suffix)
                    if _maybe_trigger(
                            "fall", f"CANH BAO: {name}Phat hien te nga!",
                            frame, track_id=tid):
                        _after_trigger(
                            "fall", f"CANH BAO: {name}Phat hien te nga!",
                            tid)
                elif st["fall_seconds"] == 0 and clear_ack_fn:
                    clear_ack_fn("fall", tid)
                # v4: nam lau sau te -> bao KHAN (1 lan / su kien) + nguoi thu 2.
                if st.get("urgent_due"):
                    status_list.append("KHAN: NAM LAU SAU TE!" + suffix)
                    urgent_text = (f"🚨 KHẨN: {name}Người bị ngã đã nằm yên "
                                   f"{int(st['fall_seconds'])} giây mà chưa tự dậy được! "
                                   f"Hãy kiểm tra ngay.")
                    if _maybe_trigger("urgent", urgent_text, frame,
                                       track_id=tid):
                        tr["state_obj"].mark_urgent_sent()
                        _after_trigger("urgent", urgent_text, tid)
                        if has_telegram:
                            import telegram_alert as _ta
                            _ta.send_to_second_chat(
                                urgent_text + "\n(Báo KHẨN - nằm lâu sau té ngã)",
                                last_photo.get("path"), kind="urgent",
                                track_id=tid)
                if st["inactive"]:
                    status_list.append("KHONG CU DONG LAU!" + suffix)
                    if _maybe_trigger(
                            "inactive",
                            f"CANH BAO: {name}Khong cu dong lau!",
                            frame, track_id=tid):
                        _after_trigger(
                            "inactive",
                            f"CANH BAO: {name}Khong cu dong lau!", tid)
                elif st["inactive_seconds"] < 1.0 and clear_ack_fn:
                    clear_ack_fn("inactive", tid)

            # v4.1: roi vung phai bao CA KHI khong thay nguoi nua (di khoi
            # khung hinh / di ra khoi phong). Truoc day khoi nay chi chay
            # khi box is not None nen di khoi khung hinh la mat canh bao.
            if st["outside"]:
                if tbox is not None:
                    status_list.append("ROI VUNG AN TOAN!" + suffix)
                    if _maybe_trigger(
                            "zone",
                            f"CANH BAO: {name}Roi khoi vung an toan!",
                            frame, track_id=tid):
                        _after_trigger(
                            "zone",
                            f"CANH BAO: {name}Roi khoi vung an toan!", tid)
                else:
                    status_list.append("KHONG THAY NGUOI - ROI VUNG AN TOAN!")
                    if _maybe_trigger(
                            "zone",
                            "CANH BAO: Khong thay nguoi trong vung an toan "
                            "(co the da roi khoi phong)!", frame,
                            track_id=tid):
                        _after_trigger(
                            "zone",
                            "CANH BAO: Khong thay nguoi trong vung an toan!",
                            tid)
            elif st["outside_seconds"] == 0 and clear_ack_fn:
                clear_ack_fn("zone", tid)
            if not st.get("person_found") and st.get("missing_seconds", 0.0) >= 2.0:
                if "KHONG THAY NGUOI" not in status_list:
                    status_list.append("KHONG THAY NGUOI")

        # v4.1: in dong ho dem nguoc moi 5 giay de thay tinh nang dang chay.
        # v15: lay so lon nhat giua cac track (track gap nhat).
        if now - last_timer_print >= 5.0:
            last_timer_print = now
            _inact = max((tr["state"].get("inactive_seconds", 0.0)
                          for tr in track_results), default=0.0)
            _out = max((tr["state"].get("outside_seconds", 0.0)
                        for tr in track_results), default=0.0)
            _out_target = max((tr["state"].get(
                "out_time_effective", float(cfg["out_time"]))
                for tr in track_results), default=float(cfg["out_time"]))
            _miss = max((tr["state"].get("missing_seconds", 0.0)
                         for tr in track_results), default=0.0)
            print(f"Khong cu dong: {_inact:.0f}s / "
                  f"{_state_kwargs['inactivity_time']:.0f}s  •  Ngoai vung: "
                  f"{_out:.0f}s / {_out_target:.0f}s"
                  + (f"  •  KHONG THAY NGUOI {_miss:.0f}s"
                     if _miss >= 2.0 else ""))

        for tr in track_results:
            tbox = tr["box"]
            if tbox is None or not tr["state"].get("valid_box"):
                continue
            x1, y1, x2, y2 = tbox
            color = (0, 0, 255) if status_list else (0, 255, 0)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            cv2.circle(frame, (cx, cy), 5, color, -1)
            if multi and tr["track_id"] is not None:
                cv2.putText(frame, f"N{tr['track_id']}", (x1, y1 - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        # v4: kiem tra leo thang moi 5 giay (v15: theo tung track).
        if now - last_escalation_check >= 5.0:
            last_escalation_check = now
            for (_kind, _tid), _text in list(last_alert_text.items()):
                if manager.check_escalation(
                        _kind, _text,
                        last_alert_photo.get((_kind, _tid)),
                        track_id=_tid):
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
