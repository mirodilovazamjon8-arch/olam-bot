"""Menyu va «👥 Guruhim» kartasi — tarmoqsiz testlar.

Ishga tushirish:  python test_menu.py
"""

import json
import os
import sys

os.environ.pop("GH_TOKEN", None)
os.environ.pop("STATE_REPO", None)
os.environ["TELEGRAM_TOKEN"] = ""

import api.index as idx                                    # noqa: E402
from api.modules.guard import settings, store, tg          # noqa: E402

OWNER = 9034716064
CHAT = -100555000111

sent: list = []
idx._api = lambda method, payload: sent.append((method, payload))


tg_calls: list = []


def fake(method, params):
    tg_calls.append((method, dict(params)))
    if method == "getChatMember":
        return True, {"status": "administrator", "can_restrict_members": True}
    if method == "getMe":
        return True, {"id": 999}
    return True, {"message_id": 1}


tg._transport = fake


def markup(payload) -> dict:
    """index.send reply_markup'ni JSON satr sifatida beradi."""
    raw = payload.get("reply_markup")
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except Exception:
            return {}
    return raw or {}

passed = failed = 0


def check(name, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  ✅ {name}")
    else:
        failed += 1
        print(f"  ❌ {name} {extra}")


def upd(text, chat_id, ctype="private", title=None):
    chat = {"id": chat_id, "type": ctype}
    if title:
        chat["title"] = title
    return {"update_id": 1, "message": {
        "message_id": 1, "date": 0, "chat": chat,
        "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
        "text": text}}


print("\n1) Pastki menyu")
plain = idx._menu(False)["keyboard"]
labels = [b["text"] for row in plain for b in row]
check("«👥 Guruhim» bor", any("Guruhim" in t for t in labels), labels)
check("menyu 5 tugma", len(labels) == 5, labels)
icon = idx._menu(True)["keyboard"]
ilabels = [b["text"] for row in icon for b in row]
check("ikonkali menyuda ham «Guruhim»", "Guruhim" in ilabels, ilabels)

print("\n2) Shaxsiy chatda bosish — guruhlar ro'yxati")
sent.clear()
idx.handle(upd("👥 Guruhim", OWNER))
text = sent[0][1].get("text", "") if sent else ""
check("ro'yxat kartasi", "Guruhlaringiz" in text, text[:60])
check("qo'shish tugmasi",
      "startgroup" in str(sent[0][1].get("reply_markup", "")) if sent else False)

print("\n2b) Guruh ro'yxatda chiqadi va sozlamalari ochiladi")
store.remember_chat({"id": CHAT, "type": "supergroup", "title": "Mening guruhim"})
sent.clear()
idx.handle(upd("👥 Guruhim", OWNER))
kb = markup(sent[0][1]).get("inline_keyboard", []) if sent else []
flat = [b for row in kb for b in row]
check("guruh tugmasi bor",
      any(b.get("callback_data") == f"gm:{CHAT}" for b in flat), flat)
check("guruh nomi tugmada",
      any("Mening guruhim" in b.get("text", "") for b in flat), flat)

sent.clear()
tg_calls.clear()
idx.handle({"update_id": 9, "callback_query": {
    "id": "g1", "data": f"gm:{CHAT}",
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "message": {"message_id": 40, "chat": {"id": OWNER, "type": "private"}}}})
etext = " ".join(str(p.get("text", "")) for m, p in tg_calls
                 if m == "editMessageText")
check("panel shaxsiy chatda ochildi", "Himoya paneli" in etext, etext[:80])
kb2 = [b for m, p in tg_calls if m == "editMessageText"
       for row in markup(p).get("inline_keyboard", []) for b in row]
check("panel tugmalari guruhga bog'langan",
      any(str(b.get("callback_data", "")).endswith(f":{CHAT}") for b in kb2),
      [b.get("callback_data") for b in kb2][:3])

sent.clear()
settings.set_many(CHAT, links=True)
idx.handle({"update_id": 10, "callback_query": {
    "id": "g2", "data": f"gd:t:links:{CHAT}",
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "message": {"message_id": 40, "chat": {"id": OWNER, "type": "private"}}}})
check("toggle guruhda qo'llandi", settings.get(CHAT)["links"] is False,
      settings.get(CHAT)["links"])

print("\n2c) HTML teglar render bo'ladi (parse_mode)")
sent.clear()
idx.handle(upd("👥 Guruhim", OWNER))
payload = sent[0][1] if sent else {}
check("parse_mode=HTML yuborildi", payload.get("parse_mode") == "HTML",
      payload.get("parse_mode"))

print("\n2d) HTML xato bo'lsa — oddiy matnda qayta urinadi")
calls_log = []
def bad_api(method, payload):
    calls_log.append(payload.get("parse_mode"))
    if payload.get("parse_mode") == "HTML":
        raise RuntimeError("Bad Request: can't parse entities")
    sent.append((method, payload))
idx._api = bad_api
sent.clear()
idx.handle(upd("👥 Guruhim", OWNER))
idx._api = lambda method, payload: sent.append((method, payload))
check("HTML xato → oddiy matn bilan yuborildi",
      bool(sent) and sent[0][1].get("parse_mode") is None, calls_log)

print("\n3) Guruhda bosish — holat kartasi")
sent.clear()
store.record(CHAT, "delete", 5, "havola")
settings.set_many(CHAT, captcha=True, welcome_on=True)
idx.handle(upd("Guruhim", CHAT, "supergroup", "Mening guruhim"))
text = sent[0][1].get("text", "") if sent else ""
check("guruh nomi", "Mening guruhim" in text, text[:80])
check("himoya holati", "Himoya: ✅" in text, text[:120])
check("statistika", "O'chirilgan" in text, text[:160])
check("/guard havolasi", "/guard" in text)

print("\n4) Boshqa menyu tugmalari buzilmagan")
sent.clear()
idx.handle(upd("🍳 Retseptlar", OWNER))
check("Retseptlar ishlaydi", bool(sent) and "mini-app" in sent[0][1].get("text", ""))
sent.clear()
idx.handle(upd("/help", OWNER))
check("/help Guruhim'ni eslatadi",
      "Guruhim" in (sent[0][1].get("text", "") if sent else ""))

print(f"\n===== {passed} passed, {failed} failed =====")
sys.exit(1 if failed else 0)
