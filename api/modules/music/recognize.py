"""MUSIQA — «Shazam»: ovozli xabardan qo'shiqni aniqlash.

Ovoz yozuvi (ogg/opus) to'g'ridan-to'g'ri AudD API'ga yuboriladi — ffmpeg
kerak emas, shuning uchun Vercel'da ham ishlaydi.

Kalit: muhit o'zgaruvchisi **AUDD_TOKEN** (audd.io — bepul sinov tokeni bor).
Kalit bo'lmasa — funksiya o'chirilgan deb xabar beriladi.
"""

from __future__ import annotations

import json
import os
import urllib.request
import uuid

API = "https://api.audd.io/"
TIMEOUT = 25


def token() -> str:
    return (os.environ.get("AUDD_TOKEN") or "").strip()


def enabled() -> bool:
    return bool(token())


def _multipart(fields: dict, file_name: str, data: bytes) -> tuple[bytes, str]:
    boundary = "----one" + uuid.uuid4().hex
    parts: list[bytes] = []
    for key, val in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"'
            f"\r\n\r\n{val}\r\n".encode("utf-8")
        )
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file";'
        f' filename="{file_name}"\r\nContent-Type: application/octet-stream'
        f"\r\n\r\n".encode("utf-8") + data + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def from_bytes(data: bytes, file_name: str = "voice.oga") -> dict | None:
    """Qo'shiqni aniqlaydi. Topilsa: {title, artist, album, link}."""
    if not token() or not data:
        return None
    body, ctype = _multipart(
        {"api_token": token(), "return": "apple_music,spotify,deezer"}, file_name, data
    )
    req = urllib.request.Request(
        API, data=body, headers={"Content-Type": ctype,
                                 "User-Agent": "onesuperapp-bot"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            payload = json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None

    res = payload.get("result")
    if not res:
        return None
    apple = res.get("apple_music") or {}
    out = {
        "title": res.get("title") or apple.get("name") or "",
        "artist": res.get("artist") or apple.get("artistName") or "",
        "album": res.get("album") or apple.get("albumName") or "",
        "link": res.get("song_link") or "",
    }
    return out if out["title"] else None
