# telegram_alert.py
# Gui canh bao qua Telegram Bot API, chi dung thu vien requests + threading.
# Khong can cai them thu vien Telegram nao khac.
#
# Cau hinh: xem telegram_config.example.py - copy thanh telegram_config.py
# va dien TOKEN / CHAT_ID that cua ban vao do (chi tren may cua ban).
# Tuyet doi khong day telegram_config.py len GitHub (da co trong .gitignore).
# Neu chua co telegram_config.py, code se thu doc config.json (muc
# telegram_token / telegram_chat_id trong app Windows). Neu ca hai deu
# khong co, cac ham gui chi in canh bao va tra False, khong lam crash app.
"""Telegram alerts with an ack button.

Moi tin canh bao kem nut inline:
  [✅ Đã nhận - Dừng cảnh báo]   callback_data = "ack_<kind>"
Khi nguoi nhan bam nut, mot thread chay nen (start_ack_listener) se doc
getUpdates, nhan callback_query, dat co acknowledged cho loai do, va gui
tin xac nhan. AlertManager / app / main se kiem tra co nay truoc moi lan
gui, va dung gui loai do cho toi khi tinh trang ket thuc va su kien moi
bat dau (khi do app goi clear_ack(kind)).
"""
import json
import os
import threading
import time

import requests

_ACK = {"fall": False, "zone": False, "inactive": False,
        "urgent": False, "cry": False}
_ACK_LOCK = threading.Lock()
_last_update_id = 0
_listener_started = False


def _load_credentials():
    """Tra ve (token, chat_id) hoac ('', ''). Khong bao gio in token ra."""
    # 1) telegram_config.py (uu tien, giong ban cu)
    try:
        from telegram_config import TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
        if TELEGRAM_TOKEN and TELEGRAM_CHAT_ID:
            return str(TELEGRAM_TOKEN), str(TELEGRAM_CHAT_ID)
    except Exception:
        pass
    # 2) config.json (app Windows luu o day)
    try:
        if os.path.exists("config.json"):
            with open("config.json", "r", encoding="utf-8") as f:
                cfg = json.load(f)
            token = str(cfg.get("telegram_token") or "")
            chat_id = str(cfg.get("telegram_chat_id") or "")
            if token and chat_id:
                return token, chat_id
    except Exception:
        pass
    return "", ""


def telegram_configured():
    """True neu da co token + chat_id (tu telegram_config.py hoac
    config.json). Dung de watchdog biet co nen kiem tra Telegram khong
    - chua cau hinh thi khong phai la 'loi Telegram'."""
    token, chat_id = _load_credentials()
    return bool(token and chat_id)


def telegram_ok():
    """Kiem tra duong Telegram con song khong bang getMe (khong gui
    tin). Tra True neu Bot API tra ok, False neu loi mang / token sai
    / chua cau hinh. Dung cho watchdog v7 (kiem tra 30 giay/lan)."""
    token, _chat_id = _load_credentials()
    if not token:
        return False
    try:
        r = requests.get(
            f"https://api.telegram.org/bot{token}/getMe", timeout=5)
        return r.status_code == 200 and bool(r.json().get("ok"))
    except Exception:
        return False


def get_second_chat_id():
    """Chat ID nguoi thu 2 (leo thang / bao KHAN), '' neu chua cau hinh.
    Doc tu config.json (second_chat_id) hoac telegram_config.py
    (SECOND_CHAT_ID). Khong bao gio in token."""
    try:
        if os.path.exists("config.json"):
            with open("config.json", "r", encoding="utf-8") as f:
                cfg = json.load(f)
            second = str(cfg.get("second_chat_id") or "").strip()
            if second:
                return second
    except Exception:
        pass
    try:
        from telegram_config import SECOND_CHAT_ID
        return str(SECOND_CHAT_ID or "").strip()
    except Exception:
        return ""


def is_acknowledged(kind):
    with _ACK_LOCK:
        return bool(_ACK.get(kind, False))


def clear_ack(kind):
    with _ACK_LOCK:
        _ACK[kind] = False


def set_ack(kind):
    with _ACK_LOCK:
        _ACK[kind] = True


def _ack_keyboard(kind):
    return {"inline_keyboard": [[
        {"text": "✅ Đã nhận - Dừng cảnh báo", "callback_data": f"ack_{kind}"}
    ]]}


def send_telegram_message(text, kind=None, chat_id=None):
    """Gui tin nhan. Neu co kind thi kem nut xac nhan. chat_id=None thi
    gui cho chat chinh. Tra True/False."""
    token, default_chat = _load_credentials()
    target = chat_id or default_chat
    if not token or not target:
        print("Chua cau hinh Telegram (thieu token/chat_id), bo qua gui tin.")
        return False
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = {"chat_id": target, "text": text}
        if kind:
            data["reply_markup"] = json.dumps(_ack_keyboard(kind))
        r = requests.post(url, data=data, timeout=10)
        if r.status_code == 200:
            print("Da gui Telegram:", text)
            return True
        print("Loi gui Telegram:", r.status_code, r.text[:200])
        return False
    except Exception as e:
        print("Loi gui Telegram:", e)
        return False


