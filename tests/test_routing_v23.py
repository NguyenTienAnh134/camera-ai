# tests/test_routing_v23.py — Test vong cai tien lon v23
# (Dinh tuyen canh bao theo camera + Checklist lan dau).
# Headless, khong can camera / mic / Telegram / Windows.
# Test logic thuan tuy trong cameras.py / telegram_alert.py /
# settings_backup.py, ham thuan tuy compute_setup_done trong
# app.py, va cac phuong thuc app bang self gia (SimpleNamespace)
# + telegram_alert gia. Dinh tuyen that chi test duoc tren
# Windows (2 camera, 2 chat Telegram).
import copy
import os
import sys
import tempfile
import time
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cameras as cameras_mod
import settings_backup
import telegram_alert as ta
import version

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class FakeEntry:
    """O nhap gia cho hop thoai them camera."""

    def __init__(self, value):
        self._value = value

    def get(self):
        return self._value


class FakeCard:
    """The checklist gia (pack / pack_forget)."""

    def __init__(self):
        self.packed = True
        self.pack_calls = []

    def pack(self, **kw):
        self.packed = True
        self.pack_calls.append(kw)

    def pack_forget(self):
        self.packed = False


class FakeVar:
    def __init__(self, value=""):
        self.value = value

    def set(self, value):
        self.value = value

    def get(self):
        return self.value


# ---------- 1. Chat ID rieng cua camera (cameras.py) ----------

class TestChatIdCleaning(unittest.TestCase):

    def test_clean_chat_id(self):
        self.assertEqual(cameras_mod._clean_chat_id("123456789"),
                         "123456789")
        self.assertEqual(cameras_mod._clean_chat_id("  123  "), "123")
        # Nhom Telegram co chat id am.
        self.assertEqual(cameras_mod._clean_chat_id("-1001234567890"),
                         "-1001234567890")
        self.assertEqual(cameras_mod._clean_chat_id(""), "")
        self.assertEqual(cameras_mod._clean_chat_id(None), "")
        self.assertEqual(cameras_mod._clean_chat_id("abc"), "")
        self.assertEqual(cameras_mod._clean_chat_id("12a34"), "")
        self.assertEqual(cameras_mod._clean_chat_id("-"), "")
        self.assertEqual(cameras_mod._clean_chat_id(5722224456),
                         "5722224456")

    def test_is_valid_chat_id(self):
        # Rong = dung chat chinh (hop le).
        self.assertTrue(cameras_mod.is_valid_chat_id(""))
        self.assertTrue(cameras_mod.is_valid_chat_id("   "))
        self.assertTrue(cameras_mod.is_valid_chat_id("123456789"))
        self.assertTrue(cameras_mod.is_valid_chat_id("-100123"))
        self.assertFalse(cameras_mod.is_valid_chat_id("abc"))
        self.assertFalse(cameras_mod.is_valid_chat_id("12a34"))
        self.assertFalse(cameras_mod.is_valid_chat_id("12.5"))
        self.assertFalse(cameras_mod.is_valid_chat_id("--123"))

    def test_camera_chat_id_helper(self):
        self.assertEqual(cameras_mod.camera_chat_id(
            {"telegram_chat_id": "999"}), "999")
        self.assertEqual(cameras_mod.camera_chat_id({}), "")
        self.assertEqual(cameras_mod.camera_chat_id(None), "")
        self.assertEqual(cameras_mod.camera_chat_id(
            {"telegram_chat_id": "khong-phai-so"}), "")


class TestParseCameraChat(unittest.TestCase):

    def test_parse_keeps_chat_id(self):
        cam = cameras_mod.parse_camera(
            {"name": "Phòng ngủ", "type": "rtsp",
             "source": "rtsp://192.168.1.2/stream",
             "telegram_chat_id": "987654321"}, 1)
        self.assertEqual(cam["telegram_chat_id"], "987654321")

    def test_parse_cleans_bad_chat_id(self):
        cam = cameras_mod.parse_camera(
            {"name": "A", "type": "usb", "source": 0,
             "telegram_chat_id": "hello"}, 0)
        self.assertEqual(cam["telegram_chat_id"], "")

    def test_migration_old_entry_has_empty_chat(self):
        # Muc camera cu (v10-v22) khong co khoa -> '' (dung chat
        # chinh), khong crash, khong doi hanh vi cu.
        cam = cameras_mod.parse_camera(
            {"name": "Camera 1", "type": "usb", "source": 0}, 0)
        self.assertIn("telegram_chat_id", cam)
        self.assertEqual(cam["telegram_chat_id"], "")
        legacy = cameras_mod.migrate_legacy_config({})
        self.assertEqual(legacy["telegram_chat_id"], "")

    def test_normalize_keeps_chat_per_camera(self):
        cams = cameras_mod.normalize_cameras([
            {"name": "A", "type": "usb", "source": 0,
             "telegram_chat_id": "111"},
            {"name": "B", "type": "usb", "source": 1},
        ], {})
        self.assertEqual(cams[0]["telegram_chat_id"], "111")
        self.assertEqual(cams[1]["telegram_chat_id"], "")


