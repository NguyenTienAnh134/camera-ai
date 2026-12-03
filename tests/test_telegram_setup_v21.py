# tests/test_telegram_setup_v21.py — Test vong cai tien lon v21
# (Huong dan ket noi Telegram tung buoc + cung co config).
# Headless, khong can camera / mic / Telegram that / Windows.
# HTTP cua Bot API duoc gia lap bang ham fake (http_get/http_post
# tiem vao). Token trong test CHI LA GIA, khong bao gio dung
# token that.
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import settings_backup
import telegram_setup
import version
from telegram_setup import (
    build_test_message, fetch_updates, mask_chat_id,
    parse_updates_for_chats, resolve_chat_id,
    send_test_message, send_test_photo, validate_token_format,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Token gia dung cho moi test (dung dinh dang BotFather that).
FAKE_TOKEN = "123456789:AAEhBOweik6ad9r_QXMENQjcrGbqCr4s6s8"


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class _FakeResp:
    """Gia lap requests.Response: chi can status_code + json()."""

    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._payload = payload if payload is not None else {}

    def json(self):
        return self._payload


class TestValidateTokenFormat(unittest.TestCase):
    def test_valid_token(self):
        ok, err = validate_token_format(FAKE_TOKEN)
        self.assertTrue(ok)
        self.assertEqual(err, "")

    def test_valid_token_with_whitespace(self):
        ok, _ = validate_token_format(f"  {FAKE_TOKEN}\n")
        self.assertTrue(ok)

    def test_empty_and_none(self):
        for bad in ("", "   ", None):
            ok, err = validate_token_format(bad)
            self.assertFalse(ok)
            self.assertIn("token", err.lower())

    def test_no_colon(self):
        ok, err = validate_token_format("123456789AAEhBOweik6ad9r")
        self.assertFalse(ok)
        self.assertIn(":", err)

    def test_bot_id_not_digits(self):
        ok, err = validate_token_format(
            "abc:AAEhBOweik6ad9r_QXMENQjcrGbqCr4s6s8")
        self.assertFalse(ok)
        self.assertIn("số", err)

    def test_secret_too_short(self):
        ok, err = validate_token_format("123456789:ABCDEF")
        self.assertFalse(ok)
        self.assertIn("ngắn", err)

    def test_secret_bad_chars(self):
        ok, err = validate_token_format(
            "123456789:AAEhBOweik6ad9r_QXMENQjcrGbqCr4s6s8!")
        self.assertFalse(ok)
        self.assertIn("chữ, số", err)

    def test_two_colons(self):
        ok, _ = validate_token_format(
            "123456789:AAEhBOweik6ad9r_QXMENQjcrGbqCr4s6s8:xx")
        self.assertFalse(ok)


class TestParseUpdatesForChats(unittest.TestCase):
    def _payload(self, *updates):
        return {"ok": True, "result": list(updates)}

    def test_message_chat(self):
        chats = parse_updates_for_chats(self._payload({
            "update_id": 1,
            "message": {"message_id": 1, "text": "/start",
                        "chat": {"id": 5722224456, "first_name": "Thế",
                                 "last_name": "Dung",
                                 "username": "thedung",
                                 "type": "private"}}}))
        self.assertEqual(len(chats), 1)
        self.assertEqual(chats[0]["chat_id"], "5722224456")
        self.assertIn("Thế", chats[0]["display"])
        self.assertIn("Dung", chats[0]["display"])

    def test_group_uses_title(self):
        chats = parse_updates_for_chats(self._payload({
            "update_id": 2,
            "my_chat_member": {"chat": {"id": -100123, "title": "Nhà mình",
                                        "type": "group"}}}))
        self.assertEqual(chats[0]["display"], "Nhà mình")

    def test_dedup_and_order(self):
        def _upd(uid, cid):
            return {"update_id": uid,
                    "message": {"chat": {"id": cid, "first_name": "A"}}}
        chats = parse_updates_for_chats(
            self._payload(_upd(1, 111), _upd(2, 222), _upd(3, 111)))
        self.assertEqual([c["chat_id"] for c in chats], ["111", "222"])

    def test_no_chats(self):
        self.assertEqual(parse_updates_for_chats(
            {"ok": True, "result": []}), [])
        self.assertEqual(parse_updates_for_chats({"ok": True}), [])
        self.assertEqual(parse_updates_for_chats({}), [])
        self.assertEqual(parse_updates_for_chats(None), [])

    def test_callback_query_chat(self):
        chats = parse_updates_for_chats(self._payload({
            "update_id": 5,
            "callback_query": {
                "id": "1", "data": "ack_fall",
                "message": {"chat": {"id": 999, "first_name": "B"}}}}))
        self.assertEqual([c["chat_id"] for c in chats], ["999"])


class TestBuildTestMessageAndMask(unittest.TestCase):
    def test_test_message(self):
        msg = build_test_message()
        self.assertIn("Camera AI", msg)
        self.assertIn("kết nối Telegram thành công", msg)

    def test_mask_chat_id(self):
        self.assertEqual(mask_chat_id("5722224456"), "5722…")
        self.assertEqual(mask_chat_id(5722224456), "5722…")
        self.assertEqual(mask_chat_id("123"), "123")
        self.assertEqual(mask_chat_id(""), "")


class TestResolveChatId(unittest.TestCase):
    def test_selected_wins(self):
        chat_id, err = resolve_chat_id("5722224456", "999")
        self.assertEqual(chat_id, "5722224456")
        self.assertEqual(err, "")

    def test_manual_fallback(self):
        chat_id, err = resolve_chat_id(None, "  999  ")
        self.assertEqual(chat_id, "999")
        self.assertEqual(err, "")

    def test_neither(self):
        chat_id, err = resolve_chat_id(None, "")
        self.assertEqual(chat_id, "")
        self.assertIn("Hãy chọn", err)

    def test_manual_not_digits(self):
        chat_id, err = resolve_chat_id(None, "abc123")
        self.assertEqual(chat_id, "")
        self.assertIn("chữ số", err)

    def test_negative_group_id_ok(self):
        chat_id, err = resolve_chat_id(None, "-100123456")
        self.assertEqual(chat_id, "-100123456")
        self.assertEqual(err, "")


class TestFetchUpdates(unittest.TestCase):
    def test_success_two_chats(self):
        calls = []

        def fake_get(url, timeout=None):
            calls.append(url)
            return _FakeResp(200, {"ok": True, "result": [
                {"update_id": 1, "message": {
                    "chat": {"id": 111, "first_name": "A"}}},
                {"update_id": 2, "message": {
                    "chat": {"id": 222, "first_name": "B"}}}]})
        chats, err = fetch_updates(FAKE_TOKEN, http_get=fake_get)
        self.assertIsNone(err)
        self.assertEqual([c["chat_id"] for c in chats], ["111", "222"])
        self.assertIn(FAKE_TOKEN, calls[0])
        self.assertIn("getUpdates", calls[0])

    def test_unauthorized_uses_description(self):
        def fake_get(url, timeout=None):
            return _FakeResp(401, {"ok": False,
                                   "description": "Unauthorized"})
        chats, err = fetch_updates("123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
                                   http_get=fake_get)
        self.assertEqual(chats, [])
        self.assertIn("Unauthorized", err)

    def test_network_error(self):
        def fake_get(url, timeout=None):
            raise ConnectionError("mang sut")
        chats, err = fetch_updates(FAKE_TOKEN, http_get=fake_get)
        self.assertEqual(chats, [])
        self.assertIn("Không kết nối được", err)


class TestSendTestMessage(unittest.TestCase):
    def test_success(self):
        seen = {}

        def fake_post(url, data=None, timeout=None):
            seen["url"] = url
            seen["data"] = data
            return _FakeResp(200, {"ok": True, "result": {}})
        ok, err = send_test_message(FAKE_TOKEN, "5722224456",
                                    http_post=fake_post)
        self.assertTrue(ok)
        self.assertIsNone(err)
        self.assertIn("sendMessage", seen["url"])
        self.assertEqual(seen["data"]["chat_id"], "5722224456")
        self.assertIn("Camera AI", seen["data"]["text"])

    def test_blocked_bot_uses_description(self):
        def fake_post(url, data=None, timeout=None):
            return _FakeResp(403, {"ok": False,
                                   "description": "Forbidden: bot was "
                                                  "blocked by the user"})
        ok, err = send_test_message(FAKE_TOKEN, "1", http_post=fake_post)
        self.assertFalse(ok)
        self.assertIn("Forbidden", err)


class TestSendTestPhoto(unittest.TestCase):
    def test_missing_file(self):
        ok, err = send_test_photo(FAKE_TOKEN, "1",
                                  "/khong/co/file.jpg")
        self.assertFalse(ok)
        self.assertIn("Không có ảnh", err)

    def test_success(self):
        seen = {}

        def fake_post(url, data=None, files=None, timeout=None):
            seen["url"] = url
            seen["files"] = files
            return _FakeResp(200, {"ok": True, "result": {}})
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "test.jpg")
            with open(path, "wb") as f:
                f.write(b"fake-jpg")
            ok, err = send_test_photo(FAKE_TOKEN, "1", path,
                                      caption="Anh thu",
                                      http_post=fake_post)
        self.assertTrue(ok)
        self.assertIsNone(err)
        self.assertIn("sendPhoto", seen["url"])
        self.assertIn("photo", seen["files"])


