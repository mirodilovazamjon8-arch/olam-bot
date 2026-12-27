"""GUARD — saqlash qatlami.

Bitta fayl: guard.json (maxfiy GitHub repo, GH_TOKEN + STATE_REPO).
Muhit sozlanmagan bo'lsa (lokal test) — xotira rejimi.

Struktura::

    {
      "chats": {
        "-100123": {"settings": {...}, "warns": {"42": {"n": 2, "at": 0}},
                    "banwords": ["..."]}
      },
      "log": [{"t": 0, "chat": -100123, "act": "warn", "user": 42, "why": "link"}],
      "stats": {"-100123": {"deleted": 12, "warns": 3, "bans": 1, "captcha": 4}}
    }
"""

from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.request

from ...config import GH_TOKEN, STATE_REPO

FILE = "guard.json"
CACHE_TTL = 8.0
MAX_LOG = 400          # umumiy jurnal yozuvlari
LOG_PER_CHAT = 40      # /log da ko'rsatiladigan oxirgi yozuvlar

_lock = threading.Lock()
_cache: dict = {"data": None, "ts": 0.0}
_MEM: dict = {"chats": {}, "log": [], "stats": {}, "users": {}}


# --------------------------------------------------------------------------
# GitHub Contents API
# --------------------------------------------------------------------------
def _gh(method: str, url: str, payload: dict | None = None, timeout: int = 8):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
            "Authorization": f"token {GH_TOKEN}",
            "User-Agent": "onesuperapp-bot",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def _url(fname: str = FILE) -> str:
    return f"https://api.github.com/repos/{STATE_REPO}/contents/{fname}"


def _remote_ready() -> bool:
    return bool(GH_TOKEN and STATE_REPO)


def load(fresh: bool = False) -> dict:
    """guard.json ni o'qiydi (8 sekund kesh)."""
    now = time.time()
    if not fresh and _cache["data"] is not None and now - _cache["ts"] < CACHE_TTL:
        return _cache["data"]
    if not _remote_ready():
        _cache.update(data=_MEM, ts=now)
        return _MEM
    try:
        meta = _gh("GET", _url())
        raw = base64.b64decode(meta.get("content") or "").decode("utf-8")
        data = json.loads(raw or "{}")
    except urllib.error.HTTPError as e:
        if e.code == 404:            # fayl hali yo'q — bo'sh holat
            data = {"chats": {}, "log": [], "stats": {}}
        else:
            data = _cache["data"] or _MEM
    except Exception:
        data = _cache["data"] or _MEM
    for k in ("chats", "log", "stats"):
        data.setdefault(k, {} if k != "log" else [])
    _cache.update(data=data, ts=now)
    return data


def save(data: dict) -> None:
    """Holatni yozadi (xato bo'lsa — jim, xotira nusxasi qoladi)."""
    _cache.update(data=data, ts=time.time())
    if not _remote_ready():
        _MEM.update(data)
        return
    with _lock:
        body = {
            "message": "guard: state update",
            "content": base64.b64encode(
                json.dumps(data, ensure_ascii=False).encode("utf-8")
            ).decode("ascii"),
        }
        try:
            meta = _gh("GET", _url())
            body["sha"] = meta.get("sha")
        except Exception:
            pass
        for _ in range(2):
            try:
                _gh("PUT", _url(), body)
                return
            except urllib.error.HTTPError as e:
                if e.code in (409, 422):
                    try:
                        body["sha"] = _gh("GET", _url()).get("sha")
                    except Exception:
                        time.sleep(0.2)
                    continue
                return
            except Exception:
                return


# --------------------------------------------------------------------------
# Chat yozuvlari
# --------------------------------------------------------------------------
def chat(chat_id) -> dict:
    """Chat yozuvi (defaultsiz) — yo'q bo'lsa bo'sh dict."""
    return load().get("chats", {}).get(str(chat_id), {})


def chat_mut(chat_id) -> tuple[dict, dict]:
    """(data, chat_record) — o'zgartirib save(data) qilish uchun."""
    data = load(fresh=True)
    rec = data.setdefault("chats", {}).setdefault(str(chat_id), {})
    return data, rec


def remember_chat(chat_obj: dict) -> None:
    """Bot qo'shilgan guruhni eslab qoladi (Guruhim ro'yxati uchun)."""
    cid = chat_obj.get("id")
    ctype = chat_obj.get("type")
    if not cid or ctype not in ("group", "supergroup"):
        return
    title = (chat_obj.get("title") or "").strip()
    rec = chat(cid) or {}
    if rec and rec.get("title") == title and rec.get("type") == ctype \
            and not rec.get("left"):
        return                                   # o'zgarish yo'q — yozmaymiz
    data, rec = chat_mut(cid)
    rec["title"] = title
    rec["type"] = ctype
    rec.pop("left", None)
    save(data)


def forget_chat(chat_id) -> None:
    """Bot guruhdan chiqarildi — ro'yxatdan olib tashlaymiz."""
    data, rec = chat_mut(chat_id)
    rec["left"] = True
    save(data)


def user_state(uid) -> dict:
    """Foydalanuvchi holati (masalan musiqa qidiruv natijalari)."""
    return (load().get("users") or {}).get(str(uid)) or {}


def user_set(uid, **fields) -> None:
    data = load(fresh=True)
    rec = data.setdefault("users", {}).setdefault(str(uid), {})
    rec.update(fields)
    save(data)


def known_chats() -> list[dict]:
    """Bot qo'shilgan guruhlar: [{id, title}]."""
    out = []
    for key, rec in (load().get("chats") or {}).items():
        if (rec or {}).get("left"):
            continue
        if (rec or {}).get("type") not in ("group", "supergroup"):
            continue
        try:
            cid = int(key)
        except (TypeError, ValueError):
            continue
        out.append({"id": cid, "title": (rec.get("title") or str(cid))})
    return out


def stats(chat_id) -> dict:
    return load().get("stats", {}).get(str(chat_id), {})


def record(chat_id, act: str, user=None, why: str = "", extra: dict | None = None,
           stat: bool = True) -> None:
    """Jurnal + statistika — bitta yozuvda (bitta GitHub PUT).

    act — harakat nomi: delete | warn | mute | ban | captcha | join | leave …
    """
    data, _ = chat_mut(chat_id)
    entry = {"t": int(time.time()), "chat": chat_id, "act": act, "why": why}
    if user is not None:
        entry["user"] = user
    if extra:
        entry.update(extra)
    log = data.setdefault("log", [])
    log.append(entry)
    del log[:-MAX_LOG]
    if stat:
        st = data.setdefault("stats", {}).setdefault(str(chat_id), {})
        st[act] = int(st.get(act, 0)) + 1
    save(data)


def recent(chat_id, limit: int = LOG_PER_CHAT) -> list[dict]:
    log = load().get("log", [])
    mine = [e for e in log if str(e.get("chat")) == str(chat_id)]
    return mine[-limit:][::-1]
