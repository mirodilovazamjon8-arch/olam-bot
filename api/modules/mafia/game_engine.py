"""ONE MAFIA — o'yin dvijoki (toza holat mashinasi, tarmoq chaqiruvsiz).

Prinsip: barcha funksiyalar SOF — data (dict) ni o'zgartiradi va EFFECT ro'yxatini
qaytaradi. Effect'larni handlers.py `run_fx` bajaradi (Telegram yuborishlari).
Shuning uchun dvijok testda tarmoqsiz to'liq sinovdan o'tadi.

Effect turlari:
  {"t":"send", chat, text, kb?, cid?, mark?}   — guruh/shaxsiy xabar
  {"t":"edit", chat, msg, text, kb?}           — xabarni tahrirlash
  {"t":"dm",   uid, text, kb?, cid?, mark?}    — shaxsiy xabar (mark: ndm/vdm → mid saqlanadi)
  {"t":"answer", cb, text?, alert?}            — callback javobi
  {"t":"stats", results:[...]}                 — statistika yozuvi (bajaruvchi saqlaydi)
  {"t":"need_start", cid}                      — async qatlam: PM tekshiruvi → start_commit
"""

from __future__ import annotations

import time

from ...config import DEFAULT_TIMES, MAX_CAP, MAX_PLAYERS, MIN_PLAYERS
from . import day_phase, night_phase, role_manager, voting
from .role_manager import EMOJI, NAME_UZ, family

PHASE_UZ = {
    "join": "⏳ Kutilmoqda",
    "night": "🌙 Tun",
    "discuss": "☀️ Munozara",
    "vote": "🗳 Ovoz berish",
    "end": "🏆 Tugadi",
}


class EngineError(Exception):
    """Foydalanuvchiga ko'rinadigan xato."""


# ─────────────────────────── yordamchilar ───────────────────────────

def settings(data: dict, cid: int) -> dict:
    st = data.setdefault("settings", {}).get(cid)
    if not st:
        st = {
            "min": MIN_PLAYERS,
            "max": MAX_PLAYERS,
            "times": dict(DEFAULT_TIMES),
            "banned": [],
        }
        data.setdefault("settings", {})[cid] = st
    st.setdefault("times", dict(DEFAULT_TIMES))
    st.setdefault("banned", [])
    return st


def room(data: dict, cid: int, need: bool = True) -> dict | None:
    g = (data.get("games") or {}).get(cid)
    if g is None and need:
        raise EngineError("Bu guruhda faol o'yin yo'q. 🎭 /mafiya bilan boshlang.")
    return g


def names(g: dict) -> dict:
    return {u: p.get("name") or str(u) for u, p in g.get("players", {}).items()}


def alive_uids(g: dict) -> list[int]:
    return [u for u, p in g["players"].items() if p.get("alive")]


def _left(end: float, now: float) -> str:
    s = max(0, int(end - now))
    m, sec = divmod(s, 60)
    return f"{m}:{sec:02d}" if m else f"{sec}s"


def _count(g: dict) -> tuple[int, int]:
    pl = g["players"]
    a = sum(1 for p in pl.values() if p.get("alive"))
    return a, len(pl)


# ─────────────────────────── matnlar ───────────────────────────

def join_text(g: dict, now: float) -> str:
    a, n = _count(g)
    st = g.get("times") or DEFAULT_TIMES
    return (
        "🎭══════ ONE MAFIA ════════\n\n"
        "✨ Yangi o'yin ochildi!\n"
        "📖 Mafiyaga qarshi jang —5-20 kishi\n"
        f"⏱ Ro'yxat yopiladi: {st.get('join',120)} soniya\n"
        f"👥 Ishtirokchilar: {n}/{g.get('max', MAX_PLAYERS)}\n\n"
        "🎮 Tugmani bosing va o'yinga qo'shiling!\n"
        "📋 /qoidalar — to'liq qoidalar"
    )


