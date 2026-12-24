"""@onesuperapp bot — Vercel serverless webhook (WSGI).

- /start → xush kelibsiz xabari + Open App (mini app) + rangli menyu
- Tugmalar: Boshlash, Mafia, Retseptlar, Qo'llab-quvvatlash
- Bot API 9.4: style (success=yo'shil) + icon_custom_emoji_id (animatsiyali emoji)
  Ikonkalar Premium talab qiladi — Telegram rad etsa, oddiy emoji ga tushadi.
"""

import json
import os
import urllib.request

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}"

# Mini App manzili — "Open App" tugmasi shuni ochadi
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


def _menu(icon: bool) -> dict:
    """Pastki menyu:1-uzun Boshlash, keyin Mafia|Retseptlar, Qo'llab-quvvatlash."""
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
                    "text": "Mafia",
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
                    "text": "Qo'llab-quvvatlash",
                    "style": "success",
                    "icon_custom_emoji_id": ICON_SUPPORT,
                }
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
                {"text": "🎭 Mafia", "style": "success"},
                {"text": "🍳 Retseptlar", "style": "success"},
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


def send(
    chat_id,
    text: str,
    inline: list | None = None,
    menu: bool = False,
) -> None:
    """Xabar yuboradi. menu=True — rangli menyu ilova qilinadi.

    Menyu avval ikonkali (animatsiyali emoji) variantda yuboriladi;
    Telegram rad etsa — oddiy emoji variantga tushadi.
    """
    if menu:
        variants = [_menu(True), _menu(False)]
    elif inline is not None:
        variants = [{"inline_keyboard": inline}]
    else:
        variants = [None]

    for markup in variants:
        payload = {"chat_id": chat_id, "text": text}
        if markup is not None:
            payload["reply_markup"] = json.dumps(markup)
        try:
            _api("sendMessage", payload)
            return
        except Exception:
            continue


def _btn(text: str, label: str) -> bool:
    """Tugma matnini tekshiradi (ikonkali va oddiy variantlarda)."""
    t = text.strip()
    return t == label or t.endswith(" " + label)


def handle(update: dict) -> None:
    msg = update.get("message") or update.get("edited_message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    text = (msg.get("text") or "").strip()
    if not chat_id or not text:
        return
    first = (msg.get("from") or {}).get("first_name") or "do'st"

    # ---- /start va "Boshlash" ----
    if text.startswith("/start") or _btn(text, "Boshlash"):
        send(
            chat_id,
            f"Assalomu alaykum, {first}!\n\n"
            "ONE SUPER APP'ga xush kelibsiz!\n\n"
            "🚀 O'yinlar, mazali retseptlar va foydali imkoniyatlar "
            "sizni kutmoqda.\n\n"
            "boshlash uchun Boshlash tugmasini bosing",
            inline=OPEN_APP_INLINE,
        )
        send(
            chat_id,
            "👇 Quyidagi menyu orqali tanlang:",
            menu=True,
        )
        return

    # ---- Mafia ----
    if _btn(text, "Mafia"):
        send(
            chat_id,
            "🕵️ Mafia o'yini tez orada!\n\n"
            "Rol o'ynash, bluf va durang — birinchi o'yin shu yerda "
            "boshlanadi. Tayyor turing! 🎭",
        )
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
            "/help — bu yordam\n\n"
            "Menyu tugmalari: Boshlash, Mafia, Retseptlar, "
            "Qo'llab-quvvatlash",
            menu=True,
        )
        return
    if _btn(text, "🏠 Menyu"):
        send(chat_id, "👇 Menyu:", menu=True)
        return

    send(chat_id, "Buyruqni bilmadim. /start yoki /help yozing.")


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

    if method == "GET":
        body = json.dumps(
            {"status": "ok", "service": "onesuperapp-bot", "token_set": bool(TOKEN)}
        ).encode("utf-8")
        return _reply(start_response, "200 OK", body)

    if method != "POST":
        return _reply(start_response, "405 Method Not Allowed", b"method not allowed")

    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except (TypeError, ValueError):
        length = 0
    stream = environ.get("wsgi.input")
    raw = stream.read(length) if (stream is not None and length > 0) else b""

    try:
        text = raw.decode("utf-8", "replace").strip()
        update = json.loads(text) if text else {}
        if update:
            handle(update)
    except Exception:
        pass  # har doim 200 — Telegram qayta yubormasin

    return _reply(start_response, "200 OK", b'{"ok": true}')