# ---------- 2. Dinh tuyen trong app.py ----------

def _fake_app(camera, config=None):
    """Self gia cho cac phuong thuc CameraApp (khong can Tk)."""
    import app as app_mod
    cfg = {"escalation_minutes": 5.0}
    if config:
        cfg.update(config)
    ns = types.SimpleNamespace(
        cameras=[camera],
        config=cfg,
        _cam_index=0,
        _selected_camera=lambda: camera,
        _camera_opened_once=False,
        _last_setup_check=0.0,
        _setup_card=None,
        _setup_card_visible=False,
        _setup_force_show=False,
        _setup_row_vars={},
        _setup_card_anchor=None)
    ns._camera_chat_id = types.MethodType(
        app_mod.CameraApp._camera_chat_id, ns)
    ns._alert_chat_id = types.MethodType(
        app_mod.CameraApp._alert_chat_id, ns)
    return ns


class TestAlertRouting(unittest.TestCase):

    def test_routing_picks_per_camera_chat(self):
        import app as app_mod
        fake = _fake_app({"name": "Phòng ngủ",
                          "telegram_chat_id": "987654321"})
        self.assertEqual(app_mod.CameraApp._camera_chat_id(fake),
                         "987654321")
        self.assertEqual(app_mod.CameraApp._alert_chat_id(fake),
                         "987654321")

    def test_routing_falls_back_to_main_chat(self):
        import app as app_mod
        # Khong dat chat rieng -> None (= chat chinh).
        fake = _fake_app({"name": "Phòng khách",
                          "telegram_chat_id": ""})
        self.assertEqual(app_mod.CameraApp._camera_chat_id(fake), "")
        self.assertIsNone(app_mod.CameraApp._alert_chat_id(fake))
        # Muc cu khong co khoa cung ve chat chinh.
        fake2 = _fake_app({"name": "Camera 1"})
        self.assertIsNone(app_mod.CameraApp._alert_chat_id(fake2))

    def test_telegram_sender_passes_camera_chat(self):
        import app as app_mod
        calls = []

        class FakeTelegram:
            def send_alert_async(self, text, photo_path, kind=None,
                                 track_id=None, chat_id=None):
                calls.append({"text": text, "kind": kind,
                              "track_id": track_id, "chat_id": chat_id})

        old = app_mod.telegram_alert
        app_mod.telegram_alert = FakeTelegram()
        try:
            fake = _fake_app({"name": "Phòng ngủ",
                              "telegram_chat_id": "987654321"})
            app_mod.CameraApp._telegram_sender(
                fake, "[Phòng ngủ] CANH BAO: Te nga!", None, "fall")
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["chat_id"], "987654321")
            self.assertEqual(calls[0]["kind"], "fall")
            # Camera khong co chat rieng -> gui chat chinh (None).
            fake2 = _fake_app({"name": "Phòng khách",
                               "telegram_chat_id": ""})
            app_mod.CameraApp._telegram_sender(
                fake2, "CANH BAO: Te nga!", None, "fall")
            self.assertIsNone(calls[1]["chat_id"])
        finally:
            app_mod.telegram_alert = old

    def test_escalation_sender_routes_to_camera_chat(self):
        import app as app_mod
        calls = []

        class FakeTelegram:
            def send_telegram_message(self, text, kind=None,
                                      chat_id=None, track_id=None):
                calls.append({"text": text, "kind": kind,
                              "chat_id": chat_id})

            def send_telegram_photo(self, *a, **k):
                calls.append({"photo": True, "chat_id": k.get("chat_id")})

            def send_to_second_chat(self, *a, **k):
                calls.append({"second_chat": True})

        old = app_mod.telegram_alert
        app_mod.telegram_alert = FakeTelegram()
        try:
            fake = _fake_app({"name": "Phòng ngủ",
                              "telegram_chat_id": "555"})
            fake._send_to_escalation_chat = types.MethodType(
                app_mod.CameraApp._send_to_escalation_chat, fake)
            app_mod.CameraApp._escalation_sender(
                fake, "CANH BAO: Te nga!", None, "fall")
            # Leo thang ve chat rieng cua camera, khong ve chat nguoi 2.
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["chat_id"], "555")
            self.assertIn("5 phút", calls[0]["text"])

            fake2 = _fake_app({"name": "Phòng khách",
                               "telegram_chat_id": ""})
            fake2._send_to_escalation_chat = types.MethodType(
                app_mod.CameraApp._send_to_escalation_chat, fake2)
            app_mod.CameraApp._escalation_sender(
                fake2, "CANH BAO: Te nga!", None, "fall")
            # Khong co chat rieng -> ve chat nguoi thu 2 nhu cu.
            self.assertEqual(calls[-1], {"second_chat": True})
        finally:
            app_mod.telegram_alert = old


