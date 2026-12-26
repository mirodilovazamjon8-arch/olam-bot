"""MUSIQA — qidiruv (Deezer preview, Audius to'liq trek, iTunes zaxira).

Barcha so'rovlar bepul, kalitsiz API'larga ketadi:

* Deezer  — litsenziyalangan **30 sekundlik preview** (audio/mpeg, to'g'ridan URL)
* Audius  — bepul musiqa platformasi, **to'liq trek** (mp3 havolasi)
* iTunes  — zaxira manba (30 sek preview)

Natija formati::

    {"kind": "preview" | "full", "title": ..., "artist": ..., "dur": sekund,
     "url": "https://…mp3", "cover": "https://…jpg", "link": "https://…"}
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

APP = "OneSuperApp"
UA = {"User-Agent": f"onesuperapp-bot ({APP})"}
TIMEOUT = 7


def _get(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def deezer(query: str, limit: int = 5) -> list[dict]:
    try:
        data = _get("https://api.deezer.com/search?"
                    + urllib.parse.urlencode({"q": query, "limit": limit}))
    except Exception:
        return []
    out = []
    for t in data.get("data") or []:
        if not t.get("preview"):
            continue
        out.append({
            "kind": "preview",
            "title": t.get("title") or "",
            "artist": (t.get("artist") or {}).get("name") or "",
            "dur": int(t.get("duration") or 0),
            "url": t["preview"],
            "cover": (t.get("album") or {}).get("cover_medium") or "",
            "link": t.get("link") or "",
        })
    return out


def itunes(query: str, limit: int = 3) -> list[dict]:
    try:
        data = _get("https://itunes.apple.com/search?"
                    + urllib.parse.urlencode({"term": query, "media": "music",
                                              "limit": limit}))
    except Exception:
        return []
    out = []
    for t in data.get("results") or []:
        url = t.get("previewUrl")
        if not url:
            continue
        out.append({
            "kind": "preview",
            "title": t.get("trackName") or "",
            "artist": t.get("artistName") or "",
            "dur": int((t.get("trackTimeMillis") or 0) / 1000),
            "url": url,
            "cover": t.get("artworkUrl100") or "",
            "link": t.get("trackViewUrl") or "",
        })
    return out


def _resolve(url: str) -> str:
    """302 yo'naltirishni oxirigacha ochadi (Telegram to'g'ridan yuklaydi)."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers=UA)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.geturl() or url
    except Exception:
        return url


def audius(query: str, limit: int = 2) -> list[dict]:
    try:
        data = _get(f"https://api.audius.co/v1/tracks/search?"
                    + urllib.parse.urlencode(
                        {"query": query, "limit": limit, "app_name": APP}))
    except Exception:
        return []
    out = []
    for t in data.get("data") or []:
        tid = t.get("id")
        if not tid:
            continue
        out.append({
            "kind": "full",
            "title": t.get("title") or "",
            "artist": (t.get("user") or {}).get("name") or "",
            "dur": int(t.get("duration") or 0),
            "url": f"https://api.audius.co/v1/tracks/{tid}/stream?app_name={APP}",
            "cover": (t.get("artwork") or {}).get("480x480") or "",
            "link": f"https://audius.co{t.get('permalink') or ''}",
        })
    return out


def _score(item: dict, tokens: list[str]) -> int:
    """So'rov so'zlari ijrochi/nomda uchraydimi — moslik bahosi."""
    hay = f"{item.get('artist', '')} {item.get('title', '')}".lower()
    hay = hay.replace("'", "").replace("‘", "").replace("`", "")
    return sum(1 for t in tokens if t and t in hay)


def search(query: str, limit: int = 5) -> list[dict]:
    """Deezer + iTunes + Audius → moslik bo'yicha saralash, takrorlarsiz."""
    query = (query or "").strip()
    if len(query) < 2:
        return []
    items = deezer(query, limit)
    items += itunes(query, 4)
    items += audius(query, 2)

    raw = query.lower().replace("'", "")
    tokens = [t for t in raw.split() if len(t) >= 3]

    seen, scored = set(), []
    for it in items:
        key = (it["title"].lower().strip(), it["artist"].lower().strip())
        if key in seen or not it.get("title"):
            continue
        seen.add(key)
        scored.append((_score(it, tokens), it))

    if tokens:
        best = [it for sc, it in scored if sc > 0]
        if len(best) < 3:                     # juda kam mos kelsa — hammasi
            best = [it for _, it in scored]
    else:
        best = [it for _, it in scored]

    # to'liq treklar ham ro'yxatda bo'lsin (oxirida, joy bo'lsa)
    out = best[:limit]
    for sc, it in scored:
        if it["kind"] == "full" and it not in out and len(out) < limit + 2:
            out.append(it)
    return out


def prepare(item: dict) -> dict:
    """Yuborishdan oldin to'liq trek havolasini aniqlaymiz."""
    if item.get("kind") == "full":
        item = dict(item)
        item["url"] = _resolve(item["url"])
    return item


def label(item: dict, idx: int) -> str:
    """Tugma matni: '1. Ijrochi — Nom'."""
    tag = " · to'liq" if item.get("kind") == "full" else ""
    text = f"{idx + 1}. {item['artist']} — {item['title']}{tag}"
    return text[:64]


def pretty_dur(sec: int) -> str:
    sec = int(sec or 0)
    return f"{sec // 60}:{sec % 60:02d}"