def board_text(g: dict, now: float) -> str:
    ph = g.get("phase", "join")
    a, n = _count(g)
    lines = ["🎭 ONE MAFIA", f"{PHASE_UZ.get(ph, ph)}"]
    if ph == "join":
        lines += [
            f"👥 Ishtirokchilar: {n}/{g.get('max', MAX_PLAYERS)}",
            f"⏱ Qolgan vaqt: {_left(g.get('join_end', now), now)}",
            f"✅ Kerakli soni: {g.get('min', MIN_PLAYERS)}",
        ]
    elif ph == "night":
        lines += [
            f"⏱ Tun tugadi: {_left((g.get('night') or {}).get('end', now), now)}",
            f"👥 Tirik: {a}/{n}",
        ]
    elif ph == "discuss":
        lines += [
            f"⏱ Munozara tugadi: {_left((g.get('day') or {}).get('end', now), now)}",
            f"👥 Tirik: {a}/{n}",
        ]
    elif ph == "vote":
        day = g.get("day") or {}
        rnd = day.get("round", 1)
        head = "🗳 Ovoz berish" + (" — QAYTA OVOZ" if rnd > 1 else "")
        lines += [
            head,
            f"⏱ Ovoz tugadi: {_left(day.get('end', now), now)}",
            f"👥 Tirik: {a}/{n}",
        ]
    elif ph == "end":
        w = g.get("winner")
        lines.append("🏆 G'olib: " + ("MAFIYA 🩸" if w == "mafia" else "TINCH AHOLI ✨"))
    dead = [p for p in g["players"].values() if not p.get("alive")]
    if dead and ph != "join":
        lines.append(f"✝️ Chiqarilganlar: {len(dead)}")
    return "\n".join(lines)


def players_text(g: dict) -> str:
    nm = names(g)
    ph = g.get("phase")
    rows = ["👥 O'YINCHILAR RO'YXATI", ""]
    for i, (u, p) in enumerate(g["players"].items(), start=1):
        if ph == "end":
            role = p.get("role") or "?"
            mark = "✅" if family(role) == g.get("winner") else "❌"
            rows.append(f"{i}. {nm[u]} — {EMOJI.get(role,'')} {NAME_UZ.get(role,role)} {mark}")
        else:
            mark = "🟢" if p.get("alive") else "✝️"
            rows.append(f"{i}. {mark} {nm[u]}")
    a, n = _count(g)
    rows.append("")
    rows.append(f"Tirik: {a}/{n}")
    return "\n".join(rows)


def status_text(g: dict, now: float) -> str:
    a, n = _count(g)
    return (
        f"📊 {PHASE_UZ.get(g.get('phase'), '?')}\n"
        f"👥 Tirik: {a}/{n}\n"
        f"🏆 G'olib: " + (
            {"mafia": "MAFIYA 🩸", "civ": "TINCH AHOLI ✨"}.get(g.get("winner") or "", "—")
        )
    )


def menu_text() -> str:
    return (
        "🎮 O'YINLAR\n"
        "━━━━━━━━━━━━━\n"
        "🎭 ONE MAFIA — guruhdagi premium Mafia o'yini\n\n"
        "🔧 O'yin yaratish — guruhga qo'shish va boshlash\n"
        "📖 Qoidalar — to'liq o'yin qoidalari\n"
        "🏆 Reyting — eng yaxshi o'yinchilar TOP10\n"
        "👤 Profil — shaxsiy statistikangiz\n"
        "📊 Statistikam — batafsil raqamlar"
    )


def rules_text() -> str:
    return (
        "📖 ONE MAFIA — QOIDALAR\n"
        "━━━━━━━━━━━━━\n"
        "🎯 Maqsad:\n"
        "• Tinch aholi — barcha mafiyani topib chiqarish\n"
        "• Mafiya — tirik o'yinchilar soniga tenglashish\n\n"
        "🎭 Rollar:\n"
        "🔫 DON — mafiyaboshlig'i, tenglikda so'nggi so'z\n"
        "🔫 MAFIA — tunda qurbon tanlaydi\n"
        "🕵️ KOMISSAR — tunda bir kishini tekshiradi\n"
        "👨‍⚕️ DOKTOR — tunda bir kishini saqlaydi\n"
        "👨‍🌾 TINCH AHOLI — ovoz beradi va mafiyani topadi\n\n"
        "⏱ Bosqichlar:\n"
        "1️⃣ Ro'yxat —120 soniya, /mafiya bilan ochiladi\n"
        "2️⃣ 🌙 Tun —30 soniya (harakatlar maxfiy)\n"
        "3️⃣ ☀️ Kun —60 soniya munozara\n"
        "4️⃣ 🗳 Ovoz —30 soniya yashirin ovoz\n"
        "5️⃣ Teng ovoz — qayta ovoz, yana teng — hech kim chiqmaydi\n\n"
        "🏆 G'alaba:\n"
        "• Mafia tugaganda → Tinch aholi g'olib\n"
        "• Mafia = tiriklar → Mafiya g'olib\n\n"
        "Buyruqlar: /mafiya /qoshilish /boshlash /holat /qoidalar /reyting /profil"
    )


