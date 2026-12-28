"""GLB qabul qiluvchi: botga (yoki bot admin bo'lgan kanalga) yuborilgan
`.glb` / `.zip` faylni olib, GitHub repo'ga commit qiladi.

Natija: `racing/models/cobalt.glb` yangilanadi → Vercel avtomatik deploy qiladi
va o'yin haqiqiy modelni yuklaydi.

Ruxsat: faqat ADMIN_IDS (bot egasi) yoki bot admin bo'lgan kanal posti.
Hajm: Telegram Bot API orqali yuklab olish chegarasi — 20 MB.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import urllib.error
import urllib.request
import zipfile

from ... import config
from ..guard import tg

log = logging.getLogger("onesuperapp.upload")

REPO = os.environ.get("MODEL_REPO", "mirodilovazamjon8-arch/olam-miniapp").strip()
PATH = os.environ.get("MODEL_PATH", "racing/models/cobalt.glb").strip()
BRANCH = os.environ.get("MODEL_BRANCH", "main").strip()
MAX_BYTES = 20 * 1024 * 1024           # Telegram getFile chegarasi (document)
MAX_URL_BYTES = 120 * 1024 * 1024       # havola orqali yuklab olish chegarasi
OK_EXT = (".glb", ".gltf", ".zip")
CARS_JSON = os.environ.get("CARS_JSON", "racing/models/cars.json").strip()

__all__ = ["handle_document", "put_file", "slugify", "register_car", "REPO", "PATH"]


CYR = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
       "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
       "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
       "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu",
       "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h"}


def slugify(name: str) -> str:
    """'Chevrolet Cobalt.glb' → 'chevrolet-cobalt'."""
    base = str(name or "").rsplit("/", 1)[-1]
    for ext in (".glb", ".gltf", ".zip"):
        if base.lower().endswith(ext):
            base = base[: -len(ext)]
            break
    base = "".join(CYR.get(ch.lower(), ch) for ch in base)
    out = "".join(ch.lower() if ch.isascii() and ch.isalnum() else "-" for ch in base)
    out = "-".join(part for part in out.split("-") if part)
    return out[:40] or "car"


def _get_json(path: str) -> dict:
    url = f"https://api.github.com/repos/{REPO}/contents/{path}?ref={BRANCH}"
    try:
        res = _api(url)
        return json.loads(base64.b64decode(res.get("content") or "").decode("utf-8"))
    except Exception:
        return {}


def register_car(slug: str, label: str, size: int, length: float | None = None) -> dict:
    """cars.json katalogini yangilaydi (garaj ro'yxati)."""
    catalog = _get_json(CARS_JSON) or {"cars": []}
    cars = [c for c in catalog.get("cars", []) if c.get("id") != slug]
    entry = {"id": slug, "name": label, "file": f"models/{slug}.glb",
             "size": size, "len": length or 4.48}
    cars.insert(0, entry)
    catalog["cars"] = cars[:24]
    put_file(json.dumps(catalog, ensure_ascii=False, indent=1).encode(),
             f"garage: {label} ({slug})", path=CARS_JSON)
    return catalog


# ---------------------------------------------------------------------------
# GitHub Contents API
# ---------------------------------------------------------------------------
def _api(url: str, method: str = "GET", payload: dict | None = None):
    data = json.dumps(payload).encode() if payload else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {config.GH_TOKEN}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "onesuperapp-bot",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode("utf-8", "replace")
        return json.loads(body) if body else {}


def _sha_of(path: str) -> str | None:
    url = f"https://api.github.com/repos/{REPO}/contents/{path}?ref={BRANCH}"
    try:
        return (_api(url) or {}).get("sha")
    except Exception:
        return None


def put_file(data: bytes, message: str, path: str | None = None) -> dict:
    """Faylni repo'ga yozadi (mavjud bo'lsa yangilaydi)."""
    path = path or PATH
    if not config.GH_TOKEN:
        raise RuntimeError("GH_TOKEN sozlanmagan")
    payload = {
        "message": message,
        "content": base64.b64encode(data).decode("ascii"),
        "branch": BRANCH,
    }
    sha = _sha_of(path)
    if sha:
        payload["sha"] = sha
    return _api(f"https://api.github.com/repos/{REPO}/contents/{path}",
                method="PUT", payload=payload)


# ---------------------------------------------------------------------------
# Telegram faylini yuklab olish
# ---------------------------------------------------------------------------
def _download(file_id: str) -> bytes:
    ok, res = tg.call("getFile", file_id=file_id)
    if not ok or not isinstance(res, dict) or not res.get("file_path"):
        return b""
    url = f"https://api.telegram.org/file/bot{config.TOKEN}/{res['file_path']}"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.read()
    except Exception:
        return b""


def _unzip_glb(data: bytes) -> bytes | None:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except Exception:
        return None
    for name in zf.namelist():
        if name.lower().endswith(".glb"):
            return zf.read(name)
    return None


def _allowed(msg: dict, ctype: str) -> bool:
    if ctype == "channel":
        return True                        # bot admin bo'lgan kanal posti
    uid = (msg.get("from") or {}).get("id")
    return bool(uid) and int(uid) in config.ADMIN_IDS


def handle_document(msg: dict, chat: dict) -> bool:
    """True — xabar qayta ishlanib, javob berildi."""
    doc = msg.get("document")
    if not doc:
        return False
    chat_id = chat.get("id")
    ctype = chat.get("type") or "private"
    if not _allowed(msg, ctype):
        return False

    name = str(doc.get("file_name") or "").lower()
    size = int(doc.get("file_size") or 0)
    if not name.endswith(OK_EXT):
        return False

    if size > MAX_BYTES:
        tg.send(chat_id,
                f"⚠️ Fayl juda katta: {size / 1048576:.1f} MB.\n"
                f"Telegram bot orqali {MAX_BYTES // 1048576} MB gacha olinadi "
                f"(bu Telegram cheklovi).\n\n"
                "<b>Katta fayl uchun yechim — havola:</b>\n"
                "1) faylni <code>catbox.moe</code> yoki <code>0x0.st</code> ga yuklang "
                "(telefonda ham 1 daqiqa);\n"
                "2) shu chatga havolani tashlang — men o‘zim yuklab olib, garajga qo‘shaman "
                f"({MAX_URL_BYTES // 1048576} MB gacha).")
        return True

    tg.send(chat_id, f"⏳ Qabul qilindi: <b>{tg.esc(name)}</b> "
                     f"({size / 1048576:.1f} MB). Garajga saqlanmoqda…\n"
                     "<i>Qolgan mashinalarni ham ketma-ket yuborishingiz mumkin.</i>")

    data = _download(doc.get("file_id"))
    if not data:
        tg.send(chat_id, "⚠️ Faylni yuklab ololmadim (Telegram limiti yoki tarmoq). "
                         "Qaytadan yuboring.")
        return True

    if name.endswith(".zip"):
        inner = _unzip_glb(data)
        if not inner:
            tg.send(chat_id, "⚠️ ZIP ichida .glb fayl topilmadi.")
            return True
        data = inner

    slug = slugify(name)
    path = f"racing/models/{slug}.glb"
    label = " ".join(w.capitalize() for w in slug.replace("-", " ").split())

    try:
        res = put_file(data, f"model: {name} (bot orqali yuklandi)", path=path)
    except Exception as e:
        log.exception("model upload failed")
        tg.send(chat_id, f"⚠️ GitHub'ga saqlanmadi: <code>{tg.esc(type(e).__name__)}: "
                         f"{tg.esc(str(e))[:160]}</code>")
        return True

    commit = ((res.get("commit") or {}).get("sha") or "")[:7]
    total = 0
    try:
        catalog = register_car(slug, label, len(data))
        total = len(catalog.get("cars") or [])
    except Exception:
        log.exception("cars.json yangilanmadi")

    tg.send(chat_id,
            f"✅ <b>{tg.esc(label)}</b> garajga qo'shildi\n\n"
            f"📁 <code>{tg.esc(path)}</code>\n"
            f"📦 {len(data) / 1048576:.1f} MB · commit <code>{commit or '—'}</code>\n"
            f"🚗 Garajda: <b>{total}</b> ta mashina\n\n"
            "Vercel 1–2 daqiqada yangilanadi — o'yindagi garajdan tanlab olasiz.")
    return True


# ---------------------------------------------------------------------------
# Havola orqali import (>20 MB fayllar uchun)
# ---------------------------------------------------------------------------
URL_RE = re.compile(r"https?://\S+", re.I)


def _download_url(url: str) -> tuple[bytes, str]:
    """Havoladan faylni yuklab oladi (oqim bilan, hajm chegarasi bilan)."""
    req = urllib.request.Request(url, headers={"User-Agent": "onesuperapp-bot"})
    buf = bytearray()
    with urllib.request.urlopen(req, timeout=60) as r:
        name = url.rsplit("/", 1)[-1].split("?")[0] or "model.glb"
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > MAX_URL_BYTES:
                raise ValueError("file too large")
    return bytes(buf), name


def handle_url(text: str, chat_id: int, uid: int) -> bool:
    """Xabar ichidagi havolani yuklab, garajga qo'shadi."""
    if not uid or int(uid) not in config.ADMIN_IDS:
        return False
    m = URL_RE.search(text or "")
    if not m:
        return False
    url = m.group(0).rstrip(".,)")
    low = url.lower()
    if not any(k in low for k in (".glb", ".gltf", ".zip", "catbox.moe", "0x0.st",
                                  "file.io", "tmpfiles.org", "raw.githubusercontent")):
        return False

    tg.send(chat_id, f"⏳ Havoladan yuklanmoqda…\n<code>{tg.esc(url[:90])}</code>")
    try:
        data, name = _download_url(url)
    except Exception as e:
        tg.send(chat_id, f"⚠️ Havoladan yuklab bo‘lmadi: <code>{tg.esc(str(e))[:120]}</code>")
        return True

    if len(data) < 64:
        tg.send(chat_id, "⚠️ Fayl bo‘sh yoki noto‘g‘ri havola.")
        return True

    # formatni aniqlash
    if data[:4] == b"glTF":
        name = (name if name.lower().endswith(".glb") else "model.glb")
    elif data[:2] == b"PK":
        inner = _unzip_glb(data)
        if not inner:
            tg.send(chat_id, "⚠️ ZIP ichida .glb topilmadi (havola HTML sahifa bo‘lishi mumkin).")
            return True
        data = inner
        name = "model.glb"
    else:
        tg.send(chat_id, "⚠️ Bu GLB fayl emas (havola yuklab olish sahifasi bo‘lishi mumkin). "
                         "To‘g‘ridan-to‘g‘ri fayl havolasini yuboring.")
        return True

    slug = slugify(name if name.lower() != "model.glb" else "model")
    path = f"racing/models/{slug}.glb"
    label = " ".join(w.capitalize() for w in slug.replace("-", " ").split())
    try:
        res = put_file(data, f"model: {name} (havoladan)", path=path)
    except Exception as e:
        tg.send(chat_id, f"⚠️ GitHub'ga saqlanmadi: <code>{tg.esc(str(e))[:140]}</code>")
        return True

    total = 0
    try:
        catalog = register_car(slug, label, len(data))
        total = len(catalog.get("cars") or [])
    except Exception:
        log.exception("cars.json yangilanmadi")

    commit = ((res.get("commit") or {}).get("sha") or "")[:7]
    tg.send(chat_id,
            f"✅ <b>{tg.esc(label)}</b> garajga qo‘shildi\n\n"
            f"📁 <code>{tg.esc(path)}</code>\n"
            f"📦 {len(data) / 1048576:.1f} MB · commit <code>{commit or '—'}</code>\n"
            f"🚗 Garajda: <b>{total}</b> ta mashina\n\n"
            "Vercel 1–2 daqiqada yangilanadi.")
    return True


def info() -> dict:
    return {"repo": REPO, "path": PATH, "token": bool(config.GH_TOKEN)}
