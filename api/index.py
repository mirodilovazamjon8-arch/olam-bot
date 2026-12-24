"""@onesuperapp bot — Vercel serverless webhook (WSGI).

GET — sog'liq (health), POST — Telegram update qayta ishlash.
Faqat stdlib — kutubxona shart emas.
"""

import json
import os
import urllib.request

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}"

KEYBOARD = {
    "keyboard": [
        [{"text": "\U0001f3e0 Menyu"}, {"text": "ℹ️ Yordam"}],
    ],
    "resize_keyboard": True,
}

# Mini App manzili — "Open App" tugmasi shuni ochadi
OPEN_APP_URL = "https://olam-miniapp.vercel.app"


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
    with_keyboard: bool = False,
    inline: list | None = None,
) -> None:
    payload = {"chat_id": chat_id, "text": text}
    if inline is not None:
        payload["reply_markup"] = json.dumps({"inline_keyboard": inline})
    elif with_keyboard:
        payload["reply_markup"] = json.dumps(KEYBOARD)
    try:
        _api("sendMessage", payload)
    except Exception:
        pass


def handle(update: dict) -> None:
    msg = update.get("message") or update.get("edited_message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    text = (msg.get("text") or "").strip()
    if not chat_id or not text:
        return
    first = (msg.get("from") or {}).get("first_name") or "do'st"

    if text.startswith("/start"):
        send(
            chat_id,
            f"Assalomu alaykum, {first}!\n\n"
            "ONE SUPER APP'ga xush kelibsiz!\n\n"
            "🚀 O'yinlar, mazali retseptlar va foydali imkoniyatlar "
            "sizni kutmoqda.\n\n"
            "boshlash uchun Open App ni bosing",
            inline=[[{"text": "🚀 Open App", "web_app": {"url": OPEN_APP_URL}}]],
        )
    elif text.startswith("/help") or text == "ℹ️ Yordam":
        send(
            chat_id,
            "Buyruqlar:\n/start — botni boshlash\n/help — bu yordam",
            with_keyboard=True,
        )
    elif text == "\U0001f3e0 Menyu":
        send(chat_id, "Bosh menyu. Quyidagilardan birini tanlang:", with_keyboard=True)
    else:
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