# ─────────────────────────── xona: ochish / qo'shilish ───────────────────────────

def create_room(data: dict, cid: int, uid: int, now: float | None = None) -> list:
    now = now if now is not None else time.time()
    st = settings(data, cid)
    g = (data.get("games") or {}).get(cid)
    if g is not None and g.get("phase") != "end":
        raise EngineError(
            "Bu guruhda o'yin allaqachon davom etmoqda. ⏳\n"
            "/holat — holat, /bekor — bekor qilish."
        )
    g = {
        "phase": "join",
        "creator": uid,
        "created": now,
        "min": st["min"],
        "max": st["max"],
        "times": dict(st["times"]),
        "players": {},
        "join_end": now + float(st["times"].get("join", 120)),
        "board": None,
        "winner": None,
        "night": None,
        "day": None,
    }
    data.setdefault("games", {})[cid] = g
    data["_dirty"] = True
    return [
        {
            "t": "send",
            "chat": cid,
            "text": join_text(g, now),
            "kb": _join_kb(cid),
            "cid": cid,
            "mark": "board",
        }
    ]


def _join_kb(cid: int):
    from . import keyboards  # yumaloq import — tsikl yo'q
    return keyboards.join(cid)


def _board_kb(cid: int, phase: str):
    from . import keyboards
    return keyboards.board(cid, phase)


def join(data: dict, cid: int, uid: int, name: str, now: float | None = None) -> list:
    now = now if now is not None else time.time()
    g = room(data, cid)
    if g.get("phase") != "join":
        raise EngineError("Ro'yxat yopilgan — o'yin boshlangan. ⏳ /holat")
    st = settings(data, cid)
    if uid in st.get("banned", []):
        raise EngineError("Siz bu guruhda o'yinga cheklangansiz. 🚫")
    if uid in g["players"]:
        raise EngineError("Siz allaqachon ro'yxatdasiz. ✅")
    if len(g["players"]) >= int(g.get("max", MAX_PLAYERS)):
        raise EngineError(f"Xona to'ldi ({g.get('max')}). ⛔")
    g["players"][uid] = {
        "name": (name or "O'yinchi").strip()[:32] or "O'yinchi",
        "alive": True,
        "role": None,
    }
    data["_dirty"] = True
    return [
        {
            "t": "edit",
            "chat": cid,
            "msg": g.get("board"),
            "text": join_text(g, now),
            "kb": _join_kb(cid),
        }
    ] if g.get("board") else []


def leave(data: dict, cid: int, uid: int, now: float | None = None) -> list:
    now = now if now is not None else time.time()
    g = room(data, cid)
    ph = g.get("phase")
    nm = names(g)
    who = nm.get(uid, str(uid))
    if ph == "join":
        if uid not in g["players"]:
            raise EngineError("Siz ro'yxatda emassiz. 🚫")
        del g["players"][uid]
        data["_dirty"] = True
        return [
            {
                "t": "edit",
                "chat": cid,
                "msg": g.get("board"),
                "text": join_text(g, now),
                "kb": _join_kb(cid),
            }
        ] if g.get("board") else []
    if ph == "end":
        raise EngineError("O'yin tugagan. 🏆 /mafiya — yangi o'yin.")
    # o'yin davomida chiqish = o'zini chiqarish
    p = g["players"].get(uid)
    if not p or not p.get("alive"):
        raise EngineError("Siz allaqachon chiqgansiz. 🚫")
    p["alive"] = False
    data["_dirty"] = True
    fx: list = []
    fx.append(
        {"t": "send", "chat": cid,
         "text": f"🚪 {who} o'yindan chiqdi."}
    )
    win = _winner(g)
    if win:
        fx += _finish(g, cid, win)
    else:
        fx += _board_edit(g, cid, now)
        # ovoz bosqichida chiqsa — qolganlar ovoz berib bo'lgan bo'lsa, hal etish
        if ph == "vote" and day_phase.all_voted(g):
            fx += _resolve_vote(data, cid, g, now)
    return fx


# ─────────────────────────── boshlash (PM tekshiruvi bilan) ───────────────────────────

