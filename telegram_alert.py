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

v15: ack theo TUNG NGUOI (track). Khi co > 1 nguoi trong khung hinh,
nut xac nhan mang theo id track: callback_data = "ack_<kind>_t<id>"
(vi du "ack_fall_t2"). Bam nut cua Nguoi 2 chi dung canh bao cua
Nguoi 2; Nguoi 1 van duoc canh bao binh thuong. Chi co 1 nguoi thi
callback van la "ack_<kind>" nhu cu, hanh vi giong het v14.

v23: ack theo TUNG CHAT (cung voi dinh tuyen canh bao rieng tung
camera). Nut ack bam o chat nao chi dung canh bao gui ve chat do:
khoa co la (kind, track_id, chat_id). Ack o chat B khong dung
canh bao cua camera A (chat A). Co 'toan cuc' (chat_id=None —
goi cu, hoac listener khong lay duoc chat) van dung het nhu cu
de tuong thich nguoc.
"""
import json
import os
import threading
import time

import requests

# v15: co ack theo (kind, track_id) — track_id=None la canh bao
# khong gan nguoi cu the (1 nguoi / che do cu / bao test / bao KHAN
# khong theo track). Bam ack cua Nguoi 2 khong dung canh bao cua
# Nguoi 1 vi khoa (kind, 2) khac khoa (kind, 1).
# v23: them chat_id — khoa la (kind, track_id, chat_id).
# Bam ack o chat B chi dung canh bao gui ve chat B; ack o chat A
# khong anh huong chat B. chat_id=None = co 'toan cuc' (goi cu /
# khong lay duoc chat), dung het nhu cu.
_ACK = {}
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


def _norm_tid(track_id):
    """Chuan hoa track id ve int hoac None (gia tri la thi None)."""
    try:
        return int(track_id) if track_id is not None else None
    except Exception:
        return None


def _norm_chat(chat_id):
    """Chuan hoa chat id ve chuoi hoac None ('' / None -> None)."""
    if chat_id is None:
        return None
    s = str(chat_id).strip()
    return s or None


def _ack_key(kind, track_id=None, chat_id=None):
    """Khoa co ack: (kind, track_id, chat_id). track_id=None =
    khong gan nguoi cu the (hanh vi cu); chat_id=None = co
    'toan cuc' (goi cu / khong lay duoc chat)."""
    return (str(kind), _norm_tid(track_id), _norm_chat(chat_id))


def _ack_is_set(kind, track_id=None, chat_id=None):
    """True neu co ack cho (kind, track_id) o chat nay.
    chat_id=None = 'bat ky chat nao' (goi cu): chi can 1 chat
    nao do da xac nhan la dung. Chat cu the thi co 'toan cuc'
    (chat_id=None) cung tinh la da xac nhan."""
    tid = _norm_tid(track_id)
    want = _norm_chat(chat_id)
    kind = str(kind)
    with _ACK_LOCK:
        for (k, t, c) in _ACK:
            if k == kind and t == tid:
                if want is None or c is None or c == want:
                    return True
    return False


def is_acknowledged(kind, track_id=None, chat_id=None):
    """True neu loai canh bao nay (cua nguoi track_id nay) da duoc
    xac nhan. Ack cua Nguoi 2 khong anh huong Nguoi 1 (v15);
    ack o chat B khong anh huong chat A (v23). Goi khong co
    chat_id thi tinh 'bat ky chat nao' nhu cu."""
    return _ack_is_set(kind, track_id, chat_id)


def clear_ack(kind, track_id=None, chat_id=None):
    """Xoa co ack cua (kind, track_id) — su kien moi co the bao
    lai. Chi xoa dung track do, track khac khong bi anh huong.
    v23: chat_id cu the -> chi xoa chat do; None -> xoa het
    cac chat cua (kind, track_id) de su kien moi bao lai duoc
    o moi chat."""
    tid = _norm_tid(track_id)
    kind = str(kind)
    want = _norm_chat(chat_id)
    with _ACK_LOCK:
        if want is None:
            for key in [k for k in _ACK
                        if k[0] == kind and k[1] == tid]:
                _ACK.pop(key, None)
        else:
            _ACK.pop(_ack_key(kind, tid, want), None)


def set_ack(kind, track_id=None, chat_id=None):
    """Dat co ack. v23: chat_id = chat da bam nut xac nhan
    (None = co toan cuc, hanh vi cu)."""
    with _ACK_LOCK:
        _ACK[_ack_key(kind, track_id, chat_id)] = True


def clear_track(track_id, chat_id=None):
    """Xoa het co ack cua 1 track (nguoi da roi khoi khung hinh
    lau / doi camera) de trang thai cu khong lan sang nguoi moi.
    v23: chat_id cu the -> chi xoa ack cua chat do; None -> xoa
    het cac chat cua track do."""
    if track_id is None:
        return
    tid = _norm_tid(track_id)
    if tid is None:
        return
    want = _norm_chat(chat_id)
    with _ACK_LOCK:
        for key in [k for k in _ACK
                    if k[1] == tid and (want is None or k[2] == want)]:
            _ACK.pop(key, None)


def clear_all_tracks():
    """Xoa het co ack gan track (doi camera / dung giam sat), giu
    lai co ack khong gan track (track_id=None)."""
    with _ACK_LOCK:
        for key in [k for k in _ACK if k[1] is not None]:
            _ACK.pop(key, None)


def _parse_ack_callback(data):
    """Giai ma callback_data cua nut xac nhan (v15, ham thuan tuy
    de test): 'ack_fall' -> ('fall', None); 'ack_fall_t2' ->
    ('fall', 2); 'ack_zone_t12' -> ('zone', 12). Du lieu la thi
    tra (None, None)."""
    if not isinstance(data, str) or not data.startswith("ack_"):
        return None, None
    rest = data[4:]
    if not rest:
        return None, None
    if "_t" in rest:
        kind, _, tid = rest.rpartition("_t")
        try:
            return kind, int(tid)
        except ValueError:
            return None, None
    return rest, None


def _ack_keyboard(kind, track_id=None):
    """Nut xac nhan. track_id khac None thi callback mang theo id
    track de chi dung canh bao cua dung nguoi do (v15)."""
    if track_id is not None:
        try:
            cb = f"ack_{kind}_t{int(track_id)}"
        except Exception:
            cb = f"ack_{kind}"
    else:
        cb = f"ack_{kind}"
    return {"inline_keyboard": [[
        {"text": "✅ Đã nhận - Dừng cảnh báo", "callback_data": cb}
    ]]}


def send_telegram_message(text, kind=None, chat_id=None, track_id=None):
    """Gui tin nhan. Neu co kind thi kem nut xac nhan (v15: nut
    mang theo track_id neu co, de chi dung canh bao cua nguoi do).
    chat_id=None thi gui cho chat chinh. Tra True/False."""
    token, default_chat = _load_credentials()
    target = chat_id or default_chat
    if not token or not target:
        print("Chua cau hinh Telegram (thieu token/chat_id), bo qua gui tin.")
        return False
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = {"chat_id": target, "text": text}
        if kind:
            data["reply_markup"] = json.dumps(
                _ack_keyboard(kind, track_id))
        r = requests.post(url, data=data, timeout=10)
        if r.status_code == 200:
            print("Da gui Telegram:", text)
            return True
        print("Loi gui Telegram:", r.status_code, r.text[:200])
        return False
    except Exception as e:
        print("Loi gui Telegram:", e)
        return False


def send_to_second_chat(text, photo_path=None, kind=None, track_id=None):
    """Gui canh bao cho nguoi thu 2 (second_chat_id, v4 - leo thang /
    bao KHAN). Chua cau hinh second_chat_id thi tra False, khong gui.
    v23: ack theo tung chat — nguoi thu 2 bam nut tren tin leo thang
    chi dung cac tin gui ve chat cua nguoi thu 2. Tin goc dung hay
    khong tuy chat cua camera: camera dung chat chinh thi co 'bat
    ky chat nao' dung luon tin goc nhu cu; camera co chat rieng thi
    tin goc chi dung khi co nguoi xac nhan o chat rieng do."""
    second = get_second_chat_id()
    if not second:
        return False
    ok = send_telegram_message(text, kind=kind, chat_id=second,
                               track_id=track_id)
    if photo_path:
        send_telegram_photo(photo_path, caption=text, kind=kind,
                            chat_id=second, track_id=track_id)
    return ok


def send_telegram_photo(photo_path, caption="", kind=None, chat_id=None,
                        track_id=None):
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
            data["reply_markup"] = json.dumps(
                _ack_keyboard(kind, track_id))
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


def send_telegram_voice(voice_path, caption="", kind=None, chat_id=None,
                        track_id=None):
    """Gui tin nhan thoai .wav/.ogg (v17: clip tieng khoc/keu cuu
    2-3 giay gui kem canh bao am thanh). Tra True/False. File
    khong ton tai -> False, khong raise."""
    token, default_chat = _load_credentials()
    target = chat_id or default_chat
    if not token or not target:
        return False
    if not voice_path or not os.path.exists(voice_path):
        return False
    try:
        url = f"https://api.telegram.org/bot{token}/sendVoice"
        data = {"chat_id": target, "caption": caption}
        if kind:
            data["reply_markup"] = json.dumps(
                _ack_keyboard(kind, track_id))
        with open(voice_path, "rb") as f:
            r = requests.post(url, data=data, files={"voice": f}, timeout=30)
        if r.status_code == 200:
            print("Da gui voice Telegram:", voice_path)
            return True
        print("Loi gui voice Telegram:", r.status_code, r.text[:200])
        return False
    except Exception as e:
        print("Loi gui voice Telegram:", e)
        return False


def send_telegram_video(video_path, caption="", kind=None, chat_id=None,
                        track_id=None):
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
            data["reply_markup"] = json.dumps(
                _ack_keyboard(kind, track_id))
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


def _chat_id_from_callback(cq):
    """Chat ID noi nut ack duoc bam (v23, ham thuan tuy de test):
    lay tu callback_query.message.chat.id; neu khong co (tin
    inline khong co message) thi fallback callback_query.from.id.
    Tra chuoi hoac None neu khong co (luc do xac nhan gui ve chat
    chinh nhu cu)."""
    try:
        cq = cq or {}
        chat = (cq.get("message") or {}).get("chat", {}) or {}
        cid = chat.get("id")
        if cid is None or cid == "":
            frm = cq.get("from") or {}
            cid = frm.get("id")
        if cid is None or cid == "":
            return None
        return str(cid)
    except Exception:
        return None


def send_alert_async(text, photo_path=None, kind="fall", video_path=None,
                     track_id=None, voice_path=None, chat_id=None):
    """Gui tin + anh (+ video / voice neu co) o thread rieng, khong
    chan camera. Video / voice chi gui 1 lan (khong lap lai 3 lan
    nhu tin nhan). v15: track_id de nut ack tren moi tin chi dung
    canh bao cua dung nguoi do. v17: voice_path = clip am thanh
    2-3 giay gui kem canh bao khoc/keu cuu. v23: chat_id = chat
    rieng cua camera (None = chat chinh); tat ca tin/anh/voice/
    video cua dot nay deu ve cung chat do."""
    def _send():
        send_telegram_message(text, kind=kind, track_id=track_id,
                              chat_id=chat_id)
        if photo_path:
            send_telegram_photo(photo_path, caption=text, kind=kind,
                                track_id=track_id, chat_id=chat_id)
        if voice_path:
            send_telegram_voice(voice_path, caption=text, kind=kind,
                                track_id=track_id, chat_id=chat_id)
        if video_path:
            send_telegram_video(video_path, caption=text, kind=kind,
                                track_id=track_id, chat_id=chat_id)
    threading.Thread(target=_send, daemon=True).start()


def _answer_callback(token, callback_query_id, text):
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/answerCallbackQuery",
            data={"callback_query_id": callback_query_id, "text": text},
            timeout=10)
    except Exception:
        pass


def _handle_callback_query(cq, token):
    """Xu ly 1 callback_query cua nut ack (v23, ham rieng de test):
    giai ma callback, dat co ack THEO CHAT da bam nut, tra loi
    callback va gui tin xac nhan ve dung chat do. Tra True neu la
    nut ack hop le, False neu khong phai nut ack."""
    cb_data = (cq or {}).get("data", "")
    kind, track_id = _parse_ack_callback(cb_data)
    if not kind:
        return False
    # v23: ack ghi theo chat da bam nut — ack o chat B khong dung
    # canh bao gui ve chat A.
    cid = _chat_id_from_callback(cq)
    set_ack(kind, track_id, chat_id=cid)
    try:
        _answer_callback(token, cq["id"],
                         "Đã xác nhận, đã dừng cảnh báo!")
    except Exception:
        pass
    who = (f" (Người {track_id})"
           if track_id is not None else "")
    # v23: tin xac nhan gui ve dung chat da bam nut (chat rieng
    # cua camera), khong phai luc nao cung ve chat chinh nhu cu.
    send_telegram_message(
        f"✅ Đã xác nhận đã nhận cảnh báo {kind}{who}. "
        "Sẽ dừng gửi cảnh báo này cho tới khi có nguy hiểm mới.",
        chat_id=cid)
    return True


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
                # v15: 'ack_fall_t2' chi dung canh bao cua Nguoi 2;
                # 'ack_fall' (khong track) dung canh bao khong gan
                # nguoi cu the nhu cu.
                _handle_callback_query(cq, token)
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
