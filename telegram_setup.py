# telegram_setup.py — Huong dan ket noi Telegram tung buoc (v21).
#
# Truoc v21, user phai tu sua tay telegram_config.py / config.json
# (chep token tu BotFather, goi getUpdates lay Chat ID, roi moi test).
# Module nay tach rieng logic THUAN TUY cua wizard ket noi trong app.py
# de test duoc headless (HTTP duoc tiem vao qua http_get / http_post):
#   - validate_token_format: token BotFather phai dang "<so>:<chu>".
#   - parse_updates_for_chats: doc getUpdates, liet ke cac chat da
#     nhan tin cho bot (user chon chat cua minh thay vi go tay).
#   - fetch_updates / send_test_message / send_test_photo: goi Bot API,
#     tra ve (ket qua, loi tieng Viet) — khong bao gio raise.
#   - build_test_message / mask_chat_id / resolve_chat_id: ham nho
#     dung chung cho wizard va hien thi trang thai.
#
# BAO MAT: ham o day KHONG ghi token vao file nao. App chi luu token
# vao config.json tren may user (da co trong .gitignore) khi user
# bam "Luu va dong" o buoc 3 sau khi gui tin thu thanh cong.
# Test chi dung token GIA (vi du "123456789:ABC..."), khong bao gio
# dung token that.
import json
import os
import re

try:
    import requests
except Exception:  # pragma: no cover - requests luon co tren may user
    requests = None

TELEGRAM_API = "https://api.telegram.org"
BOTFATHER_URL = "https://t.me/BotFather"
BOTS_DOC_URL = "https://core.telegram.org/bots#how-do-i-create-a-bot"

# Token BotFather that: "<id bot>:<bi mat>" — id la so, bi mat
# 35 ky tu [A-Za-z0-9_-] (tong cong thuong 46 ky tu). Nguong duoi
# nay (bi mat >= 30 ky tu, tong >= 35) de khong loai token hop le
# hiem co, van chan duoc chuoi go bua.
_MIN_TOKEN_LEN = 35
_MIN_BOT_ID_LEN = 5
_MIN_SECRET_LEN = 30
_SECRET_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def validate_token_format(token):
    """Kiem tra dinh dang token BotFather.
    Tra (True, "") neu hop le, (False, "ly do tieng Viet") neu khong.
    Chi kiem tra DINH DANG, khong goi mang — token sai that nhung
    dung dinh dang van qua buoc nay, buoc 2/3 se bao loi that."""
    if token is None:
        return False, "Chưa nhập token."
    token = str(token).strip()
    if not token:
        return False, "Chưa nhập token."
    if ":" not in token:
        return False, ("Token phải có dạng <số>:<chữ>, ví dụ "
                       "123456789:AAEhBOweik6ad9r_QXMENQjcr...")
    if token.count(":") != 1:
        return False, "Token chỉ được có đúng 1 dấu ':'."
    bot_id, secret = token.split(":", 1)
    if not bot_id.isdigit() or len(bot_id) < _MIN_BOT_ID_LEN:
        return False, ("Phần trước dấu ':' phải là số ID của bot "
                       "(ít nhất 5 chữ số).")
    if len(secret) < _MIN_SECRET_LEN:
        return False, ("Phần sau dấu ':' quá ngắn (cần ít nhất 30 ký tự). "
                       "Bạn có chép thiếu token không?")
    if not _SECRET_RE.match(secret):
        return False, ("Token chỉ được chứa chữ, số, '-' và '_'. "
                       "Kiểm tra lại xem có thừa khoảng trắng không.")
    if len(token) < _MIN_TOKEN_LEN:
        return False, ("Token quá ngắn (cần ít nhất 35 ký tự). "
                       "Bạn có chép thiếu token không?")
    return True, ""


def _chat_display(chat):
    """Ten hien thi cua 1 chat: nhom/kênh dung title, ca nhan dung
    ho ten (+ @username neu co)."""
    if not isinstance(chat, dict):
        return ""
    title = (chat.get("title") or "").strip()
    if title:
        return title
    first = (chat.get("first_name") or "").strip()
    last = (chat.get("last_name") or "").strip()
    name = (first + " " + last).strip()
    username = (chat.get("username") or "").strip()
    if username:
        return f"{name} (@{username})" if name else f"@{username}"
    return name or "Chat không tên"


def parse_updates_for_chats(payload):
    """Doc payload getUpdates (dict) -> danh sach chat duy nhat,
    theo thu tu xuat hien. Moi chat: {chat_id (str), display,
    first_name, last_name, username, title}. Payload loi / khong
    co ket qua -> []. Khong bao gio raise."""
    chats = []
    seen = set()
    try:
        results = payload.get("result") if isinstance(payload, dict) else None
    except Exception:
        return []
    if not isinstance(results, list):
        return []
    for upd in results:
        if not isinstance(upd, dict):
            continue
        chat = None
        for key in ("message", "edited_message", "channel_post",
                    "my_chat_member"):
            msg = upd.get(key)
            if isinstance(msg, dict) and isinstance(msg.get("chat"), dict):
                chat = msg["chat"]
                break
        if chat is None:
            cq = upd.get("callback_query")
            if isinstance(cq, dict):
                msg = cq.get("message")
                if isinstance(msg, dict) and isinstance(msg.get("chat"), dict):
                    chat = msg["chat"]
        if not isinstance(chat, dict):
            continue
        chat_id = chat.get("id")
        if chat_id is None:
            continue
        chat_id = str(chat_id)
        if chat_id in seen:
            continue
        seen.add(chat_id)
        chats.append({
            "chat_id": chat_id,
            "display": _chat_display(chat),
            "first_name": str(chat.get("first_name") or ""),
            "last_name": str(chat.get("last_name") or ""),
            "username": str(chat.get("username") or ""),
            "title": str(chat.get("title") or ""),
        })
    return chats


