"""ONE MAFIA — saqlash qatlamı (maxfiy GitHub repo).

Ikki fayl:
  mafia.json       — faol xonalar + guruh sozlamalari (restartda tiklanadi)
  mafia_stats.json — foydalanuvchi statistikasi (doimiy)

GitHub Contents API ishlatiladi (patentlangan ishonchli namuna — rule.js bilan bir xil).
Muhit sozlanmagan bo'lsa (lokal ishga tushirish/test) — xotira rejimi.
"""

import base64
import copy
import json
import threading
import time
import urllib.error
import urllib.request

from ...config import GH_TOKEN, STATE_REPO

GAMES_FILE = "mafia.json"
STATS_FILE = "mafia_stats.json"

_lock = threading.Lock()
_cache: dict = {"games": None, "games_ts": 0.0}
_MEM_GAMES: dict = {"games": {}, "settings": {}}
_MEM_STATS: dict = {"users": {}}
CACHE_TTL = 10.0  # tick o'qishlari uchun qisqa kesh (tezlik; yozuvlar har doim yangi)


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


def _url(fname: str) -> str:
    return f"https://api.github.com/repos/{STATE_REPO}/contents/{fname}"


def _decode(meta: dict) -> str:
    return base64.b64decode(meta.get("content") or "").decode("utf-8")


def _put(fname: str, obj: dict, msg: str) -> None:
    """JSON yozadi — sha eskirgan bo'lsa (409) qayta urinadi."""
    content = base64.b64encode(
        json.dumps(obj, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")
    payload = {"message": msg, "content": content}
    try:
        meta = _gh("GET", _url(fname))
        payload["sha"] = meta.get("sha")
    except Exception:
        pass  # fayl yo'q — holdsiz yaratamiz
    for _ in range(3):
        try:
            d = _gh("PUT", _url(fname), payload)
            sha = (d.get("content") or {}).get("sha")
            if sha:
                payload.pop("sha", None)  # keyingi urinish uchun emas
            return
        except urllib.error.HTTPError as e:
            if e.code in (409, 422):  # sha ziddiyati — yangisini olib qayta yozamiz
                try:
                    meta = _gh("GET", _url(fname))
                    payload["sha"] = meta.get("sha")
                except Exception:
                    time.sleep(0.2)
                continue
            raise
        except Exception:
            time.sleep(0.2)


def _norm_games(d: dict) -> dict:
    """JSON (string kalitlar) → ichki ko'rinish (int kalitlar)."""
    out = {"games": {}, "settings": {}}
    for cid, room in (d.get("games") or {}).items():
        try:
            cid_i = int(cid)
        except Exception:
            continue
        room = dict(room)
        players = {}
        for uid, p in (room.get("players") or {}).items():
            try:
                players[int(uid)] = dict(p)
            except Exception:
                continue
        room["players"] = players
        for sect in ("night", "day"):
            s = room.get(sect)
            if isinstance(s, dict):
                for key in ("kill", "save", "check", "dm", "vote"):
                    if isinstance(s.get(key), dict):
                        try:
                            s[key] = {int(a): int(b) for a, b in s[key].items()}
                        except Exception:
                            s[key] = {}
                room[sect] = s
        out["games"][cid_i] = room
    for cid, st in (d.get("settings") or {}).items():
        try:
            cid_i = int(cid)
        except Exception:
            continue
        st = dict(st)
        try:
            st["banned"] = [int(x) for x in st.get("banned") or []]
        except Exception:
            st["banned"] = []
        out["settings"][cid_i] = st
    return out


def load_games(fresh: bool = False) -> dict:
    """Xonalar + sozlamalar. fresh=True — har doim yangi o'qish (harakatlar uchun)."""
    if not (GH_TOKEN and STATE_REPO):
        return copy.deepcopy(_MEM_GAMES)
    with _lock:
        now = time.time()
        if (
            not fresh
            and _cache["games"] is not None
            and now - _cache["games_ts"] < CACHE_TTL
        ):
            return copy.deepcopy(_cache["games"])
    try:
        meta = _gh("GET", _url(GAMES_FILE))
        data = _norm_games(json.loads(_decode(meta) or "{}"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            data = {"games": {}, "settings": {}}
        else:
            with _lock:
                if _cache["games"] is not None:
                    return copy.deepcopy(_cache["games"])
            raise
    except Exception:
        with _lock:
            if _cache["games"] is not None:
                return copy.deepcopy(_cache["games"])
        raise
    with _lock:
        _cache["games"] = copy.deepcopy(data)
        _cache["games_ts"] = time.time()
    return data


def save_games(data: dict) -> None:
    data.pop("_dirty", None)
    if not (GH_TOKEN and STATE_REPO):
        _MEM_GAMES.clear()
        _MEM_GAMES.update(copy.deepcopy(data))
        return
    clean = copy.deepcopy(data)
    clean.pop("_dirty", None)
    _put(GAMES_FILE, clean, f"mafia games {int(time.time())}")
    with _lock:
        _cache["games"] = copy.deepcopy(clean)
        _cache["games_ts"] = time.time()


def load_stats() -> dict:
    if not (GH_TOKEN and STATE_REPO):
        return copy.deepcopy(_MEM_STATS)
    try:
        meta = _gh("GET", _url(STATS_FILE))
        d = json.loads(_decode(meta) or "{}")
        users = {}
        for uid, u in (d.get("users") or {}).items():
            try:
                users[int(uid)] = dict(u)
            except Exception:
                continue
        return {"users": users}
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"users": {}}
        raise
    except Exception:
        raise


def save_stats(stats: dict) -> None:
    if not (GH_TOKEN and STATE_REPO):
        _MEM_STATS.clear()
        _MEM_STATS.update(copy.deepcopy(stats))
        return
    _put(STATS_FILE, stats, f"mafia stats {int(time.time())}")
