# settings_backup.py — Sao luu / khoi phuc cai dat Camera AI (v13).
#
# Quy tac AN TOAN (khong bao gio duoc pha):
# - File sao luu KHONG bao gio chua bi mat: token Telegram, chat_id
#   (nguoi 1 + nguoi 2) va ma ban quyen. File nay user co the gui
#   cho nguoi khac / luu len mang, nen lo bi mat = mat quyen dieu
#   khien app + mat key da mua.
# - Khoi phuc: chi nhan khoa da biet (trong KNOWN_KEYS), bo qua khoa
#   la, va KHONG BAO GIO ghi de bi mat hien tai — token/key tren may
#   van giu nguyen du file sao luu co chua chung (phong thu sau).
#
# Ham thuan tuy -> test duoc headless, khong can Tkinter / file that.
# app.py goi 2 ham nay tu nut "Sao lưu cài đặt" / "Khôi phục cài đặt"
# (xem app.py _backup_settings / _restore_settings).
import copy
from datetime import datetime

BACKUP_FORMAT = "camera-ai-backup"
BACKUP_VERSION = 1

# Bi mat — loai khoi file sao luu, khong bao gio ghi de khi khoi phuc.
SECRET_KEYS = frozenset({
    "telegram_token",
    "telegram_chat_id",
    "second_chat_id",
    "license_key",
})

# Khoa cai dat duoc phep sao luu / khoi phuc — phai khop
# DEFAULT_CONFIG trong app.py (test test_polish_v13.py kiem tra).
KNOWN_KEYS = frozenset({
    "fall_time", "out_time", "inactivity_time", "frame_skip",
    "alarm_sound", "record_video", "theme", "safe_zone",
    "first_run_date", "trial_end_date",
    "long_lying_time", "escalation_minutes",
    "audio_enabled", "audio_threshold",
    "audio_cry_threshold", "audio_help_threshold", "audio_clip_seconds",
    "night_start", "night_end", "night_out_time", "night_enhance",
    "safe_zone_polygon", "bed_zone",
    "test_mode", "missing_zone_time",
    "imgsz", "conf", "calibration", "calibration_done",
    "calibration_skipped",
    "health_enabled", "health_camera_down_seconds",
    "health_cooldown_minutes", "health_ping_hours",
    "digest_enabled", "digest_hour", "last_digest_date",
    "weekly_digest_enabled", "last_weekly_digest_date",
    "cameras", "update_check_enabled", "last_update_check_date",
    "detector_backend",
    # v18: luon bat — thu nho xuong khay + khoi dong cung Windows.
    "minimize_to_tray", "autostart",
    # v19: gio yen lang — chi luu gio + toggle (danh sach tat
    # tieng la cau hinh nang cao, sua truc tiep trong config.json).
    "quiet_hours_enabled", "quiet_start", "quiet_end",
    "quiet_mute_kinds",
    # v20: ve sinh du lieu — so ngay giu lai (1-365).
    "activity_keep_days", "alert_media_keep_days",
    # v21: phien ban dinh dang config (de migrate co chu dich).
    "config_version",
    # v22: FPS thich ung — bat/tat + 2 nguong FPS.
    "adaptive_fps", "fps_low_threshold", "fps_high_threshold",
    # v23: checklist lan dau — 4 buoc + co an the (khong chua bi
    # mat). Chat rieng tung camera (trong "cameras") duoc xu ly
    # rieng o export/import ben duoi (loai khi xuat, giu khi nhap).
    "setup_done", "setup_checklist_hidden",
})


def export_settings(config):
    """config (dict) -> dict san sang ghi JSON.
    Chi giu khoa da biet, LOAI BO toan bo bi mat. Khong sua config goc.
    v23: chat Telegram RIENG tung camera (trong "cameras") cung bi
    loai — chat ID xac dinh nguoi nhan canh bao, khong duoc de lo
    vao file sao luu co the gui cho nguoi khac."""
    cfg = config or {}
    settings = {}
    for key in sorted(KNOWN_KEYS):
        if key in cfg:
            settings[key] = copy.deepcopy(cfg[key])
    cams = settings.get("cameras")
    if isinstance(cams, list):
        for cam in cams:
            if isinstance(cam, dict):
                cam["telegram_chat_id"] = ""
    return {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "app": "Camera AI",
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "settings": settings,
    }


def import_settings(backup, current):
    """Ghep file sao luu vao config hien tai, tra ve config MOI
    (khong sua dict goc). Quy tac:
    - backup phai la dict; chap nhan ca dang moi {"settings": {...}}
      va dang phang {...} (tuong thich).
    - Chi nhan khoa trong KNOWN_KEYS, bo qua khoa la.
    - Bi mat trong current LUON giu nguyen, du backup co chua.
    - backup loi / khong phai dict -> tra ban sao cua current."""
    result = dict(current or {})
    if not isinstance(backup, dict):
        return result
    settings = backup.get("settings")
    if not isinstance(settings, dict):
        # Dang phang: toan bo dict la settings (bo qua khoa meta).
        settings = {k: v for k, v in backup.items()
                    if k not in ("format", "version", "app", "exported_at")}
    for key, value in settings.items():
        if key in KNOWN_KEYS and key not in SECRET_KEYS:
            result[key] = copy.deepcopy(value)
    # v23: chat rieng tung camera KHONG BAO GIO lay tu file sao luu
    # (file xuat ra da bi loai; file sua tay co chua cung bi bo qua)
    # — giu chat hien tai tren may theo ten camera.
    if isinstance(result.get("cameras"), list):
        current_chats = {}
        for cam in (current or {}).get("cameras") or []:
            if isinstance(cam, dict) and cam.get("name"):
                current_chats[str(cam["name"])] = str(
                    cam.get("telegram_chat_id") or "")
        for cam in result["cameras"]:
            if isinstance(cam, dict):
                cam["telegram_chat_id"] = current_chats.get(
                    str(cam.get("name") or ""), "")
    # Phong thu sau: bi mat hien tai khong bao gio bi ghi de.
    for key in SECRET_KEYS:
        if key in (current or {}):
            result[key] = current[key]
    return result
