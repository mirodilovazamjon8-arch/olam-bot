"""@onesuperapp bot — Vercel serverless webhook (faqat stdlib, kutubxona shart emas).

Telegram -> POST /webhook -> update -> sendMessage javob.
GET /webhook — sog'liq (health) tekshiruvi.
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
        # Javob yuborilsa ham webhook doim 200 qaytaradi (Telegram retry qilmasin)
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


def _json_body(request) -> dict:
    body = getattr(request, "body", None)
    if body is None:
        return {}
    if isinstance(body, (bytes, bytearray)):
        body = bytes(body).decode("utf-8", "replace")
    body = str(body).strip()
    if not body:
        return {}
    return json.loads(body)


def handler(request):
    method = (getattr(request, "method", "GET") or "GET").upper()

    if method == "GET":
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(
                {
                    "status": "ok",
                    "service": "onesuperapp-bot",
                    "token_set": bool(TOKEN),
                }
            ),
        }

    if method != "POST":
        return {"statusCode": 405, "body": "method not allowed"}

    try:
        update = _json_body(request)
        if update:
            handle(update)
    except Exception:
        pass  # har doim 200 qaytarish — Telegram qayta yubormasin

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({"ok": True}),
    }