def start_request(data: dict, cid: int, uid: int, as_admin: bool = False) -> list:
    """O'yinni boshlash so'rovi → need_start effect (async PM tekshiruvi)."""
    g = room(data, cid)
    if g.get("phase") != "join":
        raise EngineError("O'yin allaqachon boshlangan. 🌙 /holat")
    if uid != g.get("creator") and not as_admin:
        raise EngineError("Faqat xonochi yoki admin boshlaydi. 🎛 /boshqaruv")
    if len(g["players"]) < int(g.get("min", MIN_PLAYERS)):
        raise EngineError(
            f"Kamida {g.get('min')} kishi kerak — hozir {len(g['players'])} ta. 👥"
        )
    return [{"t": "need_start", "cid": cid}]


def start_commit(data: dict, cid: int, failed: list[int], now: float | None = None) -> list:
    """PM tekshiruvi natijasi: failed bo'sh → rollar + tun; aks holda ogohlantirish."""
    now = now if now is not None else time.time()
    g = (data.get("games") or {}).get(cid)
    if not g or g.get("phase") != "join":
        return []
    nm = names(g)
    if failed:
        #60 soniya kechikish — takroriy ogohlantirish spam bo'lmasin
        g["join_end"] = now + 60
        data["_dirty"] = True
        who = ", ".join(f"@{nm.get(u, u)}" for u in failed)
        return [
            {
                "t": "send",
                "chat": cid,
                "text": (
                    "⚠️ O'yin boshlanmadi!\n\n"
                    f"Botga /start boshmaganlar: {who}\n\n"
                    "Ularga ayting: botda /start bosing.\n"
                    "Keyin /boshlash ni qayta bosing yoki60 soniya kuting."
                ),
            }
        ]
    # —— rollar taqsimlanadi ——
    uids = list(g["players"].keys())
    roles = role_manager.assign(len(uids))
    for u, r in zip(uids, roles):
        g["players"][u]["role"] = r
        g["players"][u]["alive"] = True
    night_phase.init(g, now, g.get("times") or DEFAULT_TIMES)
    data["_dirty"] = True
    fx: list = [
        {
            "t": "send",
            "chat": cid,
            "text": (
                "🎲══ Rollar taqsimlandi ══\n\n"
                "Shaxsiy xabarlaringizni tekshiring! 🔒\n"
                "🌙 Tun boshlandi —30 soniya."
            ),
        }
    ]
    fx += _night_prompts(g, cid, now)
    fx += _board_edit(g, cid, now)
    return fx


def force_start(data: dict, cid: int, uid: int, as_admin: bool = False,
                now: float | None = None) -> list:
    """/majburiyboshlash — kutishni e'tiborsiz, lekin minimum talab qilinadi."""
    return start_request(data, cid, uid, as_admin=as_admin)


# ─────────────────────────── tun ───────────────────────────

def _night_prompts(g: dict, cid: int, now: float) -> list:
    from . import keyboards
    act = night_phase.actors(g)
    nm = names(g)
    fx: list = []
    titles = {
        "kill": ("🌙 TUN — qurbon tanlang", "Tirik o'yinchilardan birini tanlang.\nOvozlar maxfiy."),
        "save": ("🌙 TUN — himoya qil", "Kimni o'limdan saqlaysiz? (o'zingiz mumkin)"),
        "check": ("🌙 TUN — tekshiruv", "Kimni mafiya ekanini tekshirasiz?"),
    }
    for kind in ("kill", "save", "check"):
        title, hint_t = titles[kind]
        for uid in act[kind]:
            tgts = night_phase.targets(g, uid, kind)
            fx.append({
                "t": "dm", "uid": uid, "cid": cid, "mark": "ndm",
                "text": f"{title}\n\n{hint_t}\n\nQolgan vaqt: {_left((g.get('night') or {}).get('end', now), now)}",
                "kb": keyboards.night(kind, cid, tgts, nm),
            })
    return fx


def night_action(data: dict, cid: int, uid: int, kind: str, target: int,
                 now: float | None = None) -> list:
    now = now if now is not None else time.time()
    g = room(data, cid)
    err = night_phase.act(g, uid, kind, target, now)
    if err:
        raise EngineError(err)
    data["_dirty"] = True
    nm = names(g)
    fx: list = []
    night = g.get("night") or {}
    mid = (night.get("dm") or {}).get(uid)
    if mid:
        fx.append({
            "t": "edit", "chat": uid, "msg": mid,
            "text": (
                f"✅ Tanlovingiz qabul qilindi.\n"
                f"Maqsad: {nm.get(target, target)}\n"
                f"Tun tugadi: {_left(night.get('end', now), now)}"
            ),
        })
    else:
        fx.append({"t": "dm", "uid": uid, "cid": cid, "text": "✅ Tanlovingiz qabul qilindi."})
    if night_phase.done(g):
        fx += _resolve_night(data, cid, g, now)
    else:
        fx += _board_edit(g, cid, now)
    return fx


