"""Guruh MAFIA dvijokini Telegram'siz sinovdan o'tkazadi."""
import os
import sys
import time

os.environ.pop("GH_TOKEN", None)
os.environ.pop("GIST_ID", None)
os.environ.setdefault("TELEGRAM_TOKEN", "TEST")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api.index as m  # noqa: E402

SENT = []
MID = [1000]


def fake_apiq(method, payload, timeout=6):
    SENT.append((method, dict(payload)))
    if method == "sendMessage":
        MID[0] += 1
        return {"message_id": MID[0]}
    if method == "editMessageText":
        return True
    if method == "answerCallbackQuery":
        return True
    return {}


m._apiq = fake_apiq
m._api = lambda method, payload: SENT.append((method, dict(payload)))

GRP = -1001112223334


def msg(uid, name, text, chat=GRP, ctype="group"):
    return {
        "message": {
            "chat": {"id": chat, "type": ctype},
            "from": {"id": uid, "first_name": name},
            "text": text,
        }
    }


def cb(uid, name, data, cbid="cb1"):
    return {
        "callback_query": {
            "id": cbid,
            "from": {"id": uid, "first_name": name},
            "data": data,
        }
    }


def phase():
    return m.load_state()["games"].get(str(GRP), {}).get("phase")


def players():
    return m.load_state()["games"][str(GRP)]["players"]


def alive():
    return {k: v for k, v in players().items() if v["alive"]}


fails = []


def check(cond, label):
    print(("✅" if cond else "❌"), label)
    if not cond:
        fails.append(label)


# ----1. /mafia guruhda ----
m.handle(msg(1, "Boshlovchi", "/mafia"))
g = m.load_state()["games"].get(str(GRP))
check(g is not None and g["phase"] == "join", "/mafia o'yin yaratdi")
check(any(x[0] == "sendMessage" and "MAFIA" in x[1].get("text", "") for x in SENT), "join xabar yuborildi")

# ----2.4 kishi qo'shiladi ----
for uid, nm in [(1, "Ali"), (2, "Vali"), (3, "Gani"), (4, "Sana")]:
    m.handle(cb(uid, nm, f"mj|{GRP}"))
check(len(players()) == 4, "4 kishi qo'shildi")

# ----3. kamida4 talabi ----
m.handle(msg(1, "Boshlovchi", "/mafia"))  # allaqachon bor → ogohlantirish
check(len(players()) == 4, "takroriy /mafia o'yinni buzmedi")

# ----4. boshlash (faqat boshlovchi) ----
m.handle(cb(9, "Begona", f"ms|{GRP}", "cb2"))
check(phase() == "join", "begona boshlay olmadi")
m.handle(cb(1, "Boshlovchi", f"ms|{GRP}", "cb3"))
check(phase() == "night", "o'yin tunda")
roles = {v["name"]: v["role"] for v in players().values()}
check(list(roles.values()).count("mafia") == 1, f"1 mafiya: {roles}")
check(list(roles.values()).count("sheriff") == 1, "1 sherif")
check(sum(1 for r in roles.values() if r in ("mafia", "sheriff", "villager")) == 4, "rollar to'liq")

# ----5. tungi harakatlar (barcha duty o'yinchilar) ----
night = m.load_state()["games"][str(GRP)]["night"]
mafia_uid = next(u for u, p in players().items() if p["role"] == "mafia")
sheriff_uid = next(u for u, p in players().items() if p["role"] == "sheriff")
victim = next(u for u, p in players().items() if p["role"] == "villager")
m.handle(cb(int(mafia_uid), "Mafiya", f"mn|{GRP}|{victim}", "c4"))
check(phase() == "night", "hali tun (sherif hali tekshirmadi)")
m.handle(cb(int(sheriff_uid), "Sherif", f"mc|{GRP}|{mafia_uid}", "c5"))
check(phase() == "day", "tun tugadi → kun")
g = m.load_state()["games"][str(GRP)]
check(g["players"][victim]["alive"] is False, "qurbon o'ldirildi")
check(len(alive()) == 3, "tirik:3")

# sherif natijasi yuborilganmi
check(
    any(x[0] == "sendMessage" and x[1].get("chat_id") == int(sheriff_uid) and "MAFIYA" in x[1].get("text", "") for x in SENT),
    "sherif natijasi yuborildi (mafia topdi)",
)

# ----6. kun ovozi: mafiyaning ovozi bilan sherifni chiqarish ----
# tirik: mafiya, sherif, villager(2) —3 ta tirik (mafia, sheriff, qolgan villager)
tirik = list(alive().keys())
check(len(tirik) == 3, f"3 tirik: {[players()[u]['name'] for u in tirik]}")
# barcha tiriklar ovoz bersin (mafia → sheriff, sheriff+vil → mafia)
mafia_u = next(u for u in tirik if players()[u]["role"] == "mafia")
others = [u for u in tirik if u != mafia_u]
# mafiya sherifga ovoz beradi, sherif+vil mafiya ovoz beradi (2vs1 → mafiya chiqariladi)
m.handle(cb(int(mafia_u), "M", f"mv|{GRP}|{others[0]}", "v1"))
m.handle(cb(int(others[0]), "S", f"mv|{GRP}|{mafia_u}", "v2"))
check(phase() == "day", "hali kun (3-oyinchi ovoz bermadi)")
m.handle(cb(int(others[1]), "V", f"mv|{GRP}|{mafia_u}", "v3"))
g = m.load_state["games"] if False else m.load_state()["games"].get(str(GRP))
check(g is None, f"o'yin yakunlandi (mafiya chiqarildi → dunyo g'olib): {g is None}")

# ----7. yangi o'yin + timeout tick ----
SENT.clear()
m.handle(msg(1, "Boshlovchi", "/mafia"))
gkey = str(GRP)
m.load_state()["games"][gkey]["created"] = time.time() - 7200
res = m.tick()
check(any("join-expire" in x for x in res["processed"]), "tick join expire")
check(m.load_state()["games"].get(gkey) is None, "eski o'yin o'chirildi")

# ----8. guruhdagi oddiy matn jim ----
SENT.clear()
m.handle(msg(5, "Gapiruvchi", "salom bilan"))
check(SENT == [], "guruhdagi oddiy matn javob bermaydi")

# ----9. shaxsiy /mafia → yo'riqnoma ----
SENT.clear()
m.handle(msg(7, "Foydalanuvchi", "/mafia", chat=777, ctype="private"))
check(any("guruh" in x[1].get("text", "").lower() or "GURUH" in x[1].get("text", "") for x in SENT), "shaxsiy /mafia yo'riqnoma beradi")

# ----10. /status ----
SENT.clear()
m.handle(msg(1, "Boshlovchi", "/mafia"))
m.handle(msg(1, "Boshlovchi", "/status"))
check(any("Holat" in x[1].get("text", "") for x in SENT), "/status ishlaydi")

# ----11. bekor qilish ----
m.handle(cb(1, "Boshlovchi", f"mx|{GRP}", "x1"))
check(m.load_state()["games"].get(str(GRP)) is None, "bekor qilindi")

print("\n" + ("🎉 BARCHA TESTLAR O'TDI" if not fails else f"❌ {len(fails)} ta xato: {fails}"))
sys.exit(1 if fails else 0)
