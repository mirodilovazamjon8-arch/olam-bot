"""@onesuperapp bot — Vercel serverless webhook (WSGI).

- /start → xush kelibsiz + Open App + rangli menyu
- Menyu: Boshlash | 🎮 O'yinlar | Retseptlar | Qo'llab-quvvatlash
- ONE MAFIA (modules/mafia): guruh o'yini — aiogram3 orqali.
  index.py faqat marshrutlaydi: mf:* callback va mafiya buyruqlari → aiogram.
- O'yin holati maxfiy GitHub repo'da (GH_TOKEN + STATE_REPO), tiklanadi.
- Bot API9.4: style + icon_custom_emoji_id (Premium talab — rad etsa oddiy emoji).
"""

import asyncio
import json
import logging
import os
import time
import urllib.error
import urllib.request

from . import subscription
from .config import (
    ADD_GROUP_URL,
    MAFIA_COMMANDS,
    is_menu_text,
    mafia_command,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
log = logging.getLogger("onesuperapp")

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}"

# Mini App manzili — "Boshlash" tugmasi shuni ochadi
OPEN_APP_URL = "https://olam-miniapp.vercel.app"

# Tasdiqlangan custom emoji ID lari (getCustomEmojiStickers bilan tekshirilgan)
ICON_START = "5445284980978621387"    # 🚀
ICON_MAFIA = "5891093751555694829"    # 🎭
ICON_RECIPES = "5388747006451655179"  # 🍳
ICON_SUPPORT = "6007938409857815902"  # 🎧

OPEN_APP_INLINE = [
    [
        {
            "text": "🚀 Boshlash",
            "web_app": {"url": OPEN_APP_URL},
            "style": "success",
        }
    ]
]


GROUP_HELP = (
    "🛡 <b>Guruh himoyasi</b>\n\n"
    "/guard — boshqaruv paneli (admin)\n"
    "/rules — guruh qoidalari\n"
    "/warn · /mute · /ban — javob qilib (admin)\n"
    "/captcha on|off · /setwelcome matn\n"
    "/rejalash 2h matn — rejali xabar\n\n"
    "🎭 Mafia: /mafiya · /qoidalar · /reyting"
)

GROUP_CARD = (
    "👥 <b>Guruhim</b>\n\n"
    "Botni guruhingizga qo'shing — guruh o'zi himoyalanadi:\n"
    "🛡 reklama, spam, APK va havolalar avtomatik o'chadi\n"
    "🤖 yangi a'zolarga captcha\n"
    "👋 salomlashuv · 🧹 tozalash · ⏰ rejali xabarlar\n\n"
    "Qo'shgach guruhda <b>/guard</b> yozing — boshqaruv paneli ochiladi."
)

GROUP_ADD_INLINE = [
    [{"text": "➕ Guruhga qo'shish", "url": ADD_GROUP_URL, "style": "success"}]
]


def _group_card(chat: dict) -> str:
    """Guruh ichida: himoya holati + statistika (ixcham karta)."""
    try:
        from .modules.guard import settings as gs
        from .modules.guard import store as gst
        from .modules.guard import tg as gtg

        cid = chat.get("id")
        cfg = gs.get(cid)
        st = gst.stats(cid)
        plans = len((gst.chat(cid) or {}).get("schedules") or [])
        admin_ok = gtg.bot_can_restrict(cid)
        title = gtg.esc(chat.get("title") or "guruh")
    except Exception:
        return GROUP_CARD

    on = lambda v: "✅" if v else "⛔️"      # noqa: E731
    lines = [
        f"👥 <b>{title}</b>\n",
        f"🛡 Himoya: {on(cfg['on'])} · 🔗 Havola: {on(cfg['links'])} · "
        f"📦 Fayl: {on(cfg['apk'])} · 🌊 Flood: {on(cfg['flood'])}",
        f"🤖 Captcha: {on(cfg['captcha'])} · 👋 Salom: {on(cfg['welcome_on'])} · "
        f"⏰ Reja: {plans}",
        f"📊 O'chirilgan {st.get('delete', 0)} · warn {st.get('warn', 0)} · "
        f"mute {st.get('mute', 0)} · ban {st.get('ban', 0)}",
    ]
    if not admin_ok:
        lines.append("\n⚠️ Botga <b>admin</b> huquqi kerak: xabarlarni o'chirish "
                     "+ a'zolarni cheklash.")
    lines.append("\nBoshqarish: /guard")
    return "\n".join(lines)


