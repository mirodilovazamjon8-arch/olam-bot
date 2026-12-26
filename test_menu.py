"""Menyu va «👥 Guruhim» kartasi — tarmoqsiz testlar.

Ishga tushirish:  python test_menu.py
"""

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


def fake(method, params):
    if method == "getChatMember":
        return True, {"status": "administrator", "can_restrict_members": True}
    if method == "getMe":
        return True, {"id": 999}
    return True, {"message_id": 1}


tg._transport = fake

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

print("\n2) Shaxsiy chatda bosish")
sent.clear()
idx.handle(upd("👥 Guruhim", OWNER))
text = sent[0][1].get("text", "") if sent else ""
check("karta yuborildi", "Guruhim" in text, text[:60])
check("qo'shish tugmasi",
      "startgroup" in str(sent[0][1].get("reply_markup", "")) if sent else False)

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
