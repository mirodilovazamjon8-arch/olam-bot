"""MUSIQA — bot qatlami: matn → qidiruv, ovozli xabar → «Shazam».

Matn (shaxsiy chatda): har qanday matn — qo'shiqchi yoki qo'shiq nomi.
Ovozli xabar / audio: qo'shiqni aniqlash (AUDD_TOKEN bo'lsa).
"""

from __future__ import annotations

import logging
import os
import time
import urllib.parse
import urllib.request

from ..guard import store, tg
from . import recognize, search

log = logging.getLogger("onesuperapp.music")

MAX_ITEMS = 6
TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()

HINT = (
    "🎵 <b>Musiqa</b>\n\n"
    "Qo'shiqchi yoki qo'shiq nomini yozing — topib beraman.\n"
    "Masalan: <code>Sevara Nazarxon</code> yoki <code>Shape of You</code>\n\n"
    "🎙 Ovozli xabar yuborsangiz — qo'shiqni aniqlayman (Shazam)."
)

NO_KEY = (
    "🎙 <b>Shazam</b>\n\n"
    "Ovozli xabardan qo'shiqni aniqlash hozircha o'chirilgan.\n"
    "Yoqish uchun administrator <code>AUDD_TOKEN</code> ni qo'shishi kerak "
    "(audd.io — bepul sinov tokeni)."
)


AWAIT_TTL = 600          # 10 daqiqa


def start(chat_id, uid) -> None:
    """🎵 Musiqa tugmasi — qidiruvni kutish rejimi."""
    store.user_set(uid, music_await=int(time.time()))
    tg.send(chat_id, HINT)


def pending(uid) -> bool:
    ts = int(store.user_state(uid).get("music_await") or 0)
    return bool(ts) and (time.time() - ts) < AWAIT_TTL


def clear(uid) -> None:
    store.user_set(uid, music_await=0)


def _slim(it: dict) -> dict:
    """Holatga saqlanadigan minimal maydonlar."""
    return {k: it.get(k) for k in ("kind", "src", "title", "artist", "dur",
                                   "url", "cover", "link")}


def yt_link(query: str) -> str:
    """YouTube Music'da qonuniy to'liq tinglash havolasi."""
    return ("https://music.youtube.com/search?q="
            + urllib.parse.quote(query[:80]))


# --------------------------------------------------------------------------
# Matn → qidiruv
# --------------------------------------------------------------------------
def handle_text(chat_id, uid, text: str) -> bool:
    """Matn bo'yicha qidiradi. True — javob berildi."""
    query = (text or "").strip()
    if len(query) < 2 or query.startswith("/"):
        return False
    items = search.search(query, 5)
    if not items:
        tg.send(chat_id,
                f"😔 <b>{tg.esc(query)}</b> bo'yicha hech narsa topilmadi.\n"
                "Boshqacha yozib ko'ring (ijrochi + qo'shiq nomi).")
        return True

    store.user_set(uid, res=[_slim(it) for it in items[:MAX_ITEMS]])

    lines = [f"🎵 <b>{tg.esc(query)}</b> — natijalar\n"]
    kb = []
    for i, it in enumerate(items[:MAX_ITEMS]):
        mark = "🎧" if it["kind"] == "full" else "▶️"
        src = f" · <i>{tg.esc(it['src'])}</i>" if it.get("src") else ""
        lines.append(f"{mark} {i + 1}. {tg.esc(it['artist'])} — "
                     f"{tg.esc(it['title'])} "
                     f"<i>({search.pretty_dur(it['dur'])})</i>{src}")
        kb.append([{"text": search.label(it, i), "callback_data": f"mu:{i}"}])
    kb.append([{"text": "🎧 To'liq versiya (YouTube Music)",
                "url": yt_link(query)}])
    lines.append("\nPastdagi tugmani bosing — audio yuboriladi.")
    tg.send(chat_id, "\n".join(lines), inline=kb)
    return True


