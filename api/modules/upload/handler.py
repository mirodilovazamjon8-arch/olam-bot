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
import urllib.error
import urllib.request
import zipfile

from ... import config
from ..guard import tg

log = logging.getLogger("onesuperapp.upload")

REPO = os.environ.get("MODEL_REPO", "mirodilovazamjon8-arch/olam-miniapp").strip()
PATH = os.environ.get("MODEL_PATH", "racing/models/cobalt.glb").strip()
BRANCH = os.environ.get("MODEL_BRANCH", "main").strip()
MAX_BYTES = 20 * 1024 * 1024           # Telegram getFile chegarasi
OK_EXT = (".glb", ".gltf", ".zip")

__all__ = ["handle_document", "put_file", "REPO", "PATH"]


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
                f"Telegram bot orqali {MAX_BYTES // 1048576} MB gacha yuklab olinadi.\n"
                "Yechim: modelni Draco bilan siqib qayta eksport qiling "
                "yoki ZIP qilib kichraytiring.")
        return True

    tg.send(chat_id, f"⏳ Qabul qilindi: <b>{tg.esc(name)}</b> "
                     f"({size / 1048576:.1f} MB). Saqlanmoqda…")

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

    try:
        res = put_file(data, f"model: {name} (bot orqali yuklandi)")
    except Exception as e:
        log.exception("model upload failed")
        tg.send(chat_id, f"⚠️ GitHub'ga saqlanmadi: <code>{tg.esc(type(e).__name__)}: "
                         f"{tg.esc(str(e))[:160]}</code>")
        return True

    commit = ((res.get("commit") or {}).get("sha") or "")[:7]
    tg.send(chat_id,
            "✅ <b>Model saqlandi</b>\n\n"
            f"📁 <code>{tg.esc(PATH)}</code>\n"
            f"📦 {len(data) / 1048576:.1f} MB · commit <code>{commit or '—'}</code>\n"
            f"🔗 https://github.com/{REPO}/blob/{BRANCH}/{PATH}\n\n"
            "Vercel 1–2 daqiqada yangilanadi, keyin o'yin haqiqiy modelni yuklaydi.")
    return True


def info() -> dict:
    return {"repo": REPO, "path": PATH, "token": bool(config.GH_TOKEN)}