def _resolve_night(data: dict, cid: int, g: dict, now: float) -> list:
    res = night_phase.resolve(g)
    times = g.get("times") or DEFAULT_TIMES
    nm = names(g)
    fx: list = []
    # komissar natijasi — faqat o'ziga
    for kom, is_maf in (res.get("check") or {}).items():
        verdict = "🩸 U MAFIA!" if is_maf else "✅ U tinch aholi."
        fx.append({"t": "dm", "uid": kom, "cid": cid,
                   "text": f"🔍 Tekshiruv natijasi:\n\n{verdict}"})
    # tong e'loni
    if res["reason"] == "kill" and res["victim"] is not None:
        v = res["victim"]
        g["players"][v]["alive"] = False
        head = f"☀️════ TONG OTDI ════\n\n🩸 Tunda {nm.get(v, v)} o'ldirildi!"
    elif res["reason"] == "saved":
        head = "☀️════ TONG OTDI ════\n\n🛡 Doktor himoya qildi — hech kim o'lmadi!"
    elif res["reason"] == "stalemate":
        head = "☀️════ TONG OTDI ════\n\n🤝 Mafiya kelisha olmadi — bu tun qurbon yo'q."
    else:
        head = "☀️════ TONG OTDI ════\n\n🌙 Tun o'tdi — hech kim o'lmadi."
    data["_dirty"] = True
    fx.append({"t": "send", "chat": cid, "text": head})
    win = _winner(g)
    if win:
        fx += _finish(g, cid, win)
        return fx
    # → kun: munozara
    day_phase.init_discuss(g, now, times)
    fx.append({
        "t": "send", "chat": cid,
        "text": (
            f"☀️ Munozara boshlandi — {int(times.get('discuss',60))} soniya.\n"
            f"Keyin yashirin ovoz boshlanadi. 🗳"
        ),
    })
    fx += _board_edit(g, cid, now)
    return fx


# ─────────────────────────── kun: munozara + ovoz ───────────────────────────

def vote_action(data: dict, cid: int, uid: int, target: int,
                now: float | None = None) -> list:
    now = now if now is not None else time.time()
    g = room(data, cid)
    err = day_phase.cast(g, uid, target, now)
    if err:
        raise EngineError(err)
    data["_dirty"] = True
    nm = names(g)
    day = g.get("day") or {}
    fx: list = []
    mid = (day.get("dm") or {}).get(uid)
    if mid:
        fx.append({
            "t": "edit", "chat": uid, "msg": mid,
            "text": (
                f"🗳 Ovozingiz yashirin qabul qilindi.\n"
                f"Tanlangan: {nm.get(target, target)}\n"
                f"Ovoz tugadi: {_left(day.get('end', now), now)}"
            ),
        })
    else:
        fx.append({"t": "dm", "uid": uid, "cid": cid,
                   "text": "🗳 Ovozingiz yashirin qabul qilindi."})
    if day_phase.all_voted(g):
        fx += _resolve_vote(data, cid, g, now)
    else:
        fx += _board_edit(g, cid, now)
    return fx


def _open_vote(data: dict, cid: int, g: dict, now: float) -> list:
    from . import keyboards
    times = g.get("times") or DEFAULT_TIMES
    day_phase.init_vote(g, now, times)
    nm = names(g)
    data["_dirty"] = True
    fx: list = [
        {
            "t": "send", "chat": cid,
            "text": (
                "🗳 ═══ OVOZ BOSHLANDI ═══\n\n"
                f"Yashirin ovoz — {int(times.get('vote',30))} soniya.\n"
                "Kimni o'yindan chiqaramiz? Tanlangingiz shaxsiy xabarda."
            ),
        }
    ]
    day = g["day"]
    for uid in day_phase.alive(g):
        tgts = day_phase.vote_targets(g, uid)
        fx.append({
            "t": "dm", "uid": uid, "cid": cid, "mark": "vdm",
            "text": (
                "🗳 YASHIRIN OVОZ\n\n"
                "O'yinga chiqmoqchi bo'lgan o'yinchini tanlang.\n"
                f"Ovoz tugadi: {_left(day.get('end', now), now)}"
            ),
            "kb": keyboards.vote(cid, tgts, nm),
        })
    fx += _board_edit(g, cid, now)
    return fx