class TestAckCallbackChat(unittest.TestCase):

    def test_chat_id_from_callback(self):
        cq = {"id": "1", "data": "ack_fall",
              "message": {"chat": {"id": 987654321}}}
        self.assertEqual(ta._chat_id_from_callback(cq), "987654321")
        # Nhom: chat id am.
        cq2 = {"message": {"chat": {"id": -100123}}}
        self.assertEqual(ta._chat_id_from_callback(cq2), "-100123")

    def test_chat_id_from_callback_missing(self):
        self.assertIsNone(ta._chat_id_from_callback({}))
        self.assertIsNone(ta._chat_id_from_callback({"message": {}}))
        self.assertIsNone(ta._chat_id_from_callback(None))
        self.assertIsNone(ta._chat_id_from_callback(
            {"message": {"chat": {}}}))

    def test_send_alert_async_passes_chat_id(self):
        calls = []
        old_msg = ta.send_telegram_message
        old_photo = ta.send_telegram_photo
        old_video = ta.send_telegram_video
        old_voice = ta.send_telegram_voice
        try:
            ta.send_telegram_message = lambda *a, **k: calls.append(
                ("msg", k.get("chat_id"), k.get("kind")))
            ta.send_telegram_photo = lambda *a, **k: calls.append(
                ("photo", k.get("chat_id"), k.get("kind")))
            ta.send_telegram_video = lambda *a, **k: calls.append(
                ("video", k.get("chat_id"), k.get("kind")))
            ta.send_telegram_voice = lambda *a, **k: calls.append(
                ("voice", k.get("chat_id"), k.get("kind")))
            with tempfile.NamedTemporaryFile(delete=False) as f:
                photo = f.name
            ta.send_alert_async("CANH BAO", photo_path=photo,
                                kind="fall", video_path=photo,
                                voice_path=photo, chat_id="999")
            time.sleep(0.5)
            self.assertEqual(
                [c[0] for c in calls], ["msg", "photo", "voice", "video"])
            for _kind, chat_id, kind in calls:
                self.assertEqual(chat_id, "999")
                self.assertEqual(kind, "fall")
        finally:
            ta.send_telegram_message = old_msg
            ta.send_telegram_photo = old_photo
            ta.send_telegram_video = old_video
            ta.send_telegram_voice = old_voice
            try:
                os.unlink(photo)
            except Exception:
                pass


# ---------- 3. Hop thoai them camera ----------

class TestAddCameraDialog(unittest.TestCase):

    def _dlg(self, chat_id, cam_type="usb", source="0"):
        return {"name": FakeEntry("Phòng ngủ"),
                "type": FakeEntry(cam_type),
                "source": FakeEntry(source),
                "chat_id": FakeEntry(chat_id),
                "index": None}

    def test_dialog_camera_keeps_numeric_chat(self):
        import app as app_mod
        fake = types.SimpleNamespace(cameras=[])
        cam = app_mod.CameraApp._dialog_camera(
            fake, self._dlg("987654321"))
        self.assertEqual(cam["telegram_chat_id"], "987654321")

    def test_dialog_camera_cleans_bad_chat(self):
        import app as app_mod
        fake = types.SimpleNamespace(cameras=[])
        cam = app_mod.CameraApp._dialog_camera(fake, self._dlg("abc"))
        self.assertEqual(cam["telegram_chat_id"], "")

    def test_dialog_markers(self):
        src = _read("app.py")
        self.assertIn("Chat Telegram riêng", src)
        self.assertIn("is_valid_chat_id", src)
        self.assertIn("dlg[\"chat_id\"]", src)
        # Thanh chuyen camera danh dau 📨 cho camera co chat rieng.
        self.assertIn("📨", src)