def build_test_message():
    """Tin nhan thu gui o buoc 3 cua wizard."""
    return ("✅ Test từ Camera AI Windows: kết nối Telegram thành công!\n"
            "App sẽ gửi cảnh báo té ngã / ra khỏi vùng / không cử động "
            "về chat này.")


def mask_chat_id(chat_id):
    """An bot chat ID khi hien thi: '5722224456' -> '5722…'.
    ID ngan (<= 4 ky tu) thi hien nguyen."""
    s = str(chat_id or "")
    return f"{s[:4]}…" if len(s) > 4 else s


def resolve_chat_id(selected, manual):
    """Chon Chat ID o buoc 2: uu tien chat user chon trong danh sach,
    neu khong thi dung so user go tay. Tra (chat_id, "") neu duoc,
    ("", "ly do") neu chua chon / go sai (chi nhan so, ke ca so am
    cho nhom)."""
    if selected:
        return str(selected).strip(), ""
    manual = str(manual or "").strip()
    if not manual:
        return "", "Hãy chọn 1 chat trong danh sách hoặc nhập Chat ID."
    if not re.fullmatch(r"-?\d+", manual):
        return "", "Chat ID chỉ gồm các chữ số (ví dụ 5722224456)."
    return manual, ""


def _error_text(data, default):
    """Rut mo ta loi tieng Anh tu payload Bot API (truong
    'description'), neu khong co thi dung loi mac dinh."""
    try:
        desc = data.get("description") if isinstance(data, dict) else None
    except Exception:
        desc = None
    if isinstance(desc, str) and desc.strip():
        return desc.strip()
    return default


def fetch_updates(token, http_get=None):
    """Goi getUpdates, tra (chats, None) neu ok, ([], "loi") neu loi.
    http_get tiem vao de test (mac dinh requests.get). Khong raise."""
    if requests is None and http_get is None:
        return [], "Thiếu thư viện requests — chạy: pip install -r requirements.txt"
    get = http_get or requests.get
    try:
        resp = get(f"{TELEGRAM_API}/bot{token}/getUpdates", timeout=10)
        data = resp.json()
    except Exception as e:
        return [], f"Không kết nối được Telegram: {e}"
    try:
        status = resp.status_code
    except Exception:
        status = 200
    if status != 200 or not (isinstance(data, dict) and data.get("ok")):
        return [], _error_text(
            data, f"Telegram trả lỗi HTTP {status}. Kiểm tra lại token.")
    return parse_updates_for_chats(data), None


def send_test_message(token, chat_id, http_post=None):
    """Gui tin thu (build_test_message) ve chat_id.
    Tra (True, None) neu gui duoc, (False, "loi") neu khong.
    http_post tiem vao de test (mac dinh requests.post)."""
    if requests is None and http_post is None:
        return False, "Thiếu thư viện requests — chạy: pip install -r requirements.txt"
    post = http_post or requests.post
    try:
        resp = post(
            f"{TELEGRAM_API}/bot{token}/sendMessage",
            data={"chat_id": str(chat_id), "text": build_test_message()},
            timeout=10)
        data = resp.json()
    except Exception as e:
        return False, f"Không kết nối được Telegram: {e}"
    try:
        status = resp.status_code
    except Exception:
        status = 200
    if status == 200 and isinstance(data, dict) and data.get("ok"):
        return True, None
    return False, _error_text(
        data, f"Telegram trả lỗi HTTP {status}. Kiểm tra lại token / Chat ID.")


def send_test_photo(token, chat_id, photo_path, caption="", http_post=None):
    """Gui anh thu (khung hinh hien tai) ve chat_id.
    File khong ton tai -> (False, loi). Tra (True, None) neu gui duoc.
    http_post tiem vao de test (mac dinh requests.post)."""
    if not photo_path or not os.path.exists(photo_path):
        return False, "Không có ảnh để gửi (camera chưa có khung hình)."
    if requests is None and http_post is None:
        return False, "Thiếu thư viện requests — chạy: pip install -r requirements.txt"
    post = http_post or requests.post
    try:
        with open(photo_path, "rb") as f:
            resp = post(
                f"{TELEGRAM_API}/bot{token}/sendPhoto",
                data={"chat_id": str(chat_id), "caption": caption},
                files={"photo": f},
                timeout=15)
        data = resp.json()
    except Exception as e:
        return False, f"Không kết nối được Telegram: {e}"
    try:
        status = resp.status_code
    except Exception:
        status = 200
    if status == 200 and isinstance(data, dict) and data.get("ok"):
        return True, None
    return False, _error_text(
        data, f"Telegram trả lỗi HTTP {status}. Kiểm tra lại token / Chat ID.")


__all__ = [
    "TELEGRAM_API", "BOTFATHER_URL", "BOTS_DOC_URL",
    "validate_token_format", "parse_updates_for_chats",
    "build_test_message", "mask_chat_id", "resolve_chat_id",
    "fetch_updates", "send_test_message", "send_test_photo",
]
