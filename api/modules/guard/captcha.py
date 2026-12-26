"""GUARD — captcha (botlardan himoya).

Yangi a'zo guruhga kirganda darhol **mute** qilinadi va tugmali topshiriq
yuboriladi. To'g'ri tugma bosilsa — mute olinadi. Vaqt tugasa — chiqariladi.

Holat `guard.json` → chats[chat]["pending"][uid] da saqlanadi.
"""

from __future__ import annotations

import logging
import secrets
import time

from . import settings, store, tg

log = logging.getLogger("onesuperapp.guard.captcha")

EMOJI = ["🌸", "🍀", "⭐️", "🐱", "🍋", "🎈", "🌙", "🍒"]


def _challenge() -> tuple[list[str], int]:
    """3 ta emoji va to'g'ri javob indeksi."""
    picks = secrets.SystemRandom().sample(EMOJI, 3)
    return picks, secrets.randbelow(3)


def start(chat: dict, user: dict, cfg: dict) -> bool:
    """Captcha yuboradi (a'zo allaqachon mute qilingan bo'lishi kerak)."""
    chat_id = chat.get("id")
    uid = user.get("id")
    if not chat_id or not uid or user.get("is_bot"):
        return False
    if not cfg.get("captcha"):
        return False

    secs = int(cfg.get("captcha_secs") or 120)
    ok, err = tg.restrict(chat_id, uid, seconds=secs)
    if not ok:
        log.warning("captcha restrict failed: %s", err)
        return False

    picks, right = _challenge()
    tok = secrets.token_hex(2)
    kb = [[{"text": e, "callback_data": f"cp:{uid}:{i}:{tok}"}
           for i, e in enumerate(picks)]]
    text = (f"🤖 <b>Tekshiruv</b>\n\n"
            f"{tg.link(user)}, guruhda yoza olish uchun "
            f"<b>{picks[right]}</b> tugmasini bosing.\n"
            f"⏱ {secs} sekund — aks holda chiqarilasiz.")
    ok, res = tg.send(chat_id, text, inline=kb)
    mid = (res or {}).get("message_id") if ok else None

    data, rec = store.chat_mut(chat_id)
    rec.setdefault("pending", {})[str(uid)] = {
        "t": int(time.time()) + secs,
        "mid": mid,
        "ans": right,
        "tok": tok,
    }
    store.save(data)
    store.record(chat_id, "captcha", uid, "yuborildi", stat=False)
    return True


def press(chat_id, uid: int, idx: int, tok: str) -> tuple[bool, str]:
    """Tugma bosilganda: (muvaffaqiyat, xabar)."""
    rec = (store.chat(chat_id) or {}).get("pending") or {}
    item = rec.get(str(uid))
    if not item:
        return False, "Tekshiruv topilmadi."
    if str(item.get("tok")) != str(tok):
        return False, "Eskirgan tugma."
    if int(item.get("ans", -1)) != int(idx):
        return False, "❌ Noto'g'ri. Qaytadan urinib ko'ring."
    return True, "✅ Tasdiqlandi"


def solved(chat_id, user: dict) -> None:
    """To'g'ri javob: mute olinadi, xabar o'chiriladi."""
    uid = user.get("id")
    data, rec = store.chat_mut(chat_id)
    item = (rec.get("pending") or {}).pop(str(uid), None)
    store.save(data)
    tg.unmute(chat_id, uid)
    if item and item.get("mid"):
        tg.delete(chat_id, item["mid"])
    store.record(chat_id, "captcha_ok", uid, "", stat=False)


def expire(now: float | None = None) -> int:
    """Muddati o'tgan captchalarni chiqaradi (tick ichida chaqiriladi)."""
    now = time.time() if now is None else now
    data = store.load(fresh=True)
    done = 0
    for chat_key, rec in list((data.get("chats") or {}).items()):
        pending = rec.get("pending") or {}
        if not pending:
            continue
        changed = False
        for uid_key, item in list(pending.items()):
            if float(item.get("t") or 0) > now:
                continue
            try:
                uid = int(uid_key)
            except ValueError:
                pending.pop(uid_key, None)
                changed = True
                continue
            tg.ban(chat_key, uid)
            tg.unban(chat_key, uid)
            if item.get("mid"):
                tg.delete(chat_key, item["mid"])
            pending.pop(uid_key, None)
            entry = {"t": int(now), "chat": chat_key, "act": "captcha_kick",
                     "why": "vaqt tugadi", "user": uid}
            data.setdefault("log", []).append(entry)
            st = data.setdefault("stats", {}).setdefault(str(chat_key), {})
            st["captcha_kick"] = int(st.get("captcha_kick", 0)) + 1
            done += 1
            changed = True
        if changed:
            rec["pending"] = pending
    if done:
        data["log"] = data.get("log", [])[-store.MAX_LOG:]
        store.save(data)
    return done