# ---------- 4. Checklist lan dau ----------

class TestComputeSetupDone(unittest.TestCase):

    def test_empty_config_all_false(self):
        import app as app_mod
        done = app_mod.compute_setup_done({})
        self.assertEqual(done, {"camera": False, "telegram": False,
                                "zone": False, "calibration": False})

    def test_normalize_setup_done(self):
        import app as app_mod
        self.assertEqual(app_mod.normalize_setup_done(None),
                         {"camera": False, "telegram": False,
                          "zone": False, "calibration": False})
        self.assertEqual(app_mod.normalize_setup_done(
            {"camera": True, "la": 1}),
            {"camera": True, "telegram": False,
             "zone": False, "calibration": False})
        self.assertEqual(app_mod.normalize_setup_done(
            {"camera": 1, "telegram": "yes", "zone": 0,
             "calibration": True}),
            {"camera": True, "telegram": True,
             "zone": False, "calibration": True})

    def test_telegram_step_from_credentials(self):
        import app as app_mod
        cfg = {"telegram_token": "tok", "telegram_chat_id": "123"}
        self.assertTrue(app_mod.compute_setup_done(cfg)["telegram"])
        cfg2 = {"telegram_token": "tok", "telegram_chat_id": ""}
        self.assertFalse(app_mod.compute_setup_done(cfg2)["telegram"])

    def test_zone_step_custom_rect(self):
        import app as app_mod
        # Vung mac dinh -> chua ve.
        cam = {"safe_zone": [0.15, 0.20, 0.85, 0.95],
               "safe_zone_polygon": [], "bed_zone": []}
        self.assertFalse(app_mod.compute_setup_done({}, cam)["zone"])
        # Keo vung khac mac dinh -> da ve.
        cam2 = {"safe_zone": [0.1, 0.1, 0.5, 0.5],
                "safe_zone_polygon": [], "bed_zone": []}
        self.assertTrue(app_mod.compute_setup_done({}, cam2)["zone"])
        # Polygon du diem cung tinh la da ve.
        cam3 = {"safe_zone": [0.15, 0.20, 0.85, 0.95],
                "safe_zone_polygon": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5]],
                "bed_zone": []}
        self.assertTrue(app_mod.compute_setup_done({}, cam3)["zone"])
        # Vung giuong cung tinh.
        cam4 = {"safe_zone": [0.15, 0.20, 0.85, 0.95],
                "safe_zone_polygon": [],
                "bed_zone": [0.6, 0.6, 0.9, 0.9]}
        self.assertTrue(app_mod.compute_setup_done({}, cam4)["zone"])

    def test_calibration_step_only_when_done(self):
        import app as app_mod
        # Bo qua wizard (calibration_skipped) KHONG tinh la xong.
        cfg = {"calibration_done": False, "calibration_skipped": True}
        self.assertFalse(app_mod.compute_setup_done(cfg)["calibration"])
        cfg2 = {"calibration_done": True, "calibration_skipped": False}
        self.assertTrue(app_mod.compute_setup_done(cfg2)["calibration"])

    def test_camera_step_only_from_saved_flag(self):
        import app as app_mod
        cfg = {"setup_done": {"camera": True}}
        self.assertTrue(app_mod.compute_setup_done(cfg)["camera"])
        cfg2 = {"setup_done": {"camera": False}}
        self.assertFalse(app_mod.compute_setup_done(cfg2)["camera"])


def _checklist_fake(config, camera, card=None):
    """Self gia cho cac phuong thuc checklist."""
    import app as app_mod
    cfg = dict(config)
    ns = types.SimpleNamespace(
        config=cfg,
        cameras=[camera],
        _cam_index=0,
        _selected_camera=lambda: camera,
        _camera_opened_once=False,
        _setup_card=card if card is not None else FakeCard(),
        _setup_card_visible=True,
        _setup_force_show=False,
        _setup_row_vars={k: FakeVar() for k in app_mod.SETUP_STEPS},
        _setup_card_anchor=None)
    for _name in ("_hide_setup_card_widget", "_show_setup_card_widget",
                  "_refresh_setup_checklist", "_hide_setup_card",
                  "_show_setup_card", "_mark_setup_done"):
        setattr(ns, _name, types.MethodType(
            getattr(app_mod.CameraApp, _name), ns))
    return ns


