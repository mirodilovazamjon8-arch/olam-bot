"""GUARD moduli — tarmoqsiz testlar (fake Telegram transport).

Ishga tushirish:  python test_guard.py
"""

import os
import sys

os.environ.pop("GH_TOKEN", None)      # xotira rejimi
os.environ.pop("STATE_REPO", None)
os.environ.setdefault("TELEGRAM_TOKEN", "")

from api.modules.guard import detect, handlers, settings, store, tg  # noqa: E402

ADMIN = 11
MEMBER = 22
CHAT = -1001234567890
BOT_ID = 999

calls = []
state = {"fail_delete": False, "member_status": {}}


def fake(method, params):
    calls.append((method, dict(params)))
    if method == "getMe":
        return True, {"id": BOT_ID, "is_bot": True, "first_name": "bot"}
    if method == "getChatMember":
        uid = params["user_id"]
        if uid == BOT_ID:
            return True, {"status": "administrator", "can_restrict_members": True}
        default = "administrator" if uid == ADMIN else "member"
        return True, {"status": state["member_status"].get(uid, default)}
    if method == "deleteMessage":
        if state["fail_delete"]:
            return False, "Bad Request: not enough rights to delete a message"
        return True, True
    if method == "sendMessage":
        return True, {"message_id": 5000}
    return True, {"message_id": 4000, "ok": True}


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


def reset(hard=True):
    calls.clear()
    state["fail_delete"] = False
    state["member_status"] = {}
    detect._seen.clear()
    tg._admin_cache.clear()
    if hard:
        store._MEM["chats"].clear()
        store._MEM["log"].clear()
        store._MEM["stats"].clear()
        store._cache["data"] = None


def msg(text="", user=MEMBER, mid=100, chat_type="supergroup", **extra):
    m = {
        "message_id": mid,
        "date": 0,
        "chat": {"id": CHAT, "type": chat_type, "title": "Test guruh"},
        "from": {"id": user, "is_bot": False, "first_name": f"User{user}"},
    }
    if text:
        m["text"] = text
    m.update(extra)
    return {"update_id": 1, "message": m}


def api_calls(name):
    return [c for c in calls if c[0] == name]


def sent_text():
    return " ".join(str(c[1].get("text", "")) for c in api_calls("sendMessage"))


# =========================================================================
print("\n1) Havolani avtomatik o'chirish")
reset()
handlers.handle_update(msg("Kanalimga obuna bo'ling https://t.me/spam_kanal"))
check("o'chirildi", len(api_calls("deleteMessage")) == 1)
check("warn hisoblandi", settings.warns(CHAT, MEMBER) == 1,
      settings.warns(CHAT, MEMBER))
check("statistikada delete", store.stats(CHAT).get("delete") == 1, store.stats(CHAT))

reset()
handlers.handle_update(msg("Oddiy xabar, havola yo'q"))
check("toza xabar tegilmadi", not api_calls("deleteMessage"))

reset()
state["member_status"][ADMIN] = "administrator"
handlers.handle_update(msg("Reklama https://t.me/x", user=ADMIN))
check("admin havolasi o'chirilmadi", not api_calls("deleteMessage"))

# =========================================================================
print("\n2) APK va boshqa xavfli fayllar")
reset()
handlers.handle_update(msg("", document={"file_name": "Premium.MOD.APK"}))
check("apk o'chirildi", len(api_calls("deleteMessage")) == 1)
reset()
handlers.handle_update(msg("", document={"file_name": "hisobot.pdf"}))
check("pdf tegmadi", not api_calls("deleteMessage"))

# =========================================================================
print("\n3) Ogohlantirish → mute → ban")
reset()
for i in range(3):
    handlers.handle_update(msg("link https://t.me/a", mid=200 + i))
check("3 ogohlantirishda mute", len(api_calls("restrictChatMember")) >= 1,
      api_calls("restrictChatMember"))
check("warns 3", settings.warns(CHAT, MEMBER) == 3, settings.warns(CHAT, MEMBER))

reset()
for i in range(5):
    handlers.handle_update(msg("link https://t.me/a", mid=300 + i))
check("5 ogohlantirishda ban", len(api_calls("banChatMember")) == 1,
      api_calls("banChatMember"))
check("ban'dan keyin warn 0", settings.warns(CHAT, MEMBER) == 0)

reset()
handlers.handle_update(msg("/warn", user=ADMIN,
                           reply_to_message={"message_id": 90, "from": {
                               "id": MEMBER, "is_bot": False, "first_name": "U"}}))
check("/warn javob bilan ishladi", settings.warns(CHAT, MEMBER) == 1)

reset()
handlers.handle_update(msg("/warn", user=MEMBER))
check("a'zo /warn qila olmaydi", settings.warns(CHAT, MEMBER) == 0)

# =========================================================================
print("\n4) /mute /ban /unban /warns buyruqlari")
reset()
state["member_status"][ADMIN] = "administrator"
handlers.handle_update(msg("/mute 30 reklama", user=ADMIN,
                           reply_to_message={"message_id": 91, "from": {
                               "id": MEMBER, "is_bot": False, "first_name": "U"}}))
rc = api_calls("restrictChatMember")
check("/mute 30 — until_date qo'yildi",
      bool(rc) and "until_date" in rc[0][1] and
      abs(rc[0][1]["until_date"] - (int(__import__("time").time()) + 1800)) < 5,
      rc[:1])