def _menu(icon: bool) -> dict:
    """Pastki menyu: Boshlash | 🎮 O'yinlar + Retseptlar | Qo'llab-quvvatlash."""
    if icon:
        rows = [
            [
                {
                    "text": "Boshlash",
                    "style": "success",
                    "icon_custom_emoji_id": ICON_START,
                    "web_app": {"url": OPEN_APP_URL},
                }
            ],
            [
                {
                    "text": "O'yinlar",
                    "style": "success",
                    "icon_custom_emoji_id": ICON_MAFIA,
                },
                {
                    "text": "Retseptlar",
                    "style": "success",
                    "icon_custom_emoji_id": ICON_RECIPES,
                },
            ],
            [
                {
                    "text": "Guruhim",
                    "style": "success",
                },
                {
                    "text": "Qo'llab-quvvatlash",
                    "style": "success",
                    "icon_custom_emoji_id": ICON_SUPPORT,
                },
            ],
        ]
    else:
        rows = [
            [
                {
                    "text": "🚀 Boshlash",
                    "style": "success",
                    "web_app": {"url": OPEN_APP_URL},
                }
            ],
            [
                {"text": "🎮 O'yinlar", "style": "success"},
                {"text": "🍳 Retseptlar", "style": "success"},
            ],
            [
                {"text": "🎵 Musiqa", "style": "success"},
                {"text": "👥 Guruhim", "style": "success"},
            ],
            [{"text": "🎧 Qo'llab-quvvatlash", "style": "success"}],
        ]
    return {
        "keyboard": rows,
        "resize_keyboard": True,
        "is_persistent": True,
    }


def _api(method: str, payload: dict) -> None:
    req = urllib.request.Request(
        f"{API}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10):
        pass


def _apiq(method: str, payload: dict, timeout: int = 6):
    """Telegram API — natijani qaytaradi, xato bo'lsa raise qiladi."""
    req = urllib.request.Request(
        f"{API}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8") or "{}")
    if not data.get("ok"):
        raise RuntimeError(data.get("description") or "api error")
    return data.get("result")


def send(
    chat_id,
    text: str,
    inline: list | None = None,
    menu: bool = False,
) -> None:
    """Xabar yuboradi. menu=True — rangli menyu ilova qilinadi."""
    if menu:
        variants = [_menu(True), _menu(False)]
    elif inline is not None:
        variants = [{"inline_keyboard": inline}]
    else:
        variants = [None]

    # HTML birinchi, keyin oddiy matn (teglar noto'g'ri bo'lsa ham xabar ketadi)
    for markup in variants:
        for mode in ("HTML", None):
            payload = {"chat_id": chat_id, "text": text}
            if mode:
                payload["parse_mode"] = mode
            if markup is not None:
                payload["reply_markup"] = json.dumps(markup)
            try:
                _api("sendMessage", payload)
                return
            except Exception:
                continue