def _resolve_vote(data: dict, cid: int, g: dict, now: float) -> list:
    times = g.get("times") or DEFAULT_TIMES
    day = g.get("day") or {}
    nm = names(g)
    t = day_phase.tally(g)
    fx: list = []
    data["_dirty"] = True

    if t["top"] is None and not t["tied"]:
        fx.append({"t": "send", "chat": cid,
                   "text": "🗳 Hech kim ovoz bermadi — hech kim chiqmadi."})
        return _next_night(data, cid, g, now)

    if t["top"] is not None:
        v = t["top"]
        cnt = t["counts"].get(v, 0)
        g["players"][v]["alive"] = False
        fx.append({
            "t": "send", "chat": cid,
            "text": f"🗳 ═══ OVОZ NATIJASI ═══\n\n🚶 {nm.get(v, v)} — {cnt} ta ovoz.\nO'yindan chiqarildi!",
        })
        win = _winner(g)
        if win:
            fx += _finish(g, cid, win)
            return fx
        return fx + _next_night(data, cid, g, now)

    # —— teng ovoz ——
    tied = t["tied"]
    rnd = int(day.get("round", 1))
    if rnd == 1:
        day_phase.init_vote(g, now, times, cands=tied)
        cand_names = ", ".join(nm.get(u, str(u)) for u in tied)
        fx.append({
            "t": "send", "chat": cid,
            "text": (
                "🤝 TENG OVOZ!\n\n"
                f"Nomzodlar: {cand_names}\n"
                "Qayta ovoz boshlandi — faqat shularga ovoz bering. ⏱"
            ),
        })
        day = g["day"]
        for uid in day_phase.alive(g):
            tgts = day_phase.vote_targets(g, uid)
            if not tgts:
                continue
            from . import keyboards as _kb
            fx.append({
                "t": "dm", "uid": uid, "cid": cid, "mark": "vdm",
                "text": (
                    "🗳 QAYTA OVОZ (2-tur)\n\n"
                    "Faqat teng qolgan nomzodlarga ovoz bering.\n"
                    f"Ovoz tugadi: {_left(day.get('end', now), now)}"
                ),
                "kb": _kb.vote(cid, tgts, nm),
            })
        fx += _board_edit(g, cid, now)
        return fx

    fx.append({
        "t": "send", "chat": cid,
        "text": "🤝 Yana teng ovoz — hech kim chiqmadi. O'yin davom etadi!",
    })
    return fx + _next_night(data, cid, g, now)


def _next_night(data: dict, cid: int, g: dict, now: float) -> list:
    times = g.get("times") or DEFAULT_TIMES
    night_phase.init(g, now, times)
    data["_dirty"] = True
    fx: list = [
        {
            "t": "send", "chat": cid,
            "text": f"🌙 ═══ TUN BOSHLANDI ═══\n\n{int(times.get('night',30))} soniya — harakatlar maxfiy.",
        }
    ]
    fx += _night_prompts(g, cid, now)
    fx += _board_edit(g, cid, now)
    return fx


# ─────────────────────────── g'alaba / yakun ───────────────────────────

def _winner(g: dict) -> str | None:
    pl = g["players"]
    mf = sum(1 for p in pl.values() if p.get("alive") and family(p.get("role") or "civ") == "mafia")
    cw = sum(1 for p in pl.values() if p.get("alive") and family(p.get("role") or "civ") == "civ")
    if mf == 0 and cw > 0:
        return "civ"
    if mf > 0 and mf >= cw:
        return "mafia"
    return None


