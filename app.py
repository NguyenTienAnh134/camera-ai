# app.py — Camera AI v5 (Windows, Tkinter + CustomTkinter, fallback ttk)
# Giam sat tre em va nguoi gia: te nga + ra khoi vung an toan + khong cu dong.
#
# v4 cai tien so voi v3 (xem RESEARCH.md muc 8-10, TEST_REPORT_v4.md):
# 1. Nam lau sau te = bao KHAN rieng (mac dinh 90 giay), gui ca nguoi thu 2.
# 2. Phat hien tieng khoc / keu cuu bang YAMNet (tuy chon, tat mac dinh,
#    thieu model/mic thi app van chay - xem audio_alert.py).
# 3. Vung an toan dang polygon (bam diem tren video) + che do ban dem
#    (22h-05h: ra khoi vung bao sau 2 giay thay vi 5 giay, tang sang frame).
# 4. Leo thang 2 nguoi Telegram: sau 5 phut khong ai xac nhan thi nhan
#    nguoi thu 2 (second_chat_id); ack tu nguoi nao cung dung canh bao.
# 5. Van toc roi (tam tut nhanh > 120 px/giay) + vung giuong (nam trong
#    vung giuong thi khong bao te nga, chi theo doi khong cu dong).
# Thuong mai v3 giu nguyen: dung thu 7 ngay + ma CAMERA-AI- (license.py).
#
# Chay:  python app.py   (venv da cai requirements.txt, Python 3.11)
import copy
import json
import logging
import os
import queue
import sys
import threading
import time
import webbrowser
from datetime import datetime

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

# --- Import nang: bao ve de app van py_compile / import duoc khi thieu ---
try:
    import cv2
except Exception:
    cv2 = None

try:
    import numpy as np
except Exception:
    np = None

try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None

try:
    from ultralytics import YOLO
except Exception:
    YOLO = None

try:
    import license as license_mod
except Exception:
    license_mod = None

try:
    import telegram_alert
except Exception:
    telegram_alert = None

# v21: huong dan ket noi Telegram tung buoc (thuan tuy, khong can
# Tkinter; wizard UI o cuoi file dung ham trong module nay).
try:
    import telegram_setup as telegram_setup_mod
except Exception:
    telegram_setup_mod = None

try:
    import audio_alert
except Exception:
    audio_alert = None

# v6: logic hieu chinh camera (thuan tuy, khong can Tkinter).
try:
    import calibration as calibration_mod
except Exception:
    calibration_mod = None

# v7: watchdog suc khoe he thong (thuan tuy, khong can Tkinter).
try:
    import system_health as system_health_mod
except Exception:
    system_health_mod = None

# v8: bao cao hanh vi hang ngay (thuan tuy, khong can Tkinter).
try:
    import digest as digest_mod
except Exception:
    digest_mod = None

# v10: nhieu camera USB + RTSP (thuan tuy, khong can Tkinter).
try:
    import cameras as cameras_mod
except Exception:
    cameras_mod = None

# v12: detector ONNX Runtime + Torch chung hop dong .detect()
# (thuan tuy, khong can Tkinter).
try:
    import onnx_detector as onnx_detector_mod
except Exception:
    onnx_detector_mod = None

# v11: phien ban + kiem tra ban moi (thuan tuy, khong can Tkinter).
try:
    import version as version_mod
except Exception:
    version_mod = None

try:
    import updater as updater_mod
except Exception:
    updater_mod = None

# v13: sao luu/khoi phuc cai dat + loc/xuat CSV lich su (thuan tuy,
# khong can Tkinter).
try:
    import settings_backup as settings_backup_mod
except Exception:
    settings_backup_mod = None

try:
    import history_tools as history_tools_mod
except Exception:
    history_tools_mod = None

# v18: khay he thong + khoi dong cung Windows (thuan tuy, khong
# can Tkinter; tray.py tu fallback neu thieu pystray).
try:
    import tray as tray_mod
except Exception:
    tray_mod = None

try:
    import autostart as autostart_mod
except Exception:
    autostart_mod = None

# v14: theo doi nhieu nguoi + loc thu vat (thuan tuy, khong can
# Tkinter). tracker.py giu 1 DetectorState rieng / nguoi;
# fall_detection.py (sau khi go demo vao main()) cho ham
# is_animal_overlap thuan tuy.
try:
    import tracker as tracker_mod
except Exception:
    tracker_mod = None

# v16: theo doi hoat dong + giac ngu hang ngay (thuan tuy, khong
# can Tkinter). activity.py ghi theo phut vao alerts/activity.json
# (du lieu user, khong phai repo) — xem activity.py.
try:
    import activity as activity_mod
except Exception:
    activity_mod = None

try:
    from fall_detection import ANIMAL_CLASS_IDS, is_animal_overlap
except Exception:
    ANIMAL_CLASS_IDS = (14, 15, 16)
    is_animal_overlap = None

# v22: kiem tra chat luong camera + goi y dat camera (thuan tuy,
# khong can Tkinter; camera_quality.py chi can numpy, neu thieu
# thi cac ham do tra None chu khong crash).
try:
    import camera_quality as camera_quality_mod
except Exception:
    camera_quality_mod = None

# v5: lop vo giao dien — CustomTkinter neu co, fallback ttk neu khong.
# app.py khong import customtkinter truc tiep.
import ui_kit

from camera_ai_core import (
    ALERT_COOLDOWN, ALERT_INTERVAL, ALERT_REPEAT, AdaptiveFps,
    AlertHistory, AlertManager, DetectorState, VideoClipRecorder,
    cleanup_old_alert_media, enhance_dark_frame,
    is_alert_muted, is_night_time, is_quiet_hour,
    is_valid_person_box, normalize_quiet_mute_kinds, parse_quiet_time,
    pose_is_lying, should_enhance_dark, should_run_detection,
)

logging.basicConfig(
    filename="app.log", level=logging.INFO, encoding="utf-8",
    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("camera-ai")

try:
    import winsound

    def beep():
        winsound.Beep(1000, 500)
except Exception:
    def beep():
        print("\a")

CONFIG_FILE = "config.json"
# v21: phien ban dinh dang config (de vong sau migrate co chu dich).
# load_config luon dong dau so nay khi doc xong — config cu (v3-v20)
# khong co khoa nay se duoc dong dau 21 sau khi da cung co kieu.
CONFIG_VERSION = 21

DEFAULT_CONFIG = {
    "fall_time": 3.0,
    "out_time": 5.0,
    "inactivity_time": 300.0,
    "frame_skip": 3,
    "alarm_sound": True,
    "record_video": True,
    "theme": "light",
    "safe_zone": [0.15, 0.20, 0.85, 0.95],
    "telegram_token": "",
    "telegram_chat_id": "",
    "license_key": "",
    "first_run_date": "",
    # v13: ngay dung thu CUOI CUNG (first_run_date + 6 ngay), tinh
    # 1 lan luc chay dau (license.ensure_first_run) — hien chinh
    # xac o muc Ban quyen thay vi uoc luong.
    "trial_end_date": "",
    # --- v4 ---
    "long_lying_time": 90.0,
    "escalation_minutes": 5.0,
    "second_chat_id": "",
    "audio_enabled": False,
    "audio_threshold": 0.08,
    # --- v17: nguong rieng khoc / keu cuu + do dai clip am thanh ---
    # Nguong 0,5 la muc bao thu cho softmax YAMNet (diem thuong phan
    # tan); neu khong bao gio kich hoat thi ha xuong 0,1-0,2 (xem
    # TEST_REPORT_v17.md). audio_threshold cu (0,08) chi con la
    # gia tri du phong khi config cu chua co 2 khoa moi.
    "audio_cry_threshold": 0.5,
    "audio_help_threshold": 0.5,
    "audio_clip_seconds": 3,
    "night_start": 22,
    "night_end": 5,
    "night_out_time": 2.0,
    # --- v14: tang sang ban dem (CLAHE) truoc khi detect khi frame
    # toi. Tat thi ban dem van bao nhanh hon (night_out_time) nhung
    # khong tang sang — phong sang san thi khong can tang.
    "night_enhance": True,
    "safe_zone_polygon": [],
    "bed_zone": [],
    # --- v4.1 ---
    # Che do test: bat len thi khong cu dong bao sau 30 giay (thay vi
    # 300 giay mac dinh) va ra khoi vung bao sau 5 giay, de test nhanh
    # ma khong phai doi 5 phut. Tat khi dung that.
    "test_mode": False,
    "missing_zone_time": 10.0,
    # --- v6: hieu nang (NEXT_LOOP.md §3) + hieu chinh camera (§4.1) ---
    # imgsz: kich thuoc anh dua vao YOLO (320 nhanh ~4x so voi 640,
    # 416 o giua). conf: nguong tin cay YOLO (0.05-0.9).
    "imgsz": 640,
    "conf": 0.25,
    # --- v12: backend detector (torch mac dinh; onnx can onnxruntime
    # + file yolov8n.onnx). load_config chuan hoa ve torch/onnx.
    "detector_backend": "torch",
    # calibration: ban hieu chinh do wizard luu (xem calibration.py).
    # calibration_done=False + calibration_skipped=False = lan dau
    # chay app se tu mo wizard (bo qua duoc).
    "calibration": {},
    "calibration_done": False,
    "calibration_skipped": False,
    # --- v7: watchdog suc khoe he thong (xem system_health.py) ---
    # Mat camera / Telegram / mic qua 60 giay moi bao (tranh bao nham
    # vi 1 frame sot); bao lai sau 30 phut neu loi van tiep tuc;
    # ping Telegram moi 6 gio neu khong co tin nao gui thanh cong.
    "health_enabled": True,
    "health_camera_down_seconds": 60.0,
    "health_cooldown_minutes": 30.0,
    "health_ping_hours": 6.0,
    # --- v8: bao cao hanh vi hang ngay qua Telegram ---
    # Gui 1 tin tom tat moi ngay luc digest_hour (mac dinh 21h).
    # last_digest_date: ngay YYYY-MM-DD da gui gan nhat ('' = chua gui).
    "digest_enabled": True,
    "digest_hour": 21,
    "last_digest_date": "",
    # --- v16: bao cao tuan (Chu nhat 21h, dung chung digest_hour
    # va digest_enabled; tat rieng bang weekly_digest_enabled).
    # last_weekly_digest_date: ngay Chu nhat da gui gan nhat.
    "weekly_digest_enabled": True,
    "last_weekly_digest_date": "",
    # --- v10: nhieu camera (USB + RTSP) ---
    # "cameras": None = chua co danh sach -> chuyen tu cau hinh 1
    # camera cu (safe_zone... toan cuc thanh camera 1). Moi camera
    # co ten / loai / nguon / bat-tat / vung an toan / vung giuong
    # rieng (xem cameras.py). Mac dinh 1 camera USB nhu cu.
    "cameras": None,
    # --- v11: kiem tra ban moi (xem updater.py) ---
    # Tu kiem tra 1 lan / ngay (luong rieng, khong chan UI). Chi
    # hien banner dan toi GitHub, KHONG tu tai / tu cai.
    # last_update_check_date: ngay YYYY-MM-DD da kiem tra gan nhat.
    "update_check_enabled": True,
    "last_update_check_date": "",
    # --- v18: luon bat (khay he thong + khoi dong cung Windows) ---
    # minimize_to_tray: dong cua so (nut X) thi an xuong khay he
    # thong thay vi thoat (mac dinh bat); "Thoat" o menu khay moi
    # thoat that. autostart: ghi khoa Run vao Registry de mo may
    # la chay (Windows; mac dinh tat).
    "minimize_to_tray": True,
    "autostart": False,
    # --- v19: gio yen lang (ban dem khong gui Telegram) ---
    # Mac dinh TAT (giu hanh vi cu). Bat len thi trong khung gio
    # (mac dinh 22:00-07:00) cac loai trong quiet_mute_kinds
    # (ra khoi vung / khong cu dong / tieng khoc) KHONG gui
    # Telegram nua — chi ghi vao Lich su + hoat dong ngay de
    # sang hom sau xem lai. Te nga / keu cuu / bao KHAN KHONG
    # BAO GIO bi tat (luat cung o camera_ai_core.py).
    "quiet_hours_enabled": False,
    "quiet_start": "22:00",
    "quiet_end": "07:00",
    "quiet_mute_kinds": ["zone", "inactive", "cry"],
    # --- v20: ve sinh du lieu (giu gon file theo thoi gian) ---
    # activity_keep_days: chi giu du lieu hoat dong 30 ngay gan
    # nhat (cat tia tu dong khi mo app + 1 lan / ngay).
    # alert_media_keep_days: tu xoa anh / clip / ghi am canh bao
    # cu hon 30 ngay (bao hom nay khong bao gio bi xoa).
    # Sua truc tiep trong config.json neu muon doi (1-365 ngay).
    "activity_keep_days": 30,
    "alert_media_keep_days": 30,
    # --- v21: phien ban dinh dang config (xem CONFIG_VERSION o tren) ---
    "config_version": 21,
    # --- v22: chat luong camera + FPS thich ung ---
    # adaptive_fps: may yeu tu tang "YOLO moi N frame" khi FPS
    # thap (< 5) lien tuc 10 giay, giam lai khi FPS hoi phuc
    # (> 12) lien tuc 30 giay. Khong bao gio giam duoi gia tri
    # "YOLO moi N frame" da nhap, toi da 6. Tat thi giu nguyen
    # frame_skip da nhap (hanh vi cu).
    "adaptive_fps": True,
    "fps_low_threshold": 5,
    "fps_high_threshold": 12,
    # --- v23: dinh tuyen canh bao theo camera + checklist lan dau ---
    # setup_done: 4 buoc lan dau (camera mo duoc / Telegram ket noi /
    # ve vung an toan / chay hieu chinh). Tinh tu trang thai that khi
    # co the (Telegram / vung / hieu chinh — xem compute_setup_done);
    # rieng "camera" chi nho duoc khi da mo thanh cong 1 lan.
    # setup_checklist_hidden: user an the checklist bang nut An (hoac
    # tu an khi du 4 buoc); mo lai o muc Cai dat.
    "setup_done": {"camera": False, "telegram": False,
                   "zone": False, "calibration": False},
    "setup_checklist_hidden": False,
}

THEMES = {
    "light": {
        "bg": "#F5F7FA", "card": "#FFFFFF", "text": "#111827",
        "muted": "#6B7280", "input_bg": "#FFFFFF", "list_bg": "#F9FAFB",
        "pill_bg": "#E5E7EB", "ok_bg": "#DCFCE7", "alert_bg": "#FEE2E2",
        # v5: amber (sap bao), info, ban dem (indigo).
        "amber_bg": "#FEF3C7", "amber_text": "#92400E",
        "info_bg": "#DBEAFE", "night_bg": "#4F46E5",
    },
    "dark": {
        "bg": "#111827", "card": "#1F2937", "text": "#F9FAFB",
        "muted": "#9CA3AF", "input_bg": "#374151", "list_bg": "#111827",
        "pill_bg": "#374151", "ok_bg": "#14532D", "alert_bg": "#7F1D1D",
        "amber_bg": "#78350F", "amber_text": "#F59E0B",
        "info_bg": "#1E3A8A", "night_bg": "#818CF8",
    },
}
GREEN = "#16A34A"
GREEN_DARK = "#15803D"
RED = "#DC2626"


def _config_value_ok(value, default):
    """True neu value dung kieu cua default (v21). bool/int phan
    biet ro (bool la lop con cua int trong Python). Chuoi so ("3.0")
    cho khoa so la SAI kieu — ve mac dinh thay vi tu chuyen (config
    sua tay sai kieu khong duoc am tham chap nhan).
    Rieng khoa bool: giu quy uoc cu cua app — bool(x) (chuoi "yes",
    so 1 van thanh True, test v18 khoa lai); chi list / dict /
    None / float moi la sai kieu va ve mac dinh."""
    if isinstance(default, bool):
        return isinstance(value, (bool, int, str))
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(default, str):
        return isinstance(value, str)
    if isinstance(default, list):
        return isinstance(value, list)
    if isinstance(default, dict):
        return isinstance(value, dict)
    return value is None or type(value) is type(default)


def load_config():
    cfg = DEFAULT_CONFIG.copy()
    loaded = {}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except Exception as e:
            log.warning("Khong doc duoc config.json, dung mac dinh: %s", e)
    # Hop nhat: thieu khoa moi thi them mac dinh, zone phai du 4 so.
    for k, v in DEFAULT_CONFIG.items():
        if k not in cfg:
            cfg[k] = v
    # v21: cung co kieu du lieu — config cu / sua tay sai kieu
    # (chuoi cho khoa so, so cho khoa bool, chuoi cho khoa list...)
    # thi ve mac dinh + ghi log canh bao, KHONG BAO GIO crash vi
    # config hong. Chay truoc cac buoc chuan hoa ben duoi (no chi
    # xu ly gia tri hop le / kep khoang).
    for k, v in list(DEFAULT_CONFIG.items()):
        if k in ("cameras", "config_version"):
            continue  # cameras: None/list do normalize_cameras xu ly;
            # config_version: dong dau o cuoi ham.
        if k not in cfg or _config_value_ok(cfg[k], v):
            continue
        log.warning("Config sai kieu: %s=%r, dung mac dinh %r", k, cfg[k], v)
        cfg[k] = copy.deepcopy(v)
    # v21: cameras chi nhan None (chuyen tu 1 camera cu) hoac list;
    # kieu khac (chuoi/dict...) thi ve None de normalize xu ly.
    if cfg.get("cameras") is not None and not isinstance(
            cfg.get("cameras"), list):
        log.warning("Config sai kieu: cameras=%r, dung mac dinh None",
                    cfg.get("cameras"))
        cfg["cameras"] = None
    # v17: config cu chi co audio_threshold -> dung no lam nguong
    # moi cho ca khoc va keu cuu (giu cach chinh cua user).
    if isinstance(loaded, dict):
        if ("audio_cry_threshold" not in loaded
                and "audio_threshold" in loaded):
            cfg["audio_cry_threshold"] = cfg["audio_threshold"]
        if ("audio_help_threshold" not in loaded
                and "audio_threshold" in loaded):
            cfg["audio_help_threshold"] = cfg["audio_threshold"]
    try:
        z = [float(x) for x in cfg.get("safe_zone", [])]
        cfg["safe_zone"] = z if len(z) == 4 else list(DEFAULT_CONFIG["safe_zone"])
    except Exception:
        cfg["safe_zone"] = list(DEFAULT_CONFIG["safe_zone"])
    # v4: polygon vung an toan / vung giuong - chi giu diem hop le 0-1.
    for key in ("safe_zone_polygon", "bed_zone"):
        try:
            pts = cfg.get(key) or []
            if key == "bed_zone" and len(pts) == 4 and all(
                    isinstance(v, (int, float)) for v in pts):
                cfg[key] = [float(v) for v in pts]  # vung giuong dang chu nhat
                continue
            clean = []
            for p in pts:
                x, y = float(p[0]), float(p[1])
                clean.append([max(0.0, min(1.0, x)), max(0.0, min(1.0, y))])
            cfg[key] = clean if len(clean) >= 3 else []
        except Exception:
            cfg[key] = []
    for key, default in (("long_lying_time", 90.0), ("escalation_minutes", 5.0),
                         ("audio_threshold", 0.08), ("night_out_time", 2.0)):
        try:
            cfg[key] = float(cfg.get(key, default))
        except Exception:
            cfg[key] = default
    # v17: nguong am thanh moi (0,01-1) + do dai clip (1-10 giay).
    for key, default in (("audio_cry_threshold", 0.5),
                         ("audio_help_threshold", 0.5)):
        try:
            cfg[key] = max(0.01, min(1.0, float(cfg.get(key, default))))
        except Exception:
            cfg[key] = default
    try:
        cfg["audio_clip_seconds"] = max(
            1, min(10, int(cfg.get("audio_clip_seconds", 3))))
    except Exception:
        cfg["audio_clip_seconds"] = 3
    for key, default in (("night_start", 22), ("night_end", 5)):
        try:
            cfg[key] = int(cfg.get(key, default)) % 24
        except Exception:
            cfg[key] = default
    # v14: tang sang ban dem — tat thi khong bao gio tang sang.
    cfg["night_enhance"] = bool(cfg.get("night_enhance", True))
    cfg["audio_enabled"] = bool(cfg.get("audio_enabled", False))
    cfg["second_chat_id"] = str(cfg.get("second_chat_id") or "")
    cfg["test_mode"] = bool(cfg.get("test_mode", False))
    try:
        cfg["missing_zone_time"] = float(cfg.get("missing_zone_time", 10.0))
    except Exception:
        cfg["missing_zone_time"] = 10.0
    # v6: imgsz/conf + hieu chinh (chi giu gia tri hop le).
    try:
        imgsz = int(cfg.get("imgsz", 640))
        cfg["imgsz"] = imgsz if imgsz in (320, 416, 640) else 640
    except Exception:
        cfg["imgsz"] = 640
    try:
        conf = float(cfg.get("conf", 0.25))
        cfg["conf"] = max(0.05, min(0.9, conf))
    except Exception:
        cfg["conf"] = 0.25
    # v12: backend detector — chi giu 'torch'/'onnx' (mac dinh torch).
    if onnx_detector_mod is not None:
        cfg["detector_backend"] = onnx_detector_mod.normalize_backend(
            cfg.get("detector_backend", "torch"))
    else:
        _be = str(cfg.get("detector_backend", "torch") or "torch").strip().lower()
        cfg["detector_backend"] = _be if _be in ("torch", "onnx") else "torch"
    if not isinstance(cfg.get("calibration"), dict):
        cfg["calibration"] = {}
    cfg["calibration_done"] = bool(cfg.get("calibration_done", False))
    cfg["calibration_skipped"] = bool(cfg.get("calibration_skipped", False))
    # v7: watchdog - chi giu gia tri hop le.
    cfg["health_enabled"] = bool(cfg.get("health_enabled", True))
    for key, default, lo, hi in (
            ("health_camera_down_seconds", 60.0, 10.0, 600.0),
            ("health_cooldown_minutes", 30.0, 5.0, 240.0),
            ("health_ping_hours", 6.0, 1.0, 24.0)):
        try:
            v = float(cfg.get(key, default))
            cfg[key] = max(lo, min(hi, v))
        except Exception:
            cfg[key] = default
    # v8: bao cao ngay - chi giu gia tri hop le.
    cfg["digest_enabled"] = bool(cfg.get("digest_enabled", True))
    try:
        cfg["digest_hour"] = max(0, min(23, int(cfg.get("digest_hour", 21))))
    except Exception:
        cfg["digest_hour"] = 21
    cfg["last_digest_date"] = str(cfg.get("last_digest_date") or "")
    # v16: bao cao tuan — tat rieng neu user chi muon bao cao ngay.
    cfg["weekly_digest_enabled"] = bool(
        cfg.get("weekly_digest_enabled", True))
    cfg["last_weekly_digest_date"] = str(
        cfg.get("last_weekly_digest_date") or "")
    # v11: kiem tra ban moi - chi giu gia tri hop le.
    cfg["update_check_enabled"] = bool(cfg.get("update_check_enabled", True))
    cfg["last_update_check_date"] = str(cfg.get("last_update_check_date") or "")
    # v18: luon bat — gia tri nao khong phai bool thi ve mac dinh.
    cfg["minimize_to_tray"] = bool(cfg.get("minimize_to_tray", True))
    cfg["autostart"] = bool(cfg.get("autostart", False))
    # v19: gio yen lang — gio sai dinh dang thi ve mac dinh
    # (22:00-07:00); danh sach tat tieng luon loc bo fall/help/
    # urgent (luat cung, khong tat duoc du config co ghi).
    cfg["quiet_hours_enabled"] = bool(cfg.get("quiet_hours_enabled", False))
    for _key, _default in (("quiet_start", "22:00"),
                           ("quiet_end", "07:00")):
        _v = str(cfg.get(_key, _default) or _default).strip()
        cfg[_key] = _v if parse_quiet_time(_v) is not None else _default
    cfg["quiet_mute_kinds"] = normalize_quiet_mute_kinds(
        cfg.get("quiet_mute_kinds"))
    # v20: ve sinh du lieu — so ngay giu lai (1-365, sai thi ve 30).
    for _key in ("activity_keep_days", "alert_media_keep_days"):
        try:
            _v = int(cfg.get(_key, 30))
        except Exception:
            _v = 30
        cfg[_key] = max(1, min(365, _v))
    # v22: FPS thich ung — nguong thap 1-30, nguong cao phai lon
    # hon nguong thap (toi da 60); sai thi ve mac dinh.
    cfg["adaptive_fps"] = bool(cfg.get("adaptive_fps", True))
    try:
        _lo = int(cfg.get("fps_low_threshold", 5))
    except Exception:
        _lo = 5
    cfg["fps_low_threshold"] = max(1, min(30, _lo))
    try:
        _hi = int(cfg.get("fps_high_threshold", 12))
    except Exception:
        _hi = 12
    cfg["fps_high_threshold"] = max(
        cfg["fps_low_threshold"] + 1, min(60, _hi))
    # v23: checklist lan dau — setup_done du 4 khoa bool (config
    # cu khong co thi ve False het, roi tinh lai tu trang thai
    # that o _refresh_setup_checklist); hidden la bool.
    cfg["setup_done"] = normalize_setup_done(cfg.get("setup_done"))
    cfg["setup_checklist_hidden"] = bool(
        cfg.get("setup_checklist_hidden", False))
    # v10: nhieu camera — chuan hoa danh sach (muc loi thi bo qua,
    # khong co danh sach thi chuyen tu cau hinh 1 camera cu).
    if cameras_mod is not None:
        cfg["cameras"] = cameras_mod.normalize_cameras(
            cfg.get("cameras"), cfg)
    else:
        cfg["cameras"] = [{
            "name": "Camera 1", "type": "usb", "source": 0,
            "enabled": True, "safe_zone": list(cfg["safe_zone"]),
            "safe_zone_polygon": list(cfg.get("safe_zone_polygon", [])),
            "bed_zone": list(cfg.get("bed_zone", [])),
            "telegram_chat_id": "",
        }]
    if license_mod is not None:
        cfg, _changed = license_mod.ensure_first_run(cfg)
    # v21: dong dau phien ban config hien tai (config cu khong co
    # khoa nay se duoc dong dau 21 — vong sau co the migrate theo
    # so nay thay vi doan theo khoa nao con/thieu).
    cfg["config_version"] = CONFIG_VERSION
    return cfg


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


# ---------- v23: checklist lan dau (bat dau su dung) ----------
# 4 buoc: (1) mo camera thanh cong, (2) ket noi Telegram,
# (3) ve vung an toan, (4) chay hieu chinh camera. Tinh tu trang
# thai that khi co the (Telegram / vung / hieu chinh); rieng buoc
# camera chi nho duoc qua co da mo thanh cong 1 lan (luu san vao
# config["setup_done"]["camera"]).
SETUP_STEPS = ("camera", "telegram", "zone", "calibration")
SETUP_STEP_LABELS = {
    "camera": "1. Mở camera thành công",
    "telegram": "2. Kết nối Telegram",
    "zone": "3. Vẽ vùng an toàn",
    "calibration": "4. Chạy hiệu chỉnh camera",
}


def normalize_setup_done(value):
    """Chuan hoa dict setup_done: du 4 khoa bool, sai/thieu -> False.
    Ham thuan tuy, test duoc headless."""
    out = {k: False for k in SETUP_STEPS}
    if isinstance(value, dict):
        for k in SETUP_STEPS:
            out[k] = bool(value.get(k, False))
    return out


def compute_setup_done(config, camera=None):
    """Tinh 4 buoc checklist tu trang thai that (v23, thuan tuy):
    - camera: chi doc co da luu (mo thanh cong 1 lan).
    - telegram: da co token + chat_id.
    - zone: vung cua camera khac mac dinh, hoac co polygon / vung
      giuong (tinh ca khoa toan cuc de tuong thich camera 1 cu).
    - calibration: da chay wizard hieu chinh xong (bo qua khong
      tinh — user an the bang nut An neu khong muon chay)."""
    cfg = config or {}
    done = normalize_setup_done(cfg.get("setup_done"))
    done["telegram"] = bool(cfg.get("telegram_token")
                            and cfg.get("telegram_chat_id"))
    cam = camera or {}
    zone = cam.get("safe_zone", cfg.get("safe_zone", []))
    try:
        zone = [float(x) for x in zone]
    except Exception:
        zone = []
    default_zone = list(DEFAULT_CONFIG["safe_zone"])
    done["zone"] = bool(
        (zone and zone != default_zone)
        or cam.get("safe_zone_polygon") or cfg.get("safe_zone_polygon")
        or cam.get("bed_zone") or cfg.get("bed_zone"))
    done["calibration"] = bool(cfg.get("calibration_done", False))
    return done


def _asset_path(name):
    """Duong dan file trong thu muc assets/ (icon, anh wizard).
    Chay tu source: canh app.py. Chay .exe PyInstaller: trong
    sys._MEIPASS (assets duoc gom vao datas — xem CameraAI.spec).
    Tra ve duong dan du khong ton tai (nguoi goi tu kiem tra)."""
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "assets", name)


class CameraApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Camera AI  -  Giam sat tre em va nguoi gia")
        # v13: icon cua so (taskbar/title bar) tu assets/icon.ico,
        # thieu file thi bo qua, khong bao gio crash app.
        self._icon_photo = None
        self._set_window_icon()
        # v7.1: cua so vua man hinh. v6 dung 1280x800 co dinh, cao hon
        # man hinh 1366x768 cua user nen phan duoi bi cat. Tinh theo
        # kich thuoc man hinh that, van giu 1280x780 o man hinh lon.
        _sw = self.root.winfo_screenwidth()
        _sh = self.root.winfo_screenheight()
        _w = min(1280, max(800, _sw - 40))
        _h = min(780, max(600, _sh - 80))
        self.root.geometry(f"{_w}x{_h}")
        self.root.minsize(min(1100, _w), min(700, _h))
        self.config = load_config()
        # v12: ghi ro backend + kich thuoc detect ngay khi mo app de
        # bao cao test tren Windows khong nham lan (Torch hay ONNX,
        # imgsz bao nhieu). Ghi vao app.log lan nao mo app cung co.
        log.info("Khoi dong Camera AI — detector_backend=%s imgsz=%s "
                 "conf=%s frame_skip=%s",
                 self.config.get("detector_backend"),
                 self.config.get("imgsz"), self.config.get("conf"),
                 self.config.get("frame_skip"))
        try:
            save_config(self.config)  # luu first_run_date lan dau chay
        except Exception:
            pass
        self.theme_name = self.config.get("theme", "light")
        if self.theme_name not in THEMES:
            self.theme_name = "light"
        self.theme = THEMES[self.theme_name]

        self.running = False
        # v23: checklist lan dau — _camera_opened_once: luong worker
        # dat True khi mo camera thanh cong lan dau (luong UI doc
        # o _refresh_setup_checklist); _last_setup_check: moc 1 giay
        # cua _poll_display; _setup_card*: the checklist o dau cot
        # phai (+ anchor de pack lai dung vi tri sau khi an).
        self._camera_opened_once = False
        self._last_setup_check = 0.0
        self._setup_card = None
        self._setup_card_visible = False
        self._setup_force_show = False
        self._setup_row_vars = {}
        self._setup_card_anchor = None
        # v18: khay he thong — _tray: TrayController (None neu chua
        # tao / thieu pystray); _tray_hidden: cua so dang an xuong
        # khay; _quitting: dang thoat that (menu khay "Thoat");
        # _restore_win: cua so khoi phuc Tkinter khi thieu pystray.
        self._tray = None
        self._tray_hidden = False
        self._quitting = False
        self._restore_win = None
        self.cap = None
        self.model = None
        self.pose = None
        self.worker = None
        self.frame_queue = queue.Queue(maxsize=2)
        self.photo = None
        self.canvas_w, self.canvas_h = 640, 480
        self.last_frame = None
        self.last_status = "Chua chay"
        self.fps = 0.0
        self.detector = None
        self.manager = None
        # v14: theo doi nhieu nguoi (1 DetectorState / nguoi) thay
        # cho detector don toan cuc. self.detector van giu state
        # cua track lon nhat (nguoi gan camera nhat) de code cu
        # (_trigger_urgent fallback) van chay.
        self.tracker = None
        # v14: frame vua roi co duoc tang sang ban dem khong (hien
        # chi bao o the Trang thai); _last_animal_log chong spam
        # log khi loc thu vat (ghi toi da 1 lan / 10 giay).
        self._night_enhanced = False
        self._last_animal_log = 0.0
        self.history = AlertHistory()
        self.recorder = VideoClipRecorder()
        self._last_photo_path = None
        self._drag_start = None
        self._drag_current = None
        # v10: nhieu camera — danh sach tu config (da chuan hoa o
        # load_config, mac dinh 1 camera USB nhu cu). Moi camera co
        # trang thai rieng (detector/manager/dong ho) trong
        # _cam_states; chi camera dang chon moi giam sat truc tiep.
        self.cameras = list(self.config.get("cameras") or [])
        if not self.cameras:
            self.cameras = [cameras_mod.migrate_legacy_config(self.config)
                            if cameras_mod is not None else {
                                "name": "Camera 1", "type": "usb",
                                "source": 0, "enabled": True,
                                "safe_zone": list(self.config["safe_zone"]),
                                "safe_zone_polygon": list(
                                    self.config.get("safe_zone_polygon", [])),
                                "bed_zone": list(
                                    self.config.get("bed_zone", [])),
                            }]
        self._cam_index = 0
        self._cam_states = {}
        self._source = None       # CameraSource cua camera dang chon
        self._cam_bar = None
        self._cam_buttons = {}
        # Vung dang ve = vung cua camera dang chon (khong phai khoa
        # toan cuc nua — khoa toan cuc chi la ban sao cua camera 1).
        self._zone = tuple(self._selected_camera().get(
            "safe_zone", list(DEFAULT_CONFIG["safe_zone"])))
        # v4: che do ve - "rect" (keo chu nhat, mac dinh), "polygon"
        # (bam tung diem), "bed" (keo chu nhat vung giuong).
        self._draw_mode = "rect"
        self._polygon_points = [tuple(p) for p in
                                self._selected_camera().get(
                                    "safe_zone_polygon", [])]
        self._bed_zone = list(self._selected_camera().get("bed_zone", []))
        self._audio_monitor = None
        self.audio_text = tk.StringVar(value="Âm thanh: tắt")
        # v17: dong ho muc on (cap nhat 1 lan / giay tu _poll_display).
        self.audio_level_text = tk.StringVar(value="")
        self._audio_bar = None
        self._last_audio_level_update = 0.0
        self.night_text = tk.StringVar(value="")
        self._last_alert_text = {}
        self._last_alert_photo = {}
        # v15: _last_alert_text/_last_alert_photo key theo
        # (kind, track_id) de leo thang rieng tung nguoi.
        # v15: tap track id da thay (de xoa trang thai canh bao cua
        # track da bien mat khoi khung hinh lau).
        self._seen_track_ids = set()
        self._last_escalation_check = 0.0
        self.status_text = tk.StringVar(value="Chua chay")
        self.fps_text = tk.StringVar(value="FPS: --")
        # v4.1: dong ho dem nguoc truc tiep (nguoi dung thay dong ho
        # chay thi biet tinh nang dang hoat dong, khong phai "chet").
        self.timers_text = tk.StringVar(
            value="Không cử động: 0s  •  Ngoài vùng: 0s")
        self._last_timers = None
        self._eff_inactivity = 300.0
        self._eff_out = 5.0
        self.license_text = tk.StringVar(value="")
        # v13: ngay het dung thu chinh xac (hien o muc Ban quyen).
        self.trial_end_text = tk.StringVar(value="")
        # v13: lich su dang hien sau khi loc (bam doi mo anh/clip
        # theo danh sach nay, khong phai recent(20) tho).
        self._history_filter = "all"
        self._history_visible = []
        # v11: hien phien ban o header (canh pill dung thu).
        self.version_text = tk.StringVar(
            value="v" + (version_mod.VERSION if version_mod is not None else "?"))
        # --- v5 ---
        self.telegram_text = tk.StringVar(value="Telegram: ○ Chưa kết nối")
        self.night_badge_text = tk.StringVar(value="")
        self._sections = {}       # the thu gon: title -> (body, nut, mo?)
        self._chips = {}          # chip dem nguoc: key -> (frame, label, bar, nhan)
        self._draw_segmented = None
        self._hint_visible = True
        # Nhat ky o cua so rieng: log_box=None cho toi khi mo cua so,
        # log van ghi vao bo dem _log_lines.
        self.log_box = None
        self._log_lines = []
        self._log_window = None
        self.alarm_var = tk.BooleanVar(value=bool(self.config.get("alarm_sound", True)))
        self.record_var = tk.BooleanVar(value=bool(self.config.get("record_video", True)))
        # v6: wizard hieu chinh camera (None khi khong mo).
        self._wiz = None
        # v7: watchdog suc khoe he thong (None neu thieu module).
        self.health = None
        self.health_text = tk.StringVar(value="Sức khỏe hệ thống: ○ Chưa kiểm tra")
        # v12: detector dang chay (Torch/ONNX) + backend thuc te.
        self.person_detector = None
        self._detector_backend_actual = "—"
        self.detector_text = tk.StringVar(value="Detector: ○ Chưa chạy")
        self._bench_running = False
        self.btn_bench = None
        # v22: FPS thich ung + goi y dat camera + kiem tra chat
        # luong. _adaptive_fps tao moi khi bat dau giam sat (theo
        # frame_skip cau hinh luc do); _placement_tracker giu
        # trang thai 1 phien (reset o start()).
        self._adaptive_fps = None
        self._effective_frame_skip = int(self.config.get("frame_skip", 3))
        self._placement_tracker = (
            camera_quality_mod.PlacementHintTracker()
            if camera_quality_mod is not None else None)
        self._placement_hint = None
        self._placement_hint_displayed = None
        self._placement_hint_label = None
        self._last_person_box = None
        self._quality_running = False
        self.btn_quality = None
        self._last_health_check = 0.0
        self._health_banner_visible = False
        self._make_health_monitor()
        # v8: bao cao ngay (gui 1 lan / ngay, 1 tin duy nhat).
        self._digest_sending = False
        self._last_digest_check = 0.0
        self.btn_digest = None
        self.btn_digest_ctrl = None
        self._digest_buttons = []
        # v16: theo doi hoat dong + giac ngu (file alerts/activity.json,
        # du lieu user — khong phai repo). None neu thieu module.
        self.activity = (activity_mod.ActivityStore()
                         if activity_mod is not None else None)
        # Phut wall-clock da ghi gan nhat + mau hoat dong moi nhat
        # (worker loop cap nhat moi frame, chi ghi khi sang phut moi).
        self._activity_minute = None
        self._activity_sample = None
        self._dashboard_last_refresh = 0.0
        self.dash_alerts_text = tk.StringVar(
            value="⚠️ Chưa có dữ liệu hôm nay")
        self.dash_active_text = tk.StringVar(value="—")
        self.dash_inactive_text = tk.StringVar(value="—")
        self.dash_absent_text = tk.StringVar(value="—")
        self.dash_sleep_text = tk.StringVar(
            value="😴 Ngủ đêm qua: chưa có dữ liệu")
        self.dash_uptime_text = tk.StringVar(
            value="⏱️ Giám sát hôm nay: —")
        self._dash_bars = {}
        self.btn_weekly_digest = None
        # v11: kiem tra ban moi (1 lan / ngay, luong rieng).
        self._update_checking = False
        self._update_latest = None
        self._update_banner_visible = False
        # v19: gio yen lang — lan ghi lich su gan nhat / (kind,
        # track_id) de canh bao bi tat tieng khong spam Lich su
        # moi frame (chi ghi 1 lan / 5 phut nhu dot canh bao
        # that); banner nhac dung thu sap het.
        self._last_quiet_record = {}
        self._trial_banner_visible = False
        # v20: ve sinh du lieu — ngay da chay cat tia gan nhat
        # (de chay lai 1 lan / ngay trong _poll_display).
        self._last_hygiene_date = ""
        self.data_hygiene_text = None
        os.makedirs("alerts", exist_ok=True)
        self._style()
        self.build_ui()
        # v9: video cao vua cua so (xem _fit_video_height). Resize cua
        # so chi goi after_idle (gom nhieu su kien keo cua so thanh
        # 1 lan tinh) de tranh tinh lai lien tuc khi keo.
        self.root.bind("<Configure>",
                       lambda e: self.root.after_idle(self._fit_video_height))
        self.root.after_idle(self._fit_video_height)
        self._apply_theme()
        self._update_license_label()
        # v16: hien ngay so lieu hom nay (tu lan chay truoc) ngay khi
        # mo app, khong doi toi phut giam sat dau tien.
        try:
            self._refresh_dashboard()
        except Exception:
            pass
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(30, self._poll_display)
        # v11: kiem tra ban moi 1 lan / ngay, bat dau sau 5 giay
        # (luong rieng, khong chan UI — xem _auto_update_check).
        self.root.after(5000, self._auto_update_check)
        # v20: ve sinh du lieu 1 lan khi mo app (luong rieng,
        # khong chan UI) + 1 lan / ngay trong _poll_display.
        self._start_data_hygiene()
        try:
            self._update_data_hygiene_note()
        except Exception:
            pass
        # v7.1: KHONG tu mo wizard hieu chinh nua (v6: after(600) mo
        # cua so 720x640 che mat cua so chinh, user tuong khong co
        # nut mo camera). Thay bang nhac nho mau vang o the Dieu
        # khien (xem build_ui) — user tu bam khi muon.

    # ---------- Giao dien v5 (CustomTkinter + fallback ttk) ----------
    def _style(self):
        self.style = ttk.Style()
        # Chi dung theme clam khi khong co CustomTkinter; khi co CTk thi
        # CTk tu quan ly theme, ttk chi con dung cho vai khung phu.
        if not ui_kit.HAS_CTK:
            try:
                self.style.theme_use("clam")
            except Exception:
                pass

    def _apply_theme(self):
        # v5: doi ca appearance mode cua CustomTkinter (neu co).
        ui_kit.apply_theme(self.theme_name)
        t = self.theme
        self.root.configure(bg=t["bg"])
        s = self.style
        s.configure("TFrame", background=t["bg"])
        s.configure("Card.TFrame", background=t["card"])
        s.configure("TLabel", background=t["bg"], foreground=t["text"],
                    font=("Segoe UI", 11))
        s.configure("Card.TLabel", background=t["card"], foreground=t["text"],
                    font=("Segoe UI", 11))
        s.configure("Muted.TLabel", background=t["card"], foreground=t["muted"],
                    font=("Segoe UI", 10))
        s.configure("Title.TLabel", background=t["bg"], foreground=t["text"],
                    font=("Segoe UI", 18, "bold"))
        s.configure("Sub.TLabel", background=t["bg"], foreground=t["muted"],
                    font=("Segoe UI", 10))
        s.configure("Section.TLabel", background=t["card"], foreground=t["text"],
                    font=("Segoe UI", 12, "bold"))
        s.configure("TEntry", padding=6)
        s.configure("TButton", padding=8, font=("Segoe UI", 11))
        s.configure("TCheckbutton", background=t["card"], foreground=t["text"],
                    font=("Segoe UI", 11))
        try:
            s.configure("Selected.TButton", background=ui_kit.BLUE,
                        foreground="white")
        except Exception:
            pass
        self.canvas.configure(bg="black")
        # v5: log_box chi ton tai khi mo cua so Nhat ky (xem _open_log_window).
        if getattr(self, "log_box", None) is not None:
            ui_kit.style_textbox(self.log_box, t["list_bg"], t["text"])
        self.history_list.configure(bg=t["list_bg"], fg=t["text"])
        self.status_pill.configure(bg=t["pill_bg"], fg=t["text"])
        self.license_pill.configure(bg=t["pill_bg"], fg=t["text"])
        self.version_label.configure(bg=t["pill_bg"], fg=t["text"])
        self._refresh_status_pill()

    def _toggle_theme(self):
        self.theme_name = "dark" if self.theme_name == "light" else "light"
        self.theme = THEMES[self.theme_name]
        self.config["theme"] = self.theme_name
        try:
            save_config(self.config)
        except Exception:
            pass
        self._apply_theme()
        self.theme_btn.configure(
            text="🌙 Giao diện: Tối" if self.theme_name == "dark" else "☀️ Giao diện: Sáng")

    def _card(self, parent):
        # v5: the bo tron 12 px (CTk) hoac the ttk cu (fallback).
        # Khong padding san: con truc tiep trong the tu pack padx=12.
        return ui_kit.make_card(parent)

    def _entry_row(self, parent, label, value, show=None):
        # v5: nhan 11 pt, o nhap cao 36 px. Token van show="*".
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", padx=12, pady=3)
        ui_kit.make_label(row, text=label, kind="body", width=18).pack(side="left")
        e = ui_kit.make_entry(row, show=show)
        e.insert(0, value)
        e.pack(side="left", fill="x", expand=True, padx=(8, 0))
        return e

    def build_ui(self):
        """Bo cuc v5 (xem UI_PLAN_v5.md muc 4.1):
        Header 56 px -> video trai (co gian) + cot phai 360 px cuon duoc
        -> lich su duoi video -> nut Xem nhat ky (nhat ky o cua so rieng).
        Giu nguyen moi widget self.* , StringVar va callback cu.
        """
        main = ttk.Frame(self.root, padding=14)
        main.pack(fill="both", expand=True)

        # ----- Header: ten app + pill ban dem + pill dung thu + nut theme -----
        header = ttk.Frame(main)
        header.pack(fill="x", pady=(0, 10))
        # v13: icon app nho canh tieu de (chi khi doc duoc assets/icon.png).
        self._header_icon = self._load_header_icon()
        if self._header_icon is not None:
            tk.Label(header, image=self._header_icon).pack(
                side="left", padx=(0, 4))
        ui_kit.make_label(header, text="Camera AI", kind="title").pack(side="left")
        ui_kit.make_label(
            header, text="  Giám sát trẻ em và người già  •  Video chỉ xử lý trên máy",
            kind="sub").pack(side="left", pady=6)
        self.license_pill = tk.Label(header, textvariable=self.license_text,
                                     font=("Segoe UI", 10, "bold"), padx=10, pady=5)
        self.license_pill.pack(side="right", padx=(8, 0))
        # v11: hien phien ban canh pill dung thu (vd "v11.0.0").
        self.version_label = tk.Label(header, textvariable=self.version_text,
                                      font=("Segoe UI", 10, "bold"), padx=8, pady=5)
        self.version_label.pack(side="right", padx=(8, 0))
        self.theme_btn = ui_kit.make_button(
            header, text="🌙 Giao diện: Tối" if self.theme_name == "dark" else "☀️ Giao diện: Sáng",
            kind="secondary", command=self._toggle_theme, height=36)
        self.theme_btn.pack(side="right")
        # Badge ban dem (chi hien 22h-05h, cap nhat o _update_chips).
        self.night_badge = tk.Label(header, textvariable=self.night_badge_text,
                                    font=("Segoe UI", 11, "bold"), padx=10, pady=5,
                                    bg=ui_kit.INDIGO, fg="white")
        self.night_badge.pack(side="right", padx=(8, 0))

        body = ttk.Frame(main)
        body.pack(fill="both", expand=True)

        # ----- Cot trai: video + pill trang thai + 3 chip dem nguoc + lich su -----
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        self._left_frame = left

        # v7: banner do loi he thong (an mac dinh, chi hien khi watchdog
        # da bao loi - de loi khong bi giau trong log).
        self.health_banner = tk.Label(
            left, text="", font=("Segoe UI", 12, "bold"),
            bg=RED, fg="white", padx=10, pady=8, wraplength=700,
            justify="left")
        # v11: banner vang bao co ban moi (an mac dinh). Bam vao thi
        # mo trang GitHub tren trinh duyet; app KHONG tu tai / tu cai.
        self.update_banner = tk.Label(
            left, text="", font=("Segoe UI", 12, "bold"),
            bg=ui_kit.AMBER_BG, fg=ui_kit.AMBER_TEXT, padx=10, pady=8,
            wraplength=700, justify="left", cursor="hand2")
        self.update_banner.bind("<Button-1>", lambda e: self._open_update_page())
        # v19: banner vang nhac dung thu sap het / da het han (an
        # mac dinh). La Frame (chu + nut) chu khong phai Label don
        # nhu 2 banner tren — nut "Nhap ma ban quyen" mo muc Ban
        # quyen va dua con tro vao o nhap ma. wraplength mac dinh
        # 480 (khong phai 700): _fit_banner_wraps se dat lai theo
        # chieu rong that cua cua so; 700 lam banner xin ~866 px,
        # bo cot phai lai va cat nhan vang Dieu khien (smoke v19).
        self.trial_banner = ttk.Frame(left, style="Card.TFrame")
        self.trial_banner_text = tk.Label(
            self.trial_banner, text="", font=("Segoe UI", 12, "bold"),
            bg=ui_kit.AMBER_BG, fg=ui_kit.AMBER_TEXT, padx=10, pady=8,
            wraplength=480, justify="left")
        self.trial_banner_text.pack(side="left", fill="x", expand=True)
        self.trial_banner_btn = ui_kit.make_button(
            self.trial_banner, text="Nhập mã bản quyền", kind="confirm",
            command=self._focus_license_entry, height=36)
        self.trial_banner_btn.pack(side="right", padx=(4, 8), pady=4)
        # v10: thanh chuyen camera (tren video): 1 nut / camera +
        # nut "＋ Thêm camera". Nut camera dang chon mau xanh.
        # Nut gon (cao 32 px) de tiet kiem cho doc cho video.
        cam_bar = ttk.Frame(left)
        self._cam_bar = cam_bar
        cam_bar.pack(fill="x", pady=(0, 4))
        self._cam_buttons = {}
        self._rebuild_camera_bar()
        video_card = self._card(left)
        self._video_card = video_card
        video_card.pack(fill="both", expand=True)
        # GIU NGUYEN tk.Canvas (CustomTkinter khong co CTkCanvas); dat
        # Canvas lam con cua the CTk duoc, vi CTkFrame la Frame Tk.
        self.canvas = tk.Canvas(video_card, width=640, height=480, bg="black",
                                highlightthickness=0)
        # v9: canvas chieu cao mac dinh 480, _fit_video_height se ha
        # xuong khi cua so thap (xem ben duoi) - pady 6 thay cho 10
        # (v10: tiet kiem 8 px chieu doc cho video khi them thanh
        # chuyen camera).
        self.canvas.pack(fill="both", expand=True, padx=12, pady=6)
        self.canvas.create_text(320, 240,
                                text="Camera chưa chạy\nBấm Bắt đầu giám sát để mở camera",
                                fill="white", font=("Segoe UI", 13), justify="center")
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind("<ButtonPress-1>", self._zone_press)
        self.canvas.bind("<B1-Motion>", self._zone_drag)
        self.canvas.bind("<ButtonRelease-1>", self._zone_release)

        # v7.1: nut MO CAMERA to ngay duoi video (cot trai), de khong
        # the bi cot phai cuon mat. Cung lenh start() nhu nut o the
        # Dieu khien; 2 nut chia se trang thai (xem _set_start_buttons).
        self.btn_start_big = ui_kit.make_button(
            left, text="▶  MỞ CAMERA — Bắt đầu giám sát",
            kind="primary", command=self.start)
        self.btn_start_big.pack(fill="x", pady=(6, 0))

        # v22: goi y dat camera (chi hien khi nguoi trong hinh
        # qua xa / qua gan lien tuc 60 giay, 1 lan / phien /
        # huong — xem _refresh_placement_hint). Tao san nhung
        # chua pack de khong chiem cho doc khi an; _fit_video_height
        # cong chieu cao cua no khi dang hien, _fit_banner_wraps
        # dat lai wraplength theo chieu rong that cua so.
        self._placement_hint_label = tk.Label(
            left, text="", font=("Segoe UI", 11), bg=ui_kit.AMBER_BG,
            fg=ui_kit.AMBER_TEXT, wraplength=700, justify="left",
            padx=10, pady=8)

        status_row = ttk.Frame(left)
        self._status_row = status_row
        status_row.pack(fill="x", pady=6)
        self.status_pill = tk.Label(status_row,
                                    textvariable=self.status_text,
                                    font=("Segoe UI", 14, "bold"), padx=14, pady=10,
                                    # v11: gioi han rong pill (text dai se
                                    # xuong dong thay vi lam hang trang thai
                                    # xin rong hon cot trai — xem _set_status).
                                    wraplength=300)
        self.status_pill.pack(side="left")
        ttk.Label(status_row, textvariable=self.fps_text, style="TLabel").pack(
            side="left", padx=10)
        # Cau huong dan chi hien khi chua chay (an di khi dang giam sat).
        self._hint_label = ttk.Label(
            status_row,
            text="Đặt camera cách 2-3m, thấy toàn thân. Kéo chuột trên video để vẽ vùng an toàn.",
            style="Sub.TLabel",
            # v11: gioi han rong cau huong dan (xu ly cung ly do nhu pill).
            wraplength=420)
        self._hint_label.pack(side="left", padx=10)
        self._hint_visible = True

        # v5: 3 chip dem nguoc LUON hien duoi video (fall / ra khoi vung /
        # khong cu dong), moi chip co thanh tien do mong 4 px.
        chips_row = ttk.Frame(left)
        self._chips_row = chips_row
        chips_row.pack(fill="x", pady=(0, 2))
        self._chips = {}
        for key, label in (("fall", "Té ngã"),
                           ("outside", "Ra khỏi vùng"),
                           ("inactive", "Không cử động")):
            frame = tk.Frame(chips_row, borderwidth=1, relief="flat")
            frame.pack(side="left", fill="x", expand=True, padx=2)
            lab = tk.Label(frame, font=("Segoe UI", 11, "bold"), padx=6, pady=4)
            lab.pack(anchor="w", fill="x")
            bar = ui_kit.make_progress(frame)
            bar.pack(fill="x", padx=6, pady=(0, 4))
            self._chips[key] = (frame, lab, bar, label)
        self._update_chips()

        # Lich su canh bao: bang 3 cot (Gio - Loai - Ket qua) duoi video.
        # Bam doi vao 1 dong de mo anh/clip cua canh bao do.
        hist = self._card(left)
        self._hist_card = hist
        hist.pack(fill="x", pady=(4, 0))
        ui_kit.make_label(hist, text="Lịch sử cảnh báo", kind="section").pack(
            anchor="w", padx=12, pady=(6, 2))
        # v13: chip loc lich su (chi loc hien thi, khong xoa muc nao).
        # v17: am thanh co chip rieng ("Âm thanh": khoc/keu cuu).
        _filter_options = (
            history_tools_mod.FILTER_LABELS
            if history_tools_mod is not None else [("Tất cả", "all")])
        self._history_segmented = ui_kit.make_segmented(
            hist, _filter_options, command=self._set_history_filter,
            # v13: chip loc gon (cao 28) de video khong bi co xuong
            # duoi 200 px o man 1366x768 (xem _fit_video_height).
            height=28)
        self._history_segmented.pack(fill="x", padx=12, pady=(0, 2))
        self._history_segmented.set("all")
        self.history_list = tk.Listbox(hist, height=6, font=("Segoe UI", 11),
                                       relief="flat", borderwidth=1)
        self.history_list.pack(fill="x", padx=12, pady=4)
        self.history_list.bind("<Double-Button-1>", self._open_history_entry)
        hist_row = ttk.Frame(hist, style="Card.TFrame")
        hist_row.pack(fill="x", padx=12, pady=(0, 6))
        ui_kit.make_button(hist_row, text="Làm mới", kind="secondary",
                           command=self.refresh_history, height=36).pack(
            side="left", fill="x", expand=True, padx=(0, 2))
        ui_kit.make_button(hist_row, text="Mở thư mục alerts", kind="secondary",
                           command=self.open_alerts_folder, height=36).pack(
            side="left", fill="x", expand=True, padx=2)
        # v8: gui bao cao ngay hom nay ngay lap tuc (1 tin duy nhat,
        # khong dung co che 3 lan / ack cua canh bao te nga).
        self.btn_digest = ui_kit.make_button(
            hist_row, text="📊  Gửi báo cáo hôm nay", kind="secondary",
            command=self.send_digest_now, height=36)
        self.btn_digest.pack(side="left", fill="x", expand=True, padx=2)
        self._digest_buttons.append(self.btn_digest)
        # v13: xuat lich su DANG HIEN (sau khi loc) ra CSV mo bang Excel.
        self.btn_history_csv = ui_kit.make_button(
            hist_row, text="⬇  Xuất CSV", kind="secondary",
            command=self._export_history_csv, height=36)
        self.btn_history_csv.pack(side="left", fill="x", expand=True, padx=2)
        # v13: nut Nhat ky chuyen vao hang nut Lich su (cung nhom thao
        # tac lich su) thay vi 1 hang rieng duoi the — tiet kiem ~40 px
        # chieu doc de video khong bi co xuong duoi 200 px o man
        # 1366x768 (xem _fit_video_height). Ten bien giu nguyen.
        self._btn_log = ui_kit.make_button(
            hist_row, text="📋  Xem nhật ký", kind="secondary",
            command=self._open_log_window, height=36)
        self._btn_log.pack(side="left", fill="x", expand=True, padx=(2, 0))

        # ----- Cot phai 360 px, cuon doc -----
        # v7.1: KHONG goi pack_propagate(False) o day. CTkScrollableFrame
        # + pack_propagate(False) lam khung co lai 1x1 px, toan bo cot
        # phai (nut Bat dau, Cai dat...) bien mat tren Windows.
        right = ui_kit.make_scroll(body, width=360)
        right.pack(side="right", fill="y")

        # v23: the checklist lan dau — hien o DAU cot phai cho den
        # khi du 4 buoc. KHONG chan cua so chinh, khong tu mo nhu
        # wizard o v6 (chi la 1 the, an bang nut An / tu an khi du
        # 4 buoc, mo lai o muc Cai dat).
        self._setup_card = self._card(right)
        self._setup_card.pack(fill="x", pady=(0, 10))
        self._setup_card_visible = True
        ui_kit.make_label(self._setup_card, text="✅ Bắt đầu sử dụng",
                          kind="section").pack(anchor="w", padx=12, pady=(10, 2))
        ui_kit.make_label(
            self._setup_card,
            text="Làm 4 bước sau để app trông nom tốt nhất:",
            kind="muted").pack(anchor="w", padx=12, pady=2)
        self._setup_row_vars = {}
        for _step in SETUP_STEPS:
            _var = tk.StringVar(value=f"⬜  {SETUP_STEP_LABELS[_step]}")
            ui_kit.make_label(self._setup_card, textvariable=_var,
                              kind="body").pack(anchor="w", padx=12, pady=1)
            self._setup_row_vars[_step] = _var
        ui_kit.make_button(self._setup_card, text="Ẩn", kind="secondary",
                           command=self._hide_setup_card).pack(
            fill="x", padx=12, pady=(6, 10))

        # Dieu khien — luon hien. Chi 2 nut mau day: Bat dau (xanh) / Dung (do).
        ctrl = self._card(right)
        ctrl.pack(fill="x", pady=(0, 10))
        # v23: neo de pack lai the checklist dung vi tri (tren the
        # Dieu khien) sau khi user an roi bam "Hien lai checklist".
        self._setup_card_anchor = ctrl
        ui_kit.make_label(ctrl, text="Điều khiển", kind="section").pack(
            anchor="w", padx=12, pady=(10, 2))
        # v7.1: nhac nho hieu chinh 1 lan (thay cho wizard tu mo o v6).
        if (not self.config.get("calibration_done")
                and not self.config.get("calibration_skipped")):
            self._calib_hint = tk.Label(
                ctrl,
                text="Chưa hiệu chỉnh camera — bấm “Hiệu chỉnh camera” "
                     "để đo 1 phút (khuyến nghị), hoặc bấm MỞ CAMERA để dùng ngay.",
                font=("Segoe UI", 11), bg=ui_kit.AMBER_BG,
                fg=ui_kit.AMBER_TEXT, wraplength=320, justify="left",
                padx=10, pady=8)
            self._calib_hint.pack(fill="x", padx=12, pady=(4, 2))
        else:
            self._calib_hint = None
        self.btn_start = ui_kit.make_button(
            ctrl, text="▶  Bắt đầu giám sát", kind="primary", command=self.start)
        self.btn_start.pack(fill="x", padx=12, pady=(8, 6))
        self.btn_stop = ui_kit.make_button(
            ctrl, text="■  Dừng", kind="danger", command=self.stop)
        self.btn_stop.pack(fill="x", padx=12, pady=(0, 6))
        self.btn_stop.configure(state="disabled")
        ui_kit.make_button(ctrl, text="Test cảnh báo", kind="secondary",
                           command=self.test_alert).pack(fill="x", padx=12, pady=2)
        # v7: kiem tra he thong ngay (camera / Telegram / mic).
        ui_kit.make_button(ctrl, text="🩺  Kiểm tra hệ thống", kind="secondary",
                           command=self.test_system_health).pack(fill="x", padx=12, pady=2)
        # v12: do hieu nang tren chinh may nay (30 frame) roi goi y
        # imgsz/frame_skip tot nhat — phai bam Dung truoc khi do.
        self.btn_bench = ui_kit.make_button(
            ctrl, text="📈  Đo hiệu năng", kind="secondary",
            command=self._run_bench)
        self.btn_bench.pack(fill="x", padx=12, pady=2)
        # v6: mo lai wizard hieu chinh camera bat ky luc nao (khi dang dung).
        ui_kit.make_button(ctrl, text="🎯  Hiệu chỉnh camera", kind="secondary",
                           command=self.open_calibration_wizard).pack(
            fill="x", padx=12, pady=2)
        # v22: kiem tra chat luong camera (do mo / do sang / co
        # nguoi) trong 3 giay tren khung hinh truc tiep, chay
        # luong rieng, khong dung giam sat.
        self.btn_quality = ui_kit.make_button(
            ctrl, text="📷  Kiểm tra chất lượng camera", kind="secondary",
            command=self._run_quality_check)
        self.btn_quality.pack(fill="x", padx=12, pady=2)
        # v8: nut gui bao cao ngay thu 2 o day (cung lenh voi nut o the
        # Lich su). The Lich su bi co lai tren man hinh 768 px cao
        # (video 480 px + cac the khac vuot chieu cao cua so), nen nut
        # o the Dieu khien — luon hien — moi chac chan bam duoc.
        self.btn_digest_ctrl = ui_kit.make_button(
            ctrl, text="📊  Gửi báo cáo hôm nay", kind="secondary",
            command=self.send_digest_now)
        self.btn_digest_ctrl.pack(fill="x", padx=12, pady=2)
        self._digest_buttons.append(self.btn_digest_ctrl)
        self._alarm_switch = ui_kit.make_switch(
            ctrl, "Âm báo khi có cảnh báo", self.alarm_var)
        self._alarm_switch.pack(anchor="w", padx=12, pady=2)
        self._record_switch = ui_kit.make_switch(
            ctrl, "Quay clip video 10 giây khi có cảnh báo", self.record_var)
        self._record_switch.pack(anchor="w", padx=12, pady=(2, 10))

        # v16: the "Hom nay" — buc tranh hang ngay (canh bao + hoat
        # dong + giac ngu + uptime), cap nhat 1 lan / phut (xem
        # _refresh_dashboard). So lieu tu ActivityStore nen mo app
        # len da thay ngay so hom nay (ke ca tu lan chay truoc).
        dash = self._card(right)
        dash.pack(fill="x", pady=(0, 10))
        ui_kit.make_label(dash, text="📊 Hôm nay", kind="section").pack(
            anchor="w", padx=12, pady=(10, 2))
        ui_kit.make_label(dash, textvariable=self.dash_alerts_text,
                          kind="body").pack(anchor="w", padx=12, pady=2)
        # 3 hang tien do: van dong / ngoi yen / vang (ti le trong
        # thoi gian da giam sat hom nay).
        for key, label, var in (
                ("active", "🚶 Vận động", self.dash_active_text),
                ("inactive", "🛋️ Ngồi yên", self.dash_inactive_text),
                ("absent", "🚪 Vắng mặt", self.dash_absent_text)):
            row = ttk.Frame(dash, style="Card.TFrame")
            row.pack(fill="x", padx=12, pady=1)
            tk.Label(row, text=label, font=("Segoe UI", 11)).pack(
                side="left")
            val = tk.Label(row, textvariable=var,
                           font=("Segoe UI", 11, "bold"))
            val.pack(side="right")
            bar = ui_kit.make_progress(row)
            bar.pack(side="left", fill="x", expand=True, padx=6)
            self._dash_bars[key] = bar
        ui_kit.make_label(dash, textvariable=self.dash_sleep_text,
                          kind="body").pack(anchor="w", padx=12, pady=2)
        ui_kit.make_label(dash, textvariable=self.dash_uptime_text,
                          kind="muted").pack(anchor="w", padx=12, pady=(2, 4))
        # v16: gui bao cao tuan ngay lap tuc (7 ngay ket thuc hom nay).
        self.btn_weekly_digest = ui_kit.make_button(
            dash, text="📊  Gửi báo cáo tuần", kind="secondary",
            command=self.send_weekly_digest_now)
        self.btn_weekly_digest.pack(fill="x", padx=12, pady=(4, 10))
        self._digest_buttons.append(self.btn_weekly_digest)

        # Trang thai — luon hien: Telegram, am thanh, ban dem.
        status_card = self._card(right)
        status_card.pack(fill="x", pady=(0, 10))
        ui_kit.make_label(status_card, text="Trạng thái", kind="section").pack(
            anchor="w", padx=12, pady=(10, 2))
        ui_kit.make_label(status_card, textvariable=self.telegram_text,
                          kind="body").pack(anchor="w", padx=12, pady=2)
        ui_kit.make_label(status_card, textvariable=self.audio_text,
                          kind="body").pack(anchor="w", padx=12, pady=2)
        # v17: dong ho muc on am thanh (chi chay khi dang nghe).
        _audio_row = ttk.Frame(status_card, style="Card.TFrame")
        _audio_row.pack(fill="x", padx=12, pady=(0, 2))
        self._audio_bar = ui_kit.make_progress(_audio_row)
        self._audio_bar.pack(side="left", fill="x", expand=True,
                             padx=(0, 6))
        ui_kit.make_label(_audio_row, textvariable=self.audio_level_text,
                          kind="muted").pack(side="right")
        ui_kit.make_label(status_card, textvariable=self.health_text,
                          kind="body").pack(anchor="w", padx=12, pady=2)
        # v12: backend detector dang chay (Torch/ONNX) + imgsz.
        ui_kit.make_label(status_card, textvariable=self.detector_text,
                          kind="body").pack(anchor="w", padx=12, pady=2)
        ui_kit.make_label(status_card, textvariable=self.night_text,
                          kind="muted").pack(anchor="w", padx=12, pady=(2, 10))

        # Vung an toan — luon hien: segmented 3 che do ve + nut phu.
        zone_card = self._card(right)
        zone_card.pack(fill="x", pady=(0, 10))
        ui_kit.make_label(zone_card, text="Vùng an toàn", kind="section").pack(
            anchor="w", padx=12, pady=(10, 2))
        self.zone_text = tk.StringVar(value=self._zone_label())
        ui_kit.make_label(zone_card, textvariable=self.zone_text,
                          kind="body").pack(anchor="w", padx=12, pady=2)
        self._draw_segmented = ui_kit.make_segmented(
            zone_card,
            [("Vẽ chữ nhật", "rect"), ("Vẽ polygon", "polygon"), ("Vẽ vùng giường", "bed")],
            command=self._set_draw_mode)
        self._draw_segmented.pack(fill="x", padx=12, pady=4)
        self._draw_segmented.set(self._draw_mode)
        ui_kit.make_label(
            zone_card,
            text="Polygon: bấm từng điểm trên video, bấm 'Xong polygon' để lưu. "
                 "Vùng giường: kéo chuột như vẽ chữ nhật.",
            kind="muted").pack(anchor="w", padx=12, pady=2)
        zone_btn_row = ttk.Frame(zone_card, style="Card.TFrame")
        zone_btn_row.pack(fill="x", padx=12, pady=4)
        ui_kit.make_button(zone_btn_row, text="Xong polygon", kind="secondary",
                           command=self._finish_polygon).pack(
            side="left", fill="x", expand=True, padx=(0, 2))
        ui_kit.make_button(zone_btn_row, text="Xóa polygon", kind="destructive",
                           command=self._clear_polygon).pack(
            side="left", fill="x", expand=True, padx=2)
        ui_kit.make_button(zone_btn_row, text="Xóa vùng giường", kind="destructive",
                           command=self._clear_bed_zone).pack(
            side="left", fill="x", expand=True, padx=(2, 0))
        ui_kit.make_button(zone_card, text="Đặt lại vùng mặc định",
                           kind="destructive",
                           command=self._reset_zone).pack(
            fill="x", padx=12, pady=(0, 10))

        # Cai dat / Telegram / Ban quyen / Am thanh: mac dinh THU GON.
        settings_body = self._collapsible(right, "Cài đặt")
        self.entry_fall = self._entry_row(settings_body, "Té ngã sau:", str(self.config["fall_time"]))
        self.entry_out = self._entry_row(settings_body, "Ra khỏi vùng sau:", str(self.config["out_time"]))
        self.entry_inactive = self._entry_row(settings_body, "Không cử động sau:", str(self.config["inactivity_time"]))
        self.entry_skip = self._entry_row(settings_body, "YOLO mỗi N frame:", str(self.config["frame_skip"]))
        self.entry_imgsz = self._entry_row(settings_body, "YOLO imgsz (320/416/640):", str(self.config["imgsz"]))
        self.entry_conf = self._entry_row(settings_body, "Ngưỡng tin cậy YOLO:", str(self.config["conf"]))
        # v12: chon backend detector (torch mac dinh; onnx can
        # onnxruntime + file yolov8n.onnx — xem TEST_REPORT_v12.md).
        self.entry_backend = self._entry_row(
            settings_body, "Detector (torch/onnx):",
            str(self.config.get("detector_backend", "torch")))
        self.test_var = tk.BooleanVar(value=bool(self.config.get("test_mode", False)))
        ui_kit.make_switch(
            settings_body, "Chế độ test (không cử động 30s, ra khỏi vùng 5s)",
            self.test_var).pack(anchor="w", padx=12, pady=2)
        ui_kit.make_label(
            settings_body,
            text="Không cử động mặc định 300 giây = 5 phút. Bật 'Chế độ test' để test "
                 "nhanh trong 30 giây, tắt đi khi dùng thật. YOLO mỗi 3 frame thì nhẹ CPU.",
            kind="muted").pack(anchor="w", padx=12, pady=(2, 10))
        # v22: FPS thich ung — may yeu tu tang "YOLO moi N frame"
        # khi FPS thap lien tuc 10 giay, giam lai khi FPS hoi phuc
        # lien tuc 30 giay (khong bao gio duoi gia tri da nhap,
        # toi da 6). Tat thi giu nguyen frame_skip da nhap
        # (hanh vi cu) — may manh khong can bat.
        self.adaptive_var = tk.BooleanVar(
            value=bool(self.config.get("adaptive_fps", True)))
        ui_kit.make_switch(
            settings_body, "⚡  Tự điều chỉnh YOLO mỗi N frame theo FPS (máy yếu tự giảm tải)",
            self.adaptive_var).pack(anchor="w", padx=12, pady=2)
        ui_kit.make_label(
            settings_body,
            text="Bật thì máy yếu tự tăng YOLO mỗi N frame khi FPS dưới "
                 "5, giảm lại khi FPS trên 12. Không bao giờ giảm dưới "
                 "giá trị 'YOLO mỗi N frame' đã nhập.",
            kind="muted").pack(anchor="w", padx=12, pady=(2, 10))
        # v18: luon bat — thu nho xuong khay + khoi dong cung Windows.
        self.tray_var = tk.BooleanVar(value=bool(self.config.get("minimize_to_tray", True)))
        ui_kit.make_switch(
            settings_body, "Thu nhỏ xuống khay hệ thống khi đóng cửa sổ",
            self.tray_var).pack(anchor="w", padx=12, pady=2)
        self.autostart_var = tk.BooleanVar(value=bool(self.config.get("autostart", False)))
        ui_kit.make_switch(
            settings_body, "🚀  Khởi động cùng Windows",
            self.autostart_var).pack(anchor="w", padx=12, pady=2)
        self.autostart_status_text = tk.StringVar(value="")
        ui_kit.make_label(
            settings_body, textvariable=self.autostart_status_text,
            kind="muted").pack(anchor="w", padx=12, pady=(0, 2))
        ui_kit.make_label(
            settings_body,
            text="Đóng cửa sổ (nút X) thì app ẩn xuống khay hệ thống, vẫn giám "
                 "sát — bấm chuột phải icon khay để mở lại / thoát. "
                 "Khởi động cùng Windows ghi khóa Run vào Registry "
                 "(HKCU\\...\\Run\\CameraAI); tắt đi thì xóa khóa.",
            kind="muted").pack(anchor="w", padx=12, pady=(2, 10))
        # v13: sao luu / khoi phuc cai dat. File sao luu KHONG chua
        # token Telegram / chat ID / ma ban quyen (xem settings_backup.py).
        backup_row = ttk.Frame(settings_body, style="Card.TFrame")
        backup_row.pack(fill="x", padx=12, pady=(4, 10))
        ui_kit.make_button(backup_row, text="💾  Sao lưu cài đặt", kind="secondary",
                           command=self._backup_settings).pack(
            side="left", fill="x", expand=True, padx=(0, 2))
        ui_kit.make_button(backup_row, text="📥  Khôi phục cài đặt", kind="secondary",
                           command=self._restore_settings).pack(
            side="left", fill="x", expand=True, padx=(2, 0))
        # v23: mo lai the checklist lan dau (sau khi an bang nut An
        # hoac tu an khi du 4 buoc).
        ui_kit.make_button(settings_body, text="✅  Hiện lại checklist bắt đầu sử dụng",
                           kind="secondary",
                           command=self._show_setup_card).pack(
            fill="x", padx=12, pady=(4, 2))
        # v20: ghi chu ve sinh du lieu (so ngay dang luu + gioi
        # han giu lai; cap nhat trong _refresh_settings_entries
        # va _poll_display).
        self.data_hygiene_text = tk.StringVar(value="")
        ui_kit.make_label(
            settings_body, textvariable=self.data_hygiene_text,
            kind="muted").pack(anchor="w", padx=12, pady=(2, 10))

        tele_body = self._collapsible(right, "Telegram")
        self.entry_token = self._entry_row(tele_body, "Token:", self.config["telegram_token"], show="*")
        self.entry_chat = self._entry_row(tele_body, "Chat ID:", self.config["telegram_chat_id"])
        self.entry_second_chat = self._entry_row(
            tele_body, "Chat ID người 2:", self.config.get("second_chat_id", ""))
        ui_kit.make_label(
            tele_body,
            text="Người 2 nhận báo KHẨN và nhận leo thang sau "
                 f"{self.config.get('escalation_minutes', 5):.0f} phút không ai xác nhận. "
                 "Để trống nếu chỉ có 1 người nhận.",
            kind="muted").pack(anchor="w", padx=12, pady=2)
        tele_row = ttk.Frame(tele_body, style="Card.TFrame")
        tele_row.pack(fill="x", padx=12, pady=(6, 10))
        ui_kit.make_button(tele_row, text="Lưu cài đặt", kind="confirm",
                           command=self.save_settings).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        ui_kit.make_button(tele_row, text="Test Telegram", kind="secondary",
                           command=self.test_telegram).pack(
            side="left", fill="x", expand=True, padx=(4, 0))
        # v21: huong dan ket noi Telegram tung buoc — nhap token ->
        # lay Chat ID tu dong -> gui tin thu. Khong can sua file tay.
        ui_kit.make_button(tele_body, text="🔗  Kết nối Telegram (hướng dẫn từng bước)",
                           kind="confirm",
                           command=self._open_telegram_wizard).pack(
            fill="x", padx=12, pady=(0, 10))

        lic_body = self._collapsible(right, "Bản quyền")
        self.entry_license = self._entry_row(lic_body, "Mã bản quyền:", self.config.get("license_key", ""))
        ui_kit.make_button(lic_body, text="Kích hoạt mã", kind="confirm",
                           command=self.activate_license).pack(
            fill="x", padx=12, pady=4)
        # v13: ngay ket thuc dung thu chinh xac (thay cho uoc luong).
        ui_kit.make_label(
            lic_body, textvariable=self.trial_end_text,
            kind="muted").pack(anchor="w", padx=12, pady=(2, 2))
        ui_kit.make_label(
            lic_body, text="Dùng thử 7 ngày từ lần chạy đầu. Mã bản quyền mới dạng "
                 "CAMERA-AI-XXXX-XXXX-XXXX-XXXX (có mã kiểm tra); "
                 "mã demo cũ CAMERA-AI-... vẫn dùng được.",
            kind="muted").pack(anchor="w", padx=12, pady=(2, 4))
        # v11: kiem tra ban moi bang tay (tu dong kiem tra 1 lan /
        # ngay luc mo app; chi hien banner dan toi GitHub, app
        # KHONG tu tai / tu cai).
        ui_kit.make_button(lic_body, text="🔄  Kiểm tra cập nhật", kind="secondary",
                           command=self.check_update_now).pack(
            fill="x", padx=12, pady=4)
        _ver = version_mod.VERSION if version_mod is not None else "?"
        self.update_status_text = tk.StringVar(
            value=f"Phiên bản hiện tại: v{_ver}")
        ui_kit.make_label(
            lic_body, textvariable=self.update_status_text,
            kind="muted").pack(anchor="w", padx=12, pady=(2, 10))

        audio_body = self._collapsible(right, "Âm thanh")
        self.audio_var = tk.BooleanVar(value=bool(self.config.get("audio_enabled", False)))
        ui_kit.make_switch(audio_body, "🎤  Nghe tiếng khóc / kêu cứu",
                           self.audio_var).pack(anchor="w", padx=12, pady=2)
        # v17: nguong rieng khoc / keu cuu + do dai clip gui kem.
        self.entry_cry_threshold = self._entry_row(
            audio_body, "Ngưỡng tiếng khóc (0,01-1):",
            str(self.config.get("audio_cry_threshold", 0.5)))
        self.entry_help_threshold = self._entry_row(
            audio_body, "Ngưỡng kêu cứu (0,01-1):",
            str(self.config.get("audio_help_threshold", 0.5)))
        self.entry_clip_seconds = self._entry_row(
            audio_body, "Clip âm thanh gửi kèm (giây):",
            str(self.config.get("audio_clip_seconds", 3)))
        ui_kit.make_label(
            audio_body,
            text="Âm thanh chỉ phân loại trên máy. Khi báo động, app lưu clip ngắn "
                 "2-3 giây và gửi kèm dạng voice qua Telegram. Cần cài thêm "
                 "tensorflow-hub + sounddevice (xem README) và bật mic trong "
                 "Cài đặt > Quyền riêng tư > Micro trên Windows. Ngưỡng 0,5 là "
                 "mức bảo thủ — nếu không bao giờ kích hoạt, hạ xuống 0,1-0,2. "
                 "Thiếu thư viện thì app vẫn chạy, chỉ báo 'Âm thanh: tắt'.",
            kind="muted").pack(anchor="w", padx=12, pady=(2, 10))

        # v19: gio yen lang — ban dem khong gui Telegram cac loai
        # it khan (ra khoi vung / khong cu dong / tieng khoc), chi
        # ghi vao Lich su + hoat dong ngay de sang xem lai. Te nga
        # / keu cuu / bao KHAN luon bao, khong tat duoc.
        quiet_body = self._collapsible(right, "🌙 Giờ yên lặng")
        self.quiet_var = tk.BooleanVar(
            value=bool(self.config.get("quiet_hours_enabled", False)))
        ui_kit.make_switch(
            quiet_body, "🌙  Bật giờ yên lặng (không gửi Telegram ban đêm)",
            self.quiet_var).pack(anchor="w", padx=12, pady=2)
        self.entry_quiet_start = self._entry_row(
            quiet_body, "Bắt đầu (HH:MM):",
            str(self.config.get("quiet_start", "22:00")))
        self.entry_quiet_end = self._entry_row(
            quiet_body, "Kết thúc (HH:MM):",
            str(self.config.get("quiet_end", "07:00")))
        ui_kit.make_label(
            quiet_body,
            text="Trong khung giờ này, cảnh báo 'Ra khỏi vùng', 'Không cử "
                 "động' và 'Tiếng khóc' chỉ ghi vào Lịch sử + hoạt động "
                 "ngày, KHÔNG gửi Telegram. Té ngã và kêu cứu luôn báo, "
                 "không tắt được. Khung qua nửa đêm (22:00-07:00) vẫn "
                 "tính đúng. Cần lưu cài đặt để có hiệu lực.",
            kind="muted").pack(anchor="w", padx=12, pady=(2, 10))

        self.refresh_history()
        self._update_telegram_label()
        # v23: tinh ngay 4 buoc checklist lan dau (Telegram / vung /
        # hieu chinh tinh tu trang thai that; camera chi khi da mo
        # thanh cong 1 lan truoc do).
        self._refresh_setup_checklist()

    # ---------- Video cao vua cua so — v9 ----------
    def _fit_banner_wraps(self):
        """v19: 3 banner o cot trai khong duoc xin rong hon cot trai.

        Loi goc: trial_banner_text co wraplength=700 + nut bam ~150 px
        nen banner xin ~866 px, packer bo cot phai tu 360 xuong 341 px,
        nhan vang "Chua hieu chinh camera" (wraplength 320) rong hon
        the (301 px) nen Tk can giua chu -> cat ca 2 ben trai/phai
        (tai hien o smoke v19). Cung loi nhu pill trang thai o v11.
        Sua: wraplength tinh theo chieu rong that cua cua so tru cot
        phai 360 px (cong padding), goi moi lan _fit_video_height
        chay (sau moi Configure) nen on dinh sau 1 lan dieu chinh.
        """
        try:
            root_w = self.root.winfo_width()
            if root_w < 800:
                return  # chua map xong, giu wraplength mac dinh an toan
            avail = root_w - 400  # cot trai khi cot phai du 360 px
            btn_w = 0
            btn = getattr(self, "trial_banner_btn", None)
            if btn is not None:
                try:
                    btn_w = btn.winfo_reqwidth() + 12
                except Exception:
                    btn_w = 0
            for name, extra in (("health_banner", 20),
                                ("update_banner", 20),
                                ("trial_banner_text", btn_w + 20),
                                # v22: goi y dat camera cung khong
                                # duoc xin rong hon cot trai.
                                ("placement_hint_label", 20)):
                label = getattr(self, name, None)
                if label is None:
                    continue
                wrap = max(200, int(avail - extra))
                try:
                    if int(label.cget("wraplength")) != wrap:
                        label.configure(wraplength=wrap)
                except Exception:
                    pass
        except Exception:
            pass

    def _fit_video_height(self):
        """Chinh chieu cao video theo chieu cao cua so that (v9).

        Loi goc: cot trai xin 993 px (video 480 + nut MO CAMERA +
        trang thai + 3 chip + Lich su 248 + nut Nhat ky) trong khi
        cua so 1280x688 chi co ~610 px cho cot trai. Tk packer cat
        bot cac widget pack sau cung: the Lich su co ve 1x1 px,
        nut "Lam moi" / "Mo thu muc alerts" khong bam duoc (tai
        hien o /tmp/repro_v9.py truoc khi sua).

        Cach sua: video la phan duy nhat co the co gian, nen ha
        chieu cao yeu cau cua Canvas xuong vua du cho cac the con
        lai. Neu van chat, giam so dong Lich su tu 6 xuong toi thieu
        2 dong (the Lich su van >= ~120 px, nut van bam duoc).
        Goi khi cua so resize (after_idle, da gom nhieu su kien),
        khi mo/an banner suc khoe va khi an/hien cau huong dan.
        Toa do vung an toan la toa do chuan hoa (event.x / canvas_w)
        nen doi chieu cao canvas khong lam lech vung da ve.
        """
        # v19: chong de quy — ham nay chay qua after_idle va goi
        # update_idletasks() o dau; khi banner an/hien lien tuc,
        # su kien Configure don lai, after_idle xep hang,
        # update_idletasks chay lai ham nay long trong lan chay
        # truoc -> RecursionError (tai hien o smoke v19: 5 lan).
        # Co bao ve: lan long tra ve ngay, lan ngoai chay xong thi
        # Configure moi se xep after_idle moi.
        if getattr(self, "_fitting_video", False):
            return
        self._fitting_video = True
        try:
            self._fit_banner_wraps()
            self._fit_video_height_inner()
        finally:
            self._fitting_video = False

    def _fit_video_height_inner(self):
        try:
            left = getattr(self, "_left_frame", None)
            if left is None:
                return
            self.root.update_idletasks()
            left_h = left.winfo_height()
            if left_h < 200:
                return  # chua map xong, doi lan Configure sau
            banner_h = 0
            if self._health_banner_visible:
                banner_h = self.health_banner.winfo_reqheight() + 8
            # v11: banner vang bao co ban moi cung chiem cho doc.
            update_h = 0
            if getattr(self, "_update_banner_visible", False):
                update_h = self.update_banner.winfo_reqheight() + 8
            # v19: banner vang nhac dung thu cung chiem cho doc.
            trial_h = 0
            if getattr(self, "_trial_banner_visible", False):
                trial_h = self.trial_banner.winfo_reqheight() + 8
            # v22: goi y dat camera (chi khi dang hien).
            placement_h = 0
            _pl = getattr(self, "_placement_hint_label", None)
            if _pl is not None:
                try:
                    if _pl.winfo_ismapped():
                        placement_h = _pl.winfo_reqheight() + 4
                except Exception:
                    placement_h = 0
            # Chieu cao co dinh (khong tinh video + Lich su): thanh
            # chuyen camera (nut 32 px + pady 4) + nut MO CAMERA
            # (pady 6) + trang thai (pady 6+6) + 3 chip (pady 2) +
            # the Lich su (pady 4) + Canvas trong the video
            # (pady 6+6). Nut Nhat ky o v13 nam TRONG the Lich su
            # nen chieu cao cua no tinh trong "chrome" cua the, khong
            # tinh o day nua. So phai khop voi pady that o build_ui,
            # khong thi video tinh sai chieu cao.
            cam_bar_h = 0
            if getattr(self, "_cam_bar", None) is not None:
                cam_bar_h = self._cam_bar.winfo_reqheight() + 4
            fixed = (
                banner_h
                + update_h
                + trial_h
                + placement_h
                + cam_bar_h
                + self.btn_start_big.winfo_reqheight() + 6
                + self._status_row.winfo_reqheight() + 12
                + self._chips_row.winfo_reqheight() + 2
                + 4  # pady tren cua the Lich su
                + 12)  # pady cua Canvas trong the video
            budget = left_h - fixed  # danh cho video + the Lich su
            chrome = (self._hist_card.winfo_reqheight()
                      - self.history_list.winfo_reqheight())
            rows_now = max(1, int(self.history_list["height"]))
            row_h = max(10, self.history_list.winfo_reqheight() // rows_now)
            rows = 6
            canvas_h = budget - (chrome + rows * row_h)
            if canvas_h < 200:
                # Chat cho: giam dong Lich su, giu video >= 200 px.
                rows = max(2, (budget - 200 - chrome) // row_h)
                canvas_h = budget - (chrome + rows * row_h)
            canvas_h = max(160, min(480, int(canvas_h)))
            if int(self.canvas["height"]) != canvas_h:
                self.canvas.configure(height=canvas_h)
            if int(self.history_list["height"]) != rows:
                self.history_list.configure(height=rows)
        except Exception as e:
            log.warning("Khong tinh duoc chieu cao video: %s", e)

    # ---------- The thu gon (collapsible) — v5 ----------
    def _collapsible(self, parent, title):
        """Tao 1 the co nut tieu de bam de mo/thu gon. Mac dinh THU GON.
        Tra ve khung body (con cua the) de them widget vao."""
        card = self._card(parent)
        card.pack(fill="x", pady=(0, 10))
        btn = ui_kit.make_button(card, text=f"▸  {title}", kind="secondary",
                                 command=lambda t=title: self._toggle_section(t))
        btn.pack(fill="x", padx=12, pady=(8, 4))
        body = ttk.Frame(card, style="Card.TFrame")
        body.pack(fill="x", pady=(0, 8))
        body.pack_forget()  # mac dinh thu gon
        self._sections[title] = (body, btn, False)
        return body

    def _toggle_section(self, title):
        """Mo/thu gon 1 the cai dat."""
        entry = self._sections.get(title)
        if not entry:
            return
        body, btn, expanded = entry
        expanded = not expanded
        if expanded:
            body.pack(fill="x", pady=(0, 8))
            btn.configure(text=f"▾  {title}")
        else:
            body.pack_forget()
            btn.configure(text=f"▸  {title}")
        self._sections[title] = (body, btn, expanded)

    # ---------- Chip dem nguoc 3 loai — v5 ----------
    def _set_chip(self, key, seconds, target, label):
        """Cap nhat 1 chip: binh thuong (xam) / dang dem (vang) / vuot
        nguong (do). Trang thai luon co ca mau + chu + ky hieu, khong
        bao gio chi dung mau."""
        frame, lab, bar, _ = self._chips[key]
        target = float(target) if target else 0.0
        if target > 0 and seconds >= target:
            frame.configure(bg=self.theme["alert_bg"])
            lab.configure(bg=self.theme["alert_bg"], fg=RED)
            lab.configure(text=f"✖ {label}: {seconds:.0f} / {target:.0f} s")
            ui_kit.set_progress(bar, 1.0, color=RED)
        elif seconds > 0.5:
            frame.configure(bg=ui_kit.AMBER_BG)
            lab.configure(bg=ui_kit.AMBER_BG, fg=ui_kit.AMBER_TEXT)
            lab.configure(text=f"▲ {label}: {seconds:.0f} / {target:.0f} s")
            ui_kit.set_progress(bar, seconds / target if target else 0.0,
                                color=ui_kit.AMBER)
        else:
            frame.configure(bg=self.theme["pill_bg"])
            lab.configure(bg=self.theme["pill_bg"], fg=self.theme["muted"])
            lab.configure(text=f"● {label}: — / {target:.0f} s")
            ui_kit.set_progress(bar, 0.0, color=ui_kit.GREEN)

    def _update_chips(self):
        """Cap nhat 3 chip tu _last_timers (worker loop dien moi frame).
        Giu cap nhat ca timers_text (tuong thich v4.1) va badge ban dem."""
        t = self._last_timers
        try:
            if t is not None:
                txt = (f"Không cử động: {t['inactive_seconds']:.0f}s / "
                       f"{t['inactive_target']:.0f}s  •  Ngoài vùng: "
                       f"{t['outside_seconds']:.0f}s / "
                       f"{t['outside_target']:.0f}s")
                if t.get("missing_seconds", 0.0) >= 2.0:
                    txt += (f"  •  KHÔNG THẤY NGƯỜI "
                            f"{t['missing_seconds']:.0f}s")
                self.timers_text.set(txt)
        except Exception:
            pass
        if t is None:
            fall_s, fall_t = 0.0, float(self.config.get("fall_time", 3.0))
            out_s, out_t = 0.0, float(self.config.get("out_time", 5.0))
            inact_s, inact_t = 0.0, float(self.config.get("inactivity_time", 300.0))
        else:
            fall_s = t.get("fall_seconds", 0.0)
            fall_t = t.get("fall_target", float(self.config.get("fall_time", 3.0)))
            out_s = t.get("outside_seconds", 0.0)
            out_t = t.get("outside_target", float(self.config.get("out_time", 5.0)))
            inact_s = t.get("inactive_seconds", 0.0)
            inact_t = t.get("inactive_target",
                            float(self.config.get("inactivity_time", 300.0)))
        try:
            self._set_chip("fall", fall_s, fall_t, "Té ngã")
            self._set_chip("outside", out_s, out_t, "Ra khỏi vùng")
            self._set_chip("inactive", inact_s, inact_t, "Không cử động")
        except Exception:
            pass
        # Badge ban dem o header (chi hien 22h-05h).
        try:
            if is_night_time(time.time(), int(self.config.get("night_start", 22)),
                             int(self.config.get("night_end", 5))):
                self.night_badge_text.set("🌙 Ban đêm")
            else:
                self.night_badge_text.set("")
        except Exception:
            pass

    def _telegram_configured(self):
        """True neu config da co token + chat_id (v21). Nguon su that
        la config cua app, khong doc file ngoai — de test_alert /
        wizard biet co nen gui that hay chi bao tren man hinh."""
        return bool(self.config.get("telegram_token")
                    and self.config.get("telegram_chat_id"))

    def _update_telegram_label(self):
        """Dong trang thai Telegram o the Trang thai (cot phai).
        v21: hien ca chat ID da an bot (chat 5722…) de user biet
        dang gui ve dung nguoi."""
        if self._telegram_configured():
            chat_id = str(self.config.get("telegram_chat_id"))
            if telegram_setup_mod is not None:
                masked = telegram_setup_mod.mask_chat_id(chat_id)
            else:
                masked = chat_id[:4] + "…" if len(chat_id) > 4 else chat_id
            self.telegram_text.set(
                f"Telegram: ● Đã kết nối (chat {masked})")
        else:
            self.telegram_text.set("Telegram: ○ Chưa kết nối")

    # ---------- Cua so Nhat ky rieng — v5 ----------
    def _open_log_window(self):
        """Mo cua so Nhat ky (textbox chi doc). Log van ghi vao bo dem
        ke ca khi cua so chua mo, mo len se thay du lich su."""
        if getattr(self, "_log_window", None) is not None:
            try:
                if self._log_window.winfo_exists():
                    self._log_window.lift()
                    self._log_window.focus_set()
                    return
            except Exception:
                pass
            # Cua so cu da bi huy kieu khac (khong qua nut X): reset
            # tham chieu chet truoc khi tao cua so moi.
            self._log_window = None
            self.log_box = None
        win = ui_kit.make_toplevel(self.root)
        win.title("Nhật ký - Camera AI")
        win.geometry("700x400")
        self._log_window = win
        self.log_box = ui_kit.make_textbox(win)
        self.log_box.pack(fill="both", expand=True, padx=10, pady=10)
        for line in list(getattr(self, "_log_lines", [])):
            ui_kit.append_text(self.log_box, line)
        ui_kit.style_textbox(self.log_box, self.theme["list_bg"],
                             self.theme["text"])

        def _on_close_log():
            self.log_box = None
            self._log_window = None
            try:
                win.destroy()
            except Exception:
                pass

        win.protocol("WM_DELETE_WINDOW", _on_close_log)

    # ---------- Mo anh/clip tu lich su — v5 ----------
    def _open_history_entry(self, event=None):
        """Bam doi vao 1 dong lich su -> mo anh/clip cua canh bao do."""
        try:
            sel = self.history_list.curselection()
            if not sel:
                return
            # v13: mo theo danh sach DANG HIEN (sau khi loc), khong
            # phai recent(20) tho — neu khong se mo nham muc.
            entries = getattr(self, "_history_visible", None) or self.history.recent(20)
            if sel[0] >= len(entries):
                return
            e = entries[sel[0]]
            path = e.get("video") or e.get("photo") or ""
            if path and os.path.exists(path):
                try:
                    os.startfile(os.path.abspath(path))  # Windows
                except Exception:
                    messagebox.showinfo("Cảnh báo",
                                        f"Ảnh/clip lưu ở:\n{os.path.abspath(path)}")
            else:
                messagebox.showinfo("Lịch sử",
                                    "Cảnh báo này không có ảnh/clip lưu kèm.")
        except Exception as ex:
            log.warning("Khong mo duoc muc lich su: %s", ex)


    def _zone_label(self):
        z = self._zone
        base = f"Vung hien tai: x {z[0]:.2f}-{z[2]:.2f}, y {z[1]:.2f}-{z[3]:.2f}"
        if self._polygon_points:
            base += f"  •  Polygon: {len(self._polygon_points)} diem"
        if self._bed_zone:
            base += "  •  Co vung giuong"
        return base

    def _set_draw_mode(self, mode):
        self._draw_mode = mode
        # v5: dong bo nut segmented dang chon (khi goi tu code, khong
        # phai tu nut bam).
        seg = getattr(self, "_draw_segmented", None)
        if seg is not None:
            try:
                seg.set(mode)
            except Exception:
                pass
        names = {"rect": "vẽ chữ nhật", "polygon": "vẽ polygon (bấm từng điểm)",
                 "bed": "vẽ vùng giường (kéo chuột)"}
        self.log(f"Chế độ vẽ: {names.get(mode, mode)}")

    def _finish_polygon(self):
        """Luu polygon da bam (can >= 3 diem) vao camera dang chon."""
        if len(self._polygon_points) < 3:
            messagebox.showinfo("Polygon",
                                "Cần bấm ít nhất 3 điểm trên video rồi mới bấm Xong polygon.")
            return
        self._save_zone_to_camera()
        try:
            save_config(self.config)
        except Exception:
            pass
        self.zone_text.set(self._zone_label())
        self.log(f"Đã lưu vùng an toàn polygon: {len(self._polygon_points)} điểm")

    def _clear_polygon(self):
        self._polygon_points = []
        self._save_zone_to_camera()
        try:
            save_config(self.config)
        except Exception:
            pass
        self.zone_text.set(self._zone_label())
        self.log("Đã xóa vùng an toàn polygon, về lại vùng chữ nhật")

    def _clear_bed_zone(self):
        self._bed_zone = []
        self._save_zone_to_camera()
        try:
            save_config(self.config)
        except Exception:
            pass
        self.zone_text.set(self._zone_label())
        self.log("Đã xóa vùng giường")

    def _reset_zone(self):
        self._zone = tuple(DEFAULT_CONFIG["safe_zone"])
        self._save_zone_to_camera()
        self.zone_text.set(self._zone_label())
        try:
            save_config(self.config)
        except Exception:
            pass
        self.log("Da dat lai vung an toan mac dinh")

    # ---------- Ve vung an toan bang chuot ----------
    def _on_canvas_resize(self, event):
        if event.width > 10 and event.height > 10:
            self.canvas_w, self.canvas_h = event.width, event.height

    def _zone_press(self, event):
        if self._draw_mode == "polygon":
            # Bam tung diem tren video -> them 1 dinh polygon (toa do 0-1).
            rx = max(0.0, min(1.0, event.x / max(1, self.canvas_w)))
            ry = max(0.0, min(1.0, event.y / max(1, self.canvas_h)))
            self._polygon_points.append((rx, ry))
            self.zone_text.set(self._zone_label())
            self.log(f"Đã thêm điểm polygon {len(self._polygon_points)} "
                     f"({rx:.2f}, {ry:.2f}) - bấm 'Xong polygon' khi đủ điểm")
            return
        self._drag_start = (event.x, event.y)
        self._drag_current = (event.x, event.y)

    def _zone_drag(self, event):
        self._drag_current = (event.x, event.y)

    def _zone_release(self, event):
        if self._draw_mode == "polygon":
            return  # polygon luu bang nut "Xong polygon", khong phai keo
        if not self._drag_start:
            return
        x1, y1 = self._drag_start
        x2, y2 = event.x, event.y
        self._drag_start = None
        self._drag_current = None
        if abs(x2 - x1) < 20 or abs(y2 - y1) < 20:
            return  # keo qua ngan -> bo qua, tranh vo tinh doi vung
        rx1 = min(x1, x2) / max(1, self.canvas_w)
        ry1 = min(y1, y2) / max(1, self.canvas_h)
        rx2 = max(x1, x2) / max(1, self.canvas_w)
        ry2 = max(y1, y2) / max(1, self.canvas_h)
        new_zone = (max(0.0, rx1), max(0.0, ry1), min(1.0, rx2), min(1.0, ry2))
        if self._draw_mode == "bed":
            # v4: vung giuong - nam trong nay thi khong bao te nga.
            self._bed_zone = list(new_zone)
            self._save_zone_to_camera()
            self.zone_text.set(self._zone_label())
            try:
                save_config(self.config)
            except Exception as e:
                log.warning("Khong luu duoc vung giuong: %s", e)
            self.log(f"Đã vẽ vùng giường: {self._zone_label()}")
            return
        self._zone = new_zone
        self._save_zone_to_camera()
        self.zone_text.set(self._zone_label())
        try:
            save_config(self.config)
        except Exception as e:
            log.warning("Khong luu duoc vung an toan: %s", e)
        self.log(f"Da ve vung an toan moi: {self._zone_label()}")

    # ---------- Log / trang thai ----------
    def log(self, text):
        # v5: log luon ghi vao bo dem (toi da 500 dong); neu cua so
        # Nhat ky dang mo thi ghi tiep vao textbox, neu chua mo thi
        # mo len se thay du lich su.
        t = time.strftime("%H:%M:%S")
        line = f"[{t}] {text}\n"
        self._log_lines.append(line)
        if len(self._log_lines) > 500:
            del self._log_lines[:-500]
        if getattr(self, "log_box", None) is not None:
            ui_kit.append_text(self.log_box, line)
        log.info(text)

    def _refresh_status_pill(self):
        is_alert = self.last_status not in ("Chua chay", "Da dung", "BINH THUONG",
                                            "Dang giam sat...")
        if is_alert:
            self.status_pill.configure(bg=self.theme["alert_bg"], fg=RED)
        elif self.running:
            self.status_pill.configure(bg=self.theme["ok_bg"], fg=GREEN_DARK)
        else:
            self.status_pill.configure(bg=self.theme["pill_bg"], fg=self.theme["text"])

    def _set_status(self, text, is_alert=False):
        self.last_status = text
        # v11: cat ngan text HIEN THI (banner do + log giu ban day du).
        # Pill dai lam hang trang thai xin rong hon cot trai, packer
        # se bo cot phai lai de nhuong cho (tai hien o smoke v11:
        # loi mo camera dai lam cot phai co tu 376 xuong 233 px,
        # nhan vang trong the Dieu khien bi cat trai). wraplength
        # o pill + hint chan hang xin qua rong.
        shown = text if len(text) <= 80 else text[:77] + "..."
        self.status_text.set(shown)
        self._refresh_status_pill()
        # v5: cau huong dan chi hien khi chua chay; dang giam sat thi
        # an di de trang thai la thu to nhat tren man hinh.
        hint = getattr(self, "_hint_label", None)
        if hint is not None:
            try:
                if self.running and self._hint_visible:
                    hint.pack_forget()
                    self._hint_visible = False
                    # v9: hang trang thai thap di -> tinh lai video.
                    self.root.after_idle(self._fit_video_height)
                elif not self.running and not self._hint_visible:
                    hint.pack(side="left", padx=10)
                    self._hint_visible = True
                    self.root.after_idle(self._fit_video_height)
            except Exception:
                pass

    # ---------- v13: icon cua so + icon header ----------
    def _set_window_icon(self):
        """Icon taskbar/title bar tren Windows tu assets/icon.ico
        (uu tien .ico), roi moi toi icon.png. Thieu file / loi thi
        bo qua im lang — app khong bao gio crash vi icon."""
        try:
            ico = _asset_path("icon.ico")
            if os.path.exists(ico):
                try:
                    self.root.iconbitmap(ico)
                    return
                except Exception:
                    pass
            if Image is not None and ImageTk is not None:
                png = _asset_path("icon.png")
                if os.path.exists(png):
                    photo = ImageTk.PhotoImage(Image.open(png))
                    self._icon_photo = photo  # giu tham chieu, khoi GC
                    self.root.iconphoto(True, photo)
        except Exception:
            pass

    def _load_header_icon(self):
        """Anh icon 32x32 canh tieu de 'Camera AI' o header.
        Tra ve PhotoImage hoac None (thieu Pillow/file thi an)."""
        try:
            if Image is None or ImageTk is None:
                return None
            png = _asset_path("icon.png")
            if not os.path.exists(png):
                return None
            img = Image.open(png).resize((32, 32), Image.LANCZOS)
            self._icon_photo = ImageTk.PhotoImage(img)
            return self._icon_photo
        except Exception:
            return None

    def _update_license_label(self):
        if license_mod is None:
            self.license_text.set("")
            return
        self.license_text.set(license_mod.license_label(self.config))
        # v13: ngay het dung thu chinh xac o muc Ban quyen.
        try:
            self.trial_end_text.set(license_mod.trial_end_label(self.config))
        except Exception:
            pass
        # v19: banner nhac dung thu sap het / da het han.
        try:
            self._update_trial_banner()
        except Exception:
            pass

    def _set_history_filter(self, value):
        """Chip loc lich su doi -> ve lai danh sach (v13)."""
        self._history_filter = value or "all"
        self.refresh_history()

    def refresh_history(self):
        try:
            entries = self.history.recent(20)
            # v13: loc theo chip dang chon; luu danh sach dang hien
            # de bam doi mo dung anh/clip cua dong do.
            if history_tools_mod is not None:
                entries = history_tools_mod.filter_history(
                    entries, getattr(self, "_history_filter", "all"))
            self._history_visible = entries
            self.history_list.delete(0, "end")
            for e in entries:
                hh = e.get('time', '').split()[-1] if e.get('time') else ""
                self.history_list.insert(
                    "end",
                    f"{hh:<9} {e.get('kind', ''):<9} {e.get('text', '')}")
        except Exception as e:
            log.warning("Khong doc duoc lich su: %s", e)

    def _export_history_csv(self):
        """Xuat lich su DANG HIEN (sau khi loc) ra file CSV (v13).
        File utf-8-sig de Excel tren Windows mo dung tieng Viet."""
        if history_tools_mod is None:
            messagebox.showerror("Lỗi", "Không tải được module lịch sử.")
            return
        try:
            path = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV (Excel)", "*.csv"), ("Tất cả", "*.*")],
                initialfile="camera-ai-lich-su.csv",
                title="Xuất lịch sử cảnh báo ra CSV")
            if not path:
                return
            n = history_tools_mod.export_history_csv(
                getattr(self, "_history_visible", []) or [], path)
            messagebox.showinfo("Thành công",
                                f"Đã xuất {n} mục lịch sử ra:\n{path}")
            self.log(f"Da xuat lich su ra CSV: {n} muc")
        except Exception as e:
            log.warning("Loi xuat CSV lich su: %s", e)
            messagebox.showerror("Lỗi", f"Không xuất được CSV: {e}")

    def open_alerts_folder(self):
        path = os.path.abspath("alerts")
        try:
            os.startfile(path)  # Windows
        except Exception:
            messagebox.showinfo("Thu muc alerts", f"Anh/video canh bao luu o:\n{path}")

    # ---------- Cai dat / ban quyen / Telegram ----------
    def save_settings(self):
        try:
            self.config["fall_time"] = float(self.entry_fall.get())
            self.config["out_time"] = float(self.entry_out.get())
            self.config["inactivity_time"] = float(self.entry_inactive.get())
            skip = int(self.entry_skip.get())
            self.config["frame_skip"] = max(1, min(10, skip))
            imgsz = int(self.entry_imgsz.get())
            self.config["imgsz"] = imgsz if imgsz in (320, 416, 640) else 640
            conf = float(self.entry_conf.get())
            self.config["conf"] = max(0.05, min(0.9, conf))
            # v12: backend detector — chi nhan torch/onnx, sai thi
            # ve torch. Co hieu luc tu lan Bam "Bat dau" ke tiep.
            _be = self.entry_backend.get().strip().lower()
            self.config["detector_backend"] = (
                _be if _be in ("torch", "onnx") else "torch")
            self.config["alarm_sound"] = bool(self.alarm_var.get())
            self.config["record_video"] = bool(self.record_var.get())
            self.config["telegram_token"] = self.entry_token.get().strip()
            self.config["telegram_chat_id"] = self.entry_chat.get().strip()
            self.config["second_chat_id"] = self.entry_second_chat.get().strip()
            self.config["audio_enabled"] = bool(self.audio_var.get())
            # v17: nguong am thanh + do dai clip — sai so thi giu
            # gia tri cu (khong chan luu cac cai dat khac).
            try:
                cry_thr = float(self.entry_cry_threshold.get())
                self.config["audio_cry_threshold"] = max(
                    0.01, min(1.0, cry_thr))
            except Exception:
                pass
            try:
                help_thr = float(self.entry_help_threshold.get())
                self.config["audio_help_threshold"] = max(
                    0.01, min(1.0, help_thr))
            except Exception:
                pass
            try:
                clip_s = int(self.entry_clip_seconds.get())
                self.config["audio_clip_seconds"] = max(1, min(10, clip_s))
            except Exception:
                pass
            self.config["test_mode"] = bool(self.test_var.get())
            # v22: FPS thich ung.
            self.config["adaptive_fps"] = bool(self.adaptive_var.get())
            self.config["license_key"] = self.entry_license.get().strip()
            # v18: luon bat — luu 2 toggle moi, ap dung khoa Run
            # ngay (chi ghi Registry khi toggle thay doi y muon;
            # loi Registry thi chi log + hien ghi chu, van luu
            # cac cai dat khac binh thuong).
            self.config["minimize_to_tray"] = bool(self.tray_var.get())
            _autostart_new = bool(self.autostart_var.get())
            self.config["autostart"] = _autostart_new
            # v19: gio yen lang — gio sai dinh dang thi giu gia
            # tri cu (khong chan luu cac cai dat khac).
            self.config["quiet_hours_enabled"] = bool(self.quiet_var.get())
            for _entry, _key, _default in (
                    (self.entry_quiet_start, "quiet_start", "22:00"),
                    (self.entry_quiet_end, "quiet_end", "07:00")):
                try:
                    _v = str(_entry.get()).strip()
                    if parse_quiet_time(_v) is not None:
                        self.config[_key] = _v
                except Exception:
                    pass
            save_config(self.config)
            self._apply_autostart(_autostart_new)
            self._update_license_label()
            self._update_telegram_label()
            messagebox.showinfo("Thanh cong", "Da luu cai dat!")
            self.log("Da luu cai dat")
            return True
        except ValueError:
            messagebox.showerror("Loi", "Vui long nhap so dung cho thoi gian / frame_skip!")
            return False
        except Exception as e:
            log.warning("Loi luu cai dat: %s", e)
            messagebox.showerror("Loi", f"Khong luu duoc cai dat: {e}")
            return False

    # ---------- v18: khoi dong cung Windows ----------
    def _apply_autostart(self, enabled):
        """Ghi/xoa khoa Run theo toggle 'Khoi dong cung Windows'.
        Tra True neu ap dung duoc (hoac khong co winreg — luc do
        chi luu config, hien ghi chu). Khong bao gio raise."""
        if autostart_mod is None:
            return False
        try:
            ok = autostart_mod.set_autostart(enabled)
        except Exception as e:
            log.warning("Loi ap dung khoi dong cung Windows: %s", e)
            return False
        try:
            if ok:
                self.autostart_status_text.set(
                    "Khởi động cùng Windows: ĐÃ BẬT — app sẽ tự mở khi mở máy."
                    if enabled else
                    "Khởi động cùng Windows: ĐÃ TẮT — đã xóa khóa Run.")
            else:
                self.autostart_status_text.set(
                    "Khởi động cùng Windows: KHÔNG áp dụng được trên máy này "
                    "(chỉ hỗ trợ Windows).")
        except Exception:
            pass
        return ok

    # ---------- v13: sao luu / khoi phuc cai dat ----------
    def _backup_settings(self):
        """Xuat cai dat ra file JSON — KHONG gom token Telegram,
        chat ID, ma ban quyen (xem settings_backup.py)."""
        if settings_backup_mod is None:
            messagebox.showerror("Lỗi", "Không tải được module sao lưu.")
            return
        try:
            path = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("JSON", "*.json"), ("Tất cả", "*.*")],
                initialfile="camera-ai-backup.json",
                title="Sao lưu cài đặt Camera AI")
            if not path:
                return
            data = settings_backup_mod.export_settings(self.config)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            messagebox.showinfo(
                "Thành công",
                "Đã sao lưu cài đặt (KHÔNG gồm token Telegram, "
                "chat ID và mã bản quyền).\n"
                f"File: {path}")
            self.log(f"Da sao luu cai dat ra {path}")
        except Exception as e:
            log.warning("Loi sao luu cai dat: %s", e)
            messagebox.showerror("Lỗi", f"Không sao lưu được: {e}")

    def _restore_settings(self):
        """Nhap cai dat tu file sao luu. Token Telegram + ma ban quyen
        tren may nay LUON giu nguyen (file sao luu khong chua chung)."""
        if settings_backup_mod is None:
            messagebox.showerror("Lỗi", "Không tải được module sao lưu.")
            return
        try:
            path = filedialog.askopenfilename(
                filetypes=[("JSON", "*.json"), ("Tất cả", "*.*")],
                title="Khôi phục cài đặt Camera AI")
            if not path:
                return
            with open(path, "r", encoding="utf-8") as f:
                backup = json.load(f)
            self.config = settings_backup_mod.import_settings(
                backup, self.config)
            save_config(self.config)
            self._refresh_settings_entries()
            messagebox.showinfo(
                "Thành công",
                "Đã khôi phục cài đặt.\n"
                "Token Telegram và mã bản quyền trên máy này được "
                "giữ nguyên. Khởi động lại app để áp dụng hết.")
            self.log(f"Da khoi phuc cai dat tu {path}")
        except Exception as e:
            log.warning("Loi khoi phuc cai dat: %s", e)
            messagebox.showerror("Lỗi", f"Không khôi phục được: {e}")

    def _refresh_settings_entries(self):
        """Nap lai cac o nhap cai dat tu self.config (sau khi khoi
        phuc tu file sao luu). Khong luu file, khong doi trang
        thai chay."""
        def _set(entry, value):
            try:
                entry.delete(0, "end")
                entry.insert(0, str(value))
            except Exception:
                pass
        _set(self.entry_fall, self.config.get("fall_time", ""))
        _set(self.entry_out, self.config.get("out_time", ""))
        _set(self.entry_inactive, self.config.get("inactivity_time", ""))
        _set(self.entry_skip, self.config.get("frame_skip", ""))
        _set(self.entry_imgsz, self.config.get("imgsz", ""))
        _set(self.entry_conf, self.config.get("conf", ""))
        _set(self.entry_backend, self.config.get("detector_backend", "torch"))
        _set(self.entry_cry_threshold,
             self.config.get("audio_cry_threshold", 0.5))
        _set(self.entry_help_threshold,
             self.config.get("audio_help_threshold", 0.5))
        _set(self.entry_clip_seconds,
             self.config.get("audio_clip_seconds", 3))
        _set(self.entry_quiet_start,
             self.config.get("quiet_start", "22:00"))
        _set(self.entry_quiet_end,
             self.config.get("quiet_end", "07:00"))
        _set(self.entry_token, self.config.get("telegram_token", ""))
        _set(self.entry_chat, self.config.get("telegram_chat_id", ""))
        _set(self.entry_second_chat, self.config.get("second_chat_id", ""))
        _set(self.entry_license, self.config.get("license_key", ""))
        try:
            self.test_var.set(bool(self.config.get("test_mode", False)))
            self.alarm_var.set(bool(self.config.get("alarm_sound", True)))
            self.record_var.set(bool(self.config.get("record_video", True)))
            self.audio_var.set(bool(self.config.get("audio_enabled", False)))
            self.tray_var.set(bool(self.config.get("minimize_to_tray", True)))
            self.autostart_var.set(bool(self.config.get("autostart", False)))
            self.quiet_var.set(bool(
                self.config.get("quiet_hours_enabled", False)))
            self.adaptive_var.set(bool(
                self.config.get("adaptive_fps", True)))
        except Exception:
            pass
        self._update_license_label()
        self._update_telegram_label()
        self._update_data_hygiene_note()

    def activate_license(self):
        key = self.entry_license.get().strip()
        if license_mod is None:
            messagebox.showerror("Loi", "Khong tai duoc module ban quyen.")
            return
        if not license_mod.validate_license_key(key):
            messagebox.showerror(
                "Ma khong hop le",
                "Ma ban quyen phai bat dau bang CAMERA-AI- va co it nhat 8 ky tu sau do.\n"
                "Vi du: CAMERA-AI-DEMO-2026-XXXX")
            return
        self.config["license_key"] = key
        try:
            save_config(self.config)
        except Exception:
            pass
        self._update_license_label()
        messagebox.showinfo("Thanh cong", "Da kich hoat ban quyen!")
        self.log("Da kich hoat ban quyen")

    def test_telegram(self):
        if not self.save_settings():
            return
        if telegram_alert is None:
            messagebox.showerror("Loi", "Khong tai duoc module Telegram.")
            return
        ok = telegram_alert.send_telegram_message(
            "Test tu Camera AI Windows: ket noi thanh cong!", kind=None)
        if ok:
            messagebox.showinfo("Thanh cong", "Da gui test Telegram, kiem tra dien thoai!")
            self.log("Test Telegram thanh cong")
        else:
            messagebox.showerror("Loi", "Chua gui duoc. Kiem tra Token / Chat ID va mang.")
            self.log("Test Telegram that bai (thieu token/chat_id hoac loi mang)")

    # ---------- v21: huong dan ket noi Telegram tung buoc ----------
    # Wizard 3 buoc: 1) dan token BotFather (kiem tra dinh dang) ->
    # 2) lay Chat ID tu dong tu getUpdates (chon trong danh sach hoac
    # go tay) -> 3) gui tin thu (+ anh khung hinh neu co) roi luu.
    # Token chi luu vao config.json tren may user khi user bam
    # "Luu va dong" sau khi gui thu thanh cong — khong bao gio ghi
    # vao file nao khac, khong in token ra log.
    def _open_telegram_wizard(self):
        """Mo cua so wizard ket noi Telegram. Da mo roi thi dua len
        truoc thay vi mo cua so moi."""
        if telegram_setup_mod is None:
            messagebox.showerror(
                "Lỗi", "Không tải được module telegram_setup.py.")
            return
        existing = getattr(self, "_tgwiz", None)
        if existing is not None:
            try:
                if existing["win"].winfo_exists():
                    existing["win"].lift()
                    existing["win"].focus_set()
                    return
            except Exception:
                pass
            self._tgwiz = None
        win = ui_kit.make_toplevel(self.root)
        win.title("Kết nối Telegram — Camera AI")
        win.geometry("560x620")
        wiz = {
            "win": win, "step": 1,
            "token": tk.StringVar(
                value=self.config.get("telegram_token", "")),
            "manual_chat": tk.StringVar(
                value=self.config.get("telegram_chat_id", "")),
            "chats": [], "selected": None, "chat_id": "",
            "tested": False,
            # Hang doi nhan ket qua tu thread chay nen — luong UI
            # doc qua _tgwiz_poll (giong wizard hieu chinh camera),
            # khong goi win.after tu thread chay nen.
            "queue": queue.Queue(maxsize=2),
        }
        self._tgwiz = wiz
        win.protocol("WM_DELETE_WINDOW", self._tgwiz_close)

        def _wrap(widget, px=520):
            """Nhan huong dan dai: bat xuong dong trong cua so 560 px,
            tranh bi cat chu o me phai (loi thay o smoke v21 lan 1)."""
            try:
                widget.configure(wraplength=px)
            except Exception:
                pass
            return widget

        ui_kit.make_label(win, text="Kết nối Telegram", kind="title").pack(
            anchor="w", padx=16, pady=(12, 0))
        _wrap(ui_kit.make_label(
            win,
            text="3 bước — không cần sửa file tay. Token chỉ lưu trên "
                 "máy này (config.json, đã ẩn khỏi GitHub).",
            kind="muted")).pack(anchor="w", padx=16, pady=2)

        # --- Buoc 1: token ---
        f1 = tk.Frame(win)
        wiz["frames"] = {1: f1}
        ui_kit.make_label(f1, text="Bước 1/3 — Nhập token của bot",
                          kind="section").pack(anchor="w", padx=16, pady=(10, 2))
        _wrap(ui_kit.make_label(
            f1,
            text="Mở Telegram trên điện thoại, tìm @BotFather, gửi /newbot, "
                 "đặt tên cho bot, rồi chép token BotFather trả về và dán "
                 "vào đây.",
            kind="muted")).pack(anchor="w", padx=16, pady=2)
        wiz["entry_token"] = ui_kit.make_entry(f1, show="*", width=420)
        wiz["entry_token"].pack(fill="x", padx=16, pady=6)
        wiz["entry_token"].insert(0, wiz["token"].get())
        wiz["err1"] = tk.StringVar(value="")
        _wrap(ui_kit.make_label(f1, textvariable=wiz["err1"],
                          kind="muted")).pack(anchor="w", padx=16, pady=2)
        row1 = tk.Frame(f1)
        row1.pack(fill="x", padx=16, pady=8)
        ui_kit.make_button(row1, text="📖  Mở hướng dẫn BotFather",
                           kind="secondary",
                           command=lambda: webbrowser.open(
                               telegram_setup_mod.BOTFATHER_URL)).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        ui_kit.make_button(row1, text="Tiếp tục →", kind="confirm",
                           command=self._tgwiz_next_from_step1).pack(
            side="left", fill="x", expand=True, padx=(4, 0))

        # --- Buoc 2: Chat ID ---
        f2 = tk.Frame(win)
        wiz["frames"][2] = f2
        ui_kit.make_label(f2, text="Bước 2/3 — Chọn chat nhận cảnh báo",
                          kind="section").pack(anchor="w", padx=16, pady=(10, 2))
        _wrap(ui_kit.make_label(
            f2,
            text="Trước hết, mở Telegram và gửi /start cho bot vừa tạo "
                 "(hoặc nhắn 1 tin bất kỳ cho bot), rồi bấm nút dưới "
                 "để app tự tìm chat của bạn.",
            kind="muted")).pack(anchor="w", padx=16, pady=2)
        wiz["btn_fetch"] = ui_kit.make_button(
            f2, text="🔍  Lấy Chat ID tự động", kind="confirm",
            command=self._tgwiz_fetch_chats)
        wiz["btn_fetch"].pack(fill="x", padx=16, pady=6)
        wiz["status2"] = tk.StringVar(value="")
        _wrap(ui_kit.make_label(f2, textvariable=wiz["status2"],
                          kind="muted")).pack(anchor="w", padx=16, pady=2)
        wiz["chat_list"] = tk.Listbox(f2, height=6)
        wiz["chat_list"].pack(fill="x", padx=16, pady=4)
        wiz["chat_list"].bind("<<ListboxSelect>>",
                              self._tgwiz_on_chat_select)
        ui_kit.make_label(f2, text="Hoặc nhập Chat ID tay:",
                          kind="muted").pack(anchor="w", padx=16, pady=2)
        wiz["entry_chat"] = ui_kit.make_entry(f2, width=420)
        wiz["entry_chat"].pack(fill="x", padx=16, pady=2)
        wiz["entry_chat"].insert(0, wiz["manual_chat"].get())
        wiz["err2"] = tk.StringVar(value="")
        _wrap(ui_kit.make_label(f2, textvariable=wiz["err2"],
                          kind="muted")).pack(anchor="w", padx=16, pady=2)
        row2 = tk.Frame(f2)
        row2.pack(fill="x", padx=16, pady=8)
        ui_kit.make_button(row2, text="← Quay lại", kind="secondary",
                           command=lambda: self._tgwiz_show_step(1)).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        ui_kit.make_button(row2, text="Tiếp tục →", kind="confirm",
                           command=self._tgwiz_next_from_step2).pack(
            side="left", fill="x", expand=True, padx=(4, 0))

        # --- Buoc 3: gui thu ---
        f3 = tk.Frame(win)
        wiz["frames"][3] = f3
        ui_kit.make_label(f3, text="Bước 3/3 — Gửi tin thử",
                          kind="section").pack(anchor="w", padx=16, pady=(10, 2))
        wiz["summary"] = tk.StringVar(value="")
        _wrap(ui_kit.make_label(f3, textvariable=wiz["summary"],
                          kind="body")).pack(anchor="w", padx=16, pady=2)
        _wrap(ui_kit.make_label(
            f3,
            text="App sẽ gửi 1 tin nhắn thử (kèm ảnh khung hình hiện tại "
                 "nếu camera đang chạy) về chat đã chọn. Gửi được thì "
                 "bấm Lưu — token và Chat ID mới được lưu vào máy.",
            kind="muted")).pack(anchor="w", padx=16, pady=2)
        wiz["btn_send"] = ui_kit.make_button(
            f3, text="📤  Gửi tin thử", kind="confirm",
            command=self._tgwiz_send_test)
        wiz["btn_send"].pack(fill="x", padx=16, pady=6)
        wiz["result3"] = tk.StringVar(value="")
        _wrap(ui_kit.make_label(f3, textvariable=wiz["result3"],
                          kind="muted")).pack(anchor="w", padx=16, pady=2)
        row3 = tk.Frame(f3)
        row3.pack(fill="x", padx=16, pady=8)
        ui_kit.make_button(row3, text="← Quay lại", kind="secondary",
                           command=lambda: self._tgwiz_show_step(2)).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        wiz["btn_save"] = ui_kit.make_button(
            row3, text="💾  Lưu và đóng", kind="confirm",
            command=self._tgwiz_save)
        wiz["btn_save"].pack(side="left", fill="x", expand=True, padx=(4, 0))
        wiz["btn_save"].configure(state="disabled")

        self._tgwiz_show_step(1)

    def _tgwiz_close(self):
        """Dong cua so wizard (khong luu gi — token/Chat ID chi luu
        khi user bam 'Luu va dong' o buoc 3)."""
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        self._tgwiz = None
        try:
            wiz["win"].destroy()
        except Exception:
            pass

    def _tgwiz_show_step(self, step):
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        wiz["step"] = step
        for num, frame in wiz["frames"].items():
            try:
                if num == step:
                    frame.pack(fill="both", expand=True)
                else:
                    frame.pack_forget()
            except Exception:
                pass

    def _tgwiz_next_from_step1(self):
        """Buoc 1 -> 2: chi kiem tra DINH DANG token (khong goi
        mang) — token sai that nhung dung dinh dang van qua, buoc
        2/3 se bao loi that tu Telegram."""
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        token = wiz["entry_token"].get().strip()
        ok, err = telegram_setup_mod.validate_token_format(token)
        if not ok:
            wiz["err1"].set(f"❌ {err}")
            return
        wiz["err1"].set("")
        wiz["token"].set(token)
        self._tgwiz_show_step(2)

    def _tgwiz_poll(self):
        """Doc ket qua tu thread chay nen (hang doi) o luong UI —
        giong wizard hieu chinh camera: ket qua ve qua queue, luong
        UI tu poll (win.after) thay vi thread chay nen goi win.after
        (race khi main thread dang ngu / chua vao mainloop)."""
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        try:
            item = wiz["queue"].get_nowait()
        except Exception:
            try:
                wiz["win"].after(50, self._tgwiz_poll)
            except Exception:
                pass
            return
        if not item:
            return
        if item[0] == "chats":
            self._tgwiz_on_chats(item[1], item[2])
        elif item[0] == "sent":
            self._tgwiz_on_test_sent(item[1], item[2], item[3], item[4],
                                     item[5])

    def _tgwiz_fetch_chats(self):
        """Buoc 2: goi getUpdates o thread rieng (khong dong UI).
        Ket qua ve qua hang doi, luong UI doc o _tgwiz_poll."""
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        try:
            wiz["btn_fetch"].configure(state="disabled")
        except Exception:
            pass
        wiz["status2"].set("Đang hỏi Telegram...")
        token = wiz["token"].get()

        def _work():
            chats, err = telegram_setup_mod.fetch_updates(token)
            try:
                wiz["queue"].put_nowait(("chats", chats, err))
            except Exception:
                pass

        threading.Thread(target=_work, daemon=True).start()
        try:
            wiz["win"].after(50, self._tgwiz_poll)
        except Exception:
            pass

    def _tgwiz_on_chats(self, chats, err):
        """Nhan ket qua getUpdates (chay o main thread)."""
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        try:
            wiz["btn_fetch"].configure(state="normal")
        except Exception:
            pass
        if err:
            wiz["status2"].set(f"❌ {err}")
            return
        wiz["chats"] = list(chats or [])
        try:
            wiz["chat_list"].delete(0, "end")
            for c in wiz["chats"]:
                wiz["chat_list"].insert(
                    "end", f"{c['display']}  (id: {c['chat_id']})")
        except Exception:
            pass
        if not wiz["chats"]:
            wiz["status2"].set(
                "Không thấy chat nào — hãy mở Telegram, gửi /start cho "
                "bot rồi bấm lại nút trên.")
        else:
            wiz["status2"].set(
                f"Tìm thấy {len(wiz['chats'])} chat — chọn 1 dòng rồi "
                "bấm Tiếp tục.")

    def _tgwiz_on_chat_select(self, event=None):
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        try:
            sel = wiz["chat_list"].curselection()
            if not sel:
                return
            idx = int(sel[0])
            if 0 <= idx < len(wiz["chats"]):
                wiz["selected"] = wiz["chats"][idx]["chat_id"]
                wiz["err2"].set("")
        except Exception:
            pass

    def _tgwiz_next_from_step2(self):
        """Buoc 2 -> 3: chot Chat ID (uu tien chat da chon, neu
        khong thi so go tay)."""
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        chat_id, err = telegram_setup_mod.resolve_chat_id(
            wiz.get("selected"), wiz["entry_chat"].get())
        if err:
            wiz["err2"].set(f"❌ {err}")
            return
        wiz["err2"].set("")
        wiz["chat_id"] = chat_id
        wiz["summary"].set(
            f"Bot token: ••••••{wiz['token'].get()[-4:]}   •   "
            f"Chat nhận cảnh báo: {chat_id}")
        wiz["tested"] = False
        wiz["result3"].set("")
        try:
            wiz["btn_save"].configure(state="disabled")
        except Exception:
            pass
        self._tgwiz_show_step(3)

    def _tgwiz_send_test(self):
        """Buoc 3: gui tin thu (+ anh khung hinh neu co) o thread
        rieng. Chi khi gui duoc moi mo nut Luu."""
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        try:
            wiz["btn_send"].configure(state="disabled")
        except Exception:
            pass
        wiz["result3"].set("Đang gửi tin thử...")
        token = wiz["token"].get()
        chat_id = wiz["chat_id"]
        # Anh thu: khung hinh hien tai (neu camera dang chay).
        photo_path = None
        try:
            frame = getattr(self, "last_frame", None)
            if frame is not None and cv2 is not None:
                os.makedirs("alerts", exist_ok=True)
                photo_path = os.path.join("alerts", "test_telegram.jpg")
                if not cv2.imwrite(photo_path, frame):
                    photo_path = None
        except Exception:
            photo_path = None

        def _work():
            ok_msg, err = telegram_setup_mod.send_test_message(
                token, chat_id)
            photo_sent = False
            photo_err = None
            if ok_msg and photo_path:
                photo_sent, photo_err = (
                    telegram_setup_mod.send_test_photo(
                        token, chat_id, photo_path,
                        caption="Ảnh thử từ Camera AI"))
            try:
                wiz["queue"].put_nowait(
                    ("sent", ok_msg, err, photo_sent, photo_err,
                     photo_path is not None))
            except Exception:
                pass

        threading.Thread(target=_work, daemon=True).start()
        try:
            wiz["win"].after(50, self._tgwiz_poll)
        except Exception:
            pass

    def _tgwiz_on_test_sent(self, ok_msg, err, photo_sent, photo_err,
                            had_photo):
        """Nhan ket qua gui thu (chay o main thread)."""
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None:
            return
        try:
            wiz["btn_send"].configure(state="normal")
        except Exception:
            pass
        if not ok_msg:
            wiz["result3"].set(f"❌ Không gửi được: {err}")
            return
        wiz["tested"] = True
        if had_photo:
            note = ("Ảnh gửi kèm: đã gửi." if photo_sent
                    else f"Ảnh gửi kèm: chưa gửi được ({photo_err}).")
        else:
            note = "Chưa có ảnh kèm (camera chưa có khung hình)."
        wiz["result3"].set(
            f"✅ Đã gửi tin thử — kiểm tra điện thoại! {note}")
        try:
            wiz["btn_save"].configure(state="normal")
        except Exception:
            pass
        self.log("Wizard Telegram: gui tin thu thanh cong")

    def _tgwiz_save(self):
        """Luu token + Chat ID vao config (chi tren may user) roi
        dong wizard. Chi goi duoc sau khi gui thu thanh cong."""
        wiz = getattr(self, "_tgwiz", None)
        if wiz is None or not wiz.get("tested"):
            return
        self.config["telegram_token"] = wiz["token"].get().strip()
        self.config["telegram_chat_id"] = wiz["chat_id"]
        try:
            save_config(self.config)
        except Exception as e:
            log.warning("Wizard Telegram: khong luu duoc config: %s", e)
            messagebox.showerror("Lỗi", f"Không lưu được cài đặt: {e}")
            return
        self._refresh_settings_entries()
        self._update_telegram_label()
        self.log("Wizard Telegram: da luu token + Chat ID")
        self._tgwiz_close()
        messagebox.showinfo(
            "Thành công",
            "Đã kết nối Telegram! App sẽ gửi cảnh báo về chat đã chọn.")

    # ---------- v8: bao cao hanh vi hang ngay qua Telegram ----------
    # 1 tin tom tat / ngay (mac dinh 21h), khong dung co che 3 lan /
    # 5 phut / ack cua canh bao te nga, khong gui cho nguoi thu 2.
    def _maybe_send_digest(self, now=None):
        """Gui tu dong neu da qua digest_hour hom nay va chua gui.
        Goi toi da 1 lan / 60 giay tu _poll_display."""
        if digest_mod is None or telegram_alert is None:
            return
        now = now or datetime.now()
        if not digest_mod.should_send_digest(
                now, self.config.get("last_digest_date", ""),
                self.config.get("digest_hour", 21),
                self.config.get("digest_enabled", True)):
            return
        self._send_digest_async(now.strftime("%Y-%m-%d"))

    def send_digest_now(self):
        """Nut 'Gui bao cao hom nay': gui bao cao cua ngay hien tai
        ngay lap tuc (du chua toi digest_hour)."""
        if digest_mod is None:
            messagebox.showerror("Lỗi", "Thiếu module digest.py trong thư mục app.")
            return
        if self._digest_sending:
            return
        self._send_digest_async(datetime.now().strftime("%Y-%m-%d"))

    def _send_digest_async(self, day, weekly=False):
        """Xay dung noi dung roi gui o thread rieng (khong dong UI
        trong luc cho Telegram). Chi gui khi chua co luong gui nao.
        weekly=True: bao cao tuan 7 ngay ket thuc `day` (Chu nhat),
        can ActivityStore; weekly=False: bao cao ngay nhu cu."""
        if self._digest_sending:
            return
        if telegram_alert is None or digest_mod is None:
            self.log("Không gửi được báo cáo: thiếu module Telegram/digest")
            return
        try:
            if weekly:
                if self.activity is None:
                    self.log("Không gửi được báo cáo tuần: "
                             "thiếu module activity.py")
                    return
                text = digest_mod.build_weekly_digest(self.activity, day)
            else:
                text = digest_mod.build_daily_digest(self.history.load(), day)
        except Exception as e:
            log.warning("Loi xay dung bao cao: %s", e)
            self.log("Không xây dựng được báo cáo")
            return
        self._digest_sending = True
        for btn in self._digest_buttons:
            try:
                btn.configure(state="disabled")
            except Exception:
                pass

        def _send():
            ok = False
            try:
                # kind=None: tin thuong, khong kem nut ack.
                ok = bool(telegram_alert.send_telegram_message(text, kind=None))
            except Exception as e:
                log.warning("Loi gui bao cao: %s", e)
            self.root.after(
                0, lambda: self._digest_send_done(ok, day, weekly))

        threading.Thread(target=_send, daemon=True).start()

    def _digest_send_done(self, ok, day, weekly=False):
        """Chay o luong UI sau khi gui xong: mo lai nut, ghi log,
        chi ghi ngay da gui khi gui thanh cong. Bao cao tuan ghi
        last_weekly_digest_date, bao cao ngay ghi last_digest_date."""
        self._digest_sending = False
        for btn in self._digest_buttons:
            try:
                btn.configure(state="normal")
            except Exception:
                pass
        kind_vn = "tuần" if weekly else "ngày"
        if ok:
            if weekly:
                self.config["last_weekly_digest_date"] = day
            else:
                self.config["last_digest_date"] = day
            try:
                save_config(self.config)
            except Exception as e:
                log.warning("Loi luu ngay gui bao cao: %s", e)
            self.log(f"Đã gửi báo cáo {kind_vn} {day} qua Telegram")
        else:
            self.log(f"Gửi báo cáo {kind_vn} thất bại "
                     "(kiểm tra Token / Chat ID và mạng)")

    # ---------- v16: bao cao tuan + the "Hom nay" ----------
    def _maybe_send_weekly_digest(self, now=None):
        """Gui tu dong vao Chu nhat sau digest_hour, 1 lan / tuan.
        Goi toi da 1 lan / 60 giay tu _poll_display (chung khoi
        kiem tra voi bao cao ngay)."""
        if digest_mod is None or telegram_alert is None:
            return
        if self.activity is None:
            return
        now = now or datetime.now()
        if not digest_mod.should_send_weekly_digest(
                now, self.config.get("last_weekly_digest_date", ""),
                self.config.get("digest_hour", 21),
                self.config.get("digest_enabled", True)
                and self.config.get("weekly_digest_enabled", True)):
            return
        self._send_digest_async(now.strftime("%Y-%m-%d"), weekly=True)

    def send_weekly_digest_now(self):
        """Nut 'Gui bao cao tuan' (the Hom nay): gui bao cao 7 ngay
        ket thuc hom nay ngay lap tuc (du chua toi Chu nhat 21h)."""
        if digest_mod is None:
            messagebox.showerror("Lỗi", "Thiếu module digest.py trong thư mục app.")
            return
        if self.activity is None:
            messagebox.showerror(
                "Lỗi", "Thiếu module activity.py trong thư mục app.")
            return
        if self._digest_sending:
            return
        self._send_digest_async(datetime.now().strftime("%Y-%m-%d"),
                                weekly=True)

    def _activity_camera_name(self):
        """Ten camera dang chon (de ghi phut hoat dong theo camera).
        Loi thi tra 'Camera 1', khong bao gio raise."""
        try:
            return str(self._selected_camera().get("name") or "Camera 1")
        except Exception:
            return "Camera 1"

    @staticmethod
    def _sample_activity_tracks(track_results):
        """Mau hoat dong phut nay tu ket qua PersonTracker:
        (co nguoi khong, so giay khong cu dong lon nhat, co ai dang
        ngu khong). activity_mod None thi ngu = False (khong crash
        khi thieu module)."""
        person_found = False
        inactive = 0.0
        sleeping = False
        for tr in track_results or []:
            st = tr.get("state") or {}
            if not st.get("person_found"):
                continue
            person_found = True
            try:
                inactive = max(inactive,
                               float(st.get("inactive_seconds") or 0.0))
            except Exception:
                pass
            if activity_mod is not None and activity_mod.is_sleeping(
                    st, tr.get("box")):
                sleeping = True
        return (person_found, inactive, sleeping)

    @staticmethod
    def _sample_activity_single(state, box):
        """Mau hoat dong phut nay cho duong fallback 1 DetectorState
        (thieu tracker.py): cung bo 3 nhu _sample_activity_tracks."""
        if not isinstance(state, dict):
            return (False, 0.0, False)
        person_found = bool(state.get("person_found"))
        try:
            inactive = float(state.get("inactive_seconds") or 0.0)
        except Exception:
            inactive = 0.0
        sleeping = bool(
            activity_mod is not None and person_found
            and activity_mod.is_sleeping(state, box))
        return (person_found, inactive, sleeping)

    def _run_data_hygiene(self):
        """v20: cat tia du lieu cu (luong rieng, khong chan UI).
        - ActivityStore: chi giu activity_keep_days ngay gan nhat.
        - alerts/: xoa anh / clip / ghi am cu hon
          alert_media_keep_days ngay (khong xoa file hom nay).
        Chi ghi log; khong bao gio raise."""
        removed_days = 0
        removed_files = 0
        try:
            if self.activity is not None:
                removed_days = self.activity.prune(
                    int(self.config.get("activity_keep_days", 30)))
        except Exception as e:
            log.warning("Khong cat tia duoc du lieu hoat dong: %s", e)
        try:
            removed_files = cleanup_old_alert_media(
                "alerts",
                int(self.config.get("alert_media_keep_days", 30)))
        except Exception as e:
            log.warning("Khong don duoc media canh bao cu: %s", e)
        if removed_days or removed_files:
            log.info("Ve sinh du lieu: da xoa %d ngay hoat dong cu, "
                     "%d file media cu", removed_days, removed_files)

    def _start_data_hygiene(self):
        """v20: chay _run_data_hygiene trong luong rieng (mo app /
        sang ngay moi). Ghi ngay truoc khi chay de khong chay
        trung 2 lan trong cung 1 ngay."""
        try:
            self._last_hygiene_date = datetime.now().strftime("%Y-%m-%d")
            threading.Thread(target=self._run_data_hygiene,
                             daemon=True).start()
        except Exception:
            pass

    def _update_data_hygiene_note(self):
        """v20: cap nhat ghi chu du lieu o the Cai dat (luong
        chinh — khong goi tu luong worker)."""
        try:
            text_var = getattr(self, "data_hygiene_text", None)
            if text_var is None:
                return
            days = (self.activity.day_count()
                    if self.activity is not None else 0)
            text_var.set(
                f"💾 Dữ liệu hoạt động: đang lưu {days} ngày "
                f"(giữ tối đa "
                f"{self.config.get('activity_keep_days', 30)} ngày, "
                f"tự cắt tỉa khi mở app). Ảnh / clip / ghi âm cảnh báo "
                f"cũ hơn {self.config.get('alert_media_keep_days', 30)} "
                f"ngày tự xóa (không xóa file hôm nay).")
        except Exception:
            pass

    def _activity_tick(self, now):
        """v16: ghi 1 phut hoat dong vao ActivityStore khi sang phut
        moi (wall-clock). Goi tu worker loop moi frame — re, chi ghi
        khi phut thay doi. Dung mau moi nhat (_activity_sample) de
        phan loai phut vua qua + cap nhat phien ngu."""
        if self.activity is None or activity_mod is None:
            return
        minute = datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M")
        if minute == self._activity_minute:
            return
        self._activity_minute = minute
        sample = self._activity_sample or (False, 0.0, False)
        person_found, inactive_seconds, sleeping = sample
        state = activity_mod.classify_minute(person_found,
                                             inactive_seconds)
        try:
            self.activity.record_minute(minute[:10],
                                        self._activity_camera_name(),
                                        state)
            self.activity.tick_sleep(datetime.fromtimestamp(now),
                                     sleeping)
        except Exception as e:
            log.warning("Loi ghi hoat dong: %s", e)

    def _sleep_line(self, summary):
        """Dong giac ngu cho the Hom nay:
        - co phien ngu ket thuc hom nay: 'Ngủ đêm qua: 22:30 – 06:15 (7h45)'
        - dang ngu (phien dang mo): 'Đang ngủ từ 22:30'
        - chua co: 'Ngủ đêm qua: chưa có dữ liệu'."""
        if summary.get("sleep_start"):
            return ("😴 Ngủ đêm qua: " + activity_mod.format_sleep(
                summary["sleep_start"], summary["sleep_end"],
                summary["sleep_minutes"]))
        last = self.activity.last_sleep() if self.activity is not None \
            else None
        if last is not None and last[3]:
            return f"😴 Đang ngủ từ {str(last[0])[11:16]}"
        return "😴 Ngủ đêm qua: chưa có dữ liệu"

    def _refresh_dashboard(self):
        """v16: cap nhat the 'Hom nay' tu ActivityStore (1 lan /
        phut, goi tu _poll_display; mo app len cung goi 1 lan de
        hien ngay so hom nay tu lan chay truoc). Khong co store thi
        giu nguyen text mac dinh."""
        if self.activity is None or activity_mod is None:
            return
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            s = self.activity.day_summary(today)
            self.dash_alerts_text.set(
                f"⚠️ Té ngã: {s['falls']}  •  "
                f"Ra khỏi vùng: {s['zone_exits']}  •  "
                f"Không cử động: {s['inactivity_alerts']}")
            total = (s["active_min"] + s["inactive_min"]
                     + s["absent_min"])
            for key, var in (("active", self.dash_active_text),
                             ("inactive", self.dash_inactive_text),
                             ("absent", self.dash_absent_text)):
                mins = s[f"{key}_min"]
                var.set(activity_mod.format_minutes(mins))
                bar = self._dash_bars.get(key)
                if bar is not None:
                    frac = (mins / total) if total > 0 else 0.0
                    ui_kit.set_progress(bar, frac)
            self.dash_sleep_text.set(self._sleep_line(s))
            self.dash_uptime_text.set(
                "⏱️ Giám sát hôm nay: "
                + activity_mod.format_minutes(s["uptime_min"])
                + " (chỉ tính lúc app đang giám sát)")
            self._dashboard_last_refresh = time.time()
        except Exception as e:
            log.warning("Loi cap nhat dashboard: %s", e)

    # ---------- v11: kiem tra ban moi (xem updater.py) ----------
    # Chi hien banner dan toi GitHub, KHONG tu tai / tu cai.
    def _show_update_banner(self, latest):
        """Hien banner vang tren video: co ban moi v<latest>.
        Goi tu luong UI (qua root.after), khong goi tu thread."""
        try:
            self._update_latest = latest
            self.update_banner.configure(
                text=f"⬆  Có bản mới Camera AI v{latest} — "
                     "bấm vào đây để xem trên GitHub (không tự tải / cài).")
            if not self._update_banner_visible:
                self.update_banner.pack(fill="x", pady=(0, 8),
                                        before=self._video_card)
                self._update_banner_visible = True
                # v9: banner chiem them cho doc -> tinh lai video.
                self.root.after_idle(self._fit_video_height)
        except Exception:
            pass

    def _show_trial_banner(self, text):
        """v19: hien banner vang nhac dung thu (tren video, nhu
        banner cap nhat). Goi tu luong UI."""
        try:
            self.trial_banner_text.configure(text=text)
            if not self._trial_banner_visible:
                self.trial_banner.pack(fill="x", pady=(0, 8),
                                       before=self._video_card)
                self._trial_banner_visible = True
                self.root.after_idle(self._fit_video_height)
        except Exception:
            pass

    def _hide_trial_banner(self):
        """v19: an banner nhac dung thu (da co key / con nhieu ngay)."""
        try:
            if self._trial_banner_visible:
                self.trial_banner.pack_forget()
                self._trial_banner_visible = False
                self.root.after_idle(self._fit_video_height)
        except Exception:
            pass

    def _update_trial_banner(self):
        """v19: tinh lai banner nhac dung thu tu license hien tai.
        - Con <= 3 ngay: 'Dùng thử còn X ngày (hết ngày DD/MM/YYYY)
          — Nhập mã bản quyền để tiếp tục'.
        - Da het han: nhac nhap ma de tiep tuc giam sat.
        - Da co key / con > 3 ngay: an banner.
        Goi moi khi _update_license_label chay (mo app, luu cai
        dat, kich hoat ma, khoi phuc sao luu)."""
        if license_mod is None:
            return
        try:
            st = license_mod.trial_reminder_state(self.config)
        except Exception:
            return
        if not st.get("show"):
            self._hide_trial_banner()
            return
        end = st.get("end_label") or ""
        if st.get("expired"):
            text = ("⛔  Đã hết hạn dùng thử"
                    + (f" (hết ngày {end})" if end else "")
                    + " — nhập mã bản quyền vào mục Bản quyền rồi bấm "
                      "'Kích hoạt mã' để tiếp tục giám sát.")
        else:
            text = (f"⏰  Dùng thử còn {st.get('days_left')} ngày"
                    + (f" (hết ngày {end})" if end else "")
                    + " — nhập mã bản quyền để tiếp tục.")
        self._show_trial_banner(text)

    def _focus_license_entry(self):
        """v19: nut tren banner dung thu — mo muc Ban quyen (neu
        dang thu gon) roi dua con tro vao o nhap ma ban quyen."""
        try:
            entry = self._sections.get("Bản quyền")
            if entry is not None and not entry[2]:
                self._toggle_section("Bản quyền")
            self.entry_license.focus_set()
            self.entry_license.select_range(0, "end")
        except Exception:
            pass

    def _hide_update_banner(self):
        try:
            if self._update_banner_visible:
                self.update_banner.pack_forget()
                self._update_banner_visible = False
                self.root.after_idle(self._fit_video_height)
        except Exception:
            pass

    def _open_update_page(self):
        """Bam vao banner cap nhat: mo trang GitHub tren trinh
        duyet de user tu xem / tai ban moi."""
        url = (updater_mod.REPO_URL if updater_mod is not None
               else "https://github.com/NguyenTienAnh134/camera-ai")
        try:
            webbrowser.open(url)
        except Exception as e:
            log.warning("Khong mo duoc trinh duyet: %s", e)
        self.log(f"Đã mở trang GitHub để xem bản mới: {url}")

    def _auto_update_check(self):
        """Tu dong kiem tra 1 lan / ngay (goi 1 lan sau khi mo app
        5 giay). Loi mang thi bo qua, mai kiem tra lai."""
        if not self.config.get("update_check_enabled", True):
            return
        today = datetime.now().strftime("%Y-%m-%d")
        if self.config.get("last_update_check_date", "") == today:
            return  # hom nay da kiem tra roi
        self._check_update_async(manual=False)

    def check_update_now(self):
        """Nut 'Kiem tra cap nhat' (muc Ban quyen): kiem tra ngay,
        bao ket qua bang hop thoai (user tu bam nen hop thoai duoc)."""
        if updater_mod is None:
            messagebox.showerror("Lỗi", "Thiếu module updater.py trong thư mục app.")
            return
        if self._update_checking:
            return
        self._check_update_async(manual=True)

    def _check_update_async(self, manual=False):
        """Chay kiem tra o thread rieng (khong dong UI luc cho
        mang); ket qua ve luong UI qua _update_check_done."""
        if updater_mod is None or self._update_checking:
            return
        self._update_checking = True

        def _run():
            try:
                available, latest, url = updater_mod.check_for_update(
                    updater_mod.current_version())
            except Exception as e:
                log.warning("Loi kiem tra cap nhat: %s", e)
                available, latest, url = False, None, None
            self.root.after(
                0, lambda: self._update_check_done(available, latest, url, manual))

        threading.Thread(target=_run, daemon=True).start()

    def _update_check_done(self, available, latest, url, manual):
        """Chay o luong UI sau khi kiem tra xong: ghi ngay da kiem
        tra (du co ban moi hay khong), hien/an banner, bao user
        neu la kiem tra bang tay."""
        self._update_checking = False
        today = datetime.now().strftime("%Y-%m-%d")
        self.config["last_update_check_date"] = today
        try:
            save_config(self.config)
        except Exception as e:
            log.warning("Loi luu last_update_check_date: %s", e)
        cur = updater_mod.current_version() if updater_mod is not None else "?"
        if available and latest:
            self._show_update_banner(latest)
            self.log(f"Có bản mới Camera AI v{latest} — xem trên GitHub")
            if manual:
                messagebox.showinfo(
                    "Có bản mới",
                    f"Đã có Camera AI v{latest} (bạn đang dùng v{cur}).\n"
                    "Bấm vào banner vàng trên video để xem trên GitHub.")
        else:
            self._hide_update_banner()
            if latest:
                try:
                    self.update_status_text.set(
                        f"Phiên bản hiện tại: v{cur} (mới nhất, kiểm tra {today})")
                except Exception:
                    pass
            if manual:
                messagebox.showinfo(
                    "Kiểm tra cập nhật",
                    f"Bạn đang dùng bản mới nhất (v{cur}).")

    # ---------- v6: wizard hieu chinh camera (1 phut, bo qua duoc) ----------
    # Luong: buoc 1 dung thang 10 giay (do tam + chieu cao hop) ->
    # buoc 2 nam tren giuong/ghe 5 giay (goi y vung giuong) -> buoc 3
    # hien vung an toan goi y, bam Luu de ap dung vao config.json.
    # Logic tinh toan o calibration.py (test duoc headless); o day chi
    # la UI + doc camera + chay YOLO o thread rieng. Wizard dung
    # camera rieng nen chi mo khi app DANG DUNG (khong giam sat).
    def open_calibration_wizard(self):
        if self._wiz is not None:
            try:
                self._wiz["win"].lift()
            except Exception:
                pass
            return
        if self.running:
            messagebox.showinfo(
                "Hiệu chỉnh camera",
                "Hãy bấm Dừng trước, rồi mở hiệu chỉnh lại.")
            return
        # v10: wizard chi do duoc camera USB (no mo VideoCapture(0)).
        # Camera IP thi hieu chinh bang cach keo chuot ve vung tren video.
        if self._selected_camera().get("type") == "rtsp":
            messagebox.showinfo(
                "Hiệu chỉnh camera",
                "Camera IP không dùng được wizard hiệu chỉnh.\n"
                "Hãy kéo chuột trên video để vẽ vùng an toàn cho "
                "camera này, hoặc chọn 1 camera USB để hiệu chỉnh.")
            return
        if cv2 is None:
            messagebox.showerror(
                "Lỗi", "Thiếu OpenCV — chạy: pip install -r requirements.txt")
            return
        if calibration_mod is None:
            messagebox.showerror(
                "Lỗi", "Thiếu module calibration.py trong thư mục app.")
            return
        self._start_wizard()

    def _start_wizard(self):
        win = ui_kit.make_toplevel(self.root)
        win.title("Hiệu chỉnh camera — 1 phút")
        win.geometry("720x640")
        wiz = {"win": win, "step": 1, "stop": False,
               "queue": queue.Queue(maxsize=2),
               "standing": [], "lying": [], "sampling": None,
               "sampling_end": 0.0, "photo": None, "last_box": None,
               "model": None, "measured": {1: None, 2: None}}
        self._wiz = wiz
        win.protocol("WM_DELETE_WINDOW", self._wiz_skip)

        ui_kit.make_label(win, text="Hiệu chỉnh camera", kind="title").pack(
            anchor="w", padx=16, pady=(12, 0))
        ui_kit.make_label(
            win,
            text="Mỗi nhà đặt camera khác nhau nên app cần đo 1 lần: "
                 "đứng thẳng, nằm lên giường, rồi app tự gợi ý vùng an toàn. "
                 "Bỏ qua được — app vẫn chạy bằng vùng mặc định.",
            kind="muted").pack(anchor="w", padx=16, pady=2)
        wiz["preview"] = tk.Canvas(win, width=640, height=360, bg="black",
                                   highlightthickness=0)
        wiz["preview"].pack(padx=16, pady=8)
        wiz["preview"].create_text(
            320, 180, text="Đang mở camera...", fill="white",
            font=("Segoe UI", 12))
        wiz["instr"] = tk.StringVar(value="")
        ui_kit.make_label(win, textvariable=wiz["instr"], kind="body").pack(
            anchor="w", padx=16, pady=2)
        wiz["count"] = tk.StringVar(value="")
        ui_kit.make_label(win, textvariable=wiz["count"], kind="section").pack(
            anchor="w", padx=16, pady=2)
        wiz["result"] = tk.StringVar(value="")
        ui_kit.make_label(win, textvariable=wiz["result"], kind="muted").pack(
            anchor="w", padx=16, pady=2)

        row = tk.Frame(win)
        row.pack(fill="x", padx=16, pady=10)
        wiz["btn_measure"] = ui_kit.make_button(
            row, text="▶  Bắt đầu đo (10 giây)", kind="confirm",
            command=self._wiz_start_sampling)
        wiz["btn_measure"].pack(side="left", fill="x", expand=True, padx=(0, 4))
        wiz["btn_next"] = ui_kit.make_button(
            row, text="Tiếp theo →", kind="secondary",
            command=self._wiz_next_step)
        wiz["btn_next"].pack(side="left", fill="x", expand=True, padx=4)
        wiz["btn_next"].configure(state="disabled")
        wiz["btn_skip"] = ui_kit.make_button(
            row, text="Bỏ qua", kind="secondary", command=self._wiz_skip)
        wiz["btn_skip"].pack(side="left", fill="x", expand=True, padx=(4, 0))

        self._wiz_show_step()
        threading.Thread(target=self._wiz_capture, daemon=True).start()
        win.after(50, self._wiz_poll)

    def _wiz_show_step(self):
        wiz = self._wiz
        if wiz is None:
            return
        step = wiz["step"]
        if step == 1:
            wiz["instr"].set(
                "Bước 1/3 — Đứng thẳng: đứng trước camera, thấy toàn thân, "
                "rồi bấm 'Bắt đầu đo (10 giây)'. Đứng yên trong lúc đo.")
            wiz["btn_measure"].configure(text="▶  Bắt đầu đo (10 giây)")
            wiz["btn_next"].configure(text="Tiếp theo →", state="disabled")
            wiz["count"].set("")
            wiz["result"].set("")
        elif step == 2:
            wiz["instr"].set(
                "Bước 2/3 — Nằm lên giường/ghế: nằm như khi ngủ trưa, "
                "rồi bấm 'Bắt đầu đo (5 giây)'. App dùng hộp này để gợi ý "
                "vùng giường (nằm trong vùng giường thì không báo té ngã).")
            wiz["btn_measure"].configure(text="▶  Bắt đầu đo (5 giây)")
            wiz["btn_next"].configure(text="Tiếp theo →", state="disabled")
            wiz["count"].set("")
            wiz["result"].set("")
        else:
            cal = calibration_mod.build_calibration(
                wiz["standing"], wiz["lying"])
            if cal is None:
                wiz["instr"].set(
                    "Bước 3/3 — Không đo được người ở bước nào cả. "
                    "Bấm 'Bỏ qua' để dùng vùng mặc định, hoặc quay lại đo.")
                wiz["result"].set("")
                wiz["btn_measure"].configure(state="disabled")
                wiz["btn_next"].configure(text="← Đo lại từ đầu",
                                         state="normal")
                return
            wiz["calibration"] = cal
            wiz["instr"].set(
                "Bước 3/3 — Vùng gợi ý (xem bên dưới). Bấm 'Giữ vùng này "
                "và lưu' để áp dụng, hoặc 'Bỏ qua' để giữ vùng cũ.")
            wiz["result"].set(calibration_mod.calibration_summary(cal)
                               + (f"  •  Vùng an toàn gợi ý: {cal.get('suggested_safe_zone')}"
                                  if cal.get("suggested_safe_zone") else ""))
            wiz["btn_measure"].configure(state="disabled")
            wiz["btn_next"].configure(text="✓  Giữ vùng này và lưu",
                                     state="normal")

    def _wiz_capture(self):
        """Thread rieng cua wizard: doc camera + YOLO, day (frame, box)
        vao queue cho main thread ve. Loi thi gui None (UI bao loi)."""
        wiz = self._wiz
        if wiz is None:
            return
        cap = None
        model = None
        try:
            if YOLO is not None:
                try:
                    model = YOLO("yolov8n.pt")
                    wiz["model"] = model
                except Exception as e:
                    log.warning("Wizard khong nap duoc YOLO: %s", e)
            # v10: mo dung camera dang chon (USB index bat ky), khong
            # phai luc nao cung VideoCapture(0).
            if cameras_mod is not None:
                cap = cameras_mod.open_capture(self._selected_camera())
            else:
                cap = cv2.VideoCapture(0)
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            if cap is None or not cap.isOpened():
                wiz["queue"].put(("error", None))
                return
            idx = 0
            while not wiz["stop"]:
                ok, frame = cap.read()
                if not ok or frame is None:
                    time.sleep(0.05)
                    continue
                frame = cv2.resize(frame, (640, 480))
                box = None
                if model is not None and idx % 3 == 0:
                    try:
                        results = model(
                            frame, imgsz=int(self.config.get("imgsz", 640)),
                            conf=float(self.config.get("conf", 0.25)),
                            verbose=False)
                        box = self._largest_person_box(results)
                    except Exception:
                        box = None
                idx += 1
                try:
                    wiz["queue"].put_nowait((frame, box))
                except queue.Full:
                    try:
                        wiz["queue"].get_nowait()
                    except queue.Empty:
                        pass
                    try:
                        wiz["queue"].put_nowait((frame, box))
                    except queue.Full:
                        pass
        except Exception as e:
            log.warning("Loi capture wizard: %s", e)
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass

    def _wiz_poll(self):
        wiz = self._wiz
        if wiz is None:
            return
        item = None
        try:
            while True:
                item = wiz["queue"].get_nowait()
        except queue.Empty:
            pass
        if isinstance(item, tuple) and item[0] == "error":
            wiz["result"].set(
                "Không mở được camera — kiểm tra webcam / camera USB "
                "rồi đóng wizard mở lại.")
            wiz["btn_measure"].configure(state="disabled")
        elif item is not None:
            frame, box = item
            wiz["last_box"] = box
            if wiz["sampling"] == 1 and box is not None:
                wiz["standing"].append(box)
            elif wiz["sampling"] == 2 and box is not None:
                wiz["lying"].append(box)
            self._wiz_draw(frame, box)
        try:
            wiz["win"].after(50, self._wiz_poll)
        except Exception:
            pass

    def _wiz_draw(self, frame, box):
        wiz = self._wiz
        if wiz is None or Image is None or ImageTk is None:
            return
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb).resize((640, 360), Image.LANCZOS)
            photo = ImageTk.PhotoImage(image=img)
            wiz["photo"] = photo
            canvas = wiz["preview"]
            canvas.delete("all")
            canvas.create_image(0, 0, anchor="nw", image=photo)
            if box is not None:
                x1, y1, x2, y2 = box
                sx, sy = 640 / 640.0, 360 / 480.0
                canvas.create_rectangle(x1 * sx, y1 * sy, x2 * sx, y2 * sy,
                                        outline="#22C55E", width=2)
        except Exception as e:
            log.warning("Loi ve preview wizard: %s", e)

    def _wiz_start_sampling(self):
        wiz = self._wiz
        if wiz is None or wiz["sampling"] is not None:
            return
        step = wiz["step"]
        seconds = 10 if step == 1 else 5
        wiz["sampling"] = step
        wiz["sampling_end"] = time.time() + seconds
        if step == 1:
            wiz["standing"] = []
        else:
            wiz["lying"] = []
        wiz["btn_measure"].configure(state="disabled")
        wiz["btn_next"].configure(state="disabled")
        wiz["win"].after(200, self._wiz_sample_tick)

    def _wiz_sample_tick(self):
        wiz = self._wiz
        if wiz is None or wiz["sampling"] is None:
            return
        remain = wiz["sampling_end"] - time.time()
        if remain > 0:
            wiz["count"].set(f"Đang đo... còn {remain:.0f} giây — đứng/nằm yên!")
            wiz["win"].after(200, self._wiz_sample_tick)
            return
        step = wiz["sampling"]
        wiz["sampling"] = None
        wiz["count"].set("")
        boxes = wiz["standing"] if step == 1 else wiz["lying"]
        med = calibration_mod.median_box(boxes)
        if med is None:
            wiz["result"].set(
                "Không thấy người trong lúc đo (cần ít nhất 3 lần nhận diện). "
                "Kiểm tra camera / ánh sáng rồi bấm đo lại.")
            wiz["btn_measure"].configure(state="normal")
            return
        wiz["measured"][step] = med
        if step == 1:
            base = calibration_mod.standing_baseline(boxes)
            wiz["result"].set(
                f"Đo được: tâm người ({base['centre'][0]:.0f}, "
                f"{base['centre'][1]:.0f}), cao ~{base['height']:.0f}px. "
                "Bấm 'Tiếp theo' để đo bước nằm.")
        else:
            wiz["result"].set(
                f"Đo được hộp nằm {tuple(int(v) for v in med)}. "
                "Bấm 'Tiếp theo' để xem vùng gợi ý.")
        wiz["btn_measure"].configure(state="normal")
        wiz["btn_next"].configure(state="normal")

    def _wiz_next_step(self):
        wiz = self._wiz
        if wiz is None:
            return
        if wiz["step"] == 3 and wiz.get("calibration") is not None:
            # Luu: ap dung vao config + cap nhat vung dang hien.
            # v10: ghi ca vao camera dang chon (neu la camera 1 thi
            # _save_zone_to_camera dong bo luon khoa toan cuc).
            try:
                self.config = calibration_mod.apply_calibration(
                    wiz["calibration"], self.config)
                save_config(self.config)
                self._zone = tuple(self.config["safe_zone"])
                self._polygon_points = [tuple(p) for p in
                                        self.config.get("safe_zone_polygon", [])]
                self._bed_zone = self.config.get("bed_zone", [])
                self._save_zone_to_camera()
                save_config(self.config)
                self.zone_text.set(self._zone_label())
                self.log("Đã lưu hiệu chỉnh camera: "
                         + calibration_mod.calibration_summary(
                             wiz["calibration"]))
                messagebox.showinfo(
                    "Xong",
                    "Đã lưu hiệu chỉnh camera!\nVùng an toàn và vùng giường "
                    "đã được gợi ý từ vị trí thật của bạn.")
            except Exception as e:
                log.warning("Loi luu hieu chinh: %s", e)
                messagebox.showerror("Lỗi", f"Không lưu được hiệu chỉnh: {e}")
                return
            self._wiz_close()
            return
        if wiz["step"] == 3:
            # Buoc 3 nhung khong do duoc gi: quay lai buoc 1.
            wiz["step"] = 1
            wiz["standing"] = []
            wiz["lying"] = []
            wiz["measured"] = {1: None, 2: None}
            wiz.pop("calibration", None)
            wiz["btn_measure"].configure(state="normal")
            self._wiz_show_step()
            return
        wiz["step"] += 1
        self._wiz_show_step()

    def _wiz_skip(self):
        """Bo qua wizard: danh dau da bo qua de lan sau khong tu mo
        lai, nhung van mo lai duoc bang nut 'Hieu chinh camera'."""
        wiz = self._wiz
        if wiz is None:
            return
        try:
            self.config["calibration_skipped"] = True
            save_config(self.config)
        except Exception:
            pass
        self.log("Đã bỏ qua hiệu chỉnh camera (dùng vùng mặc định)")
        self._wiz_close()

    def _wiz_close(self):
        wiz = self._wiz
        self._wiz = None
        if wiz is None:
            return
        wiz["stop"] = True
        try:
            wiz["win"].destroy()
        except Exception:
            pass

    # ---------- v10: nhieu camera (USB + RTSP) ----------
    def _selected_camera(self):
        """Dict camera dang chon (luon hop le)."""
        try:
            return self.cameras[self._cam_index]
        except Exception:
            self._cam_index = 0
            return self.cameras[0]

    def _load_camera_zone(self):
        """Nap vung cua camera dang chon vao trang thai ve hien tai
        (self._zone / _polygon_points / _bed_zone)."""
        cam = self._selected_camera()
        self._zone = tuple(cam.get(
            "safe_zone", list(DEFAULT_CONFIG["safe_zone"])))
        self._polygon_points = [tuple(p) for p in
                                cam.get("safe_zone_polygon", [])]
        self._bed_zone = list(cam.get("bed_zone", []))
        try:
            self.zone_text.set(self._zone_label())
        except Exception:
            pass

    def _save_zone_to_camera(self):
        """Ghi vung dang ve vao camera dang chon; neu la camera 1 thi
        dong bo ca khoa toan cuc (main.py + wizard cu dung khoa nay).
        Goi truoc moi save_config() khi doi vung."""
        cam = self._selected_camera()
        cam["safe_zone"] = list(self._zone)
        cam["safe_zone_polygon"] = [list(p) for p in self._polygon_points]
        cam["bed_zone"] = list(self._bed_zone)
        if self._cam_index == 0:
            self.config["safe_zone"] = list(self._zone)
            self.config["safe_zone_polygon"] = [
                list(p) for p in self._polygon_points]
            self.config["bed_zone"] = list(self._bed_zone)
        self.config["cameras"] = self.cameras

    def _alert_prefix(self):
        """Tien to '[Ten camera] ' cho canh bao. Camera 1 mac dinh
        duy nhat thi '' (giu nguyen text cu)."""
        if cameras_mod is None:
            return ""
        return cameras_mod.alert_prefix(
            self._selected_camera(), multi=len(self.cameras) > 1)

    # ---------- v23: dinh tuyen canh bao theo camera ----------
    def _camera_chat_id(self):
        """Chat Telegram rieng cua camera dang chon, '' neu khong
        dat (dung chat chinh)."""
        if cameras_mod is None:
            return ""
        try:
            return cameras_mod.camera_chat_id(self._selected_camera())
        except Exception:
            return ""

    def _alert_chat_id(self):
        """Chat nhan canh bao cua camera dang chon: chat rieng neu
        co, khong thi None (= chat chinh cua telegram_alert)."""
        chat = self._camera_chat_id()
        return chat or None

    def _send_to_escalation_chat(self, text, photo_path, kind,
                                 track_id=None):
        """v23: leo thang / bao KHAN phu — camera co chat rieng thi
        gui ve chat do (nguoi phu trach phong do); khong thi gui
        cho nguoi thu 2 (second_chat_id) nhu cu."""
        if telegram_alert is None:
            return
        cam_chat = self._camera_chat_id()
        if cam_chat:
            telegram_alert.send_telegram_message(
                text, kind=kind, chat_id=cam_chat, track_id=track_id)
            if photo_path:
                telegram_alert.send_telegram_photo(
                    photo_path, caption=text, kind=kind,
                    chat_id=cam_chat, track_id=track_id)
            return
        telegram_alert.send_to_second_chat(
            text, photo_path, kind=kind, track_id=track_id)

    # ---------- v23: checklist lan dau ----------
    def _mark_setup_done(self, step):
        """Danh dau 1 buoc checklist da xong (goi tu luong UI, vd
        sau khi luong worker bao mo camera thanh cong) + luu config
        + cap nhat the ngay. Buoc la thi bo qua, khong raise."""
        if step not in SETUP_STEPS:
            return
        try:
            done = normalize_setup_done(self.config.get("setup_done"))
            if not done.get(step):
                done[step] = True
                self.config["setup_done"] = done
                try:
                    save_config(self.config)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            self._refresh_setup_checklist()
        except Exception:
            pass

    def _hide_setup_card_widget(self):
        """An the checklist khoi cot phai (khong doi config)."""
        try:
            if getattr(self, "_setup_card", None) is not None:
                self._setup_card.pack_forget()
        except Exception:
            pass
        self._setup_card_visible = False

    def _show_setup_card_widget(self):
        """Hien lai the checklist o dau cot phai (tren the Dieu
        khien)."""
        try:
            if getattr(self, "_setup_card", None) is not None:
                anchor = getattr(self, "_setup_card_anchor", None)
                if anchor is not None:
                    self._setup_card.pack(fill="x", pady=(0, 10),
                                          before=anchor)
                else:
                    self._setup_card.pack(fill="x", pady=(0, 10))
                self._setup_card_visible = True
        except Exception:
            pass

    def _hide_setup_card(self):
        """Nut An o the checklist — an the + luu hidden=True de lan
        sau mo app khong hien lai (mo lai o muc Cai dat)."""
        self._setup_force_show = False
        self.config["setup_checklist_hidden"] = True
        try:
            save_config(self.config)
        except Exception:
            pass
        self._hide_setup_card_widget()

    def _show_setup_card(self):
        """Nut 'Hien lai checklist' o muc Cai dat — hien lai the
        (ke ca khi da du 4 buoc) de xem lai cac dau tick."""
        self._setup_force_show = True
        self.config["setup_checklist_hidden"] = False
        try:
            save_config(self.config)
        except Exception:
            pass
        self._show_setup_card_widget()
        try:
            self._refresh_setup_checklist()
        except Exception:
            pass

    def _refresh_setup_checklist(self):
        """Cap nhat the checklist lan dau (v23). Goi 1 lan / giay
        tu _poll_display + ngay khi mo app: tinh 4 buoc tu trang
        thai that, cap nhat dau tick, luu config chi khi co thay
        doi, tu an the khi du 4 buoc (tru khi user vua bam Hien
        lai). Khong bao gio raise / chan UI."""
        card = getattr(self, "_setup_card", None)
        if card is None:
            return
        try:
            done = compute_setup_done(self.config,
                                      self._selected_camera())
        except Exception:
            return
        # Buoc camera: luong worker dat co khi mo thanh cong lan dau.
        if getattr(self, "_camera_opened_once", False):
            done["camera"] = True
        try:
            stored = normalize_setup_done(self.config.get("setup_done"))
            if stored != done:
                self.config["setup_done"] = dict(done)
                try:
                    save_config(self.config)
                except Exception:
                    pass
        except Exception:
            pass
        for key, var in (getattr(self, "_setup_row_vars", {}) or {}).items():
            try:
                mark = "✅" if done.get(key) else "⬜"
                var.set(f"{mark}  {SETUP_STEP_LABELS[key]}")
            except Exception:
                pass
        all_done = all(done.values())
        hidden = bool(self.config.get("setup_checklist_hidden", False))
        force = bool(getattr(self, "_setup_force_show", False))
        # Tu an khi du 4 buoc (tru khi user vua bam Hien lai de xem).
        if all_done and not force and self._setup_card_visible:
            self.config["setup_checklist_hidden"] = True
            try:
                save_config(self.config)
            except Exception:
                pass
            self._hide_setup_card_widget()
            return
        if (not hidden or force) and not self._setup_card_visible:
            self._show_setup_card_widget()

    def _new_cam_runtime(self):
        """Tao trang thai rieng cho camera dang chon: PersonTracker
        (v14: 1 DetectorState / nguoi) + AlertManager + dong ho +
        text leo thang. Moi camera co dong ho te nga / ra khoi vung /
        khong cu dong rieng, khong lan nhau khi chuyen camera.
        Neu thieu tracker.py thi "tracker" la None va worker loop
        ve DetectorState don nhu cu (van chay, chi khong tach
        duoc 2 nguoi)."""
        cam = self._selected_camera()
        state_kwargs = dict(
            fall_time=float(self.config["fall_time"]),
            out_time=self._eff_out,
            inactivity_time=self._eff_inactivity,
            long_lying_time=float(self.config.get("long_lying_time", 90.0)),
            bed_zone=list(cam.get("bed_zone", [])),
            safe_polygon=[list(p) for p in
                          cam.get("safe_zone_polygon", [])],
            safe_zone=tuple(cam.get(
                "safe_zone", list(DEFAULT_CONFIG["safe_zone"]))),
            night_start=int(self.config.get("night_start", 22)),
            night_end=int(self.config.get("night_end", 5)),
            night_out_time=float(self.config.get("night_out_time", 2.0)),
            missing_zone_time=float(
                self.config.get("missing_zone_time", 10.0)))

        def _make_state():
            return DetectorState(**state_kwargs)

        tracker = None
        if tracker_mod is not None:
            tracker = tracker_mod.PersonTracker(_make_state)
            tracker.update_zone(
                tuple(cam.get("safe_zone",
                              list(DEFAULT_CONFIG["safe_zone"]))),
                [list(p) for p in cam.get("safe_zone_polygon", [])],
                list(cam.get("bed_zone", [])))
        manager = AlertManager(
            repeat=ALERT_REPEAT, interval=ALERT_INTERVAL,
            cooldown=ALERT_COOLDOWN,
            sender=self._telegram_sender,
            ack_check=(telegram_alert.is_acknowledged
                       if telegram_alert else None),
            saver=self._save_photo, beeper=self._beep_if_enabled,
            escalation_sender=self._escalation_sender,
            escalation_minutes=float(
                self.config.get("escalation_minutes", 5.0)),
            # v23: ack theo chat rieng cua camera dang chon
            # (goi dong qua _alert_chat_id moi lan kiem tra).
            chat_id=self._alert_chat_id)
        return {"tracker": tracker, "detector": _make_state(),
                "manager": manager,
                "last_alert_text": {}, "last_alert_photo": {},
                "timers": None}

    def select_camera(self, index):
        """Chuyen sang camera khac. Dang giam sat thi dung roi mo lai
        (mo dung nguon + dung trang thai rieng cua camera do). Chip
        dem nguoc hien theo camera moi, khong hien dong ho cua camera
        cu (fix (b) v10)."""
        if index == self._cam_index:
            return
        if index < 0 or index >= len(self.cameras):
            return
        if not self.cameras[index].get("enabled", True):
            messagebox.showinfo(
                "Camera",
                f"Camera '{self.cameras[index].get('name', '')}' đang tắt. "
                "Bấm đúp vào nút camera để bật lại.")
            return
        was_running = self.running
        if was_running:
            self.stop()
        self._cam_index = index
        self._load_camera_zone()
        runtime = self._cam_states.get(index)
        self._last_timers = runtime["timers"] if runtime else None
        self._update_chips()
        self._rebuild_camera_bar()
        self.log(f"Đã chuyển sang camera: "
                 f"{self._selected_camera().get('name', '')}")
        if was_running:
            self.start()

    def _rebuild_camera_bar(self):
        """Ve lai thanh chuyen camera: 1 nut / camera + nut Them.
        Nut camera dang chon mau xanh (kind confirm), nut khac xam."""
        bar = getattr(self, "_cam_bar", None)
        if bar is None:
            return
        for child in bar.winfo_children():
            try:
                child.destroy()
            except Exception:
                pass
        self._cam_buttons = {}
        for i, cam in enumerate(self.cameras):
            name = str(cam.get("name", f"Camera {i + 1}"))
            label = name if cam.get("enabled", True) else f"{name} (tắt)"
            # v23: 📨 danh dau camera co chat Telegram rieng.
            if cameras_mod is not None and cameras_mod.camera_chat_id(cam):
                label = f"📨 {label}"
            btn = ui_kit.make_button(
                bar, text=label, height=32,
                kind="confirm" if i == self._cam_index else "secondary",
                command=lambda idx=i: self.select_camera(idx))
            btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
            # Bam doi mo hop thoai sua / xoa camera do.
            btn.bind("<Double-Button-1>",
                     lambda e, idx=i: self._open_camera_dialog(idx))
            self._cam_buttons[i] = btn
        add_btn = ui_kit.make_button(
            bar, text="＋ Thêm camera", kind="secondary", height=32,
            command=lambda: self._open_camera_dialog(None))
        add_btn.pack(side="left", fill="x", expand=True, padx=(4, 0))

    def _open_camera_dialog(self, index):
        """Hop thoai them / sua camera. index=None = them moi;
        index = sua camera co san (co nut Xoa). Chi mo khi app dang
        dung (khong giam sat)."""
        if self.running:
            messagebox.showinfo(
                "Camera",
                "Hãy bấm Dừng trước, rồi thêm/sửa camera.")
            return
        if index is None and len(self.cameras) >= (
                cameras_mod.MAX_CAMERAS if cameras_mod is not None else 4):
            messagebox.showinfo(
                "Camera",
                f"Tối đa {cameras_mod.MAX_CAMERAS if cameras_mod else 4} "
                "camera — hãy xóa 1 camera rồi thêm mới.")
            return
        editing = self.cameras[index] if index is not None else None
        win = ui_kit.make_toplevel(self.root)
        win.title("Sửa camera" if editing else "Thêm camera")
        win.geometry("480x510")
        dlg = {"win": win, "index": index, "type": tk.StringVar(
            value=(editing or {}).get("type", "usb"))}
        ui_kit.make_label(win, text="Sửa camera" if editing
                          else "Thêm camera", kind="title").pack(
            anchor="w", padx=16, pady=(12, 0))
        ui_kit.make_label(
            win,
            text="USB: webcam / camera USB cắm vào máy. RTSP: camera IP "
                 "trong mạng nhà (cần URL rtsp://...). Chỉ giám sát "
                 "trực tiếp camera đang chọn, camera khác ở chế độ chờ.",
            kind="muted").pack(anchor="w", padx=16, pady=2)
        ui_kit.make_label(win, text="Tên camera:", kind="body").pack(
            anchor="w", padx=16, pady=(8, 0))
        dlg["name"] = ui_kit.make_entry(win)
        dlg["name"].pack(fill="x", padx=16, pady=2)
        dlg["name"].insert(0, (editing or {}).get(
            "name", f"Camera {len(self.cameras) + 1}"))
        ui_kit.make_label(win, text="Loại camera:", kind="body").pack(
            anchor="w", padx=16, pady=(8, 0))
        dlg["segmented"] = ui_kit.make_segmented(
            win, [("USB / Webcam", "usb"), ("Camera IP (RTSP)", "rtsp")],
            command=lambda v: dlg["type"].set(v))
        dlg["segmented"].pack(fill="x", padx=16, pady=2)
        dlg["segmented"].set(dlg["type"].get())
        dlg["source_label"] = ui_kit.make_label(
            win, text="Chỉ số USB (0, 1, 2...):", kind="body")
        dlg["source_label"].pack(anchor="w", padx=16, pady=(8, 0))
        dlg["source"] = ui_kit.make_entry(win)
        dlg["source"].pack(fill="x", padx=16, pady=2)
        src = (editing or {}).get("source", 0)
        dlg["source"].insert(0, str(src))
        # v23: chat Telegram rieng cho camera nay (tuy chon).
        ui_kit.make_label(
            win, text="Chat Telegram riêng (để trống = dùng chat chính):",
            kind="body").pack(anchor="w", padx=16, pady=(8, 0))
        dlg["chat_id"] = ui_kit.make_entry(win)
        dlg["chat_id"].pack(fill="x", padx=16, pady=2)
        dlg["chat_id"].insert(0, str(
            (editing or {}).get("telegram_chat_id", "") or ""))
        ui_kit.make_label(
            win,
            text="Chỉ số, vd: 123456789. Cảnh báo của camera này "
                 "(té ngã, ra khỏi vùng, khóc...) sẽ gửi về chat đó "
                 "thay vì chat chính. Nhắn /start cho bot rồi lấy "
                 "chat ID như hướng dẫn ở mục Telegram.",
            kind="muted").pack(anchor="w", padx=16, pady=2)
        dlg["result"] = tk.StringVar(value="")
        ui_kit.make_label(win, textvariable=dlg["result"],
                          kind="muted").pack(anchor="w", padx=16, pady=2)

        def _refresh_source_label(*_a):
            if dlg["type"].get() == "rtsp":
                dlg["source_label"].configure(
                    text="URL RTSP (vd: rtsp://admin:matkhau@192.168.1.64:554/stream1):")
            else:
                dlg["source_label"].configure(text="Chỉ số USB (0, 1, 2...):")

        dlg["type"].trace_add("write", _refresh_source_label)
        _refresh_source_label()

        def _test():
            cam = self._dialog_camera(dlg)
            if cam is None:
                dlg["result"].set(
                    "Chưa hợp lệ: kiểm tra loại camera và nguồn "
                    "(USB: số 0, 1, 2...; RTSP: bắt đầu bằng rtsp://).")
                return
            if cameras_mod is None:
                dlg["result"].set("Thiếu module cameras.py.")
                return
            dlg["result"].set("Đang kiểm tra kết nối...")
            win.update_idletasks()

            def _run():
                ok, msg = cameras_mod.test_connection(cam)
                win.after(0, lambda: dlg["result"].set(
                    ("✅ " if ok else "✖ ") + msg))

            threading.Thread(target=_run, daemon=True).start()

        def _save():
            # v23: chat rieng phai la so (hoac de trong); chu / ky
            # tu la thi bao loi, khong luu.
            if cameras_mod is not None:
                chat_raw = dlg["chat_id"].get().strip()
                if not cameras_mod.is_valid_chat_id(chat_raw):
                    messagebox.showerror(
                        "Lỗi",
                        "Chat Telegram riêng phải là số "
                        "(vd: 123456789), hoặc để trống để dùng "
                        "chat chính.")
                    return
            cam = self._dialog_camera(dlg)
            if cam is None:
                messagebox.showerror(
                    "Lỗi",
                    "Camera chưa hợp lệ: kiểm tra loại camera và nguồn "
                    "(USB: số 0, 1, 2...; RTSP: bắt đầu bằng rtsp://).")
                return
            if index is None:
                self.cameras.append(cam)
                self._cam_index = len(self.cameras) - 1
            else:
                # Giu lai vung an toan cu cua camera nay.
                old = self.cameras[index]
                cam["safe_zone"] = old.get("safe_zone")
                cam["safe_zone_polygon"] = old.get("safe_zone_polygon")
                cam["bed_zone"] = old.get("bed_zone")
                self.cameras[index] = cam
            self.config["cameras"] = self.cameras
            try:
                save_config(self.config)
            except Exception as e:
                log.warning("Khong luu duoc danh sach camera: %s", e)
            self._load_camera_zone()
            self._last_timers = None
            self._update_chips()
            self._rebuild_camera_bar()
            self.root.after_idle(self._fit_video_height)
            self.log(f"Đã lưu camera: {cam.get('name', '')} "
                     f"({cam.get('type')})")
            win.destroy()

        def _delete():
            if len(self.cameras) <= 1:
                messagebox.showinfo(
                    "Camera", "Phải giữ ít nhất 1 camera.")
                return
            if not messagebox.askyesno(
                    "Xóa camera",
                    f"Xóa camera '{editing.get('name', '')}' khỏi danh sách?"):
                return
            del self.cameras[index]
            self._cam_states.pop(index, None)
            # Dich lai chi so trang thai con lai (chi so > index giam 1).
            self._cam_states = {
                (k - 1 if k > index else k): v
                for k, v in self._cam_states.items()}
            self._cam_index = 0
            self.config["cameras"] = self.cameras
            try:
                save_config(self.config)
            except Exception as e:
                log.warning("Khong luu duoc danh sach camera: %s", e)
            self._load_camera_zone()
            self._last_timers = None
            self._update_chips()
            self._rebuild_camera_bar()
            self.root.after_idle(self._fit_video_height)
            self.log(f"Đã xóa camera: {editing.get('name', '')}")
            win.destroy()

        row = tk.Frame(win)
        row.pack(fill="x", padx=16, pady=10)
        ui_kit.make_button(row, text="🔍  Kiểm tra kết nối",
                           kind="secondary", command=_test).pack(
            side="left", fill="x", expand=True, padx=(0, 4))
        ui_kit.make_button(row, text="💾  Lưu camera", kind="confirm",
                           command=_save).pack(
            side="left", fill="x", expand=True, padx=4)
        if editing is not None:
            ui_kit.make_button(row, text="🗑  Xóa", kind="destructive",
                               command=_delete).pack(
                side="left", fill="x", expand=True, padx=(4, 0))

    def _dialog_camera(self, dlg):
        """Doc hop thoai them/sua camera -> dict chuan hoa hoac None.
        Sua camera thi giu lai vung an toan cu cua chinh camera do."""
        if cameras_mod is None:
            return None
        source = dlg["source"].get().strip()
        if dlg["type"].get() == "usb":
            # "0" -> 0 (int), giu nguyen chuoi neu khong phai so.
            try:
                source = int(source)
            except Exception:
                pass
        editing = (self.cameras[dlg["index"]]
                   if dlg["index"] is not None else None)
        return cameras_mod.parse_camera({
            "name": dlg["name"].get().strip(),
            "type": dlg["type"].get(),
            "source": source,
            "enabled": True,
            # v23: chat rieng (parse_camera chuan hoa: sai -> '').
            "telegram_chat_id": dlg["chat_id"].get().strip(),
            "safe_zone": (editing.get("safe_zone")
                          if editing is not None else None),
            "safe_zone_polygon": (editing.get("safe_zone_polygon")
                                  if editing is not None else None),
            "bed_zone": (editing.get("bed_zone")
                         if editing is not None else None),
        }, dlg["index"] if dlg["index"] is not None
            else len(self.cameras))

    # ---------- Bat / dung ----------
    def _set_start_buttons(self, state):
        """v7.1: 2 nut mo camera (nut lon duoi video + nut o the Dieu
        khien) luon cung trang thai."""
        for name in ("btn_start", "btn_start_big"):
            btn = getattr(self, name, None)
            if btn is not None:
                try:
                    btn.configure(state=state)
                except Exception:
                    pass

    def start(self):
        if self.running:
            return
        # v12: chi can cv2 + Pillow; detector Torch hay ONNX deu duoc
        # (neu ca 2 deu thieu thi worker se bao loi nhe roi dung).
        if cv2 is None or Image is None:
            messagebox.showerror(
                "Loi", "Thieu thu vien (opencv / Pillow).\n"
                "Chay: pip install -r requirements.txt")
            return
        if YOLO is None and onnx_detector_mod is None:
            messagebox.showerror(
                "Loi", "Thieu ca ultralytics (Torch) lan onnx_detector.\n"
                "Chay: pip install -r requirements.txt")
            return
        if license_mod is not None:
            st = license_mod.license_status(self.config)
            if st["status"] == "expired":
                messagebox.showerror(
                    "Het han dung thu",
                    "Ban dung thu 7 ngay da het han.\n"
                    "Nhap ma ban quyen (bat dau CAMERA-AI-) roi bam Kich hoat ma.")
                self._update_license_label()
                return
        if not self.save_settings():
            return
        # v4.1: che do test rut ngan nguong de test nhanh: khong cu dong
        # 30 giay (thay vi 300), ra khoi vung 5 giay. Tat khi dung that.
        test_mode = bool(self.config.get("test_mode", False))
        self._eff_inactivity = 30.0 if test_mode else float(self.config["inactivity_time"])
        self._eff_out = 5.0 if test_mode else float(self.config["out_time"])
        if test_mode:
            log.info("Che do test: khong cu dong 30s, ra khoi vung 5s")
        # v10: dung trang thai rieng cua camera dang chon (detector +
        # manager + dong ho). Camera nao cung co dong ho rieng; chuyen
        # camera thi dung lai trang thai cua camera do, khong tao moi.
        runtime = self._cam_states.get(self._cam_index)
        if runtime is None:
            runtime = self._new_cam_runtime()
            self._cam_states[self._cam_index] = runtime
        self.detector = runtime["detector"]
        # v14: tracker nhieu nguoi (None neu thieu tracker.py thi
        # worker loop ve DetectorState don nhu cu).
        self.tracker = runtime.get("tracker")
        self._night_enhanced = False
        self.manager = runtime["manager"]
        self._last_alert_text = runtime["last_alert_text"]
        self._last_alert_photo = runtime["last_alert_photo"]
        self._last_timers = runtime["timers"]
        if telegram_alert is not None:
            try:
                telegram_alert.start_ack_listener()
            except Exception as e:
                log.warning("Khong khoi dong duoc ack listener: %s", e)
        # v4: am thanh - tuy chon, tat mac dinh, thieu model/mic thi van chay.
        self._start_audio()
        # v12: xoa detector + hop cu truoc khi mo lai (doi backend giua
        # 2 lan chay khong duoc dung hop cu cua backend truoc).
        self.person_detector = None
        self.model = None
        self._detector_backend_actual = "—"
        self._update_detector_label()
        log.info("Bat dau giam sat — detector_backend=%s imgsz=%s "
                 "conf=%s frame_skip=%s",
                 self.config.get("detector_backend"),
                 self.config.get("imgsz"), self.config.get("conf"),
                 self.config.get("frame_skip"))
        # v7: reset watchdog moi lan bat dau giam sat.
        self._make_health_monitor()
        self._last_health_check = 0.0
        self._hide_health_banner()
        self.health_text.set("Sức khỏe hệ thống: ● Bình thường")
        self.running = True
        # v16: bat dau phien giam sat moi — xoa phut da ghi cu de
        # phut dau tien cua phien nay duoc ghi dung (khong nham
        # phut cua phien truoc).
        self._activity_minute = None
        # v22: phien giam sat moi — goi y dat camera tinh lai tu
        # dau (1 lan / phien / huong); FPS thich ung khoi dong
        # lai theo frame_skip cau hinh hien tai.
        if self._placement_tracker is not None:
            self._placement_tracker.reset()
        self._placement_hint = None
        self._placement_hint_displayed = None
        self._effective_frame_skip = max(
            1, int(self.config.get("frame_skip", 3)))
        try:
            self._refresh_placement_hint()
        except Exception:
            pass
        self._set_start_buttons("disabled")
        self.btn_stop.configure(state="normal")
        self._set_status("Dang giam sat...")
        self.log("Bat dau giam sat")
        self.worker = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker.start()
        self._refresh_tray()  # v18: icon khay xanh la

    def stop(self):
        self.running = False
        # v16: dong phien ngu dang mo (neu co) o thoi diem dung giam
        # sat — khong de phien ngu keo dai qua luc app dung (nguoi
        # co the da day, chi la app khong nhin thay nua). Cap nhat
        # the Hom nay ngay de so lieu moi nhat hien luon.
        if self.activity is not None:
            try:
                self.activity.tick_sleep(datetime.now(), False)
            except Exception:
                pass
        try:
            self._refresh_dashboard()
        except Exception:
            pass
        self._hide_health_banner()
        self._refresh_tray()  # v18: icon khay xam (da dung)
        self.health_text.set("Sức khỏe hệ thống: ○ Đã dừng")
        # v12: xoa detector (hop cu khong duoc dung lai lan sau).
        self.person_detector = None
        self.model = None
        self._detector_backend_actual = "—"
        self._update_detector_label()
        # v10: cat trang thai cua camera dang giam sat (dong ho dem
        # nguoc) de chuyen camera khac roi quay lai van tiep tuc.
        runtime = self._cam_states.get(self._cam_index)
        if runtime is not None:
            runtime["timers"] = self._last_timers
            runtime["last_alert_text"] = self._last_alert_text
            runtime["last_alert_photo"] = self._last_alert_photo
        if self._audio_monitor is not None:
            try:
                self._audio_monitor.stop()
            except Exception:
                pass
            self._audio_monitor = None
        # v10: dong qua CameraSource (USB hoac RTSP).
        if self._source is not None:
            try:
                self._source.release()
            except Exception:
                pass
            self._source = None
        self.cap = None
        self.btn_stop.configure(state="disabled")
        self._set_start_buttons("normal")
        self._set_status("Da dung")
        self.log("Da dung giam sat")

    # ---------- v4: am thanh / leo thang / bao KHAN ----------
    def _start_audio(self):
        """Bat giam sat am thanh neu nguoi dung bat trong cai dat.
        Thieu model/mic thi bao loi nhe 1 lan, app van chay binh
        thuong (khong thu lai lien tuc)."""
        self.audio_text.set("Âm thanh: tắt")
        self.audio_level_text.set("")
        if not self.config.get("audio_enabled", False):
            return
        if audio_alert is None:
            self.audio_text.set("Âm thanh: tắt (thiếu module audio_alert)")
            log.warning("Khong tai duoc audio_alert, am thanh tat")
            return
        # v17: nguong rieng khoc / keu cuu + clip am thanh gui kem.
        self._audio_monitor = audio_alert.AudioMonitor(
            on_cry=self._on_cry,
            on_event=self._on_audio_event,
            threshold=float(self.config.get("audio_threshold", 0.08)),
            cry_threshold=float(
                self.config.get("audio_cry_threshold", 0.5)),
            help_threshold=float(
                self.config.get("audio_help_threshold", 0.5)),
            clip_seconds=int(self.config.get("audio_clip_seconds", 3)))
        if self._audio_monitor.start():
            self.audio_text.set("Âm thanh: đang nghe • mức ồn: —")
            self.log("Đã bật phát hiện tiếng khóc / kêu cứu (YAMNet)")
        else:
            self.audio_text.set(
                f"Âm thanh: tắt ({self._audio_monitor.status})")
            log.warning("Khong bat duoc am thanh: %s",
                        self._audio_monitor.status)
            self._audio_monitor = None

    def _on_audio_event(self, kind, score, clip_path=None):
        """v17: callback khi YAMNet phat hien khoc/keu cuu du 3 cua so
        1 giay lien tiep. Gui canh bao kind 'cry'/'help' qua
        AlertManager (3 lan / 5 phut / ack nhu cac loai khac, khong
        gan nguoi cu the), kem clip am thanh 2-3 giay dang voice
        neu co. Goi tu thread am thanh -> _trigger_alert chi dung
        AlertManager (thread-safe) nen goi truc tiep duoc."""
        if kind not in ("cry", "help"):
            kind = "cry"
        name = ("tiếng khóc em bé" if kind == "cry" else "tiếng kêu cứu")
        frame = self.last_frame
        text = (f"CANH BAO: Phat hien {name}! "
                f"(diem YAMNet {score:.2f})")
        if self._trigger_alert(kind, text, frame, voice_path=clip_path):
            if self._is_quiet_muted(kind):
                self.log(f"Đã ghi lại {name} (giờ yên lặng, "
                         "không gửi Telegram)")
            else:
                self.log(f"Đã gửi cảnh báo {name} (điểm {score:.2f})")

    def _on_cry(self, score):
        """Tuong thich AudioMonitor cu (chi truyen diem, khong co
        kind/clip): coi nhu tieng khoc, khong kem clip."""
        self._on_audio_event("cry", score, None)

    def _refresh_audio_level(self):
        """v17: cap nhat dong ho muc on + dong trang thai am thanh
        (1 lan / giay, goi tu _poll_display). Mic tat / loi thi
        de nguyen text loi luc khoi dong, chi dua thanh ve 0."""
        mon = getattr(self, "_audio_monitor", None)
        try:
            if mon is None or not getattr(mon, "_running", False):
                if self._audio_bar is not None:
                    ui_kit.set_progress(self._audio_bar, 0.0)
                return
            try:
                level = float(getattr(mon, "last_level", 0.0) or 0.0)
            except Exception:
                level = 0.0
            if self._audio_bar is not None:
                ui_kit.set_progress(self._audio_bar, level)
            if audio_alert is not None:
                label = audio_alert.level_label(level)
                self.audio_text.set(
                    f"Âm thanh: đang nghe • mức ồn: {label}")
                self.audio_level_text.set(f"{level * 100:.0f}%")
        except Exception:
            pass

    def _escalation_sender(self, text, photo_path, kind, track_id=None):
        """Gui leo thang cho nguoi thu 2 (second_chat_id). v15: nut
        ack tren tin leo thang cung mang track_id de chi dung canh
        bao cua dung nguoi do. v23: camera co chat rieng thi leo
        thang ve chat do (nguoi phu trach phong do) thay vi chat
        nguoi thu 2."""
        if telegram_alert is None:
            return
        note = f"{text}\n(Lưu ý: đã {self.config.get('escalation_minutes', 5):.0f} phút mà chưa ai xác nhận)"
        self._send_to_escalation_chat(note, photo_path, kind,
                                      track_id=track_id)

    def _check_escalations(self):
        """Kiem tra dinh ky (moi 5 giay): dot canh bao nao het thoi gian
        leo thang ma chua ai xac nhan thi gui cho nguoi thu 2.
        v15: duyet theo (kind, track_id) — Nguoi 2 leo thang doc lap
        voi Nguoi 1."""
        if self.manager is None:
            return
        now = time.time()
        if now - self._last_escalation_check < 5.0:
            return
        self._last_escalation_check = now
        for (kind, track_id), text in list(
                self._last_alert_text.items()):
            if not text:
                continue
            if self.manager.check_escalation(
                    kind, text, self._last_alert_photo.get(
                        (kind, track_id)), track_id=track_id):
                who = (f" (Người {track_id})"
                       if track_id is not None else "")
                self.log(f"Đã leo thang cảnh báo {kind}{who} cho người thứ 2")

    # ---------- v18: khay he thong (luon bat) ----------
    def _tray_state(self):
        """(running, co loi) de ve icon khay. Loi = banner do suc
        khoe dang hien."""
        has_error = bool(getattr(self, "_health_banner_visible", False))
        return bool(self.running), has_error

    def _ensure_tray(self):
        """Tao TrayController (lan dau can). Tra None neu thieu
        pystray/Pillow — luc do app dung cua so khoi phuc Tkinter."""
        if self._tray is not None:
            return self._tray
        if tray_mod is None:
            return None
        try:
            self._tray = tray_mod.TrayController(
                on_show=self._show_from_tray,
                on_toggle=self._tray_toggle_monitoring,
                on_quit=self._quit_from_tray,
                root=self.root)
        except Exception as e:
            log.warning("Khong tao duoc tray: %s", e)
            self._tray = None
        return self._tray

    def _refresh_tray(self):
        """Cap nhat icon khay theo trang thai hien tai (chi khi
        dang an xuong khay). Khong bao gio raise."""
        try:
            if self._tray is not None and self._tray_hidden:
                running, has_error = self._tray_state()
                self._tray.update(running, has_error)
        except Exception:
            pass

    def _hide_to_tray(self):
        """An cua so xuong khay he thong (nut X). Neu khong co
        pystray thi dung cua so khoi phuc Tkinter nho (fallback)."""
        self._tray_hidden = True
        running, has_error = self._tray_state()
        tray = self._ensure_tray()
        shown = False
        if tray is not None:
            try:
                shown = tray.show(running, has_error)
            except Exception as e:
                log.warning("Khong hien duoc icon khay: %s", e)
                shown = False
        try:
            self.root.withdraw()
        except Exception:
            pass
        if not shown:
            self._show_restore_window()
        self.log("Da an app xuong khay he thong (van giam sat)"
                 if self.running else "Da an app xuong khay he thong")

    def _show_restore_window(self):
        """Fallback khi thieu pystray: cua so nho luon noi tren cung
        co nut mo lai app (an khi mo lai / thoat that)."""
        try:
            if self._restore_win is not None:
                try:
                    self._restore_win.deiconify()
                    self._restore_win.lift()
                except Exception:
                    pass
                return
            win = tk.Toplevel(self.root)
            win.title("Camera AI")
            win.attributes("-topmost", True)
            win.resizable(False, False)
            ui_kit.make_label(win, text="Camera AI đang chạy ẩn",
                              kind="body").pack(padx=16, pady=(12, 4))
            ui_kit.make_button(win, text="Mở lại Camera AI",
                               kind="confirm",
                               command=self._show_from_tray).pack(
                padx=16, pady=(4, 12))
            win.protocol("WM_DELETE_WINDOW", self._show_from_tray)
            self._restore_win = win
        except Exception as e:
            log.warning("Khong mo duoc cua so khoi phuc: %s", e)

    def _show_from_tray(self):
        """Mo lai cua so chinh tu khay / cua so khoi phuc."""
        try:
            if self._restore_win is not None:
                try:
                    self._restore_win.destroy()
                except Exception:
                    pass
                self._restore_win = None
        except Exception:
            pass
        self._tray_hidden = False
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass
        self._refresh_tray()

    def _tray_toggle_monitoring(self):
        """Menu khay: Bat dau / Dung giam sat (TrayController dua ve
        thread Tk qua root.after nen goi start()/stop() an toan)."""
        try:
            if self.running:
                self.stop()
            else:
                self.start()
        except Exception as e:
            log.warning("Loi doi trang thai giam sat tu khay: %s", e)
        self._refresh_tray()

    def _quit_from_tray(self):
        """Thoat that tu menu khay: an icon, dung giam sat, dong app."""
        self._quitting = True
        self._quit_app()

    def _quit_app(self):
        """Dong app that (an tray + dong cua so khoi phuc + dung
        giam sat + huy cua so chinh)."""
        try:
            if self._tray is not None:
                self._tray.hide()
        except Exception:
            pass
        try:
            if self._restore_win is not None:
                self._restore_win.destroy()
        except Exception:
            pass
        self._tray_hidden = False
        self.stop()
        try:
            self.root.destroy()
        except Exception:
            pass

    def _on_close(self):
        # v18: mac dinh an xuong khay thay vi thoat (van giam sat).
        # Chi thoat that khi chon "Thoat" o menu khay hoac tat
        # "Thu nho xuong khay" trong Cai dat.
        if (not self._quitting
                and self.config.get("minimize_to_tray", True)):
            self._hide_to_tray()
            return
        self._quit_app()

    # ---------- Gui canh bao ----------
    def _beep_if_enabled(self):
        if self.config.get("alarm_sound", True):
            beep()

    def _save_photo(self, frame, path):
        """Saver cho AlertManager: luu anh + nho duong dan de ghi lich su."""
        try:
            if cv2 is not None:
                cv2.imwrite(path, frame)
                self._last_photo_path = path
        except Exception as e:
            log.warning("Khong luu duoc anh canh bao %s: %s", path, e)

    def _is_quiet_muted(self, kind, now=None):
        """v19: True neu loai canh bao nay bi tat tieng luc nay
        (gio yen lang dang bat + dang trong khung gio + kind nam
        trong danh sach tat tieng). Te nga / keu cuu / bao KHAN
        khong bao gio bi tat (luat cung o camera_ai_core.py)."""
        try:
            return bool(is_alert_muted(
                kind, now=now,
                quiet_enabled=bool(
                    self.config.get("quiet_hours_enabled", False)),
                quiet_start=str(
                    self.config.get("quiet_start", "22:00")),
                quiet_end=str(self.config.get("quiet_end", "07:00")),
                quiet_mute_kinds=self.config.get("quiet_mute_kinds")))
        except Exception:
            return False

    def _telegram_sender(self, text, photo_path, kind, track_id=None):
        """v23: gui qua chat rieng cua camera dang chon neu co
        (None = chat chinh)."""
        if telegram_alert is None:
            return
        telegram_alert.send_alert_async(text, photo_path, kind=kind,
                                        track_id=track_id,
                                        chat_id=self._alert_chat_id())

    def _trigger_alert(self, kind, text, frame, track_id=None,
                       count=True, voice_path=None):
        """Gui 1 dot canh bao qua AlertManager; neu gui duoc thi ghi them
        clip video + lich su + gui video qua Telegram (1 lan).
        v10: text duoc gan '[Ten camera] ' truoc (camera 1 mac dinh
        duy nhat thi giu nguyen text cu).
        v15: track_id (id track cua PersonTracker) de dot canh bao /
        cooldown / ack / leo thang tinh rieng tung nguoi. track_id
        None = canh bao khong gan nguoi (bao test, bao tieng khoc,
        che do 1 DetectorState cu) — hanh vi giong het v14.
        v16: count=True thi dem su kien vao hoat dong ngay (chi khi
        dot that su duoc gui — manager da loc trung / cooldown).
        Bao test goi count=False de khong lam dep so lieu hom nay.
        v17: voice_path = clip am thanh 2-3 giay (khoc/keu cuu),
        gui 1 lan dang voice neu file ton tai; khong co clip thi
        chi gui text + anh nhu cu (fallback)."""
        if self.manager is None:
            return False
        text = self._alert_prefix() + text
        # v19: gio yen lang — KHONG gui Telegram (khong goi
        # manager.trigger nen khong tieu cooldown / khong can ack),
        # nhung VAN ghi vao Lich su + dem vao hoat dong ngay de
        # sang hom sau xem lai duoc (khong mat dau vet). Chi ghi
        # 1 lan / 5 phut / (kind, track) de khong spam Lich su moi
        # frame trong luc tinh trang van tiep tuc. Te nga / keu
        # cuu / bao KHAN khong bao gio vao nhanh nay.
        if self._is_quiet_muted(kind):
            now = time.time()
            key = (kind, track_id)
            last = self._last_quiet_record.get(key, 0.0)
            if now - last < ALERT_COOLDOWN:
                return False
            self._last_quiet_record[key] = now
            if count and self.activity is not None:
                try:
                    self.activity.record_alert(
                        kind, datetime.now().strftime("%Y-%m-%d"),
                        self._activity_camera_name())
                except Exception:
                    pass
            self.history.append(
                kind, text + " (giờ yên lặng — chưa gửi Telegram)")
            self.refresh_history()
            self.log(f"Da tat tieng canh bao {kind} (gio yen lang): {text}")
            return True
        ok = self.manager.trigger(kind, text, frame, track_id=track_id)
        if not ok:
            return False
        # v16: dem su kien that vao ActivityStore (fall / zone /
        # inactive; urgent / cry / health tu bo qua trong store).
        if count and self.activity is not None:
            try:
                self.activity.record_alert(
                    kind, datetime.now().strftime("%Y-%m-%d"),
                    self._activity_camera_name())
            except Exception:
                pass
        # v4: nho lai de leo thang cho nguoi thu 2 neu khong ai xac nhan.
        # v15: key theo (kind, track_id) de moi nguoi leo thang rieng.
        self._last_alert_text[(kind, track_id)] = text
        self._last_alert_photo[(kind, track_id)] = self._last_photo_path
        video_path = None
        if self.config.get("record_video", True):
            stamp = time.strftime("%Y%m%d_%H%M%S")
            track_suffix = (f"_t{int(track_id)}"
                            if track_id is not None else "")
            video_path = os.path.join(
                "alerts", f"{kind}{track_suffix}_{stamp}.mp4")
            if self.recorder.save_clip(video_path):
                log.info("Da luu clip canh bao: %s", video_path)
            else:
                video_path = None
        self.history.append(kind, text, photo_path=self._last_photo_path,
                            video_path=video_path)
        self.refresh_history()
        if video_path and telegram_alert is not None:
            threading.Thread(
                target=telegram_alert.send_telegram_video,
                args=(video_path,), daemon=True,
                kwargs={"caption": text, "kind": kind,
                        "track_id": track_id,
                        # v23: clip ve cung chat rieng cua camera.
                        "chat_id": self._alert_chat_id()}).start()
        # v17: clip am thanh gui kem 1 lan (khoc/keu cuu); file
        # khong ton tai thi send_telegram_voice tu tra False.
        if voice_path and telegram_alert is not None:
            threading.Thread(
                target=telegram_alert.send_telegram_voice,
                args=(voice_path,), daemon=True,
                kwargs={"caption": text, "kind": kind,
                        "track_id": track_id,
                        # v23: voice ve cung chat rieng cua camera.
                        "chat_id": self._alert_chat_id()}).start()
        return True

    def _trigger_urgent(self, frame, fall_seconds, state_obj=None,
                        name="", track_id=None):
        """v4: bao KHAN khi nam lau sau te (1 lan / su kien). Gui cho
        chat chinh (dot 3 lan nhu canh bao thuong) VA cho nguoi thu 2
        ngay lap tuc (khong doi leo thang 5 phut).
        v14: state_obj = DetectorState cua track dang bao (de danh
        dau urgent tren dung track do); name = "Nguoi 2 " khi co
        > 1 nguoi trong khung hinh. Khong truyen thi dung
        self.detector nhu cu (tuong thich 1 nguoi).
        v15: track_id de dot bao KHAN / ack / leo thang tinh rieng
        tung nguoi."""
        if self.manager is None:
            return False
        state = state_obj if state_obj is not None else self.detector
        if state is None:
            return False
        text = (f"🚨 KHẨN: {name}Người bị ngã đã nằm yên "
                f"{int(fall_seconds)} giây mà chưa tự dậy được! "
                f"Hãy kiểm tra ngay.")
        ok = self._trigger_alert("urgent", text, frame, track_id=track_id)
        if ok:
            state.mark_urgent_sent()
            if telegram_alert is not None:
                # v23: bao KHAN phu ve chat rieng cua camera neu co,
                # khong thi ve chat nguoi thu 2 nhu cu.
                self._send_to_escalation_chat(
                    text + "\n(Báo KHẨN - nằm lâu sau té ngã)",
                    self._last_photo_path, kind="urgent",
                    track_id=track_id)
            self.log(f"Đã gửi báo KHẨN (nằm {int(fall_seconds)}s sau té)")
        return ok

    def test_alert(self):
        if not self.running or self.manager is None:
            messagebox.showinfo("Test canh bao",
                                "Hay bam Bat dau giam sat truoc, roi moi test.")
            return
        frame = self.last_frame
        if frame is None:
            messagebox.showinfo("Test canh bao", "Chua co khung hinh nao tu camera.")
            return
        # v16: bao test khong dem vao hoat dong ngay.
        # v21: bao test van chay tren man hinh du chua cau hinh
        # Telegram (bip + lich su + clip) — chi them dong huong dan
        # mo wizard ket noi thay vi im lang khong gui duoc.
        configured = self._telegram_configured()
        ok = self._trigger_alert("fall", "CANH BAO TEST: Phat hien te nga!",
                                 frame, count=False)
        if not configured:
            self._set_status(
                "Chưa cấu hình Telegram — mở Kết nối Telegram để cài đặt",
                is_alert=True)
            self.log("Test canh bao: chua cau hinh Telegram "
                     "(chi bao tren man hinh, chua gui di)")
        elif ok:
            self.log("Da gui canh bao test (te nga)")
        else:
            self.log("Canh bao test bi chan (dang trong 5 phut cooldown hoac da xac nhan)")

    # ---------- v7: watchdog suc khoe he thong ----------
    def _make_health_monitor(self):
        """Tao moi HealthMonitor tu config (goi khi khoi dong app va
        moi lan Bat dau giam sat de reset dong ho loi cu)."""
        if system_health_mod is None:
            self.health = None
            return
        try:
            configured = (telegram_alert.telegram_configured()
                          if telegram_alert is not None else bool(
                              self.config.get("telegram_token")
                              and self.config.get("telegram_chat_id")))
        except Exception:
            configured = False
        self.health = system_health_mod.HealthMonitor(
            camera_down_seconds=float(
                self.config.get("health_camera_down_seconds", 60.0)),
            cooldown_seconds=float(
                self.config.get("health_cooldown_minutes", 30.0)) * 60.0,
            ping_seconds=float(
                self.config.get("health_ping_hours", 6.0)) * 3600.0,
            telegram_configured=configured)

    def _show_health_banner(self, text):
        """Hien banner do tren video. Goi tu main thread (qua log /
        _poll_display), khong goi truc tiep tu thread camera."""
        try:
            self.health_banner.configure(text=text)
            if not self._health_banner_visible:
                self.health_banner.pack(fill="x", pady=(0, 8),
                                        before=self._video_card)
                self._health_banner_visible = True
                self._refresh_tray()  # v18: icon khay do (co loi)
                # v9: banner chiem them cho doc -> tinh lai video.
                self.root.after_idle(self._fit_video_height)
        except Exception:
            pass

    def _hide_health_banner(self):
        try:
            if self._health_banner_visible:
                self.health_banner.pack_forget()
                self._health_banner_visible = False
                self._refresh_tray()  # v18: het loi -> icon khay xanh
                self.root.after_idle(self._fit_video_height)
        except Exception:
            pass

    def _send_system_alert(self, text):
        """Gui 1 canh bao he thong: keu bip + banner do + lich su +
        Telegram 1 tin (KHONG dung co che gui 3 lan / nut ack nhu
        canh bao te nga - loi he thong khong can xac nhan). Tra True
        neu gui Telegram duoc (van bip/banner/lich su ca khi gui loi)."""
        try:
            self._beep_if_enabled()
        except Exception:
            pass
        try:
            self.root.after(0, lambda t=text: self._show_health_banner(t))
        except Exception:
            pass
        try:
            self.history.append("system", text)
            self.root.after(0, self.refresh_history)
        except Exception:
            pass
        log.warning("Canh bao he thong: %s", text)
        self.log(text)
        ok = False
        if telegram_alert is not None:
            try:
                ok = telegram_alert.send_telegram_message(text)
            except Exception as e:
                log.warning("Khong gui duoc canh bao he thong: %s", e)
        return ok

    def _handle_health_events(self, events):
        """Xu ly su kien tu HealthMonitor (goi tu thread camera - chi
        dung ham thread-safe: _send_system_alert + log)."""
        for ev in events or []:
            if ev.get("kind") == "down":
                self._send_system_alert(ev.get("text", "Lỗi hệ thống"))
            elif ev.get("kind") == "recovered":
                text = ev.get("text", "")
                log.info("He thong khoi phuc: %s", text)
                self.log(text)
                if telegram_alert is not None:
                    try:
                        telegram_alert.send_telegram_message(text)
                    except Exception:
                        pass
                try:
                    self.history.append("system", text)
                except Exception:
                    pass
                try:
                    self.root.after(0, self._hide_health_banner)
                except Exception:
                    pass

    def _health_check_now(self):
        """Kiem tra dinh ky (moi 30 giay, goi tu _poll_display o main
        thread): Telegram con song khong, mic con song khong, co den
        luc ping Telegram 6 gio khong. Camera duoc kiem tra lien tuc
        trong _worker_loop, khong kiem tra o day."""
        if not self.running or self.health is None:
            return
        if not self.config.get("health_enabled", True):
            return
        now = time.time()
        if now - self._last_health_check < 30.0:
            return
        self._last_health_check = now
        # Telegram: chi kiem tra khi da cau hinh (chua cau hinh thi
        # khong phai loi). getMe that bai 60 giay lien tuc moi bao.
        if telegram_alert is not None:
            try:
                configured = telegram_alert.telegram_configured()
            except Exception:
                configured = False
            if configured:
                try:
                    ok = telegram_alert.telegram_ok()
                except Exception:
                    ok = False
                events = self.health.record_telegram_send(ok, now)
                self._handle_health_events(events)
                if ok and self.health.ping_due(now):
                    ping = ("✅ Camera AI vẫn đang giám sát "
                            "(kiểm tra định kỳ 6 giờ).")
                    try:
                        sent = telegram_alert.send_telegram_message(ping)
                    except Exception:
                        sent = False
                    self.health.record_telegram_send(bool(sent), now)
                    if sent:
                        self.health.mark_ping_sent(now)
        # Am thanh: chi kiem tra khi nguoi dung bat (tat = khong loi).
        if self.config.get("audio_enabled", False):
            audio_ok = (self._audio_monitor is not None
                        and getattr(self._audio_monitor, "status", "")
                        == "dang chay")
            events = self.health.update("audio", audio_ok, now)
            self._handle_health_events(events)
        # Cap nhat dong trang thai he thong o the Trang thai.
        try:
            if self.health.any_alerted():
                self.health_text.set(
                    "Sức khỏe hệ thống: ✖ " + self.health.down_text())
            elif self.health.any_down(now):
                self.health_text.set(
                    "Sức khỏe hệ thống: ▲ Đang kiểm tra lỗi…")
            else:
                self.health_text.set(
                    "Sức khỏe hệ thống: ● Bình thường")
        except Exception:
            pass

    def test_system_health(self):
        """Nut 'Kiem tra he thong': kiem tra ngay camera / Telegram /
        mic roi bao ket qua bang hop thoai (khong doi 30 giay)."""
        if not self.running:
            messagebox.showinfo(
                "Kiểm tra hệ thống",
                "Hãy bấm Bắt đầu giám sát trước, rồi mới kiểm tra.")
            return
        lines = []
        cam_ok = self.cap is not None
        try:
            cam_ok = bool(self.cap is not None and self.cap.isOpened())
        except Exception:
            cam_ok = False
        lines.append(f"Camera: {'● Bình thường' if cam_ok else '✖ Lỗi'}")
        tele_ok = None
        if telegram_alert is not None:
            try:
                if telegram_alert.telegram_configured():
                    tele_ok = telegram_alert.telegram_ok()
                    lines.append(
                        "Telegram: "
                        + ("● Bình thường" if tele_ok
                           else "✖ Lỗi (kiểm tra Token / mạng)"))
                    if self.health is not None:
                        self.health.record_telegram_send(
                            bool(tele_ok), time.time())
                else:
                    lines.append("Telegram: ○ Chưa cấu hình")
            except Exception as e:
                lines.append(f"Telegram: ✖ Lỗi ({e})")
        else:
            lines.append("Telegram: ○ Chưa có module")
        if self.config.get("audio_enabled", False):
            audio_ok = (self._audio_monitor is not None
                        and getattr(self._audio_monitor, "status", "")
                        == "dang chay")
            lines.append(f"Âm thanh: {'● Bình thường' if audio_ok else '✖ Lỗi'}")
        else:
            lines.append("Âm thanh: ○ Tắt (không kiểm tra)")
        msg = "\n".join(lines)
        if cam_ok and tele_ok is not False:
            messagebox.showinfo("Kiểm tra hệ thống", msg)
            self.log("Kiểm tra hệ thống: bình thường")
        else:
            messagebox.showwarning("Kiểm tra hệ thống", msg)
            self.log("Kiểm tra hệ thống: " + msg.replace("\n", " | "))
            if not cam_ok and self.health is not None:
                self._handle_health_events(self.health.update(
                    "camera", False, time.time()))

    # ---------- Vong lap camera (thread rieng, khong cham Tkinter) ----------
    def _worker_loop(self):
        # v12: detector thong nhat (Torch/ONNX) — cung hop dong
        # .detect(frame, imgsz, conf) -> list hop. ONNX loi thi tu
        # ve Torch (ghi chu trong log); ca 2 deu loi thi bao loi
        # nhe roi dung nhu cu (v11: chi banner + log, khong modal).
        detector = None
        if onnx_detector_mod is not None:
            detector, actual, note = onnx_detector_mod.load_detector(
                self.config.get("detector_backend", "torch"))
            self._detector_backend_actual = actual
            if note:
                log.warning("Detector: %s", note)
            if detector is not None:
                log.info("Detector dang chay: %s (%s)",
                         actual, detector.model_path)
        if detector is None:
            err = ("Khong nap duoc detector. "
                   "Torch: pip install ultralytics; ONNX: pip install "
                   "onnxruntime + chay python export_onnx.py.")
            log.warning("Khong load duoc detector: %s", err)
            self._put_queue(("error", err + "\n"
                                      "Kiem tra mang (lan dau tai model) hoac cai lai ultralytics."))
            self.root.after(0, self.stop)
            return
        self.person_detector = detector
        # Torch: giu self.model tro toi model YOLO that (code cu dung
        # self.model o vai cho; ONNX thi None). Worker dung bien
        # cuc bo `detector` de stop() xoa self.person_detector giua
        # chung khong lam loi vong lap.
        self.model = getattr(detector, "model", None)
        self.root.after(0, self._update_detector_label)

        # MediaPipe Pose: tin hieu thu 2 cho te nga. Loi/thieu thi ve box-only.
        self.pose = None
        try:
            import mediapipe as mp
            self.pose = mp.solutions.pose.Pose(
                static_image_mode=False, model_complexity=0,
                min_detection_confidence=0.5, min_tracking_confidence=0.5)
            log.info("MediaPipe Pose da bat")
        except Exception as e:
            log.warning("Khong dung duoc MediaPipe Pose, dung box-only: %s", e)
            self.pose = None

        if not self._open_camera():
            self.root.after(0, self.stop)
            return

        # v23: mo camera thanh cong lan dau — checklist buoc 1 xong
        # (luong UI se doc co nay o _refresh_setup_checklist).
        self._camera_opened_once = True

        frame_skip = max(1, int(self.config.get("frame_skip", 3)))
        # v22: FPS thich ung — tao bo theo doi theo frame_skip
        # cau hinh luc bat dau (neu bat). Tat thi giu nguyen
        # frame_skip da nhap suot phien (hanh vi cu).
        self._effective_frame_skip = frame_skip
        self._adaptive_fps = None
        if self.config.get("adaptive_fps", True):
            try:
                self._adaptive_fps = AdaptiveFps(
                    base_skip=frame_skip,
                    low_threshold=float(
                        self.config.get("fps_low_threshold", 5)),
                    high_threshold=float(
                        self.config.get("fps_high_threshold", 12)))
            except Exception as e:
                log.warning("Khong bat duoc FPS thich ung: %s", e)
                self._adaptive_fps = None
        last_box = None
        # v14: hop nguoi frame detect gan nhat (ca danh sach, khong
        # chi hop lon nhat) de tracker cap nhat moi frame, ke ca
        # frame khong chay YOLO.
        last_person_boxes = []
        last_detect_frame = -10 ** 9
        frame_index = 0
        fail_count = 0
        last_time = time.time()
        zone = self._zone  # v10: vung cua camera dang chon

        while self.running:
            ret, frame = self.cap.read() if self.cap is not None else (False, None)
            if not ret or frame is None:
                fail_count += 1
                # v7: watchdog camera - bao khi loi keo dai du nguong
                # (60 giay), khong doi den luc mo lai that bai.
                if self.health is not None and self.config.get(
                        "health_enabled", True):
                    self._handle_health_events(self.health.update(
                        "camera", False, time.time()))
                if fail_count > 30:
                    log.warning("Mat ket noi camera, dang thu mo lai...")
                    self._put_queue(("status", "Mat ket noi camera - dang thu mo lai...", True))
                    if not self._open_camera():
                        # v7: truoc v7 app dung im lang o day (chi hien
                        # loi tren man hinh). Gio gui canh bao he thong
                        # cho gia dinh truoc khi dung, ke ca khi camera
                        # moi mat vai giay (chua du 60 giay de watchdog
                        # tu bao) - vi mo lai that bai la bang chung
                        # chac chan camera da chet, khong phai nhieu.
                        # v10: gan ten camera de biet phong nao mat.
                        self._send_system_alert(
                            self._alert_prefix()
                            + "⚠️ CẢNH BÁO HỆ THỐNG: Mất camera, không mở "
                            "lại được! App đã dừng giám sát — kiểm tra "
                            "webcam / camera USB rồi bấm Bắt đầu lại.")
                        self._put_queue(("error", "Khong mo lai duoc camera. "
                                                 "Kiem tra webcam roi bam Bat dau lai."))
                        self.root.after(0, self.stop)
                        return
                    fail_count = 0
                time.sleep(0.05)
                continue
            fail_count = 0
            # v7: doc duoc frame tro lai -> camera khoi phuc (neu truoc
            # do watchdog da bao loi thi gui tin "da hoat dong lai").
            if self.health is not None and self.config.get(
                    "health_enabled", True):
                self._handle_health_events(self.health.update(
                    "camera", True, time.time()))
            frame = cv2.resize(frame, (640, 480))
            self.last_frame = frame
            if self.config.get("record_video", True):
                self.recorder.add_frame(frame)

            now = time.time()
            dt = now - last_time
            last_time = now
            if dt > 0:
                self.fps = self.fps * 0.8 + (1.0 / dt) * 0.2 if self.fps else 1.0 / dt
            # v22: FPS thich ung — dua FPS khung hinh vua do vao;
            # neu frame_skip doi thi log + hien o the Trang thai.
            if self._adaptive_fps is not None:
                try:
                    _new_skip = self._adaptive_fps.update(self.fps, now)
                    if _new_skip != frame_skip:
                        log.info("Tu giam tai: frame_skip %s -> %s "
                                 "(FPS %.1f)", frame_skip, _new_skip,
                                 self.fps)
                        frame_skip = _new_skip
                        self._effective_frame_skip = _new_skip
                except Exception:
                    pass
            # v14: ban dem + frame toi thi tang sang truoc khi detect
            # (night_enhance, mac dinh True). CHI tang sang BAN SAO
            # detect_frame — frame goc (hien thi / luu clip / anh
            # canh bao) giu nguyen mau, khong nhu truoc v14 ghi de
            # ca frame hien thi. self.last_frame van la anh goc.
            detect_frame = frame
            self._night_enhanced = False
            try:
                import numpy as np
                night_now = is_night_time(
                    now, int(self.config.get("night_start", 22)),
                    int(self.config.get("night_end", 5)))
                if should_enhance_dark(float(np.mean(frame)), night_now,
                                       self.config.get("night_enhance", True)):
                    detect_frame = enhance_dark_frame(frame)
                    self._night_enhanced = True
            except Exception:
                detect_frame = frame
                self._night_enhanced = False

            status_list = []
            pose_lying = None
            box = last_box
            person_boxes = list(last_person_boxes)
            if should_run_detection(frame_index, frame_skip):
                try:
                    # v12: detector thong nhat tra list hop (x1, y1,
                    # x2, y2, conf) — Torch hay ONNX deu giong nhau.
                    # v14: xin them lop thu vat (bird 14 / cat 15 /
                    # dog 16) de loc cho meo nam san bi nhan nham
                    # thanh nguoi nam — tra 6-tuple (..., cls).
                    try:
                        boxes6 = detector.detect(
                            detect_frame,
                            imgsz=int(self.config.get("imgsz", 640)),
                            conf=float(self.config.get("conf", 0.25)),
                            classes=(0,) + tuple(ANIMAL_CLASS_IDS))
                    except TypeError:
                        # Detector cu khong co tham so classes.
                        boxes6 = detector.detect(
                            detect_frame,
                            imgsz=int(self.config.get("imgsz", 640)),
                            conf=float(self.config.get("conf", 0.25)))
                    person_boxes, animal_boxes = self._split_person_animal(
                        boxes6)
                    if animal_boxes and is_animal_overlap is not None:
                        kept = []
                        dropped = 0
                        for pb in person_boxes:
                            if is_animal_overlap(pb, animal_boxes):
                                dropped += 1
                            else:
                                kept.append(pb)
                        if dropped:
                            # Chong spam log: ghi toi da 1 lan / 10 giay.
                            if now - self._last_animal_log >= 10.0:
                                self._last_animal_log = now
                                log.info(
                                    "Bo qua %d hop giong thu vat "
                                    "(trung hop cho/meo/chim)", dropped)
                            person_boxes = kept
                    box = self._largest_box_from_list(
                        [tuple(b) + (0.0,) for b in person_boxes]
                        ) if person_boxes else None
                    last_box = box
                    last_person_boxes = list(person_boxes)
                    last_detect_frame = frame_index
                    if box is not None and self.pose is not None:
                        pose_lying = self._pose_lying(detect_frame)
                except Exception as e:
                    log.warning("Loi detector frame %s: %s", frame_index, e)
                    box = last_box
                    person_boxes = list(last_person_boxes)
            frame_index += 1
            # Hop cu qua 10 frame thi bo (nguoi da di khoi tu lau).
            if box is not None and frame_index - last_detect_frame > 10:
                box = None
                last_box = None
                person_boxes = []
                last_person_boxes = []

            # v10: vung cua camera dang chon (self._zone /
            # _polygon_points / _bed_zone duoc nap khi chon camera
            # va cap nhat khi ve lai vung), khong phai khoa toan cuc.
            zone = self._zone
            draw_boxes = None
            if self.tracker is not None:
                # v14: theo doi nhieu nguoi — moi nguoi 1
                # DetectorState rieng, dong ho doc lap.
                self.tracker.update_zone(
                    zone, [list(p) for p in self._polygon_points],
                    list(self._bed_zone))
                track_results = self.tracker.update(
                    person_boxes, 640, 480, now, pose_lying=pose_lying)
                draw_boxes = []
                for tr in track_results:
                    if tr["box"] is None:
                        continue
                    label = (f"N{tr['track_id']}"
                             if self.tracker.active_count > 1 else None)
                    draw_boxes.append((tr["box"], label))
                self._handle_track_results(track_results, frame,
                                           status_list)
            elif self.detector is not None:
                self.detector.safe_zone = zone
                self.detector.safe_polygon = [list(p) for p in self._polygon_points]
                self.detector.bed_zone = list(self._bed_zone)
                st = self.detector.update(box, 640, 480, now, pose_lying=pose_lying)
                # v4.1: luu dong ho de hien dem nguoc truc tiep tren UI.
                self._last_timers = {
                    "inactive_seconds": st.get("inactive_seconds", 0.0),
                    "inactive_target": self._eff_inactivity,
                    "outside_seconds": st.get("outside_seconds", 0.0),
                    "outside_target": st.get("out_time_effective",
                                             self._eff_out),
                    "missing_seconds": st.get("missing_seconds", 0.0),
                    "person_found": st.get("person_found", False),
                    # v5: chip dem nguoc te nga can them 2 so nay.
                    "fall_seconds": st.get("fall_seconds", 0.0),
                    "fall_target": float(self.config.get("fall_time", 3.0)),
                }
                if st["person_found"] and st["valid_box"]:
                    if st["lying"]:
                        status_list.append("TE NGA!")
                        self._trigger_alert("fall", "CANH BAO: Phat hien te nga!", frame)
                    elif st["fall_seconds"] == 0 and telegram_alert is not None:
                        telegram_alert.clear_ack("fall")
                    # v4: nam lau sau te -> bao KHAN (1 lan / su kien)
                    if st.get("urgent_due"):
                        status_list.append("KHAN: NAM LAU SAU TE!")
                        self._trigger_urgent(frame, st["fall_seconds"])
                    if st["inactive"]:
                        status_list.append("KHONG CU DONG LAU!")
                        self._trigger_alert("inactive", "CANH BAO: Khong cu dong lau!", frame)
                    elif st["inactive_seconds"] < 1.0 and telegram_alert is not None:
                        telegram_alert.clear_ack("inactive")
                # v4.1: roi vung phai bao CA KHI khong thay nguoi nua
                # (nguoi di khoi khung hinh / di ra khoi phong). Truoc
                # day khoi nay nam trong `if person_found` nen di khoi
                # khung hinh la mat luon canh bao.
                if st["outside"]:
                    if st.get("person_found"):
                        status_list.append("ROI VUNG AN TOAN!")
                        self._trigger_alert("zone", "CANH BAO: Roi khoi vung an toan!", frame)
                    else:
                        status_list.append("KHONG THAY NGUOI - ROI VUNG!")
                        self._trigger_alert(
                            "zone",
                            "CANH BAO: Khong thay nguoi trong vung an toan "
                            "(co the da roi khoi phong)!", frame)
                elif st["outside_seconds"] == 0 and telegram_alert is not None:
                    telegram_alert.clear_ack("zone")
                if not st.get("person_found") and st.get("missing_seconds", 0.0) >= 2.0:
                    status_list.append("KHONG THAY NGUOI")

            # v22: goi y dat camera — hop nguoi lon nhat qua xa /
            # qua gan lien tuc 60 giay thi hien goi y 1 lan /
            # phien / huong (xem PlacementHintTracker). Chi ghi
            # vao bien trang thai; _poll_display (luong UI) moi
            # duoc cham Tk. Hop lon nhat cung luu lai cho nut
            # "Kiem tra chat luong camera" dung.
            self._last_person_box = box
            try:
                if (self._placement_tracker is not None
                        and camera_quality_mod is not None):
                    _guidance = camera_quality_mod.person_size_guidance(
                        box, 640, 480)
                    self._placement_hint = \
                        self._placement_tracker.update(_guidance, now)
            except Exception:
                pass

            # v16: lay mau hoat dong phut nay (co nguoi / cu dong /
            # dang ngu) roi ghi 1 phut vao ActivityStore khi sang
            # phut moi. Mau cap nhat moi frame, tick chi ghi khi
            # phut wall-clock thay doi — vong lap camera khong cham
            # lai vi ghi file (1 lan / phut, file JSON nho).
            try:
                if self.tracker is not None:
                    self._activity_sample = \
                        self._sample_activity_tracks(track_results)
                elif self.detector is not None:
                    self._activity_sample = \
                        self._sample_activity_single(st, box)
            except Exception:
                self._activity_sample = None
            self._activity_tick(now)

            annotated = self._annotate(frame, box, zone, status_list,
                                       boxes=draw_boxes)
            self._put_queue(("frame", annotated, " | ".join(status_list)
                             if status_list else "BINH THUONG",
                             bool(status_list)))

        if self.pose is not None:
            try:
                self.pose.close()
            except Exception:
                pass
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

    def _open_camera(self):
        """v10: mo camera dang chon qua CameraSource (USB index hoac
        URL RTSP). Mo loi thi tra False + dua loi vao queue, khong
        raise — camera IP chet khong duoc lam crash app."""
        try:
            if self._source is not None:
                self._source.release()
        except Exception:
            pass
        self._source = None
        self.cap = None
        cam = self._selected_camera()
        if cameras_mod is not None:
            self._source = cameras_mod.CameraSource(cam)
            if not self._source.open():
                if cam.get("type") == "rtsp":
                    self._put_queue(("error",
                                     f"Khong mo duoc camera IP '{cam.get('name', '')}'! "
                                     "Kiem tra URL RTSP, tai khoan/mat khau va mang LAN."))
                else:
                    self._put_queue(("error",
                                     f"Khong mo duoc camera '{cam.get('name', '')}'! "
                                     "Kiem tra webcam / camera USB."))
                return False
            self.cap = self._source.cap
            return True
        # Fallback khi thieu cameras.py: mo webcam 0 nhu cu.
        if cv2 is None:
            self._put_queue(("error", "Thieu OpenCV — chay: "
                                      "pip install -r requirements.txt"))
            return False
        self.cap = cv2.VideoCapture(0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        if not self.cap.isOpened():
            self._put_queue(("error", "Khong mo duoc camera! Kiem tra webcam / camera USB."))
            return False
        return True

    def _largest_person_box(self, results):
        """Hop nguoi co dien tich lon nhat (nguoi gan camera nhat)."""
        best = None
        best_area = 0
        for r in results:
            for b in r.boxes:
                if int(b.cls[0]) != 0:
                    continue
                x1, y1, x2, y2 = map(int, b.xyxy[0])
                if not is_valid_person_box(x1, y1, x2, y2):
                    continue
                area = (x2 - x1) * (y2 - y1)
                if area > best_area:
                    best_area = area
                    best = (x1, y1, x2, y2)
        return best

    def _split_person_animal(self, boxes6):
        """v14: tach list hop 6-tuple (x1, y1, x2, y2, conf, cls)
        thanh (person_boxes, animal_boxes), moi cai la list 4-tuple.
        Hop 5-tuple (detector cu, khong co cls) thi coi tat ca la
        nguoi. Chi giu hop du lon (is_valid_person_box) nhu ban cu.
        Lop thu vat: bird 14 / cat 15 / dog 16 (xem ANIMAL_CLASS_IDS)."""
        person_boxes, animal_boxes = [], []
        for b in boxes6 or []:
            try:
                x1, y1, x2, y2 = int(b[0]), int(b[1]), int(b[2]), int(b[3])
            except Exception:
                continue
            if not is_valid_person_box(x1, y1, x2, y2):
                continue
            cls = int(b[5]) if len(b) > 5 else 0
            if cls in ANIMAL_CLASS_IDS:
                animal_boxes.append((x1, y1, x2, y2))
            elif cls == 0:
                person_boxes.append((x1, y1, x2, y2))
        return person_boxes, animal_boxes

    def _handle_track_results(self, track_results, frame, status_list):
        """v14: xu ly ket qua PersonTracker — canh bao tung track +
        cap nhat chip dem nguoc + self.detector. 1 nguoi thi hanh vi
        giong het ban cu (khong ten nguoi trong text, dong ho nhu cu).
        > 1 nguoi thi canh bao ghi ten track ('Nguoi 2 ...'), chip
        dem nguoc lay track gap nhat, ack chi xoa khi KHONG track
        nao con trong tinh trang do."""
        if not track_results:
            self._last_timers = None
            return
        multi = self.tracker is not None and self.tracker.active_count > 1
        # Chip dem nguoc: lay so lon nhat giua cac track (track gap
        # nhat) de nguoi dung thay ngay muc nguy hiem cao nhat.
        self._last_timers = {
            "inactive_seconds": max(
                (tr["state"].get("inactive_seconds", 0.0)
                 for tr in track_results), default=0.0),
            "inactive_target": self._eff_inactivity,
            "outside_seconds": max(
                (tr["state"].get("outside_seconds", 0.0)
                 for tr in track_results), default=0.0),
            "outside_target": max(
                (tr["state"].get("out_time_effective", self._eff_out)
                 for tr in track_results), default=self._eff_out),
            "missing_seconds": max(
                (tr["state"].get("missing_seconds", 0.0)
                 for tr in track_results), default=0.0),
            "person_found": any(
                tr["state"].get("person_found", False)
                for tr in track_results),
            "fall_seconds": max(
                (tr["state"].get("fall_seconds", 0.0)
                 for tr in track_results), default=0.0),
            "fall_target": float(self.config.get("fall_time", 3.0)),
        }
        # self.detector = state cua track co hop lon nhat (nguoi gan
        # camera nhat) — code cu doc self.detector van thay nguoi chinh.
        largest = None
        largest_area = 0
        for tr in track_results:
            if tr["box"] is None:
                continue
            x1, y1, x2, y2 = tr["box"]
            area = (x2 - x1) * (y2 - y1)
            if area > largest_area:
                largest_area = area
                largest = tr
        if largest is not None:
            self.detector = largest.get("state_obj")
        for tr in track_results:
            st = tr["state"]
            tid = tr["track_id"]
            name = (self.tracker.person_label(tid)
                    if self.tracker is not None else "")
            suffix = f" (Người {tid})" if multi else ""
            if st.get("person_found") and st.get("valid_box"):
                if st.get("lying"):
                    status_list.append("TE NGA!" + suffix)
                    self._trigger_alert(
                        "fall", f"CANH BAO: {name}Phat hien te nga!",
                        frame, track_id=tid)
                # v4: nam lau sau te -> bao KHAN (1 lan / su kien)
                if st.get("urgent_due"):
                    status_list.append("KHAN: NAM LAU SAU TE!" + suffix)
                    self._trigger_urgent(
                        frame, st["fall_seconds"],
                        state_obj=tr.get("state_obj"), name=name,
                        track_id=tid)
                if st.get("inactive"):
                    status_list.append("KHONG CU DONG LAU!" + suffix)
                    self._trigger_alert(
                        "inactive",
                        f"CANH BAO: {name}Khong cu dong lau!", frame,
                        track_id=tid)
            # v4.1: roi vung phai bao CA KHI khong thay nguoi nua
            # (nguoi di khoi khung hinh / di ra khoi phong).
            if st.get("outside"):
                if st.get("person_found"):
                    status_list.append("ROI VUNG AN TOAN!" + suffix)
                    self._trigger_alert(
                        "zone",
                        f"CANH BAO: {name}Roi khoi vung an toan!", frame,
                        track_id=tid)
                else:
                    if "KHONG THAY NGUOI - ROI VUNG!" not in status_list:
                        status_list.append("KHONG THAY NGUOI - ROI VUNG!")
                    self._trigger_alert(
                        "zone",
                        f"CANH BAO: {name}Khong thay nguoi trong vung "
                        "an toan (co the da roi khoi phong)!", frame,
                        track_id=tid)
            if (not st.get("person_found")
                    and st.get("missing_seconds", 0.0) >= 2.0
                    and "KHONG THAY NGUOI" not in status_list):
                status_list.append("KHONG THAY NGUOI")
        # v15: xoa ack RIENG TUNG TRACK. Track nao het tinh trang
        # (dung day lai / cu dong lai / ve trong vung) thi xoa ack
        # cua track do de su kien sau bao lai duoc; track khac van
        # dang te nga thi ack cua no van giu (truoc v15 xoa chung
        # toan cuc nen ack cua Nguoi 2 bi xoa theo Nguoi 1).
        if telegram_alert is not None:
            for tr in track_results:
                st = tr["state"]
                tid = tr["track_id"]
                if st.get("person_found") and st.get("valid_box"):
                    if st.get("fall_seconds", 0.0) == 0:
                        telegram_alert.clear_ack("fall", tid)
                    if st.get("inactive_seconds", 0.0) < 1.0:
                        telegram_alert.clear_ack("inactive", tid)
                if st.get("outside_seconds", 0.0) == 0:
                    telegram_alert.clear_ack("zone", tid)
        # v15: track da bien mat khoi ket qua (tracker xoa sau 30
        # frame mat hop) thi xoa luon trang thai canh bao cu cua
        # no de id khong bi tai su dung lan sang nguoi moi.
        current_tids = {tr["track_id"] for tr in track_results}
        gone = self._seen_track_ids - current_tids
        if gone:
            for tid in gone:
                if self.manager is not None:
                    self.manager.clear_track(tid)
                if telegram_alert is not None:
                    telegram_alert.clear_track(tid)
            self._seen_track_ids = current_tids
        else:
            self._seen_track_ids |= current_tids

    def _largest_box_from_list(self, boxes):
        """v12: hop lon nhat trong list (x1, y1, x2, y2, conf) ma
        detector thong nhat tra ve (Torch hay ONNX deu giong nhau).
        Bo hop khong hop le (is_valid_person_box) nhu ban cu."""
        best = None
        best_area = 0
        for b in boxes or []:
            try:
                x1, y1, x2, y2 = int(b[0]), int(b[1]), int(b[2]), int(b[3])
            except Exception:
                continue
            if not is_valid_person_box(x1, y1, x2, y2):
                continue
            area = (x2 - x1) * (y2 - y1)
            if area > best_area:
                best_area = area
                best = (x1, y1, x2, y2)
        return best

    def _update_detector_label(self):
        """v12: hien backend detector dang chay o the Trang thai."""
        try:
            if self.person_detector is None:
                self.detector_text.set("Detector: ○ Chưa chạy")
            else:
                name = {"torch": "Torch", "onnx": "ONNX"}.get(
                    self._detector_backend_actual, "?")
                self.detector_text.set(
                    f"Detector: {name} • {self.person_detector.model_path} "
                    f"• imgsz {self.config.get('imgsz', 640)}")
        except Exception:
            pass

    # ---------- v12: do hieu nang tren chinh may nay ----------
    def _run_bench(self):
        """Nut 'Do hieu nang': do 30 frame x 4 cau hinh bang bench.py
        roi goi y imgsz/frame_skip tot nhat, ap dung vao config.
        Chi do khi dang DUNG (tranh nap 2 model cung luc lam may
        yeu qua tai) — chay luong rieng, khong dong UI."""
        if self._bench_running:
            return
        if self.running:
            messagebox.showinfo(
                "Đo hiệu năng",
                "Hãy bấm Dừng trước, rồi mới đo hiệu năng\n"
                "(đo lúc đang giám sát sẽ làm máy chậm đi).")
            return
        self._bench_running = True
        if self.btn_bench is not None:
            try:
                self.btn_bench.configure(state="disabled")
            except Exception:
                pass
        self.log("Đang đo hiệu năng (30 frame x 4 cấu hình)...")
        threading.Thread(target=self._bench_thread, daemon=True).start()

    def _bench_thread(self):
        """Luong do: dung bench.py + detector hien tai (Torch/ONNX)."""
        result = {"ok": False, "error": None, "suggestion": None,
                  "rows": [], "backend": None}
        try:
            import bench as bench_mod
            imports = bench_mod._try_imports()
            backend = self.config.get("detector_backend", "torch")
            detector, actual, err = bench_mod.load_detector_for_bench(
                imports, backend, "yolov8n.pt", "yolov8n.onnx")
            result["backend"] = actual
            if detector is None:
                result["error"] = err or "khong nap duoc detector"
            else:
                frame = self.last_frame
                if frame is None:
                    frame = bench_mod.make_synthetic_frame(
                        imports.get("numpy"))
                rows = []
                for cfg in ({"imgsz": 640, "frame_skip": 3},
                            {"imgsz": 416, "frame_skip": 3},
                            {"imgsz": 320, "frame_skip": 3},
                            {"imgsz": 320, "frame_skip": 5}):
                    rows.append(bench_mod.run_config(
                        detector, None, frame, 15,
                        cfg["imgsz"], cfg["frame_skip"], imports))
                result["rows"] = rows
                result["suggestion"] = bench_mod.suggest_config(rows)
                result["ok"] = True
        except Exception as e:
            result["error"] = str(e)
        self.root.after(0, lambda: self._bench_done(result))

    def _bench_done(self, result):
        """Ap dung ket qua do (chay tren luong UI chinh)."""
        self._bench_running = False
        if self.btn_bench is not None:
            try:
                self.btn_bench.configure(state="normal")
            except Exception:
                pass
        if not result.get("ok") or result.get("suggestion") is None:
            msg = result.get("error") or "khong do duoc"
            self.log(f"Đo hiệu năng thất bại: {msg}")
            messagebox.showwarning("Đo hiệu năng",
                                   f"Không đo được hiệu năng.\n{msg}")
            return
        sugg = result["suggestion"]
        self.config["imgsz"] = int(sugg["imgsz"])
        self.config["frame_skip"] = int(sugg["frame_skip"])
        try:
            save_config(self.config)
            self.entry_imgsz.delete(0, "end")
            self.entry_imgsz.insert(0, str(sugg["imgsz"]))
            self.entry_skip.delete(0, "end")
            self.entry_skip.insert(0, str(sugg["frame_skip"]))
        except Exception as e:
            log.warning("Luu cau hinh sau khi do hieu nang loi: %s", e)
        text = (f"Đã đo xong (backend {result.get('backend') or '?'}):\n"
                f"Đề xuất: imgsz {sugg['imgsz']}, YOLO mỗi "
                f"{sugg['frame_skip']} frame.\n{sugg['reason']}\n"
                "Đã lưu vào cài đặt — bấm MỞ CAMERA để chạy với "
                "cấu hình mới.")
        self.log(f"Đo hiệu năng xong: imgsz {sugg['imgsz']}, "
                 f"frame_skip {sugg['frame_skip']}")
        messagebox.showinfo("Đo hiệu năng", text)

    # ---------- v22: goi y dat camera + kiem tra chat luong ----------
    def _refresh_placement_hint(self):
        """An/hien goi y dat camera duoi video theo
        self._placement_hint (worker loop cap nhat). Chi doi pack
        khi trang thai doi de khong xep lai giao dien lien tuc.
        Nhan pack truoc status_row (sau nut MO CAMERA)."""
        hint = getattr(self, "_placement_hint", None)
        label = getattr(self, "_placement_hint_label", None)
        if label is None:
            return
        if hint == getattr(self, "_placement_hint_displayed", None):
            return
        self._placement_hint_displayed = hint
        if hint == "xa":
            text = ("⚠️ Người trong hình quá nhỏ — đặt camera gần hơn "
                    "(cách 2-3m, thấy toàn thân) để bắt té ngã chính xác hơn.")
        elif hint == "gần":
            text = ("⚠️ Người trong hình quá lớn — đặt camera xa hơn "
                    "(cách 2-3m, thấy toàn thân) để bắt té ngã chính xác hơn.")
        else:
            try:
                if label.winfo_ismapped():
                    label.pack_forget()
                    self._fit_video_height()
            except Exception:
                pass
            return
        try:
            label.configure(text=text)
            label.pack(fill="x", pady=(0, 4), before=self._status_row)
            self._fit_video_height()
        except Exception:
            pass

    def _run_quality_check(self):
        """Nut 'Kiem tra chat luong camera': lay mau 3 giay tu khung
        hinh truc tiep (luong rieng, khong dung giam sat) roi hien
        bao cao do mo / do sang / co nguoi + loi khuyen."""
        if camera_quality_mod is None:
            messagebox.showwarning(
                "Kiểm tra chất lượng camera",
                "Không tải được module camera_quality.")
            return
        if not self.running or self.last_frame is None:
            messagebox.showinfo(
                "Kiểm tra chất lượng camera",
                "Hãy bấm MỞ CAMERA trước, đợi vài giây cho camera "
                "chạy rồi bấm kiểm tra lại.")
            return
        if self._quality_running:
            return
        self._quality_running = True
        if self.btn_quality is not None:
            try:
                self.btn_quality.configure(state="disabled")
            except Exception:
                pass
        self.log("Đang kiểm tra chất lượng camera (3 giây)...")
        threading.Thread(target=self._quality_check_thread,
                         daemon=True).start()

    def _quality_check_thread(self):
        """Luong lay mau: 6 mau cach nhau 0,5 giay (3 giay) tu
        self.last_frame (worker loop cap nhat moi frame) + hop
        nguoi lon nhat moi nhat."""
        result = {"ok": False, "error": None, "report": None}
        try:
            frames = []
            box = None
            for _ in range(6):
                f = self.last_frame
                if f is not None:
                    frames.append(f)
                box = getattr(self, "_last_person_box", None)
                time.sleep(0.5)
            if not frames:
                result["error"] = "không lấy được khung hình từ camera"
            else:
                result["report"] = camera_quality_mod.assess_frames(
                    frames, person_box=box)
                result["ok"] = True
        except Exception as e:
            result["error"] = str(e)
        self.root.after(0, lambda: self._quality_check_done(result))

    def _quality_check_done(self, result):
        """Hien bao cao (chay tren luong UI chinh)."""
        self._quality_running = False
        if self.btn_quality is not None:
            try:
                self.btn_quality.configure(state="normal")
            except Exception:
                pass
        if not result.get("ok") or result.get("report") is None:
            msg = result.get("error") or "không đo được"
            self.log(f"Kiểm tra chất lượng camera thất bại: {msg}")
            messagebox.showwarning(
                "Kiểm tra chất lượng camera",
                f"Không đo được chất lượng camera.\n{msg}")
            return
        rep = result["report"]
        self.log("Kiểm tra chất lượng camera: " + rep["summary"])
        messagebox.showinfo("Chất lượng camera", rep["text"])

    def _pose_lying(self, frame):
        """Chay MediaPipe Pose tren frame, tra True/False/None.
        Diem vai = trung binh landmark 11+12, hong = 23+24."""
        if self.pose is None or cv2 is None:
            return None
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            res = self.pose.process(rgb)
            if not res.pose_landmarks:
                return None
            lm = res.pose_landmarks.landmark
            h, w = frame.shape[:2]
            shoulder = ((lm[11].x + lm[12].x) / 2 * w,
                        (lm[11].y + lm[12].y) / 2 * h)
            hip = ((lm[23].x + lm[24].x) / 2 * w,
                   (lm[23].y + lm[24].y) / 2 * h)
            return pose_is_lying(shoulder, hip)
        except Exception as e:
            log.warning("Loi MediaPipe Pose: %s", e)
            return None

    def _annotate(self, frame, box, zone, status_list, boxes=None):
        # v14: boxes = list (box, label) cua moi track dang thay
        # (label "N1"/"N2" khi co > 1 nguoi). boxes=None thi ve hop
        # don nhu cu (tuong thich fallback 1 nguoi / code cu).
        # v4: vung an toan polygon (neu co) thi ve polygon, khong thi chu nhat.
        # v10: polygon/vung giuong cua camera dang chon.
        poly = self._polygon_points
        if poly and len(poly) >= 3:
            import numpy as np
            pts = np.array([[(int(p[0] * 640), int(p[1] * 480))] for p in poly],
                           dtype=np.int32)
            cv2.polylines(frame, [pts], True, (0, 255, 0), 2)
            cv2.putText(frame, "VUNG AN TOAN", (int(poly[0][0] * 640) + 10,
                        int(poly[0][1] * 480) + 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        else:
            zx1 = int(640 * zone[0])
            zy1 = int(480 * zone[1])
            zx2 = int(640 * zone[2])
            zy2 = int(480 * zone[3])
            cv2.rectangle(frame, (zx1, zy1), (zx2, zy2), (0, 255, 0), 2)
            cv2.putText(frame, "VUNG AN TOAN", (zx1 + 10, zy1 + 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        # v4: vung giuong (xanh duong) - nam trong nay khong bao te nga.
        # v10: vung giuong cua camera dang chon.
        bed = self._bed_zone
        try:
            if bed and len(bed) == 4 and all(isinstance(v, (int, float)) for v in bed):
                bx1, by1, bx2, by2 = (int(bed[0] * 640), int(bed[1] * 480),
                                      int(bed[2] * 640), int(bed[3] * 480))
                cv2.rectangle(frame, (bx1, by1), (bx2, by2), (255, 0, 0), 2)
                cv2.putText(frame, "GIUONG", (bx1 + 10, by1 + 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)
            elif bed and len(bed) >= 3:
                import numpy as np
                pts = np.array([[(int(p[0] * 640), int(p[1] * 480))] for p in bed],
                               dtype=np.int32)
                cv2.polylines(frame, [pts], True, (255, 0, 0), 2)
                cv2.putText(frame, "GIUONG", (int(bed[0][0] * 640) + 10,
                            int(bed[0][1] * 480) + 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)
        except Exception:
            pass
        if is_night_time(time.time(), int(self.config.get("night_start", 22)),
                         int(self.config.get("night_end", 5))):
            cv2.putText(frame, "BAN DEM - bao nhanh khi ra khoi vung", (30, 80),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
        draw = boxes if boxes is not None else (
            [(box, None)] if box is not None else [])
        for b, label in draw:
            x1, y1, x2, y2 = b
            color = (0, 0, 255) if status_list else (0, 255, 0)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.circle(frame, ((x1 + x2) // 2, (y1 + y2) // 2), 5, color, -1)
            if label:
                cv2.putText(frame, label, (x1 + 4, max(16, y1 - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        if status_list:
            cv2.putText(frame, " | ".join(status_list), (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        return frame

    def _put_queue(self, item):
        try:
            self.frame_queue.put_nowait(item)
        except queue.Full:
            try:
                self.frame_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self.frame_queue.put_nowait(item)
            except queue.Full:
                pass

    # ---------- Ve anh len Canvas (chi chay o main thread) ----------
    def _poll_display(self):
        item = None
        try:
            while True:
                item = self.frame_queue.get_nowait()
        except queue.Empty:
            pass
        if item is not None:
            kind = item[0]
            if kind == "frame":
                _, frame, status, is_alert = item
                self._draw_frame(frame)
                self._set_status(status, is_alert)
                # v22: hien frame_skip HIEU LUC (co the da tu tang
                # len khi may yeu) + danh dau "(tự động)" khi khac
                # gia tri cau hinh; khong thi hien nhu cu.
                _eff_skip = getattr(
                    self, "_effective_frame_skip",
                    self.config.get("frame_skip", 3))
                _cfg_skip = self.config.get("frame_skip", 3)
                _auto = (" (tự động)" if _eff_skip != _cfg_skip else "")
                self.fps_text.set(f"FPS: {self.fps:.0f}  •  YOLO moi "
                                  f"{_eff_skip} frame{_auto}")
            elif kind == "status":
                _, text, is_alert = item
                self._set_status(text, is_alert)
            elif kind == "error":
                _, msg = item
                # v11: KHONG dung hop thoai modal nua. Hop thoai chan
                # ca luong UI: loi mo camera luc khoi dong / mo lai
                # tu dong (khong ai bam nut) cung bat user phai bam
                # OK moi chay tiep, script tu dong bi ket. Thay bang
                # banner do + trang thai do + log (khong chan).
                # Hop thoai chi con o loi dong bo trong start()
                # (thieu thu vien / het han dung thu) khi user vua
                # bam nut Mo camera.
                self._show_health_banner("⚠️ " + msg)
                self._set_status("Lỗi: " + msg, True)
                self.log(msg)
        # v5: cap nhat 3 chip dem nguoc + badge ban dem (ke ca timers_text).
        try:
            self._update_chips()
        except Exception:
            pass
        # v22: an/hien goi y dat camera (chi doi pack khi trang
        # thai doi — xem _refresh_placement_hint).
        try:
            self._refresh_placement_hint()
        except Exception:
            pass
        try:
            if is_night_time(time.time(), int(self.config.get("night_start", 22)),
                             int(self.config.get("night_end", 5))):
                # v14: frame vua roi co duoc tang sang that khong
                # (chi khi ban dem + frame toi + night_enhance bat).
                enhance = (" • 🌙 Tăng sáng ban đêm: Bật"
                           if getattr(self, "_night_enhanced", False)
                           else "")
                self.night_text.set(
                    f"🌙 Ban đêm ({self.config.get('night_start', 22)}h-"
                    f"{self.config.get('night_end', 5)}h): ra khỏi vùng báo sau "
                    f"{self.config.get('night_out_time', 2.0):.0f} giây"
                    f"{enhance}")
            else:
                self.night_text.set("")
        except Exception:
            pass
        self._check_escalations()
        # v17: dong ho muc on am thanh — cap nhat toi da 1 lan / giay
        # (vong lap _poll_display chay moi 30 ms).
        try:
            if time.time() - self._last_audio_level_update >= 1.0:
                self._last_audio_level_update = time.time()
                self._refresh_audio_level()
        except Exception:
            pass
        # v23: checklist lan dau — cap nhat toi da 1 lan / giay
        # (tinh tu trang thai that + co mo camera lan dau).
        try:
            if time.time() - self._last_setup_check >= 1.0:
                self._last_setup_check = time.time()
                self._refresh_setup_checklist()
        except Exception:
            pass
        # v7: kiem tra suc khoe dinh ky (Telegram / mic / ping 6 gio).
        try:
            self._health_check_now()
        except Exception:
            pass
        # v8/v16: bao cao ngay + bao cao tuan + cap nhat the Hom nay
        # — kiem tra toi da 1 lan / 60 giay (vong lap _poll_display
        # chay moi 30 ms, khong kiem tra moi lan).
        try:
            if time.time() - self._last_digest_check >= 60.0:
                self._last_digest_check = time.time()
                self._maybe_send_digest()
                self._maybe_send_weekly_digest()
                self._refresh_dashboard()
        except Exception:
            pass
        # v20: ve sinh du lieu 1 lan / ngay (cat tia + don media
        # cu) + cap nhat ghi chu o the Cai dat.
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            if today != getattr(self, "_last_hygiene_date", ""):
                self._start_data_hygiene()
            self._update_data_hygiene_note()
        except Exception:
            pass
        self.root.after(30, self._poll_display)

    def _draw_frame(self, frame):
        if Image is None or ImageTk is None or cv2 is None:
            return
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            if (self.canvas_w, self.canvas_h) != (640, 480):
                img = img.resize((self.canvas_w, self.canvas_h), Image.LANCZOS)
            imgtk = ImageTk.PhotoImage(image=img)
            self.photo = imgtk
            self.canvas.delete("all")
            self.canvas.create_image(0, 0, anchor="nw", image=imgtk)
            # Ve lai vung an toan theo ti le canvas (khop voi anh da co gian).
            # v10: polygon/vung giuong cua camera dang chon.
            poly = self._polygon_points
            if poly and len(poly) >= 3:
                pts = [(p[0] * self.canvas_w, p[1] * self.canvas_h) for p in poly]
                self.canvas.create_polygon(pts, outline="#22C55E", width=2, fill="")
            else:
                z = self._zone
                self.canvas.create_rectangle(
                    z[0] * self.canvas_w, z[1] * self.canvas_h,
                    z[2] * self.canvas_w, z[3] * self.canvas_h,
                    outline="#22C55E", width=2)
            # v4: ve diem polygon dang bam + vung giuong.
            for (px, py) in self._polygon_points:
                self.canvas.create_oval(px * self.canvas_w - 4, py * self.canvas_h - 4,
                                        px * self.canvas_w + 4, py * self.canvas_h + 4,
                                        fill="#FACC15", outline="")
            bed = self._bed_zone
            if bed and len(bed) == 4 and all(isinstance(v, (int, float)) for v in bed):
                self.canvas.create_rectangle(
                    bed[0] * self.canvas_w, bed[1] * self.canvas_h,
                    bed[2] * self.canvas_w, bed[3] * self.canvas_h,
                    outline="#3B82F6", width=2)
            if self._drag_start and self._drag_current:
                x1, y1 = self._drag_start
                x2, y2 = self._drag_current
                self.canvas.create_rectangle(x1, y1, x2, y2,
                                             outline="#FACC15", width=2, dash=(4, 2))
        except Exception as e:
            log.warning("Loi ve frame: %s", e)


if __name__ == "__main__":
    root = ui_kit.make_root()
    app = CameraApp(root)
    root.mainloop()