def _esc(text) -> str:
    return (str(text or "").replace("&", "&amp;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def welcome(chat_id, first: str = "do'st") -> None:
    """Xush kelibsiz xabari + ilova tugmasi + rangli menyu."""
    # Bitta ixcham xabar: salom + menyu (ikki xabar spam ko'rinardi)
    send(
        chat_id,
        f"Assalomu alaykum, {_esc(first)}! 👋\n\n"
        "ONE SUPER APP — o'yinlar, retseptlar va foydali imkoniyatlar bir joyda.",
        menu=True,
    )


def _btn(text: str, label: str) -> bool:
    """Tugma matnini tekshiradi (ikonkali va oddiy variantlarda)."""
    t = text.strip()
    return t == label or t.endswith(" " + label)


# =========================================================================
# ONE MAFIA — aiogramga uzatish (mf:* callback va mafiya buyruqlari)
# =========================================================================

def _feed(update: dict) -> None:
    try:
        from .modules.mafia import handlers as mh

        asyncio.run(mh.feed_update(update))
    except Exception:
        log.exception("mafia feed failed")


async def _diag_async() -> dict:
    """Feed pipeline'ini qadam-baqadam sinaydi (yuborishlarsiz)."""
    from .modules.mafia import handlers as mh

    r: dict = {}
    try:
        import aiogram
        r["aiogram"] = aiogram.__version__
    except Exception as e:
        r["aiogram"] = f"ERR {type(e).__name__}: {e}"
        return r
    try:
        from aiogram import Bot
        from aiogram.types import Update

        bot = Bot(mh.TOKEN)
        r["bot"] = "OK"
    except Exception as e:
        r["bot"] = f"{type(e).__name__}: {e}"
        return r
    try:
        u = Update.model_validate({
            "update_id": 1,
            "message": {
                "message_id": 1, "date": 1,
                "chat": {"id": 1, "type": "private"},
                "from": {"id": 1, "is_bot": False, "first_name": "D"},
                "text": "/diag_nonexistent",
            },
        })
        r["validate"] = "OK"
    except Exception as e:
        r["validate"] = f"{type(e).__name__}: {e}"
        await bot.session.close()
        return r
    try:
        await bot.set_my_commands(mh._commands())
        r["commands"] = "OK"
    except Exception as e:
        r["commands"] = f"{type(e).__name__}: {e}"
    try:
        dp = mh._dispatcher()
        r["dispatcher"] = "OK"
    except Exception as e:
        r["dispatcher"] = f"{type(e).__name__}: {e}"
        await bot.session.close()
        return r
    try:
        await dp.feed_update(bot, u)
        r["feed"] = "OK"
    except Exception as e:
        r["feed"] = f"{type(e).__name__}: {e}"
    try:
        await bot.session.close()
    except Exception:
        pass
    return r


def _music_info() -> dict:
    """Musiqa moduli holati (GET / uchun)."""
    try:
        from .modules.music import handlers as music

        return {"ok": True, **music.debug_state()}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def _guard_info() -> dict:
    """GUARD moduli yuklanganini tekshirish uchun (GET /)."""
    try:
        from .modules.guard import store as gstore

        return {
            "ok": True,
            "state_repo": gstore._remote_ready(),
            "groups": len(gstore.known_chats()),
            "features": ["links", "apk", "flood", "repeat", "badwords",
                         "warn", "mute", "ban", "panel", "log", "stats",
                         "captcha", "welcome", "goodbye", "schedule"],
        }
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def tick(force: bool = False) -> dict:
    """Vaqt bo'yicha ilgari surish — har yangilanishda va /tick da chaqiriladi.

    GUARD: captcha muddati tugagan a'zolarni chiqaradi + rejali xabarlarni yuboradi.
    MAFIA: o'yin fazalarini (tun/kun/ovoz) ilgari suradi.
    """
    out: dict = {}
    try:
        from .modules.guard import handlers as guard

        out["guard"] = guard.tick(force=force)
    except Exception:
        log.exception("guard tick failed")

    try:
        from .modules.mafia import database as mdb

        data = mdb.load_games(fresh=False)
    except Exception as e:
        out.update(ok=False, error=str(e)[:100])
        return out
    if not data.get("games"):
        out.update(ok=True, games=0)
        return out
    try:
        from .modules.mafia import handlers as mh

        out.update(asyncio.run(mh.tick_async(data)))
    except Exception as e:
        log.exception("tick failed")
        out.update(ok=False, error=str(e)[:100], games=len(data.get("games") or {}))
    return out


# =========================================================================
# Yangi xabarlarni qayta ishlash
# =========================================================================

def handle(update: dict) -> None:
    # Har qanday yangilanishda timeoutlarni ilgari surish (avtomatik tick)
    try:
        tick()
    except Exception:
        pass

    # ---- GUARD: guruh/kanal himoyasi (spam, warn/mute/ban, panel, jurnal) ----
    try:
        from .modules.guard import handlers as guard

        if guard.handle_update(update):
            return
    except Exception:
        log.exception("guard failed")

    # ---- Callback: 🎵 musiqa tugmalari ----
    cb = update.get("callback_query")
    if cb:
        data = str(cb.get("data") or "")
        if data.startswith("mu:"):
            try:
                from .modules.music import handlers as music

                music.handle_callback(cb)
            except Exception:
                log.exception("music callback failed")
            return

    # ---- Callback: ONE MAFIA tugmalari → aiogram ----
    cb = update.get("callback_query")
    if cb:
        data = str(cb.get("data") or "")
        if data == subscription.CHECK_CB:
            # ✅ Tekshirish — obuna bo'lgach shu yerda ochiladi
            subscription.answer_callback(cb)
            ok, _ = subscription.check_member((cb.get("from") or {}).get("id"))
            if ok:
                chat_id = ((cb.get("message") or {}).get("chat") or {}).get("id")
                first = (cb.get("from") or {}).get("first_name") or "do'st"
                if chat_id:
                    welcome(chat_id, first)
            return
        if data.startswith("mf:"):
            _feed(update)
        return

    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    ctype = chat.get("type") or "private"
    text = (msg.get("text") or "").strip()

    # ---- 🎙 Ovozli xabar → «Shazam» (faqat shaxsiy chatda) ----
    if chat_id and ctype == "private" and (msg.get("voice") or msg.get("audio")):
        try:
            from .modules.music import handlers as music

            if music.handle_voice(msg, chat):
                return
        except Exception:
            log.exception("music voice failed")

    if not chat_id or not text:
        return
    first = (msg.get("from") or {}).get("first_name") or "do'st"
    uid = (msg.get("from") or {}).get("id")

    # ---- Majburiy obuna (@Oneapp_news) — faqat shaxsiy chatda ----
    if ctype == "private":
        ok, why = subscription.check_member(uid)
        if not ok:
            subscription.send_gate(chat_id, first)
            return

    # ---- Mafiyaga tegishli buyruq → aiogram (/start va /help emas) ----
    if mafia_command(text):
        _feed(update)
        return

    # ---- 🎮 O'yinlar menyusi matnlari → aiogram karta ----
    if is_menu_text(text):
        _feed(update)
        return

    # ---- Guruh: faqat /start va /help (qolganlar jim — spam yo'q) ----
    if ctype in ("group", "supergroup"):
        if _btn(text, "Guruhim"):
            send(chat_id, _group_card(chat))
            return
        if text.startswith("/"):
            base = text.split()[0].split("@")[0]
            # /start — jim (guruhga qo'shilganda hech narsa chiqmasin)
            if base == "/help":
                send(chat_id, GROUP_HELP)
        return

    # ---- /gate — egasi darvoza ko'rinishini sinab ko'radi ----
    if text.startswith("/gate") and uid in subscription.OWNER_IDS:
        subscription.send_gate(chat_id, first)
        return

    # ---- 🎵 Musiqa (faqat pastki tugma yoki /musiqa orqali) ----
    if _btn(text, "Musiqa"):
        try:
            from .modules.music import handlers as music

            music.start(chat_id, uid)
        except Exception:
            log.exception("music start failed")
        return

    if text.startswith("/musiqa"):
        try:
            from .modules.music import handlers as music

            arg = text[7:].strip()
            if arg:
                music.handle_text(chat_id, uid, arg)
            else:
                music.start(chat_id, uid)
        except Exception:
            log.exception("music command failed")
        return

    # ---- 👥 Guruhim (shaxsiy chat) — bot qo'shilgan guruhlar ro'yxati ----
    if _btn(text, "Guruhim"):
        try:
            from .modules.guard import handlers as guard

            title, kb = guard.groups_card(uid)
            send(chat_id, title, inline=kb)
        except Exception:
            log.exception("groups card failed")
            send(chat_id, GROUP_CARD, inline=GROUP_ADD_INLINE)
        return

    # ---- /start va "Boshlash" ----
    if text.startswith("/start") or _btn(text, "Boshlash"):
        welcome(chat_id, first)
        return

    # ---- Retseptlar ----
    if _btn(text, "Retseptlar"):
        send(
            chat_id,
            "🍳 Retseptlar mini-app'da!\n\n"
            "O'zbek taomlari va xalqaro retseptlar — barchasi bitta "
            "joyda. Boshlash tugmasini bosing 👇",
            inline=OPEN_APP_INLINE,
        )
        return

    # ---- Qo'llab-quvvatlash ----
    if _btn(text, "Qo'llab-quvvatlash"):
        send(
            chat_id,
            "💬 Qo'llab-quvvatlash\n\n"
            "Savol va murojaatlaringizni shu yerga yozing — "
            "tez javob beramiz! 😊",
        )
        return

    # ---- /help va eski tugmalar ----
    if text.startswith("/help") or _btn(text, "ℹ️ Yordam"):
        send(
            chat_id,
            "Buyruqlar:\n"
            "/start — botni boshlash\n"
            "/help — bu yordam\n"
            "/menu — 🎮 O'yinlar menyusi\n"
            "/mafiya — guruhda ONE MAFIA o'yini\n"
            "/guard — guruh himoyasi paneli\n"
            "🎵 Pastki «Musiqa» tugmasi — qo'shiq qidiruvi\n"
            "/qoidalar — o'yin qoidalari\n"
            "/reyting — TOP10\n"
            "/profil — shaxsiy statistika\n\n"
            "Menyu tugmalari: Boshlash, O'yinlar, Retseptlar, "
            "Guruhim, Qo'llab-quvvatlash",
            menu=True,
        )
        return
    if _btn(text, "🏠 Menyu"):
        send(chat_id, "👇 Menyu:", menu=True)
        return

    # ---- 🎵 «Musiqa» tugmasidan keyin yozilgan matn ----
    if ctype == "private" and len(text) >= 2 and not text.startswith("/"):
        try:
            from .modules.music import handlers as music

            if music.pending(uid):
                music.clear(uid)
                if music.handle_text(chat_id, uid, text):
                    return
        except Exception:
            log.exception("music search failed")

    send(chat_id, "Buyruqni bilmadim. /start yoki /help yozing.")


# =========================================================================
# WSGI — Vercel Python runtime shuni yuklaydi
# =========================================================================

def _reply(start_response, status: str, body: bytes) -> list:
    start_response(
        status,
        [
            ("Content-Type", "application/json"),
            ("Content-Length", str(len(body))),
        ],
    )
    return [body]


def app(environ, start_response):
    """WSGI ilova — Vercel Python runtime shuni yuklaydi."""
    method = (environ.get("REQUEST_METHOD") or "GET").upper()
    path = environ.get("PATH_INFO") or "/"

    if method == "GET":
        if path == "/tick":
            body = json.dumps(tick(force=True)).encode("utf-8")
            return _reply(start_response, "200 OK", body)
        if path == "/sub":
            body = json.dumps(subscription.info(), ensure_ascii=False).encode("utf-8")
            return _reply(start_response, "200 OK", body)
        if path == "/diag":
            try:
                res = asyncio.run(_diag_async())
            except Exception as e:
                res = {"fatal": f"{type(e).__name__}: {e}"}
            body = json.dumps(res).encode("utf-8")
            return _reply(start_response, "200 OK", body)
        body = json.dumps(
            {
                "status": "ok",
                "service": "onesuperapp-bot",
                "token_set": bool(TOKEN),
                "sub_channel": subscription.CHANNEL,
                "sub_bot_admin": subscription.bot_is_admin(),
                "gate_ui": subscription.ui_preview(),
                "guard": _guard_info(),
                "music": _music_info(),
            }
        ).encode("utf-8")
        return _reply(start_response, "200 OK", body)

    if method == "POST":
        if path == "/tick":
            body = json.dumps(tick(force=True)).encode("utf-8")
            return _reply(start_response, "200 OK", body)
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
        except (TypeError, ValueError):
            length = 0
        stream = environ.get("wsgi.input")
        raw = stream.read(length) if stream is not None and length > 0 else b""

        try:
            text = raw.decode("utf-8", "replace").strip()
            update = json.loads(text) if text else {}
            if update:
                handle(update)
        except Exception:
            pass  # har doim 200 — Telegram qayta yubormasin

        return _reply(start_response, "200 OK", b'{"ok": true}')

    return _reply(start_response, "405 Method Not Allowed", b"method not allowed")