class TestChecklistCard(unittest.TestCase):

    def setUp(self):
        import app as app_mod
        self._old_save = app_mod.save_config
        self.saved = []
        app_mod.save_config = lambda cfg: self.saved.append(copy.deepcopy(cfg))

    def tearDown(self):
        import app as app_mod
        app_mod.save_config = self._old_save

    def test_refresh_updates_row_marks(self):
        import app as app_mod
        cfg = {"telegram_token": "tok", "telegram_chat_id": "1",
               "calibration_done": True,
               "setup_done": {"camera": False, "telegram": False,
                              "zone": False, "calibration": False},
               "setup_checklist_hidden": False}
        cam = {"safe_zone": [0.1, 0.1, 0.5, 0.5],
               "safe_zone_polygon": [], "bed_zone": []}
        fake = _checklist_fake(cfg, cam)
        app_mod.CameraApp._refresh_setup_checklist(fake)
        rows = {k: v.value for k, v in fake._setup_row_vars.items()}
        self.assertTrue(rows["telegram"].startswith("✅"))
        self.assertTrue(rows["zone"].startswith("✅"))
        self.assertTrue(rows["calibration"].startswith("✅"))
        self.assertTrue(rows["camera"].startswith("⬜"))
        # Co thay doi -> luu config (setup_done moi).
        self.assertTrue(self.saved)
        self.assertTrue(self.saved[-1]["setup_done"]["telegram"])

    def test_refresh_marks_camera_when_opened_once(self):
        import app as app_mod
        fake = _checklist_fake(
            {"setup_done": {"camera": False, "telegram": False,
                            "zone": False, "calibration": False},
             "setup_checklist_hidden": False},
            {"safe_zone": [0.15, 0.20, 0.85, 0.95],
             "safe_zone_polygon": [], "bed_zone": []})
        fake._camera_opened_once = True
        app_mod.CameraApp._refresh_setup_checklist(fake)
        self.assertTrue(
            fake._setup_row_vars["camera"].value.startswith("✅"))

    def test_refresh_auto_hides_when_all_done(self):
        import app as app_mod
        cfg = {"telegram_token": "tok", "telegram_chat_id": "1",
               "calibration_done": True,
               "setup_done": {"camera": True, "telegram": True,
                              "zone": True, "calibration": True},
               "setup_checklist_hidden": False}
        cam = {"safe_zone": [0.1, 0.1, 0.5, 0.5],
               "safe_zone_polygon": [], "bed_zone": []}
        fake = _checklist_fake(cfg, cam)
        app_mod.CameraApp._refresh_setup_checklist(fake)
        # Tu an + luu hidden=True de lan sau khong hien lai.
        self.assertFalse(fake._setup_card.packed)
        self.assertFalse(fake._setup_card_visible)
        self.assertTrue(fake.config["setup_checklist_hidden"])

    def test_hide_and_show_again(self):
        import app as app_mod
        fake = _checklist_fake(
            {"setup_done": {"camera": False, "telegram": False,
                            "zone": False, "calibration": False},
             "setup_checklist_hidden": False},
            {"safe_zone": [0.15, 0.20, 0.85, 0.95],
             "safe_zone_polygon": [], "bed_zone": []})
        app_mod.CameraApp._hide_setup_card(fake)
        self.assertFalse(fake._setup_card.packed)
        self.assertTrue(fake.config["setup_checklist_hidden"])
        self.assertFalse(fake._setup_force_show)
        # Hien lai o muc Cai dat: hien ca khi chua du buoc.
        app_mod.CameraApp._show_setup_card(fake)
        self.assertTrue(fake._setup_card.packed)
        self.assertTrue(fake._setup_card_visible)
        self.assertFalse(fake.config["setup_checklist_hidden"])
        self.assertTrue(fake._setup_force_show)

    def test_mark_setup_done_persists(self):
        import app as app_mod
        fake = _checklist_fake(
            {"setup_done": {"camera": False, "telegram": False,
                            "zone": False, "calibration": False},
             "setup_checklist_hidden": False},
            {"safe_zone": [0.15, 0.20, 0.85, 0.95],
             "safe_zone_polygon": [], "bed_zone": []})
        app_mod.CameraApp._mark_setup_done(fake, "camera")
        self.assertTrue(fake.config["setup_done"]["camera"])
        self.assertTrue(self.saved)
        # Buoc la thi bo qua, khong crash.
        app_mod.CameraApp._mark_setup_done(fake, "khong-co")
        self.assertEqual(len(self.saved), 1)