class TestConfigMigration(unittest.TestCase):
    def _load(self, raw):
        import app
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(raw, f)
            old = app.CONFIG_FILE
            try:
                app.CONFIG_FILE = cfg_path
                return app.load_config()
            finally:
                app.CONFIG_FILE = old

    def test_wrong_types_replaced_with_defaults(self):
        cfg = self._load({
            "fall_time": "3.0",          # chuoi cho so
            "alarm_sound": ["yes"],      # list cho bool
            "imgsz": "640",              # chuoi cho int
            "quiet_mute_kinds": "zone",  # chuoi cho list
            "telegram_token": 123,       # so cho chuoi
            "night_start": "22",         # chuoi cho int
            "safe_zone": "0.15,0.2",     # chuoi cho list
        })
        import app
        self.assertEqual(cfg["fall_time"], app.DEFAULT_CONFIG["fall_time"])
        self.assertEqual(cfg["alarm_sound"], True)
        self.assertEqual(cfg["imgsz"], 640)
        self.assertEqual(cfg["quiet_mute_kinds"],
                         app.DEFAULT_CONFIG["quiet_mute_kinds"])
        self.assertEqual(cfg["telegram_token"], "")
        self.assertEqual(cfg["night_start"], 22)
        self.assertEqual(cfg["safe_zone"], app.DEFAULT_CONFIG["safe_zone"])

    def test_bool_not_confused_with_int(self):
        # True la bool, khong phai int — khoa int dung True phai ve
        # mac dinh; khoa bool dung 1 (int) cung ve mac dinh.
        cfg = self._load({"imgsz": True, "alarm_sound": 1,
                          "frame_skip": 3.5})
        self.assertEqual(cfg["imgsz"], 640)
        self.assertEqual(cfg["alarm_sound"], True)
        self.assertEqual(cfg["frame_skip"], 3)

    def test_float_accepts_int(self):
        cfg = self._load({"fall_time": 3, "conf": 1})
        self.assertEqual(cfg["fall_time"], 3)
        self.assertEqual(cfg["conf"], 0.9)  # 1 kep ve 0.9 nhu cu

    def test_cameras_wrong_type(self):
        cfg = self._load({"cameras": "usb"})
        self.assertIsInstance(cfg["cameras"], list)
        self.assertEqual(cfg["cameras"][0]["name"], "Camera 1")

    def test_config_version_stamped(self):
        import app
        self.assertEqual(app.DEFAULT_CONFIG["config_version"], 21)
        self.assertEqual(app.CONFIG_VERSION, 21)
        cfg = self._load({"config_version": 20})
        self.assertEqual(cfg["config_version"], 21)
        cfg2 = self._load({})
        self.assertEqual(cfg2["config_version"], 21)

    def test_config_example_has_version(self):
        with open(os.path.join(ROOT, "config.example.json"),
                  encoding="utf-8") as f:
            example = json.load(f)
        self.assertEqual(example["config_version"], 21)
        self.assertIn("config_version", settings_backup.KNOWN_KEYS)


