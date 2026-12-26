"""GUARD — guruh/kanal sozlamalari (defaults + o'qish/yozish).

Har chat uchun bitta lug'at. Noma'lum kalit qo'shilsa — defaultdan olinadi,
shuning uchun yangi funksiya qo'shganda eski yozuvlar buzilmaydi.
"""

from __future__ import annotations

import time

from . import store

DEFAULTS: dict = {
    # umumiy
    "on": True,              # guard butunlay yoqilgan
    "log": True,             # jurnal yuritilsin
    # 1) reklama / spam / flood / apk / havola
    "links": True,           # havolalar (http, t.me, www) o'chiriladi
    "mentions": False,       # @username lar ham havola hisoblanadi
    "apk": True,             # xavfli fayllar (apk, exe, msi…)
    "flood": True,           # tez ketma-ket xabarlar
    "repeat": True,          # bir xil matnni takrorlash
    "flood_msgs": 5,         # N ta xabar …
    "flood_secs": 8,         # … shu sekund ichida
    "mute_minutes": 60,      # avtomatik mute muddati (daqiqa)
    # 2) captcha
    "captcha": True,         # yangi a'zo tugma bosmaguncha yozolmaydi
    "captcha_secs": 120,
    # 3) salomlashuv
    "welcome_on": True,      # yangi a'zoga salom
    "goodbye_on": False,     # chiqqanda xayrlashuv
    "welcome": None,         # None → standart matn
    "goodbye": None,         # None → standart matn
    "clean_service": True,   # "X guruhga qo'shildi" kabi xizmat xabarlari o'chadi
    # 4) ogohlantirish
    "warn_mute": 3,          # 3 ogohlantirish → mute
    "warn_ban": 5,           # 5 ogohlantirish → ban
    # qo'shimcha
    "rules": None,
    "schedules": [],         # 5) rejali xabarlar
}


def get(chat_id) -> dict:
    """Chat sozlamalari (defaultlar bilan to'ldirilgan)."""
    rec = store.chat(chat_id) or {}
    cfg = dict(DEFAULTS)
    cfg.update(rec.get("settings") or {})
    cfg["badwords"] = list(rec.get("badwords") or [])
    return cfg


def set_many(chat_id, **fields) -> dict:
    data, rec = store.chat_mut(chat_id)
    s = rec.setdefault("settings", {})
    for k, v in fields.items():
        if k in DEFAULTS:
            s[k] = v
    store.save(data)
    return get(chat_id)


def toggle(chat_id, key: str) -> bool:
    """True/False kalitni ag'daradi va yangi holatni qaytaradi."""
    cfg = get(chat_id)
    if key not in DEFAULTS or not isinstance(DEFAULTS[key], bool):
        return bool(cfg.get(key))
    val = not bool(cfg.get(key))
    set_many(chat_id, **{key: val})
    return val


# ---- ogohlantirishlar (warns) -------------------------------------------
def warns(chat_id, user_id) -> int:
    rec = store.chat(chat_id) or {}
    return int(((rec.get("warns") or {}).get(str(user_id)) or {}).get("n") or 0)


def warn_add(chat_id, user_id, by: int = 1) -> int:
    data, rec = store.chat_mut(chat_id)
    w = rec.setdefault("warns", {}).setdefault(str(user_id), {"n": 0})
    w["n"] = int(w.get("n", 0)) + by
    w["at"] = int(time.time())
    store.save(data)
    return w["n"]


def warn_reset(chat_id, user_id) -> None:
    data, rec = store.chat_mut(chat_id)
    (rec.get("warns") or {}).pop(str(user_id), None)
    store.save(data)


# ---- taqiqlangan so'zlar -------------------------------------------------
def badwords(chat_id) -> list[str]:
    rec = store.chat(chat_id) or {}
    return [w for w in (rec.get("badwords") or []) if w]


def badword_add(chat_id, word: str) -> list[str]:
    word = word.strip().lower()
    if not word:
        return badwords(chat_id)
    data, rec = store.chat_mut(chat_id)
    lst = [w for w in (rec.get("badwords") or []) if w]
    if word not in lst:
        lst.append(word)
        rec["badwords"] = lst[:200]
        store.save(data)
    return lst


def badword_del(chat_id, word: str) -> list[str]:
    word = word.strip().lower()
    data, rec = store.chat_mut(chat_id)
    lst = [w for w in (rec.get("badwords") or []) if w and w != word]
    rec["badwords"] = lst
    store.save(data)
    return lst