# ---------- 5. Config + sao luu ----------

class TestConfigAndBackup(unittest.TestCase):

    def test_config_defaults(self):
        import app as app_mod
        cfg = app_mod.load_config()
        self.assertEqual(cfg["setup_done"],
                         {"camera": False, "telegram": False,
                          "zone": False, "calibration": False})
        self.assertIs(cfg["setup_checklist_hidden"], False)
        # Camera mac dinh khong co chat rieng.
        self.assertEqual(cfg["cameras"][0]["telegram_chat_id"], "")

    def test_config_example_has_setup_keys(self):
        import json
        cfg = json.loads(_read("config.example.json"))
        self.assertIn("setup_done", cfg)
        self.assertIn("setup_checklist_hidden", cfg)
        self.assertEqual(cfg["setup_done"]["camera"], False)
        for cam in cfg["cameras"]:
            self.assertIn("telegram_chat_id", cam)

    def test_backup_keys_include_setup(self):
        self.assertIn("setup_done", settings_backup.KNOWN_KEYS)
        self.assertIn("setup_checklist_hidden",
                      settings_backup.KNOWN_KEYS)

    def test_backup_strips_camera_chat_ids(self):
        cfg = {"cameras": [
            {"name": "Phòng ngủ", "telegram_chat_id": "987654321",
             "type": "rtsp", "source": "rtsp://x"},
            {"name": "Phòng khách", "telegram_chat_id": "",
             "type": "usb", "source": 0}],
            "telegram_token": "tok", "telegram_chat_id": "1"}
        out = settings_backup.export_settings(cfg)
        cams = out["settings"]["cameras"]
        self.assertEqual(cams[0]["telegram_chat_id"], "")
        self.assertEqual(cams[1]["telegram_chat_id"], "")
        # Config goc khong bi sua.
        self.assertEqual(cfg["cameras"][0]["telegram_chat_id"],
                         "987654321")

    def test_backup_import_preserves_camera_chat_ids(self):
        current = {"cameras": [
            {"name": "Phòng ngủ", "telegram_chat_id": "987654321"},
            {"name": "Phòng khách", "telegram_chat_id": ""}],
            "telegram_chat_id": "1", "telegram_token": "tok"}
        # File sao luu da bi loai chat (hoac sua tay co chua chat la).
        backup = {"settings": {"cameras": [
            {"name": "Phòng ngủ", "telegram_chat_id": "999999999"},
            {"name": "Phòng khách", "telegram_chat_id": "888"}]}}
        out = settings_backup.import_settings(backup, current)
        self.assertEqual(out["cameras"][0]["telegram_chat_id"],
                         "987654321")
        self.assertEqual(out["cameras"][1]["telegram_chat_id"], "")
        # Camera moi trong file sao luu (khong co tren may) -> ''.
        backup2 = {"settings": {"cameras": [
            {"name": "Phòng mới", "telegram_chat_id": "777"}]}}
        out2 = settings_backup.import_settings(backup2, current)
        self.assertEqual(out2["cameras"][0]["telegram_chat_id"], "")


# ---------- 6. Dau hieu tich hop + phien ban ----------

class TestAppMarkers(unittest.TestCase):

    def test_routing_markers(self):
        src = _read("app.py")
        for marker in ("def _camera_chat_id", "def _alert_chat_id",
                       "def _send_to_escalation_chat",
                       "chat_id=self._alert_chat_id()",
                       "def _refresh_setup_checklist",
                       "def _mark_setup_done",
                       "def _hide_setup_card",
                       "def _show_setup_card",
                       "Bắt đầu sử dụng",
                       "Hiện lại checklist",
                       "_camera_opened_once",
                       "def compute_setup_done",
                       "def normalize_setup_done"):
            self.assertIn(marker, src)

    def test_version_23_everywhere(self):
        self.assertEqual(version.VERSION, "23.0.0")
        with open(os.path.join(ROOT, "VERSION.txt"),
                  encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), version.VERSION)
        iss = _read(os.path.join("installer", "CameraAI.iss"))
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)


if __name__ == "__main__":
    unittest.main()
