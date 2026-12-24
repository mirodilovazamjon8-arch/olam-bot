"""@onesuperapp bot — Vercel serverless webhook.

Ikki chaqirish formatini ham qo'llaydi:
- WSGI: handler(environ, start_response) — Vercel'ning asosiy rejimi
- Legacy: handler(request) — dict response

GET — sog'liq (health), POST — Telegram update qayta ishlash.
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


def _api(method: str, payload: dict) -> None:
    req = urllib.request.Request(
        f"{API}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10):
        pass


def send(chat_id, text: str, with_keyboard: bool = False) -> None:
    payload = {"chat_id": chat_id, "text": text}
    if with_keyboard:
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
            f"Assalomu alaykum, {first}! 👋\n\n"
            "Men Olam botman.\n"
            "Bu yerdan o'ynaylasiz, yangi retseptlar o'rganasiz va "
            "kundalik ishlarni tez bajarasiz.\n\n"
            "Bot hozircha rivojlanmoqda — tez orada ko'proq funksiyalar "
            "qo'shiladi! 🚀",
            with_keyboard=True,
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


def _health_json() -> str:
    return json.dumps(
        {"status": "ok", "service": "onesuperapp-bot", "token_set": bool(TOKEN)}
    )


def _process_body(raw: bytes) -> None:
    try:
        text = (raw or b"").decode("utf-8", "replace").strip()
        update = json.loads(text) if text else {}
        if update:
            handle(update)
    except Exception:
        pass  # har doim 200 qaytarish — Telegram qayta yubormasin


def _legacy(request):
    method = (getattr(request, "method", "GET") or "GET").upper()
    if method == "GET":
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": _health_json(),
        }
    if method != "POST":
        return {"statusCode": 405, "body": "method not allowed"}
    body = getattr(request, "body", None)
    if isinstance(body, str):
        body = body.encode("utf-8")
    _process_body(body or b"")
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({"ok": True}),
    }


def _wsgi(environ, start_response):
    method = (environ.get("REQUEST_METHOD") or "GET").upper()
    if method == "GET":
        body = _health_json().encode("utf-8")
        start_response(
            "200 OK",
            [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
        )
        return [body]
    if method != "POST":
        start_response("405 Method Not Allowed", [("Content-Type", "text/plain")])
        return [b"method not allowed"]
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except (TypeError, ValueError):
        length = 0
    stream = environ.get("wsgi.input")
    raw = b""
    if stream is not None and length > 0:
        raw = stream.read(length)
    _process_body(raw)
    body = json.dumps({"ok": True}).encode("utf-8")
    start_response(
        "200 OK",
        [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
    )
    return [body]


def handler(*args, **kwargs):
    """Polymorphic: WSGI (environ, start_response) yoki legacy (request)."""
    if len(args) >= 2 and callable(args[1]):
        return _wsgi(args[0], args[1])
    return _legacy(args[0] if args else None)
