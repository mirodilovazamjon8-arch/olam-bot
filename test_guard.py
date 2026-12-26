"""GUARD moduli — tarmoqsiz testlar (fake Telegram transport).

Ishga tushirish:  python test_guard.py
"""

import os
import sys

os.environ.pop("GH_TOKEN", None)      # xotira rejimi
os.environ.pop("STATE_REPO", None)
os.environ.setdefault("TELEGRAM_TOKEN", "")

from api.modules.guard import (captcha as guard_captcha,  # noqa: E402
                               detect, handlers, schedule as guard_schedule,
                               settings, store, tg)  # noqa: E402


def handlers_captcha_expire():
    return guard_captcha.expire(now=__import__("time").time() + 999)


def handlers_schedule():
    return guard_schedule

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
print("\n10) Captcha — yangi a'zo")
reset()
handlers.handle_update(msg("", new_chat_members=[
    {"id": 777, "is_bot": False, "first_name": "Yangi"}], mid=1000))
check("mute qilindi", len(api_calls("restrictChatMember")) == 1,
      api_calls("restrictChatMember")[:1])
check("tugmali captcha yuborildi",
      any("cp:" in str(c[1].get("reply_markup", ""))
          for c in api_calls("sendMessage")))
check("xizmat xabari o'chirildi", len(api_calls("deleteMessage")) == 1)
pend = (store.chat(CHAT) or {}).get("pending") or {}
check("pending saqlandi", "777" in pend, pend)

ans = pend["777"]["ans"]
tok = pend["777"]["tok"]
cap_chat = {"id": CHAT, "type": "supergroup", "title": "Test guruh"}

# noto'g'ri tugma
wrong = (ans + 1) % 3
reset(hard=False)
handlers.handle_update({"update_id": 11, "callback_query": {
    "id": "c0", "data": f"cp:777:{wrong}:{tok}",
    "from": {"id": 777, "is_bot": False, "first_name": "Yangi"},
    "message": {"message_id": 1001, "chat": cap_chat}}})
check("noto'g'ri javob: mute qolmadi (unmute yo'q)",
      not api_calls("restrictChatMember"))
check("noto'g'ri javob: ogohlantirish",
      any("Noto'g'ri" in str(c[1].get("text", ""))
          for c in api_calls("answerCallbackQuery")))

# to'g'ri tugma
reset(hard=False)
handlers.handle_update({"update_id": 12, "callback_query": {
    "id": "c1", "data": f"cp:777:{ans}:{tok}",
    "from": {"id": 777, "is_bot": False, "first_name": "Yangi"},
    "message": {"message_id": 1001, "chat": cap_chat}}})
rc = api_calls("restrictChatMember")
check("to'g'ri javob: mute olindi",
      bool(rc) and rc[0][1]["permissions"].get("can_send_messages") is True)
check("captcha xabari o'chirildi", len(api_calls("deleteMessage")) >= 1)
check("pending bo'shatildi", "777" not in ((store.chat(CHAT) or {}).get("pending") or {}))
check("salomlashuv yuborildi", "xush kelibsiz" in sent_text().lower(), sent_text()[:80])

print("\n11) Captcha muddati tugasa — chiqarish")
reset()
handlers.handle_update(msg("", new_chat_members=[
    {"id": 888, "is_bot": False, "first_name": "Bot"}], mid=1002))
check("888 uchun captcha", "888" in ((store.chat(CHAT) or {}).get("pending") or {}))
reset(hard=False)
kicked = handlers_captcha_expire()
check("muddat tugadi → ban+unban",
      len(api_calls("banChatMember")) == 1 and len(api_calls("unbanChatMember")) == 1)
check("expire 1 ta", kicked == 1, kicked)
check("pending tozalandi", not ((store.chat(CHAT) or {}).get("pending") or {}))

print("\n12) Salomlashuv / xayrlashuv matni")
reset()
state["member_status"][ADMIN] = "administrator"
handlers.handle_update(msg("/setwelcome 👋 {name}, {chat} ga xush kelibsiz!", user=ADMIN))
check("welcome saqlandi", "xush kelibsiz!" in (settings.get(CHAT).get("welcome") or ""))
settings.set_many(CHAT, captcha=False, welcome_on=True, goodbye_on=True)
reset(hard=False)
handlers.handle_update(msg("", new_chat_members=[
    {"id": 5555, "is_bot": False, "first_name": "Ali"}], mid=1003))