def _finish(g: dict, cid: int, winner: str) -> list:
    g["phase"] = "end"
    g["winner"] = winner
    nm = names(g)
    head = (
        "🏆══════ NATIJA ══════\n\n"
        + ("MAFIYA G'OLIB! 🩸" if winner == "mafia" else "TINCH AHOLI G'OLIB! ✨")
    )
    lines = [head, "", "🎭 Rollar ochiq:", ""]
    results = []
    for u, p in g["players"].items():
        role = p.get("role") or "civ"
        mark = "✅" if family(role) == winner else "❌"
        state = "" if p.get("alive") else "✝️"
        lines.append(f"• {nm[u]} — {EMOJI.get(role,'')} {NAME_UZ.get(role,role)} {mark}{state}")
        results.append({
            "uid": u, "name": nm[u], "role": role,
            "won": family(role) == winner,
        })
    lines += ["", "🔄 /qayta — qayta o'ynash"]
    from . import keyboards
    fx: list = [
        {"t": "send", "chat": cid, "text": "\n".join(lines),
         "kb": keyboards.result(cid)},
        {"t": "stats", "results": results},
    ]
    fx += _board_edit(g, cid, time.time())
    return fx


def again(data: dict, cid: int, now: float | None = None) -> list:
    """/qayta — xonni saqlab, yangi tur (o'yinchilar qoladi)."""
    now = now if now is not None else time.time()
    g = room(data, cid)
    if g.get("phase") != "end":
        raise EngineError("O'yin hali tugmagan. ⏳ /bekor — bekor qilish.")
    st = settings(data, cid)
    g.update({
        "phase": "join",
        "created": now,
        "min": st["min"],
        "max": st["max"],
        "times": dict(st["times"]),
        "join_end": now + float(st["times"].get("join", 120)),
        "winner": None,
        "night": None,
        "day": None,
    })
    for p in g["players"].values():
        p["alive"] = True
        p["role"] = None
    data["_dirty"] = True
    return [
        {
            "t": "send", "chat": cid, "text": join_text(g, now),
            "kb": _join_kb(cid), "cid": cid, "mark": "board",
        }
    ]


# ─────────────────────────── bekor qilish ───────────────────────────

def cancel(data: dict, cid: int, uid: int, as_admin: bool = False,
           now: float | None = None) -> list:
    g = room(data, cid)
    if uid != g.get("creator") and not as_admin:
        raise EngineError("Faqat xonochi yoki admin bekor qiladi. 🎛 /boshqaruv")
    fx = [{"t": "send", "chat": cid, "text": "⛔ O'yin bekor qilindi."}]
    if g.get("board"):
        fx.append({"t": "edit", "chat": cid, "msg": g["board"],
                   "text": "⛔ ONE MAFIA — o'yin bekor qilindi."})
    del data["games"][cid]
    data["_dirty"] = True
    return fx


# ─────────────────────────── sozlamalar (admin) ───────────────────────────

def set_limit(data: dict, cid: int, kind: str, value: int) -> str:
    st = settings(data, cid)
    if kind == "min":
        if not (MIN_PLAYERS <= value <= MAX_CAP):
            raise EngineError(f"Min {MIN_PLAYERS}..{MAX_CAP} oralig'ida bo'lishi kerak.")
        st["min"] = value
        if value > st["max"]:
            st["max"] = value
    else:
        if not (MIN_PLAYERS <= value <= MAX_CAP):
            raise EngineError(f"Max {MIN_PLAYERS}..{MAX_CAP} oralig'ida bo'lishi kerak.")
        st["max"] = value
        if value < st["min"]:
            st["min"] = value
    # faol xona "kutish" bosqichida bo'lsa — jonli yangilanadi
    g = (data.get("games") or {}).get(cid)
    if g and g.get("phase") == "join":
        g["min"], g["max"] = st["min"], st["max"]
    data["_dirty"] = True
    return f"✅ Sozlama: minimal {st['min']} kishi, maksimal {st['max']} kishi."


def set_time(data: dict, cid: int, key: str, seconds: int) -> str:
    allowed = {"join": (30, 600), "night": (15, 300), "discuss": (30, 300), "vote": (15, 300)}
    if key not in allowed:
        raise EngineError("Tugmasi: join | night | discuss | vote\nMisol: /vaqt night 45")
    lo, hi = allowed[key]
    if not (lo <= seconds <= hi):
        raise EngineError(f"{key}: {lo}..{hi} soniya oralig'i.")
    st = settings(data, cid)
    st["times"][key] = seconds
    g = (data.get("games") or {}).get(cid)
    if g and g.get("phase") == "join" and key == "join":
        g["times"]["join"] = seconds
        g["join_end"] = g.get("created", time.time()) + seconds
    data["_dirty"] = True
    labels = {"join": "Ro'yxat", "night": "Tun", "discuss": "Munozara", "vote": "Ovoz"}
    return f"✅ {labels[key]} vaqti: {seconds} soniya."


