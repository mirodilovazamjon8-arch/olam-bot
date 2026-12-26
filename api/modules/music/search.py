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
import os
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


def jamendo(query: str, limit: int = 2) -> list[dict]:
    """Jamendo — CC litsenziyali **to'liq** treklar (bepul kalit: JAMENDO_ID)."""
    cid = (os.environ.get("JAMENDO_ID") or "").strip()
    if not cid:
        return []
    try:
        data = _get("https://api.jamendo.com/v3.0/tracks/?"
                    + urllib.parse.urlencode({
                        "client_id": cid, "format": "json", "limit": limit,
                        "search": query, "audioformat": "mp32",
                        "include": "musicinfo", "order": "relevance"}))
    except Exception:
        return []
    out = []
    for t in data.get("results") or []:
        if not t.get("audio"):
            continue
        out.append({
            "kind": "full",
            "src": "Jamendo · CC",
            "title": t.get("name") or "",
            "artist": t.get("artist_name") or "",
            "dur": int(t.get("duration") or 0),
            "url": t["audio"],
            "cover": t.get("image") or "",
            "link": t.get("shareurl") or "",
        })
    return out


def archive(query: str, limit: int = 1) -> list[dict]:
    """Internet Archive — faqat **CC/ochiq litsenziyali** audio yozuvlar."""
    if len(query) < 3:
        return []
    params = [("q", f"({query}) AND mediatype:(audio) AND licenseurl:(*)"),
              ("fl[]", "identifier"), ("fl[]", "licenseurl"),
              ("rows", str(max(2, limit + 1))), ("page", "1"),
              ("output", "json"), ("sort[]", "downloads desc")]
    try:
        data = _get("https://archive.org/advancedsearch.php?"
                    + urllib.parse.urlencode(params))
        ids = [d.get("identifier") for d in data["response"]["docs"]
               if d.get("identifier")]
    except Exception:
        return []

    out: list[dict] = []
    for ident in ids:
        if len(out) >= limit:
            break
        try:
            meta = _get(f"https://archive.org/metadata/{ident}")
        except Exception:
            continue
        md = meta.get("metadata") or {}
        if not md.get("licenseurl"):
            continue
        mp3 = next((f for f in (meta.get("files") or [])
                    if str(f.get("name", "")).lower().endswith(".mp3")), None)
        if not mp3:
            continue
        creator = md.get("creator") or ""
        if isinstance(creator, list):
            creator = creator[0] if creator else ""
        try:
            dur = int(float(mp3.get("length") or 0))
        except (TypeError, ValueError):
            dur = 0
        out.append({
            "kind": "full",
            "src": "Internet Archive · CC",
            "title": str(md.get("title") or mp3.get("name") or "")[:80],
            "artist": str(creator)[:60] or "Archive.org",
            "dur": dur,
            "url": f"https://archive.org/download/{ident}/"
                   + urllib.parse.quote(str(mp3.get("name"))),
            "cover": f"https://archive.org/services/img/{ident}",
            "link": f"https://archive.org/details/{ident}",
        })
    return out


def _score(item: dict, tokens: list[str]) -> int:
    """So'rov so'zlari ijrochi/nomda uchraydimi — moslik bahosi."""
    hay = f"{item.get('artist', '')} {item.get('title', '')}".lower()
    for ch in ("'", "\u2018", "\u2019", "`"):
        hay = hay.replace(ch, "")
    return sum(1 for t in tokens if t and t in hay)


def _tokens(text: str) -> list[str]:
    text = (text or "").lower()
    for ch in ("'", "\u2018", "\u2019", "`"):
        text = text.replace(ch, "")
    return [t for t in text.split() if len(t) >= 2]


def _collect(query: str, limit: int, everything: bool) -> list[dict]:
    items = deezer(query, limit) + itunes(query, 4)
    if everything:                       # to'liq treklar faqat birinchi urinishda
        items += audius(query, 2) + jamendo(query, 2) + archive(query, 1)
    return items


def search(query: str, limit: int = 5) -> list[dict]:
    """Deezer + iTunes (+ Audius/Jamendo/Archive) — moslik bo'yicha saralash.

    Agar to'liq so'rov bo'yicha mos natija kam bo'lsa, so'rov qisqartirilib
    qayta uriniladi (masalan «oq ilon oppoq ilon» → «oq ilon»).
    Mos kelmagan natijalar ko'rsatilmaydi.
    """
    query = (query or "").strip()
    if len(query) < 2:
        return []

    tokens = _tokens(query)
    longer = [t for t in tokens if len(t) >= 3]
    if longer:                           # 2 harfli bo'laklar shovqin qiladi
        tokens = longer
    words = query.split()
    variants = [query]
    for n in (2, 3):
        v = " ".join(words[:n])
        if len(words) > n and v not in variants:
            variants.append(v)

    best: list[dict] = []
    seen: set = set()
    for i, variant in enumerate(variants[:3]):
        raw = _collect(variant, limit, everything=(i == 0))
        vt = _tokens(variant)
        vt = [t for t in vt if len(t) >= 3] or vt
        scored = []
        for it in raw:
            if not it.get("title"):
                continue
            key = (it["title"].lower().strip(), it["artist"].lower().strip())
            if key in seen:
                continue
            seen.add(key)
            scored.append((max(_score(it, tokens), _score(it, vt)), it))
        scored.sort(key=lambda p: -p[0])
        good = [it for sc, it in scored if sc > 0]
        if len(good) > len(best):
            best = good
        if len(best) >= 3:
            break

    if not best:
        return []
    out = best[:limit]
    for it in best:
        if it.get("kind") == "full" and it not in out and len(out) < limit + 2:
            out.append(it)
    return out


def prepare(item: dict) -> dict:
    """Yuborishdan oldin to'liq trek havolasini aniqlaymiz (302 → CDN)."""
    if item.get("kind") == "full" and "audius" in item.get("url", ""):
        item = dict(item)
        item["url"] = _resolve(item["url"])
    return item


def label(item: dict, idx: int) -> str:
    """Tugma matni: '1. Ijrochi — Nom'."""
    tag = " · to'liq" if item.get("kind") == "full" else ""
    text = f"{idx + 1}. {item.get('artist', '')} — {item.get('title', '')}{tag}"
    return text[:64]


def pretty_dur(sec: int) -> str:
    sec = int(sec or 0)
    if sec <= 0:
        return "--:--"
    return f"{sec // 60}:{sec % 60:02d}"