class TestAlarmSoundRestore(unittest.TestCase):
    def test_backup_round_trip_keeps_alarm_sound(self):
        # (b) v21: toggle "Am bao khi co canh bao" phai song sot
        # sau sao luu -> khoi phuc (khoa co trong KNOWN_KEYS va
        # duong refresh). Tat am bao, sao luu, khoi phuc -> van tat.
        self.assertIn("alarm_sound", settings_backup.KNOWN_KEYS)
        cfg = {"alarm_sound": False, "fall_time": 5.0,
               "telegram_token": "SECRET"}
        out = settings_backup.export_settings(cfg)
        self.assertFalse(out["settings"]["alarm_sound"])
        restored = settings_backup.import_settings(
            out, {"alarm_sound": True, "telegram_token": "SECRET"})
        self.assertFalse(restored["alarm_sound"])
        self.assertEqual(restored["telegram_token"], "SECRET")

    def test_refresh_settings_entries_restores_alarm_var(self):
        # Duong refresh trong app.py phai set alarm_var tu config.
        src = _read("app.py")
        self.assertIn("self.alarm_var.set(bool(self.config.get("
                      "\"alarm_sound\", True)))", src)


class _StubVar:
    def __init__(self, value=""):
        self._value = value

    def set(self, value):
        self._value = value

    def get(self):
        return self._value


class _StubHistory:
    def __init__(self):
        self.entries = []

    def append(self, kind, text, photo_path=None, video_path=None):
        self.entries.append((kind, text))