def ban(data: dict, cid: int, uid: int, name: str) -> str:
    st = settings(data, cid)
    if uid not in st["banned"]:
        st["banned"].append(uid)
    data["_dirty"] = True
    return f"🚫 {name} o'yinga cheklandi. (/cheklovniolish — olib tashlash)"


def unban(data: dict, cid: int, uid: int, name: str) -> str:
    st = settings(data, cid)
    if uid in st["banned"]:
        st["banned"].remove(uid)
        data["_dirty"] = True
        return f"✅ {name} cheklov olib tashlandi."
    return f"{name} cheklangan emas."


def ban_list(data: dict, cid: int) -> str:
    st = settings(data, cid)
    if not st["banned"]:
        return "📋 Cheklangan o'yinchilar yo'q."
    return "📋 Cheklanganlar:\n" + "\n".join(f"• ID {u}" for u in st["banned"])


# ─────────────────────────── boshqaruv paneli ───────────────────────────

def admin_panel(data: dict, cid: int, now: float | None = None) -> str:
    now = now if now is not None else time.time()
    st = settings(data, cid)
    g = (data.get("games") or {}).get(cid)
    times = (g or st).get("times", st["times"])
    phase = PHASE_UZ.get(g.get("phase"), "o'yin yo'q") if g else "o'yin yo'q"
    return (
        "🎛 BOSHQARUV PANELI\n"
        "━━━━━━━━━━━━━\n"
        f"🎮 Holat: {phase}\n"
        f"👥 Min/Max: {st['min']}/{st['max']}\n"
        f"⏱ Ro'yxat: {times.get('join')}s | Tun: {times.get('night')}s\n"
        f"☀️ Munozara: {times.get('discuss')}s | 🗳 Ovoz: {times.get('vote')}s\n"
        f"🚫 Cheklangan: {len(st['banned'])} ta\n"
        "━━━━━━━━━━━━━\n"
        "O'zgartirish buyruqlari:\n"
        "/minson 6 — minimal ishtirokchi\n"
        "/maxson 15 — maksimal ishtirokchi\n"
        "/vaqt night 45 — tun vaqti\n"
        "/majburiyboshlash — darhol boshlash\n"
        "/tugatish — o'yinni yopish\n"
        "/cheklash (javob) — cheklash\n"
        "/cheklovniolish (javob) — cheklovni olish"
    )


# ─────────────────────────── tick (avtomatik vaqt) ───────────────────────────

def tick_games(data: dict, now: float | None = None) -> list:
    """Barcha xonalarni vaqt bo'yicha ilgari suradi. Effect ro'yxati."""
    now = now if now is not None else time.time()
    fx: list = []
    for cid, g in list((data.get("games") or {}).items()):
        try:
            ph = g.get("phase")
            if ph == "join":
                if now >= float(g.get("join_end", 0)):
                    if len(g.get("players") or {}) >= int(g.get("min", MIN_PLAYERS)):
                        fx.append({"t": "need_start", "cid": cid})
                    else:
                        txt = (
                            "⏰ Vaqt tugadi — ishtirokchi kam "
                            f"({len(g['players'])}/{g.get('min')}).\n"
                            "O'yin bekor qilindi."
                        )
                        if g.get("board"):
                            fx.append({
                                "t": "edit", "chat": cid, "msg": g["board"],
                                "text": txt,
                            })
                        else:
                            fx.append({"t": "send", "chat": cid, "text": txt})
                        del data["games"][cid]
                        data["_dirty"] = True
            elif ph == "night":
                n = g.get("night") or {}
                if night_phase.done(g) or now >= float(n.get("end", 0)):
                    fx += _resolve_night(data, cid, g, now)
            elif ph == "discuss":
                day = g.get("day") or {}
                if now >= float(day.get("end", 0)):
                    fx += _open_vote(data, cid, g, now)
            elif ph == "vote":
                day = g.get("day") or {}
                if day_phase.all_voted(g) or now >= float(day.get("end", 0)):
                    fx += _resolve_vote(data, cid, g, now)
        except Exception:
            continue  # bitta xona xatosi boshqasini to'xtatmasin
    return fx


def _board_edit(g: dict, cid: int, now: float) -> list:
    if not g.get("board"):
        return []
    return [{
        "t": "edit", "chat": cid, "msg": g["board"],
        "text": board_text(g, now), "kb": _board_kb(cid, g.get("phase", "join")),
    }]