def handle_callback(cb: dict) -> None:
    """mu:<indeks> — tanlangan qo'shiqni yuboradi."""
    data = str(cb.get("data") or "")
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    uid = (cb.get("from") or {}).get("id")
    try:
        idx = int(data.split(":", 1)[1])
    except (IndexError, ValueError):
        return
    items = store.user_state(uid).get("res") or []
    if idx < 0 or idx >= len(items):
        tg.answer(cb.get("id"), "Eskirgan tugma — qaytadan qidiring.", alert=True)
        return
    item = items[idx]
    tg.answer(cb.get("id"), "⏳ Yuborilmoqda…")

    full = search.prepare(item)
    caption = f"🎵 <b>{tg.esc(full['artist'])} — {tg.esc(full['title'])}</b>"
    if full.get("kind") == "preview":
        caption += "\n<i>30 sekundlik preview (litsenziyalangan)</i>"
    if full.get("src"):
        caption += f"\n<i>To'liq trek · {tg.esc(full['src'])}</i>"
    kb = [[{"text": "🎧 To'liq tinglash",
            "url": yt_link(f"{full.get('artist', '')} {full.get('title', '')}")}]]
    if full.get("link"):
        kb[0].append({"text": "🔗 Manba", "url": full["link"]})
    ok, err = tg.send_audio(chat_id, full["url"], title=full.get("title") or "",
                            performer=full.get("artist") or "",
                            duration=full.get("dur") or None,
                            caption=caption, inline=kb)
    if not ok:
        tg.send(chat_id, f"⚠️ Audio yuborilmadi: {tg.esc(err)}")


# --------------------------------------------------------------------------
# Ovozli xabar → Shazam
# --------------------------------------------------------------------------
def _download(file_id: str) -> bytes:
    """Telegram'dan faylni yuklab oladi (getFile → file_url)."""
    ok, res = tg.call("getFile", file_id=file_id)
    if not ok or not isinstance(res, dict):
        return b""
    path = res.get("file_path")
    if not path or not TOKEN:
        return b""
    url = f"https://api.telegram.org/file/bot{TOKEN}/{path}"
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.read()
    except Exception:
        return b""


def handle_voice(msg: dict, chat: dict) -> bool:
    """Ovozli xabar / audio → qo'shiqni aniqlash."""
    media = msg.get("voice") or msg.get("audio") or msg.get("video_note")
    if not media:
        return False
    chat_id = chat.get("id")
    if not recognize.enabled():
        tg.send(chat_id, NO_KEY)
        return True

    tg.send(chat_id, "🎙 Tinglayapman…")
    data = _download(media.get("file_id"))
    if not data:
        tg.send(chat_id, "⚠️ Ovozli xabarni yuklab ololmadim. Qaytadan yuboring.")
        return True

    found = recognize.from_bytes(data)
    if not found:
        tg.send(chat_id,
                "😔 Qo'shiqni aniqlay olmadim.\n\n"
                "Ovozni qo'shiqning o'rtasidan 10–15 sekund yozib ko'ring "
                "(shovqinsiz joyda yaxshiroq ishlaydi).")
        return True

    query = f"{found['artist']} {found['title']}".strip()
    items = search.search(query, 3)
    text = (f"🎙 <b>Topildi</b>\n\n"
            f"🎵 <b>{tg.esc(found['artist'])} — {tg.esc(found['title'])}</b>")
    if found.get("album"):
        text += f"\n💿 {tg.esc(found['album'])}"
    if not items:
        tg.send(chat_id, text + "\n\n<i>Audio nusxasi topilmadi.</i>")
        return True

    store.user_set((msg.get("from") or {}).get("id"),
                   res=[_slim(it) for it in items[:MAX_ITEMS]])
    kb = [[{"text": search.label(it, i), "callback_data": f"mu:{i}"}]
          for i, it in enumerate(items[:MAX_ITEMS])]
    tg.send(chat_id, text + "\n\nPastdagi tugma bilan tinglang 👇", inline=kb)
    return True


def debug_state() -> dict:
    """GET / da ko'rinadi."""
    return {"shazam": recognize.enabled()}