class TestTestAlertWithoutTelegram(unittest.TestCase):
    """(a) v21: nut 'Test canh bao' phai chay duoc khi chua cau hinh
    Telegram — bao tren man hinh + lich su, kem huong dan mo wizard."""

    def _stub_app(self, config):
        import app
        obj = app.CameraApp.__new__(app.CameraApp)
        obj.config = dict(config)
        obj.running = True
        obj.manager = object()
        obj.last_frame = object()
        obj.history = _StubHistory()
        obj.refresh_history = lambda: None
        obj.log_messages = []
        obj.log = lambda *a: obj.log_messages.append(" ".join(map(str, a)))
        obj.statuses = []
        obj._set_status = lambda text, is_alert=False: obj.statuses.append(
            (text, is_alert))
        obj.triggered = []

        def _trigger(kind, text, frame, count=True, voice_path=None):
            obj.triggered.append((kind, text))
            obj.history.append(kind, text)
            return True
        obj._trigger_alert = _trigger
        return obj

    def test_unconfigured_shows_guidance_and_still_alerts(self):
        import app
        obj = self._stub_app({"telegram_token": "",
                              "telegram_chat_id": ""})
        app.CameraApp.test_alert(obj)
        self.assertEqual(len(obj.triggered), 1)
        self.assertEqual(obj.triggered[0][0], "fall")
        self.assertEqual(len(obj.history.entries), 1)
        self.assertTrue(any(
            "Chưa cấu hình Telegram" in text and "Kết nối Telegram" in text
            for text, _alert in obj.statuses))
        self.assertTrue(any(status[1] for status in obj.statuses))

    def test_configured_does_not_show_guidance(self):
        import app
        obj = self._stub_app({"telegram_token": FAKE_TOKEN,
                              "telegram_chat_id": "5722224456"})
        app.CameraApp.test_alert(obj)
        self.assertEqual(len(obj.triggered), 1)
        self.assertFalse(any("Chưa cấu hình Telegram" in text
                             for text, _ in obj.statuses))
        self.assertTrue(any("Da gui canh bao test" in m
                            for m in obj.log_messages))

    def test_telegram_configured_helper(self):
        import app
        obj = self._stub_app({"telegram_token": FAKE_TOKEN,
                              "telegram_chat_id": "5722224456"})
        self.assertTrue(app.CameraApp._telegram_configured(obj))
        obj2 = self._stub_app({"telegram_token": FAKE_TOKEN,
                               "telegram_chat_id": ""})
        self.assertFalse(app.CameraApp._telegram_configured(obj2))
        obj3 = self._stub_app({"telegram_token": "",
                               "telegram_chat_id": "5722224456"})
        self.assertFalse(app.CameraApp._telegram_configured(obj3))


class TestAppWizardMarkers(unittest.TestCase):
    def test_wizard_button_and_methods(self):
        src = _read("app.py")
        for marker in ("Kết nối Telegram", "_open_telegram_wizard",
                       "_tgwiz_show_step", "_tgwiz_next_from_step1",
                       "_tgwiz_fetch_chats", "_tgwiz_poll",
                       "_tgwiz_on_chats",
                       "_tgwiz_next_from_step2", "_tgwiz_send_test",
                       "_tgwiz_on_test_sent", "_tgwiz_save",
                       "_telegram_configured"):
            self.assertIn(marker, src)

    def test_telegram_label_shows_masked_chat(self):
        src = _read("app.py")
        self.assertIn("Đã kết nối (chat {masked})", src)
        self.assertIn("mask_chat_id", src)
        self.assertIn("Chưa kết nối", src)

    def test_wizard_uses_telegram_setup_module(self):
        src = _read("app.py")
        self.assertIn("import telegram_setup as telegram_setup_mod", src)
        self.assertIn("validate_token_format", src)
        self.assertIn("resolve_chat_id", src)
        self.assertIn("send_test_message", src)
        self.assertIn("send_test_photo", src)
        self.assertIn("fetch_updates", src)

    def test_wizard_labels_wrap_inside_window(self):
        # Nhan huong dan dai phai xuong dong trong cua so 560 px,
        # khong bi cat chu o me phai (loi thay o smoke v21 lan 1).
        src = _read("app.py")
        self.assertIn("def _wrap(widget, px=520)", src)
        self.assertIn("widget.configure(wraplength=px)", src)
        self.assertIn("_wrap(ui_kit.make_label(", src)

    def test_version_21_everywhere(self):
        # So phien ban hien tai phai dong nhat o 3 cho (doi theo
        # tung vong, khong cung so co dinh o day).
        self.assertEqual(_read("VERSION.txt").strip(), version.VERSION)
        iss = _read(os.path.join("installer", "CameraAI.iss"))
        self.assertIn(f'#define MyAppVersion "{version.VERSION}"', iss)
        self.assertEqual(version.VERSION, "21.0.0")
        self.assertEqual(len(version.VERSION.split(".")), 3)


if __name__ == "__main__":
    unittest.main()
