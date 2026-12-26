"""GUARD — xabar tekshiruvi: havola, xavfli fayl, flood, takror, taqiqlangan so'z."""

from __future__ import annotations

import re
import time

LINK_RE = re.compile(
    r"(https?://|www\.|t\.me/|telegram\.me/|tg://|joinchat/|discord\.gg/)", re.I
)
USERNAME_RE = re.compile(r"(?<![\w@/])@[A-Za-z0-9_]{4,}")
DANGER_EXT = (
    ".apk", ".xapk", ".apks", ".exe", ".msi", ".bat", ".cmd", ".scr",
    ".vbs", ".jar", ".com", ".pif", ".hta", ".reg",
)

# (chat, user) → [(vaqt, matn), ...]
_seen: dict[tuple, list[tuple[float, str]]] = {}
_WINDOW = 120.0        # xotirani tozalash oynasi


def _prune(now: float) -> None:
    for key in list(_seen):
        lst = [x for x in _seen[key] if now - x[0] < _WINDOW]
        if lst:
            _seen[key] = lst
        else:
            _seen.pop(key, None)


def note(chat_id, user_id, text: str) -> None:
    """Yangi xabarni eslab qoladi (flood/takror uchun)."""
    now = time.time()
    if len(_seen) > 500:
        _prune(now)
    _seen.setdefault((str(chat_id), user_id), []).append((now, (text or "")[:200]))
    lst = _seen[(str(chat_id), user_id)]
    if len(lst) > 40:
        del lst[:-40]


def has_link(text: str, mentions: bool = False) -> bool:
    if not text:
        return False
    if LINK_RE.search(text):
        return True
    return bool(mentions and USERNAME_RE.search(text))


def danger_file(msg: dict) -> str:
    """Xavfli fayl nomi yoki '' (apk/exe/…)."""
    doc = msg.get("document") or {}
    name = (doc.get("file_name") or "").lower()
    if name.endswith(DANGER_EXT):
        return name
    # video/animation ichiga yashirilgan bo'lishi mumkin emas — faqat hujjat
    return ""


def flood(chat_id, user_id, msgs: int, secs: int) -> bool:
    """`secs` ichida `msgs` tadan ko'p xabar yozdimi?"""
    now = time.time()
    lst = _seen.get((str(chat_id), user_id)) or []
    recent = [x for x in lst if now - x[0] <= secs]
    return len(recent) > msgs


def repeat(chat_id, user_id, text: str, times: int = 4, secs: int = 90) -> bool:
    """Bir xil matnni `times` marta takrorladimi?"""
    text = (text or "").strip().lower()
    if len(text) < 6:
        return False
    now = time.time()
    lst = _seen.get((str(chat_id), user_id)) or []
    same = [x for x in lst if now - x[0] <= secs and x[1].strip().lower() == text]
    return len(same) >= times


def badword(text: str, words: list[str]) -> str:
    if not text or not words:
        return ""
    low = text.lower()
    for w in words:
        if w and w in low:
            return w
    return ""


def service_kind(msg: dict) -> str:
    """Xizmat xabari turi: join | leave | pin | title | photo | '' ."""
    if msg.get("new_chat_members"):
        return "join"
    if msg.get("left_chat_member"):
        return "leave"
    if msg.get("pinned_message"):
        return "pin"
    if msg.get("new_chat_title") or msg.get("new_chat_photo"):
        return "title"
    return ""