reset()
handlers.handle_update(msg("/ban", user=ADMIN,
                           reply_to_message={"message_id": 92, "from": {
                               "id": MEMBER, "is_bot": False, "first_name": "U"}}))
check("/ban ishladi", len(api_calls("banChatMember")) == 1)

reset()
handlers.handle_update(msg("/unban", user=ADMIN,
                           reply_to_message={"message_id": 93, "from": {
                               "id": MEMBER, "is_bot": False, "first_name": "U"}}))
check("/unban + unmute", len(api_calls("unbanChatMember")) == 1 and
      len(api_calls("restrictChatMember")) == 1)

reset()
handlers.handle_update(msg("/warns", user=ADMIN,
                           reply_to_message={"message_id": 94, "from": {
                               "id": MEMBER, "is_bot": False, "first_name": "U"}}))
check("/warns javob berdi", "ogohlantirish" in sent_text())

# =========================================================================
print("\n5) Flood, takror, taqiqlangan so'z")
reset()
for i in range(7):
    handlers.handle_update(msg(f"xabar {i}", mid=400 + i))
check("flood: mute qo'llandi", len(api_calls("restrictChatMember")) >= 1,
      api_calls("restrictChatMember")[:1])
check("flood: xabarlar o'chirildi", len(api_calls("deleteMessage")) >= 2)

reset()
for i in range(5):
    handlers.handle_update(msg("bir xil matn takror", mid=500 + i))
check("takroriy spam o'chirildi", len(api_calls("deleteMessage")) >= 1)

reset()
state["member_status"][ADMIN] = "administrator"
handlers.handle_update(msg("/badword add kazino", user=ADMIN))
check("so'z qo'shildi", "kazino" in settings.badwords(CHAT),
      settings.badwords(CHAT))
reset()
state["member_status"][ADMIN] = "administrator"
handlers.handle_update(msg("/badword add kazino", user=ADMIN))
calls.clear()
detect._seen.clear()
handlers.handle_update(msg("Eng yaxshi KAZINO taklifi"))
check("taqiqlangan so'z o'chirildi", len(api_calls("deleteMessage")) == 1)

# =========================================================================
print("\n6) Panel (inline tugmalar)")
reset()
state["member_status"][ADMIN] = "administrator"
handlers.handle_update(msg("/guard", user=ADMIN))
check("panel yuborildi", "Himoya paneli" in sent_text())

panel_toggle = {"id": "cb1", "data": "gd:t:links",
                "from": {"id": ADMIN, "is_bot": False, "first_name": "A"},
                "message": {"message_id": 600, "chat": {"id": CHAT,
                                                        "type": "supergroup",
                                                        "title": "Test guruh"}}}
reset()
state["member_status"][ADMIN] = "administrator"
handlers.handle_update({"update_id": 2, "callback_query": dict(panel_toggle)})
check("admin toggle → links False", settings.get(CHAT)["links"] is False,
      settings.get(CHAT)["links"])

reset()
handlers.handle_update({"update_id": 3, "callback_query": {
    "id": "cb2", "data": "gd:t:links",
    "from": {"id": MEMBER, "is_bot": False, "first_name": "U"},
    "message": {"message_id": 601, "chat": {"id": CHAT, "type": "supergroup"}}}})
check("a'zo toggle qila olmaydi", settings.get(CHAT)["links"] is True)
check("ogohlantirish (alert) yuborildi",
      any("Faqat adminlar" in str(c[1].get("text", ""))
          for c in api_calls("answerCallbackQuery")))

reset()
settings.set_many(CHAT, links=False)
handlers.handle_update(msg("havola https://t.me/a", mid=700))
check("o'chirilgan himoyada filtr ishlamaydi (links=False)",
      not api_calls("deleteMessage"))
settings.set_many(CHAT, links=True)

# =========================================================================
print("\n7) Bot admin bo'lmasa — ogohlantirish")
reset()
state["fail_delete"] = True
handlers.handle_update(msg("reklama https://t.me/a", mid=800))
check("admin huquqi haqida xabar", "admin" in sent_text().lower(),
      sent_text()[:80])
check("jurnalga 'fail' yozildi",
      any(e.get("act") == "fail" for e in store.load(fresh=True)["log"]))

# =========================================================================
print("\n8) Xizmat xabarlari va kanal")
reset()
handlers.handle_update(msg("", new_chat_members=[{"id": 555, "is_bot": False,
                                                  "first_name": "Yangi"}], mid=900))
check("kirdi xabari o'chirildi", len(api_calls("deleteMessage")) == 1)

reset()
handlers.handle_update({"update_id": 4, "channel_post": {
    "message_id": 901, "date": 0,
    "chat": {"id": -100777, "type": "channel", "title": "Kanal"},
    "text": "reklama https://t.me/x"}})
check("kanal posti ham tekshiriladi", len(api_calls("deleteMessage")) == 1)

# =========================================================================
print("\n9) /log va /stats")
reset()
state["member_status"][ADMIN] = "administrator"
handlers.handle_update(msg("link https://t.me/a", mid=910))
handlers.handle_update(msg("/log", user=ADMIN))
check("/log ko'rsatdi", "Oxirgi harakatlar" in sent_text(), sent_text()[:60])
reset()
handlers.handle_update(msg("/stats", user=ADMIN))
check("/stats ishladi", "Statistika" in sent_text() or "ma'lumot yo'q" in sent_text())

# =========================================================================
print(f"\n===== {passed} passed, {failed} failed =====")
sys.exit(1 if failed else 0)