check("captcha o'chirilganda darhol salom", "Ali" in sent_text(),
      sent_text()[:100])
reset(hard=False)
handlers.handle_update(msg("", left_chat_member={"id": 5555, "is_bot": False,
                                                "first_name": "Ali"}, mid=1004))
check("xayrlashuv yuborildi", "chiqdi" in sent_text().lower(), sent_text()[:80])

print("\n13) chat_member yangilanishi")
reset()
settings.set_many(CHAT, captcha=True)
handlers.handle_update({"update_id": 13, "chat_member": {
    "chat": {"id": CHAT, "type": "supergroup", "title": "Test guruh"},
    "from": {"id": 444, "is_bot": False},
    "old_chat_member": {"status": "left", "user": {"id": 444, "is_bot": False,
                                                   "first_name": "Vali"}},
    "new_chat_member": {"status": "member", "user": {"id": 444, "is_bot": False,
                                                     "first_name": "Vali"}}}})
check("chat_member → captcha boshlandi",
      "444" in ((store.chat(CHAT) or {}).get("pending") or {}))

print("\n14) Rejali xabarlar")
reset()
state["member_status"][ADMIN] = "administrator"
handlers.handle_update(msg("/rejalash 30m Eslatma: efir boshlanadi", user=ADMIN))
rows = handlers_schedule().items(CHAT)
check("reja qo'shildi", len(rows) == 1, rows)
check("vaqt ~30 daq", 1700 < rows[0]["at"] - __import__("time").time() < 1900)
reset(hard=False)
handlers.handle_update(msg("/rejalar", user=ADMIN))
check("/rejalar ro'yxati", "#1" in sent_text(), sent_text()[:80])

reset(hard=False)
sent = handlers_schedule().run_due(now=__import__("time").time() + 1900)
check("tick yubordi", sent == 1 and "efir" in sent_text().lower(), sent_text()[:80])
check("bir martalik reja o'chdi", handlers_schedule().items(CHAT) == [])

reset(hard=False)
handlers.handle_update(msg("/rejalash har 1h Takroriy eslatma", user=ADMIN))
handlers_schedule().run_due(now=__import__("time").time() + 3700)
rows = handlers_schedule().items(CHAT)
check("takroriy reja qoldi", len(rows) == 1 and rows[0]["every"] == 3600, rows)
reset(hard=False)
handlers.handle_update(msg(f"/bekorreja {rows[0]['id']}", user=ADMIN))
check("/bekorreja o'chirdi", handlers_schedule().items(CHAT) == [])

reset(hard=False)
handlers.handle_update(msg("/rejalash xato matn", user=ADMIN))
check("noto'g'ri formatda ogohlantirish", "Misol" in sent_text())

print("\n15) tick() umumiy")
reset(hard=False)
res = handlers.tick()
check("tick dict qaytardi", isinstance(res, dict) and "captcha" in res, res)

print("\n16) Bot guruhga qo'shilganda")
reset(hard=False)
handlers.handle_update({"update_id": 16, "my_chat_member": {
    "chat": {"id": CHAT, "type": "supergroup", "title": "Test guruh"},
    "from": {"id": ADMIN, "is_bot": False},
    "old_chat_member": {"status": "left", "user": {"id": BOT_ID, "is_bot": True,
                                                   "first_name": "bot"}},
    "new_chat_member": {"status": "member", "user": {"id": BOT_ID, "is_bot": True,
                                                     "first_name": "bot"}}}})
check("bot o'zini mute qilmadi", not api_calls("restrictChatMember"))
check("qo'shilganda hech qanday xabar yo'q", not api_calls("sendMessage"),
      sent_text()[:100])
check("guruh «Guruhim» ro'yxatiga yozildi",
      any(g["id"] == CHAT for g in store.known_chats()), store.known_chats())

reset(hard=False)
handlers.handle_update({"update_id": 17, "chat_member": {
    "chat": {"id": CHAT, "type": "supergroup", "title": "Test guruh"},
    "from": {"id": ADMIN, "is_bot": False},
    "old_chat_member": {"status": "left", "user": {"id": 6666, "is_bot": True,
                                                   "first_name": "boshqa bot"}},
    "new_chat_member": {"status": "member", "user": {"id": 6666, "is_bot": True,
                                                     "first_name": "boshqa bot"}}}})
check("boshqa botga captcha qo'yilmadi", not api_calls("restrictChatMember"))

# =========================================================================
print(f"\n===== {passed} passed, {failed} failed =====")
sys.exit(1 if failed else 0)
