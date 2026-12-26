"""Majburiy obuna — @Oneapp_news (One App | News) kanali.

Bot kanalda **administrator** bo'lishi shart: Telegram `getChatMember` ni
faqat kanal adminiga ruxsat beradi. Aks holda API
"Bad Request: member list is inaccessible" qaytaradi — bu holatda
foydalanuvchini bloklamaymiz (fail-open), faqat /sub diagnostikada ko'rinadi.
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger("onesuperapp.sub")

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}"

# Kanal: @username yoki -100… id. Env orqali o'zgartirish mumkin.
CHANNEL = (os.environ.get("SUB_CHANNEL") or "@Oneapp_news").strip()
CHANNEL_URL = os.environ.get("SUB_CHANNEL_URL", "https://t.me/OneApp_News").strip()
# Tugmada ko'rinadigan nom (matnda takrorlamaymiz — premium, ixcham)
CHANNEL_TITLE = (os.environ.get("SUB_CHANNEL_TITLE") or "One App | News").strip()

# Egasi va adminlar — obuna tekshirilmaydi
OWNER_IDS: set[int] = {9034716064}
for _x in (os.environ.get("OWNER_IDS") or "").replace(" ", "").split(","):
    if _x.isdigit():
        OWNER_IDS.add(int(_x))

CHECK_CB = "sub:check"
JOIN_CB = "sub:join"
CACHE_TTL = 90  # sekund — qayta so'rov yubormaslik uchun

_cache: dict[int, tuple[float, bool]] = {}
_bot_admin: tuple[float, bool] | None = None


def _api(method: str, params: dict, timeout: int = 6):
    """Telegram API — (ok, result/description) qaytaradi, raise qilmaydi."""
    if not TOKEN:
        return False, "no token"
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(f"{API}/{method}", data=data)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8") or "{}")
        if body.get("ok"):
            return True, body.get("result")
        return False, body.get("description") or "api error"
    except urllib.error.HTTPError as e:  # 400 — "member list is inaccessible"
        try:
            body = json.loads(e.read().decode("utf-8") or "{}")
            return False, body.get("description") or f"HTTP {e.code}"
        except Exception:
            return False, f"HTTP {e.code}"
    except Exception as e:  # tarmoq
        return False, f"{type(e).__name__}: {e}"


def bot_is_admin() -> bool:
    """Bot kanalda adminmi? (60 sekund kesh)"""
    global _bot_admin
    now = time.time()
    if _bot_admin and now - _bot_admin[0] < 60:
        return _bot_admin[1]
    bot_id = TOKEN.split(":")[0] if ":" in TOKEN else ""
    ok, res = _api("getChatMember", {"chat_id": CHANNEL, "user_id": bot_id})
    admin = bool(ok and isinstance(res, dict) and res.get("status") in ("creator", "administrator"))
    _bot_admin = (now, admin)
    return admin


def check_member(user_id, force: bool = False) -> tuple[bool, str]:
    """(ruxsat, sabab) — 'owner' | 'member' | 'no' | 'unknown'."""
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return True, "unknown"
    if uid in OWNER_IDS:
        return True, "owner"
    now = time.time()
    hit = _cache.get(uid)
    if hit and not force and now - hit[0] < CACHE_TTL:
        return hit[1], "cache"
    ok, res = _api("getChatMember", {"chat_id": CHANNEL, "user_id": uid})
    if not ok:
        # Bot admin emas yoki tarmoq xatosi — foydalanuvchini bloklamaymiz
        log.warning("getChatMember failed for %s: %s", uid, res)
        return True, "unknown"
    status = (res or {}).get("status") if isinstance(res, dict) else None
    if status in ("creator", "administrator", "member"):
        allowed = True
    elif status == "restricted":
        allowed = bool(res.get("is_member"))
    else:  # 'left', 'kicked', None
        allowed = False
    _cache[uid] = (now, allowed)
    return allowed, "member" if allowed else "no"


def _kb(styled: bool = True) -> dict:
    """Ixcham klaviatura: kanal nomi + tekshirish, ikkalasi yashil.

    Bot API 9.4 dan boshlab inline tugmalarga ham `style` beriladi
    (success = yashil). Eski serverda rad etilsa — `styled=False` bilan
    qayta yuboriladi.
    """
    b1 = {"text": f"🔔 {CHANNEL_TITLE}", "url": CHANNEL_URL}
    b2 = {"text": "✅ Tekshirish", "callback_data": CHECK_CB}
    if styled:
        b1["style"] = "success"
        b2["style"] = "success"
    return {"inline_keyboard": [[b1], [b2]]}


# Bir qatorlik darvoza matni — hamma narsa tugmalarda
GATE_TEXT = "⚠️ <b>Botdan foydalanish uchun quyidagi kanalga obuna bo'ling:</b>"


def gate_text(first: str = "") -> str:
    """Qisqa, premium darvoza matni (first — moslik uchun, ishlatilmaydi)."""
    return GATE_TEXT


def ui_preview() -> dict:
    """Deploy tekshiruvi: darvoza matni va tugmalari."""
    return {"gate_text": gate_text(), "buttons": _kb(True)["inline_keyboard"]}


def send_gate(chat_id, first: str = "do'st") -> None:
    base = {
        "chat_id": chat_id,
        "text": gate_text(first),
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }
    # Avval rangli (yashil) tugmalar bilan, rad etilsa — oddiy ko'rinishda
    ok, err = _api("sendMessage", {**base, "reply_markup": json.dumps(_kb(True))})
    if not ok:
        log.warning("styled gate rejected (%s) — oddiy tugmalarga qaytamiz", err)
        _api("sendMessage", {**base, "reply_markup": json.dumps(_kb(False))})


def answer_callback(cb: dict) -> None:
    """«✅ Tekshirish» tugmasi."""
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    uid = (cb.get("from") or {}).get("id")
    first = (cb.get("from") or {}).get("first_name") or "do'st"
    ok, why = check_member(uid, force=True)
    if ok:
        _api("answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "✅ Obuna tasdiqlandi"})
        # Darvoza xabarini o'chiramiz — chat toza qoladi (pastda welcome keladi)
        if chat_id and mid and not _api("deleteMessage", {"chat_id": chat_id, "message_id": mid})[0]:
            _api(
                "editMessageText",
                {
                    "chat_id": chat_id,
                    "message_id": mid,
                    "text": "✅ <b>Obuna tasdiqlandi</b>",
                    "parse_mode": "HTML",
                    "reply_markup": json.dumps({"inline_keyboard": []}),
                },
            )
        return
    _api(
        "answerCallbackQuery",
        {
            "callback_query_id": cb.get("id"),
            "text": "❌ Avval kanalga a'zo bo'ling",
            "show_alert": "true",
        },
    )


def info() -> dict:
    """Diagnostika: kanal, bot adminmi, kesh hajmi."""
    return {
        "channel": CHANNEL,
        "channel_url": CHANNEL_URL,
        "bot_admin": bot_is_admin(),
        "owners": sorted(OWNER_IDS),
        "cached": len(_cache),
        "ui": ui_preview(),
    }
