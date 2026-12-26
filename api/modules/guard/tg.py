"""GUARD — Telegram API qatlami (yupqa o'ram).

Barcha chaqiruvlar `_transport(method, params)` orqali ketadi — testda uni
almashtirib, tarmoqsiz tekshirish mumkin.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}" if TOKEN else ""

_ADMIN_TTL = 300
_admin_cache: dict[tuple, tuple[float, bool]] = {}
_transport = None      # test uchun


def _http(method: str, params: dict, timeout: int = 6):
    if not TOKEN:
        return False, "no token"
    data = json.dumps(params).encode("utf-8")
    req = urllib.request.Request(
        f"{API}/{method}", data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8") or "{}")
        if body.get("ok"):
            return True, body.get("result")
        return False, body.get("description") or "api error"
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8") or "{}")
            return False, body.get("description") or f"HTTP {e.code}"
        except Exception:
            return False, f"HTTP {e.code}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def call(method: str, timeout: int = 6, **params):
    """(ok, result|description) — hech qachon raise qilmaydi."""
    if _transport is not None:
        return _transport(method, params)
    return _http(method, params, timeout)


# --------------------------------------------------------------------------
# Xabarlar
# --------------------------------------------------------------------------
def send(chat_id, text: str, inline: list | None = None, reply_to=None,
         parse_mode: str = "HTML", preview: bool = False):
    params = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "link_preview_options": {"is_disabled": not preview},
    }
    if reply_to:
        params["reply_to_message_id"] = reply_to
        params["allow_sending_without_reply"] = True
    if inline is not None:
        params["reply_markup"] = {"inline_keyboard": inline}
    return call("sendMessage", **params)


def edit(chat_id, message_id, text: str, inline: list | None = None):
    params = {"chat_id": chat_id, "message_id": message_id, "text": text,
              "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}
    if inline is not None:
        params["reply_markup"] = {"inline_keyboard": inline}
    return call("editMessageText", **params)


def send_audio(chat_id, url: str, title: str = "", performer: str = "",
               duration=None, caption: str = "", inline=None):
    """Audio'ni havola orqali yuboradi (Telegram o'zi yuklab oladi)."""
    params = {"chat_id": chat_id, "audio": url}
    if title:
        params["title"] = title[:60]
    if performer:
        params["performer"] = performer[:60]
    if duration:
        params["duration"] = int(duration)
    if caption:
        params["caption"] = caption[:1000]
        params["parse_mode"] = "HTML"
    if inline:
        params["reply_markup"] = json.dumps({"inline_keyboard": inline})
    return call("sendAudio", **params)


def delete(chat_id, message_id):
    return call("deleteMessage", chat_id=chat_id, message_id=message_id)


def answer(cb_id: str, text: str = "", alert: bool = False):
    return call("answerCallbackQuery", callback_query_id=cb_id, text=text,
                show_alert=alert)


# --------------------------------------------------------------------------
# A'zolarni cheklash
# --------------------------------------------------------------------------
DENY = {
    "can_send_messages": False,
    "can_send_audios": False,
    "can_send_documents": False,
    "can_send_photos": False,
    "can_send_videos": False,
    "can_send_video_notes": False,
    "can_send_voice_notes": False,
    "can_send_polls": False,
    "can_send_other_messages": False,
    "can_add_web_page_previews": False,
    "can_change_info": False,
    "can_invite_users": False,
    "can_pin_messages": False,
}

ALLOW = {
    "can_send_messages": True,
    "can_send_audios": True,
    "can_send_documents": True,
    "can_send_photos": True,
    "can_send_videos": True,
    "can_send_video_notes": True,
    "can_send_voice_notes": True,
    "can_send_polls": True,
    "can_send_other_messages": True,
    "can_add_web_page_previews": True,
    "can_change_info": False,
    "can_invite_users": True,
    "can_pin_messages": False,
}


def restrict(chat_id, user_id, seconds: int = 0, allow: bool = False):
    params = {
        "chat_id": chat_id,
        "user_id": user_id,
        "permissions": ALLOW if allow else DENY,
    }
    if not allow and seconds:
        params["until_date"] = int(time.time()) + int(seconds)
    return call("restrictChatMember", **params)


def mute(chat_id, user_id, minutes: int = 60):
    return restrict(chat_id, user_id, seconds=max(1, int(minutes)) * 60)


def unmute(chat_id, user_id):
    return restrict(chat_id, user_id, allow=True)


def ban(chat_id, user_id):
    return call("banChatMember", chat_id=chat_id, user_id=user_id)


def unban(chat_id, user_id):
    return call("unbanChatMember", chat_id=chat_id, user_id=user_id,
                only_if_banned=True)


def member(chat_id, user_id):
    ok, res = call("getChatMember", chat_id=chat_id, user_id=user_id)
    return res if ok else None


def is_admin(chat_id, user_id, fresh: bool = False) -> bool:
    """Foydalanuvchi shu chatda adminmi (5 daqiqa kesh)."""
    if not user_id:
        return False
    key = (str(chat_id), int(user_id))
    now = time.time()
    hit = _admin_cache.get(key)
    if hit and not fresh and now - hit[0] < _ADMIN_TTL:
        return hit[1]
    m = member(chat_id, user_id) or {}
    val = m.get("status") in ("creator", "administrator")
    _admin_cache[key] = (now, val)
    return val


def bot_can_restrict(chat_id) -> bool:
    """Bot o'zini tekshiradi: cheklash huquqi bormi."""
    m = member(chat_id, _self_id() or 0) or {}
    if m.get("status") in ("creator", "administrator"):
        return bool(m.get("can_restrict_members", True))
    return False


_ME: dict = {"id": None, "ts": 0.0}


def _self_id():
    if _ME["id"] and time.time() - _ME["ts"] < 3600:
        return _ME["id"]
    ok, res = call("getMe")
    if ok and isinstance(res, dict):
        _ME.update(id=res.get("id"), ts=time.time())
        return res.get("id")
    return None


# --------------------------------------------------------------------------
# Yordamchi
# --------------------------------------------------------------------------
def esc(text) -> str:
    return (str(text or "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def who(user: dict) -> str:
    """Ko'rsatish uchun ism (html-escape qilingan)."""
    if not user:
        return "?"
    name = user.get("first_name") or user.get("title") or "?"
    if user.get("last_name"):
        name += " " + user["last_name"]
    return esc(name)


def link(user: dict) -> str:
    """Foydalanuvchi uchun bosiladigan havola."""
    if not user:
        return "?"
    name = who(user)
    return f'<a href="tg://user?id={user.get("id")}">{name}</a>'