def send_to_second_chat(text, photo_path=None, kind=None):
    """Gui canh bao cho nguoi thu 2 (second_chat_id, v4 - leo thang /
    bao KHAN). Chua cau hinh second_chat_id thi tra False, khong gui.
    Ack tu nguoi thu 2 (cung nut ack_<kind> cua cung bot) cung dung
    canh bao nhu ack tu nguoi thu nhat, vi cung 1 co _ACK."""
    second = get_second_chat_id()
    if not second:
        return False
    ok = send_telegram_message(text, kind=kind, chat_id=second)
    if photo_path:
        send_telegram_photo(photo_path, caption=text, kind=kind,
                            chat_id=second)
    return ok


def send_telegram_photo(photo_path, caption="", kind=None, chat_id=None):
    """Gui anh. Tra True/False."""
    token, default_chat = _load_credentials()
    target = chat_id or default_chat
    if not token or not target:
        return False
    if not photo_path or not os.path.exists(photo_path):
        return False
    try:
        url = f"https://api.telegram.org/bot{token}/sendPhoto"
        data = {"chat_id": target, "caption": caption}
        if kind:
            data["reply_markup"] = json.dumps(_ack_keyboard(kind))
        with open(photo_path, "rb") as f:
            r = requests.post(url, data=data, files={"photo": f}, timeout=15)
        if r.status_code == 200:
            print("Da gui anh Telegram:", photo_path)
            return True
        print("Loi gui anh Telegram:", r.status_code, r.text[:200])
        return False
    except Exception as e:
        print("Loi gui anh Telegram:", e)
        return False


def send_telegram_video(video_path, caption="", kind=None, chat_id=None):
    """Gui video clip .mp4 (v3). Tra True/False. File lon qua (>50 MB)
    thi Bot API se tu choi - clip 10 giay 640x480 thuong chi vai MB."""
    token, default_chat = _load_credentials()
    target = chat_id or default_chat
    if not token or not target:
        return False
    if not video_path or not os.path.exists(video_path):
        return False
    try:
        url = f"https://api.telegram.org/bot{token}/sendVideo"
        data = {"chat_id": target, "caption": caption,
                "supports_streaming": "true"}
        if kind:
            data["reply_markup"] = json.dumps(_ack_keyboard(kind))
        with open(video_path, "rb") as f:
            r = requests.post(url, data=data, files={"video": f}, timeout=60)
        if r.status_code == 200:
            print("Da gui video Telegram:", video_path)
            return True
        print("Loi gui video Telegram:", r.status_code, r.text[:200])
        return False
    except Exception as e:
        print("Loi gui video Telegram:", e)
        return False


def send_alert_async(text, photo_path=None, kind="fall", video_path=None):
    """Gui tin + anh (+ video neu co) o thread rieng, khong chan camera.
    Video chi gui 1 lan (khong lap lai 3 lan nhu tin nhan)."""
    def _send():
        send_telegram_message(text, kind=kind)
        if photo_path:
            send_telegram_photo(photo_path, caption=text, kind=kind)
        if video_path:
            send_telegram_video(video_path, caption=text, kind=kind)
    threading.Thread(target=_send, daemon=True).start()


def _answer_callback(token, callback_query_id, text):
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/answerCallbackQuery",
            data={"callback_query_id": callback_query_id, "text": text},
            timeout=10)
    except Exception:
        pass


def _ack_listener():
    """Poll getUpdates, xu ly nut xac nhan. Chay mai o thread nen."""
    global _last_update_id
    while True:
        try:
            token, _chat_id = _load_credentials()
            if not token:
                time.sleep(5)
                continue
            params = {"timeout": 10}
            if _last_update_id:
                params["offset"] = _last_update_id + 1
            resp = requests.get(
                f"https://api.telegram.org/bot{token}/getUpdates",
                params=params, timeout=15)
            data = resp.json()
            if not data.get("ok"):
                time.sleep(2)
                continue
            for upd in data.get("result", []):
                _last_update_id = upd["update_id"]
                cq = upd.get("callback_query")
                if not cq:
                    continue
                cb_data = cq.get("data", "")
                if cb_data.startswith("ack_"):
                    kind = cb_data[4:]
                    set_ack(kind)
                    _answer_callback(token, cq["id"],
                                     "Đã xác nhận, đã dừng cảnh báo!")
                    send_telegram_message(
                        f"✅ Đã xác nhận đã nhận cảnh báo {kind}. "
                        "Sẽ dừng gửi cảnh báo này cho tới khi có nguy hiểm mới.")
        except Exception as e:
            print("Loi ack listener:", e)
        time.sleep(2)


def start_ack_listener():
    """Khoi dong listener 1 lan duy nhat. Goi 1 lan khi app bat dau."""
    global _listener_started
    if _listener_started:
        return
    _listener_started = True
    threading.Thread(target=_ack_listener, daemon=True).start()
