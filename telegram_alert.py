import requests
import threading
import time
from telegram_config import TELEGRAM_TOKEN, TELEGRAM_CHAT_ID

ACKNOWLEDGED = {}
ACK_LOCK = threading.Lock()
_last_update_id = 0

def is_acknowledged(kind):
    with ACK_LOCK:
        return ACKNOWLEDGED.get(kind, False)

def clear_ack(kind):
    with ACK_LOCK:
        ACKNOWLEDGED[kind] = False

def set_ack(kind):
    with ACK_LOCK:
        ACKNOWLEDGED[kind] = True

def _ack_keyboard(kind):
    return {"inline_keyboard": [[{"text": "✅ Đã nhận - Dừng cảnh báo", "callback_data": f"ack_{kind}"}]]}

def send_telegram_message(text, kind=None):
    try:
        import json
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        data = {"chat_id": TELEGRAM_CHAT_ID, "text": text}
        if kind:
            data["reply_markup"] = json.dumps(_ack_keyboard(kind))
        requests.post(url, data=data, timeout=10)
        print("Da gui Telegram:", text)
    except Exception as e:
        print("Loi gui Telegram:", e)

def send_telegram_photo(photo_path, caption="", kind=None):
    try:
        import json
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
        data = {"chat_id": TELEGRAM_CHAT_ID, "caption": caption}
        if kind:
            data["reply_markup"] = json.dumps(_ack_keyboard(kind))
        with open(photo_path, "rb") as f:
            files = {"photo": f}
            requests.post(url, data=data, files=files, timeout=15)
        print("Da gui anh Telegram:", photo_path)
    except Exception as e:
        print("Loi gui anh Telegram:", e)

def send_alert_async(text, photo_path=None, kind="fall"):
    def _send():
        send_telegram_message(text, kind=kind)
        if photo_path:
            send_telegram_photo(photo_path, caption=text, kind=kind)
    threading.Thread(target=_send, daemon=True).start()

def _ack_listener():
    global _last_update_id
    while True:
        try:
            url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
            params = {"timeout": 10}
            if _last_update_id:
                params["offset"] = _last_update_id + 1
            resp = requests.get(url, params=params, timeout=15)
            data = resp.json()
            if not data.get("ok"):
                time.sleep(2)
                continue
            for upd in data.get("result", []):
                _last_update_id = upd["update_id"]
                cq = upd.get("callback_query")
                if cq:
                    cb_data = cq.get("data", "")
                    if cb_data.startswith("ack_"):
                        kind = cb_data[4:]
                        set_ack(kind)
                        requests.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/answerCallbackQuery", data={"callback_query_id": cq["id"], "text": "Đã xác nhận, đã dừng cảnh báo!"}, timeout=10)
                        send_telegram_message(f"✅ Đã xác nhận đã nhận cảnh báo {kind}. Sẽ dừng gửi cảnh báo này cho tới khi có nguy hiểm mới.")
        except Exception as e:
            print("Loi ack listener:", e)
        time.sleep(2)

def start_ack_listener():
    threading.Thread(target=_ack_listener, daemon=True).start()