"""MUSIQA moduli — tarmoqsiz testlar (Tashqi API'lar mock qilinadi).

Ishga tushirish:  python test_music.py
"""

import os
import sys

os.environ.pop("GH_TOKEN", None)
os.environ.pop("STATE_REPO", None)
os.environ.pop("AUDD_TOKEN", None)
os.environ["TELEGRAM_TOKEN"] = ""

import api.index as idx                                          # noqa: E402
from api.modules.guard import store, tg                          # noqa: E402
from api.modules.music import handlers as music                  # noqa: E402
from api.modules.music import recognize, search                  # noqa: E402

OWNER = 9034716064
passed = failed = 0
calls: list = []


def check(name, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  ✅ {name}")
    else:
        failed += 1
        print(f"  ❌ {name} {extra}")


tg._transport = lambda m, p: (calls.append((m, dict(p))), (True, {"message_id": 1}))[1]
idx._api = lambda m, p: calls.append((m, p))


def sent_text():
    return " ".join(str(p.get("text", "")) for m, p in calls if m == "sendMessage")


def reset():
    calls.clear()
    store._MEM["users"].clear()
    store._cache["data"] = None


FAKE = [
    {"kind": "preview", "title": "Nazorat", "artist": "Sevara Nazarxon",
     "dur": 214, "url": "https://cdn.example/1.mp3", "cover": "", "link": ""},
    {"kind": "full", "title": "Lofi Night", "artist": "Somebody",
     "dur": 180, "url": "https://api.audius.co/v1/tracks/X/stream", "cover": "",
     "link": ""},
]
search.search = lambda q, limit=5: [
    dict(it) for it in FAKE if "xato" not in q.lower()
]
search.prepare = lambda it: it

print("\n1) Matn → qidiruv")
reset()
ok = music.handle_text(OWNER, OWNER, "Sevara Nazarxon")
check("qidiruv ishladi", ok is True)
check("natijalar ko'rsatildi", "natijalar" in sent_text(), sent_text()[:80])
kb0 = str(calls[-1][1].get("reply_markup"))
check("to'liq trek tugmada belgilangan", "to'liq" in kb0, kb0[:120])
kb = calls[-1][1].get("reply_markup")
check("tugmalar yuborildi", kb is not None and "mu:0" in str(kb), kb)
check("YouTube Music havolasi",
      "music.youtube.com" in str(calls[-1][1].get("reply_markup")),
      str(calls[-1][1].get("reply_markup"))[:160])
check("natijalar saqlandi",
      len(store.user_state(OWNER).get("res") or []) == 2,
      store.user_state(OWNER))

reset()
check("bo'sh natijada xabar", music.handle_text(OWNER, OWNER, "xato so'rov")
      and "topilmadi" in sent_text(), sent_text()[:80])
check("juda qisqa matn e'tiborsiz", music.handle_text(OWNER, OWNER, "a") is False)
check("buyruqlar e'tiborsiz", music.handle_text(OWNER, OWNER, "/start") is False)

print("\n2) Tugma → audio yuborish")
reset()
music.handle_text(OWNER, OWNER, "Sevara")
calls.clear()
music.handle_callback({"id": "m1", "data": "mu:0",
                       "from": {"id": OWNER, "is_bot": False},
                       "message": {"message_id": 5,
                                   "chat": {"id": OWNER, "type": "private"}}})
audio = [p for m, p in calls if m == "sendAudio"]
check("sendAudio chaqirildi", len(audio) == 1, [m for m, _ in calls])
check("trek metasi", audio and audio[0]["title"] == "Nazorat"
      and audio[0]["performer"] == "Sevara Nazarxon", audio[:1])
check("preview izohi", audio and "preview" in audio[0].get("caption", ""))
check("audio bilan to'liq tinglash tugmasi",
      audio and "music.youtube.com" in str(audio[0].get("reply_markup")),
      str(audio[0].get("reply_markup"))[:120])

reset()
music.handle_callback({"id": "m2", "data": "mu:9",
                       "from": {"id": OWNER, "is_bot": False},
                       "message": {"message_id": 6,
                                   "chat": {"id": OWNER, "type": "private"}}})
check("eskirgan tugma → ogohlantirish",
      any("Eskirgan" in str(p.get("text", ""))
          for m, p in calls if m == "answerCallbackQuery"))

print("\n3) Ovozli xabar → Shazam (kalitsiz)")
reset()
check("kalit yo'q — ogohlantirish",
      music.handle_voice({"voice": {"file_id": "v1"}},
                         {"id": OWNER, "type": "private"}) is True)
check("AUDD_TOKEN aytilgan", "AUDD_TOKEN" in sent_text(), sent_text()[:100])

print("\n4) Ovozli xabar → Shazam (kalit bilan, mock)")
os.environ["AUDD_TOKEN"] = "test-token"
recognize.token = lambda: "test-token"
recognize.enabled = lambda: True
recognize.from_bytes = lambda data, name="voice.oga": {
    "title": "Nazorat", "artist": "Sevara Nazarxon", "album": "Album", "link": ""}
music._download = lambda file_id: b"OggS-fake-audio"
reset()
music.handle_voice({"voice": {"file_id": "v2"}, "from": {"id": OWNER}},
                   {"id": OWNER, "type": "private"})
check("qo'shiq aniqlandi", "Topildi" in sent_text(), sent_text()[:120])
kb = calls[-1][1].get("reply_markup")
check("tinglash tugmasi", kb is not None and "mu:0" in str(kb), kb)

recognize.from_bytes = lambda data, name="voice.oga": None
reset()
music.handle_voice({"voice": {"file_id": "v3"}, "from": {"id": OWNER}},
                   {"id": OWNER, "type": "private"})
check("aniqlanmasa — maslahat", "aniqlay olmadim" in sent_text(), sent_text()[:120])

print("\n5) index.py integratsiyasi (menyu, matn, callback)")
os.environ.pop("AUDD_TOKEN", None)
recognize.enabled = lambda: False
menu = [b["text"] for row in idx._menu(False)["keyboard"] for b in row]
check("menyuda 🎵 Musiqa", any("Musiqa" in t for t in menu), menu)

reset()
idx.handle({"update_id": 1, "message": {
    "message_id": 1, "date": 0, "chat": {"id": OWNER, "type": "private"},
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "text": "🎵 Musiqa"}})
check("Musiqa tugmasi — qo'llanma", "Musiqa" in sent_text() and
      "Qo'shiqchi" in sent_text(), sent_text()[:100])

reset()
check("tugmasiz matn → musiqa javob bermaydi",
      music.pending(OWNER) is False)
idx.handle({"update_id": 2, "message": {
    "message_id": 2, "date": 0, "chat": {"id": OWNER, "type": "private"},
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "text": "Sevara Nazarxon"}})
check("tugmasiz matn → «Buyruqni bilmadim»",
      "topilmadi" not in sent_text() and "natijalar" not in sent_text()
      and "Buyruqni bilmadim" in sent_text(), sent_text()[:110])

reset()
idx.handle({"update_id": 20, "message": {
    "message_id": 20, "date": 0, "chat": {"id": OWNER, "type": "private"},
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "text": "🎵 Musiqa"}})
check("tugma → kutish rejimi", music.pending(OWNER) is True,
      store.user_state(OWNER))
idx.handle({"update_id": 21, "message": {
    "message_id": 21, "date": 0, "chat": {"id": OWNER, "type": "private"},
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "text": "Sevara Nazarxon"}})
check("tugmadan keyin matn → qidiruv", "natijalar" in sent_text(),
      sent_text()[:80])
check("qidiruvdan keyin rejim yopildi", music.pending(OWNER) is False)

reset()
idx.handle({"update_id": 22, "message": {
    "message_id": 22, "date": 0, "chat": {"id": OWNER, "type": "private"},
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "text": "/musiqa Sevara"}})
check("/musiqa buyrug'i ishlaydi", "natijalar" in sent_text(), sent_text()[:80])

reset()
idx.handle({"update_id": 29, "message": {
    "message_id": 29, "date": 0, "chat": {"id": OWNER, "type": "private"},
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "text": "🎵 Musiqa"}})
idx.handle({"update_id": 30, "message": {
    "message_id": 30, "date": 0, "chat": {"id": OWNER, "type": "private"},
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "text": "Sevara"}})
calls.clear()
idx.handle({"update_id": 3, "callback_query": {
    "id": "c1", "data": "mu:0",
    "from": {"id": OWNER, "is_bot": False},
    "message": {"message_id": 7, "chat": {"id": OWNER, "type": "private"}}}})
check("callback index orqali ishladi",
      any(m == "sendAudio" for m, _ in calls), [m for m, _ in calls])

reset()
idx.handle({"update_id": 4, "message": {
    "message_id": 3, "date": 0, "chat": {"id": OWNER, "type": "private"},
    "from": {"id": OWNER, "is_bot": False, "first_name": "Azam"},
    "voice": {"file_id": "vv", "duration": 12}}})
check("ovozli xabar index orqali", "Shazam" in sent_text(), sent_text()[:100])

print(f"\n===== {passed} passed, {failed} failed =====")
sys.exit(1 if failed else 0)
