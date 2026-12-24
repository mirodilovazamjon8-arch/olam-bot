"""@onesuperapp bot — Vercel serverless webhook (WSGI).

- /start → xush kelibsiz xabari + Open App (mini app) + rangli menyu
- Tugmalar: Boshlash, Mafia, Retseptlar, Qo'llab-quvvatlash
- Bot API 9.4: style (success=yo'shil) + icon_custom_emoji_id (animatsiyali emoji)
  Ikonkalar Premium talab qiladi — Telegram rad etsa, oddiy emoji ga tushadi.
- GURUH MAFIA: botni guruhga qo'shing → /mafia → qo'shilish → rollar DMda
  → tun (o'ldirish/davolash/tekshir) → kun (ovoz berish) → g'olibgacha.
  O'yin holati maxfiy GitHub repo'da (GH_TOKEN + STATE_REPO), timeoutlar /tick da.
"""

import json
import os
import random
import time
import urllib.error
import urllib.request

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}"

# Mini App manzili — "Open App" tugmasi shuni ochadi
OPEN_APP_URL = "https://olam-miniapp.vercel.app"

# Tasdiqlangan custom emoji ID lari (getCustomEmojiStickers bilan tekshirilgan)
ICON_START = "5445284980978621387"    # 🚀
ICON_MAFIA = "5891093751555694829"    # 🎭
ICON_RECIPES = "5388747006451655179"  # 🍳
ICON_SUPPORT = "6007938409857815902"  # 🎧

OPEN_APP_INLINE = [
    [
        {
            "text": "🚀 Boshlash",
            "web_app": {"url": OPEN_APP_URL},
            "style": "success",
        }
    ]
]

GROUP_MAFIA_HELP = (
    "👥 GURUH MAFIA\n\n"
    "Botni guruhga qo'shing va /mafia deb yozing.\n"
    "Kamida4 kishi qo'shiladi → Boshlash.\n"
    "Rollar shaxsiy chatda keladi: Mafiya, Shifokor, Sherif, Ko'chachi.\n"
    "🌙 Tun — o'ldirish/davolash, ☀️ Kun — ovoz berish.\n\n"
    "Buyruqlar: /mafia — o'yin, /join — qo'shilish, /status — holat"
)


def _menu(icon: bool) -> dict:
    """Pastki menyu:1-uzun Boshlash, keyin Mafia|Retseptlar, Qo'llab-quvvatlash."""
    if icon:
        rows = [
            [
                {
                    "text": "Boshlash",
                    "style": "success",
                    "icon_custom_emoji_id": ICON_START,
                    "web_app": {"url": OPEN_APP_URL},
                }
            ],
            [
                {
                    "text": "Guruhda mafia",
                    "style": "success",
                    "icon_custom_emoji_id": ICON_MAFIA,
                },
                {
                    "text": "Retseptlar",
                    "style": "success",
                    "icon_custom_emoji_id": ICON_RECIPES,
                },
            ],
            [
                {
                    "text": "Qo'llab-quvvatlash",
                    "style": "success",
                    "icon_custom_emoji_id": ICON_SUPPORT,
                }
            ],
        ]
    else:
        rows = [
            [
                {
                    "text": "🚀 Boshlash",
                    "style": "success",
                    "web_app": {"url": OPEN_APP_URL},
                }
            ],
            [
                {"text": "🎭 Guruhda mafia", "style": "success"},
                {"text": "🍳 Retseptlar", "style": "success"},
            ],
            [{"text": "🎧 Qo'llab-quvvatlash", "style": "success"}],
        ]
    return {
        "keyboard": rows,
        "resize_keyboard": True,
        "is_persistent": True,
    }


def _api(method: str, payload: dict) -> None:
    req = urllib.request.Request(
        f"{API}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10):
        pass


def _apiq(method: str, payload: dict, timeout: int = 6):
    """Telegram API — natijani qaytaradi, xato bo'lsa raise qiladi."""
    req = urllib.request.Request(
        f"{API}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8") or "{}")
    if not data.get("ok"):
        raise RuntimeError(data.get("description") or "api error")
    return data.get("result")


def send(
    chat_id,
    text: str,
    inline: list | None = None,
    menu: bool = False,
) -> None:
    """Xabar yuboradi. menu=True — rangli menyu ilova qilinadi.

    Menyu avval ikonkali (animatsiyali emoji) variantda yuboriladi;
    Telegram rad etsa — oddiy emoji variantga tushadi.
    """
    if menu:
        variants = [_menu(True), _menu(False)]
    elif inline is not None:
        variants = [{"inline_keyboard": inline}]
    else:
        variants = [None]

    for markup in variants:
        payload = {"chat_id": chat_id, "text": text}
        if markup is not None:
            payload["reply_markup"] = json.dumps(markup)
        try:
            _api("sendMessage", payload)
            return
        except Exception:
            continue


def _btn(text: str, label: str) -> bool:
    """Tugma matnini tekshiradi (ikonkali va oddiy variantlarda)."""
    t = text.strip()
    return t == label or t.endswith(" " + label)


# =========================================================================
# GURUH MAFIA — o'yin dvijoki
# =========================================================================

GH_TOKEN = os.environ.get("GH_TOKEN", "")
STATE_REPO = os.environ.get("STATE_REPO", "")  # masalan: user/olam-mafia-state (maxfiy)
_MEM: dict = {"games": {}}  # repo sozlanmagan bo'lsa (dev)
_SHA: dict = {}  # oxirgi state.json sha (cache)
_STATE_URL = (
    f"https://api.github.com/repos/{STATE_REPO}/contents/state.json"
    if STATE_REPO
    else ""
)

MIN_N, MAX_N = 4, 20
JOIN_T, NIGHT_T, DAY_T = 3600.0, 180.0, 150.0


def _gh(method: str, url: str, payload: dict | None = None, timeout: int = 6):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
            "Authorization": f"token {GH_TOKEN}",
            "User-Agent": "olam-bot",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def load_state() -> dict | None:
    """Holatni yuklaydi. None = server xatosi (yozmaslik kerak — o'chirmaslik uchun)."""
    if not (GH_TOKEN and STATE_REPO):
        return _MEM
    try:
        d = _gh("GET", _STATE_URL)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            _SHA.pop("sha", None)
            return {"games": {}}  # fayl hali yo'q — bo'sh holat
        return None
    except Exception:
        return None
    try:
        import base64

        _SHA["sha"] = d.get("sha") or ""
        content = base64.b64decode(d.get("content") or "").decode("utf-8")
        st = json.loads(content or "{}")
        if not isinstance(st.get("games"), dict):
            st = {"games": {}}
        return st
    except Exception:
        return None


def save_state(st: dict) -> None:
    if not (GH_TOKEN and STATE_REPO):
        # dev rejim: load_state o'zi _MEM ni qaytaradi — o'zini tozalamang
        if st is not _MEM:
            _MEM.clear()
            _MEM.update(st)
        return
    import base64

    content = base64.b64encode(
        json.dumps(st, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")
    payload = {
        "message": f"state {int(time.time())}",
        "content": content,
    }
    if _SHA.get("sha"):
        payload["sha"] = _SHA["sha"]
    try:
        d = _gh("PUT", _STATE_URL, payload)
        sha = (d.get("content") or {}).get("sha")
        if sha:
            _SHA["sha"] = sha
        return
    except Exception:
        pass
    #409 (sha eskirgan) yoki fayl yo'q — yangi sha bilan qayta urinish
    try:
        meta = _gh("GET", _STATE_URL)
        payload["sha"] = meta.get("sha")
        d = _gh("PUT", _STATE_URL, payload)
        sha = (d.get("content") or {}).get("sha")
        if sha:
            _SHA["sha"] = sha
    except Exception:
        try:
            d = _gh("PUT", _STATE_URL, payload)  # fayl yo'q bo'lsa — yaratish
            sha = (d.get("content") or {}).get("sha")
            if sha:
                _SHA["sha"] = sha
        except Exception:
            pass


def _answer(cb_id: str, text: str | None = None, alert: bool = False) -> None:
    payload = {"callback_query_id": cb_id}
    if text:
        payload["text"] = text
        payload["show_alert"] = bool(alert)
    try:
        _apiq("answerCallbackQuery", payload)
    except Exception:
        pass


def _edit(chat_id, message_id: int, text: str, inline: list | None = None) -> None:
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "reply_markup": json.dumps(
            {"inline_keyboard": inline or []}
        ),
    }
    try:
        _apiq("editMessageText", payload)
    except Exception:
        pass


def _pname(u: dict) -> str:
    n = (u.get("first_name") or u.get("username") or "O'yinchi").strip()
    return n[:16]


def _players_line(g: dict) -> str:
    ps = list(g.get("players", {}).values())
    if not ps:
        return "—"
    return "\n".join(
        f"{i}. {p['name']}" for i, p in enumerate(ps, 1)
    )


def _join_text(g: dict) -> str:
    n = len(g.get("players", {}))
    return (
        "🎭 MAFIA — guruh o'yini\n\n"
        f"Boshlovchi: {g.get('starter_name', '—')}\n"
        f"O'yinchilar: {n}/{MAX_N}\n\n"
        f"{_players_line(g)}\n\n"
        "🎮 — qo'shilish (PM orqali)\n"
        "▶️ — boshlash (kamida4 kishi)\n"
        "✕ — bekor qilish"
    )


def _join_kb(cid: str) -> list:
    return [
        [{"text": "🎮 Qo'shilish", "callback_data": f"mj|{cid}"}],
        [
            {"text": "▶️ Boshlash", "callback_data": f"ms|{cid}"},
            {"text": "✕ Bekor", "callback_data": f"mx|{cid}"},
        ],
    ]


def _alive(g: dict) -> dict:
    return {k: v for k, v in g.get("players", {}).items() if v.get("alive")}


def _assign_roles(n: int) -> list:
    nmaf = 2 if n >= 7 else 1
    ndoc = 1 if n >= 5 else 0
    roles = ["mafia"] * nmaf + ["doctor"] * ndoc + ["sheriff"]
    roles += ["villager"] * (n - len(roles))
    random.shuffle(roles)
    return roles


ROLE_NAME = {
    "mafia": "MAFIYA 🩸",
    "doctor": "SHIFOKOR 🩺",
    "sheriff": "SHERIF 🔍",
    "villager": "KO'CHACHI 🏘",
}

ROLE_TEXT = {
    "mafia": (
        "🩸 Siz MAFIA!\n\n"
        "🌙 Tun: kimni o'ldiramiz — tugmani bosing.\n"
        "Agar sherifingiz bo'lsa tanlov teng bo'ladi.\n"
        "Kunduz: ko'chachilarga ovoz bermang — o'zingizni himoya qiling."
    ),
    "doctor": (
        "🩺 Siz SHIFOKOR!\n\n"
        "🌙 Tun: kimni davolaysiz — tugmani bosing.\n"
        "Mafiya o'sha odamni o'ldirmoqchi bo'lsa — qutqarasiz.\n"
        "O'zingizni ham davolash mumkin."
    ),
    "sheriff": (
        "🔍 Siz SHERIF!\n\n"
        "🌙 Tun: kimni tekshirasiz — tugmani bosing.\n"
        "Natija ertalab shaxsiy chatingizga keladi."
    ),
    "villager": (
        "🏘 Siz KO'CHACHI!\n\n"
        "Kunduz: mafiyanib topib, ovoz bering.\n"
        "Tungi ovozlaringiz — yo'q, faqat kunduzi qatnashing."
    ),
}


def _role_kb(cid: str, targets: list, pref: str) -> list:
    rows = []
    row = []
    for uid, name in targets:
        row.append({"text": name, "callback_data": f"{pref}|{cid}|{uid}"})
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return rows


def _send_night_prompts(cid: str, g: dict) -> None:
    """Tungi rollarga DM yuboradi (mafia/shifokor/sherif)."""
    al = _alive(g)
    for uid, p in al.items():
        role = p.get("role")
        if role == "mafia":
            tgts = [
                (u, q["name"])
                for u, q in al.items()
                if q.get("role") != "mafia"
            ]
            pref = "mn"
        elif role == "doctor":
            tgts = [(u, q["name"]) for u, q in al.items()]
            pref = "md"
        elif role == "sheriff":
            tgts = [
                (u, q["name"]) for u, q in al.items() if u != uid
            ]
            pref = "mc"
        else:
            continue
        try:
            _apiq(
                "sendMessage",
                {
                    "chat_id": int(uid),
                    "text": ROLE_TEXT[role]
                    + "\n\nTanlang:",
                    "reply_markup": json.dumps(
                        {"inline_keyboard": _role_kb(cid, tgts, pref)}
                    ),
                },
            )
        except Exception:
            pass  # PM yopiq bo'lsa — tick timeout hal qiladi


def _night_done(g: dict) -> bool:
    n = g.get("night") or {}
    for uid, p in _alive(g).items():
        role = p.get("role")
        if role == "mafia" and uid not in n.get("kill", {}):
            return False
        if role == "doctor" and n.get("save") is None:
            return False
        if role == "sheriff" and not n.get("check"):
            return False
    return True


def _win_check(g: dict) -> str | None:
    al = _alive(g).values()
    mf = sum(1 for p in al if p.get("role") == "mafia")
    ot = sum(1 for p in al if p.get("role") != "mafia")
    if mf == 0:
        return "town"
    if mf >= ot:
        return "mafia"
    return None


def _roles_reveal(g: dict) -> str:
    lines = []
    for p in g.get("players", {}).values():
        mark = "☠️" if not p.get("alive") else "✅"
        lines.append(f"{mark} {p['name']} — {ROLE_NAME.get(p.get('role'), '?')}")
    return "\n".join(lines)


def _finish(st: dict, cid: str, g: dict, winner: str, why: str) -> None:
    if winner == "mafia":
        head = "🩸 MAFIYA G'OLIB! Shahar uyquda qoldi."
    else:
        head = "🏆 DUNYO G'OLIB! Barcha mafiya yo'q qilindi."
    text = f"{head}\n\n{why}\n\n{_roles_reveal(g)}"
    mid = g.get("status_msg")
    if mid:
        _edit(int(cid), mid, text)
    st["games"].pop(cid, None)


def resolve_night(st: dict, cid: str, g: dict, now: float) -> None:
    n = g.get("night") or {}
    kills = [t for t in (n.get("kill") or {}).values() if t]
    target = None
    if kills:
        counts: dict = {}
        for t in kills:
            counts[t] = counts.get(t, 0) + 1
        top = max(counts.values())
        cands = [t for t, c in counts.items() if c == top]
        target = random.choice(cands)
    save = n.get("save")
    check = n.get("check")

    died = None
    if target and target != save and target in g.get("players", {}):
        g["players"][target]["alive"] = False
        died = target

    # Sherif natijasi
    sheriff_uid = _sherif_uid(g)
    if check and check in g.get("players", {}) and sheriff_uid:
        is_maf = g["players"][check].get("role") == "mafia"
        try:
            _apiq(
                "sendMessage",
                {
                    "chat_id": int(sheriff_uid),
                    "text": (
                        "🔍 Sherif natijasi: "
                        + g["players"][check]["name"]
                        + " — "
                        + ("🔴 MAFIYA!" if is_maf else "🟢 Mafiya emas")
                    ),
                },
            )
        except Exception:
            pass

    g["day"] = int(g.get("day", 1)) + 1
    g["phase"] = "day"
    g["night"] = {}
    g["votes"] = {}
    g["day_end"] = now + DAY_T

    alive_n = len(_alive(g))
    if died:
        who = g["players"][died]["name"]
        morning = f"☀️ KUN {g['day']}\n\n☠️ Tunda {who} o'ldirildi."
    else:
        morning = f"☀️ KUN {g['day']}\n\n🌙 Hech kim o'lmadi (yoki shifokor qutqardi)."
    text = (
        f"{morning}\nTirik: {alive_n} ta\n\n"
        "🗳 Kimni chiqaramiz? Tugmani bosing (o'zingizga ovoz hisoblanmaydi).\n"
        "Ovozlar: {v}"
    )
    _day_text_update(st, cid, g, text)


def _sherif_uid(g: dict) -> str | None:
    for uid, p in g.get("players", {}).items():
        if p.get("role") == "sheriff":
            return uid
    return None


def _day_text_update(st: dict, cid: str, g: dict, base: str) -> None:
    al = _alive(g)
    votes = g.get("votes") or {}
    text = base.format(v=len(votes)) if "{v}" in base else base
    rows = []
    row = []
    for uid, p in al.items():
        row.append({"text": p["name"], "callback_data": f"mv|{cid}|{uid}"})
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    mid = g.get("status_msg")
    if mid:
        _edit(int(cid), mid, text, rows if al else None)


def resolve_day(st: dict, cid: str, g: dict, now: float) -> None:
    votes = g.get("votes") or {}
    counts: dict = {}
    for v, t in votes.items():
        if v == t:
            continue
        if v not in _alive(g) or t not in _alive(g):
            continue
        counts[t] = counts.get(t, 0) + 1
    lynched = None
    if counts:
        top = max(counts.values())
        cands = [t for t, c in counts.items() if c == top]
        # teng bo'lsa — chiqarilmaydi
        if len(cands) == 1 and top >= 1:
            lynched = cands[0]
    detail = []
    for t, c in sorted(counts.items(), key=lambda x: -x[1]):
        detail.append(f"{g['players'][t]['name']} — {c} ovoz")
    if lynched:
        g["players"][lynched]["alive"] = False
        line = f"🗳 Kun yakunlandi: {g['players'][lynched]['name']} chiqarildi."
    else:
        line = "🗳 Kun yakunlandi: ovozlar teng — hech kim chiqarilmadi."
    if detail:
        line += "\n" + "\n".join(detail)

    winner = _win_check(g)
    if winner:
        _finish(st, cid, g, winner, line)
        return
    _start_night(st, cid, g, now, intro=line)


def _start_night(st: dict, cid: str, g: dict, now: float, intro: str = "") -> None:
    g["phase"] = "night"
    g["night"] = {"kill": {}, "save": None, "check": None}
    g["votes"] = {}
    g["night_end"] = now + NIGHT_T
    day = int(g.get("day", 1))
    alive_n = len(_alive(g))
    text = (
        (intro + "\n\n" if intro else "")
        + f"🌙 {day}-TUN tushdi\nTirik: {alive_n} ta\n\n"
        "Rollar DMga yuborildi. Rolli o'yinchilar tanlov qilmoqda…"
    )
    mid = g.get("status_msg")
    if mid:
        _edit(int(cid), mid, text)
    _send_night_prompts(cid, g)
    if _night_done(g):
        resolve_night(st, cid, g, now)


def _maybe_resolve_night(st: dict, cid: str, g: dict, now: float) -> None:
    if g.get("phase") == "night" and _night_done(g):
        resolve_night(st, cid, g, now)


def _maybe_resolve_day(st: dict, cid: str, g: dict, now: float) -> None:
    if g.get("phase") != "day":
        return
    al = _alive(g)
    votes = g.get("votes") or {}
    if al and all(uid in votes for uid in al):
        resolve_day(st, cid, g, now)


def _new_game(msg: dict, cid: int) -> None:
    st = load_state()
    if st is None:
        send(cid, "⏳ Server bilan aloqa yo'q — bir ozdan keyin urinib ko'ring.")
        return
    key = str(cid)
    old = st["games"].get(key)
    if old and old.get("phase") in ("join", "night", "day"):
        send(cid, "🎭 Bu guruhda o'yin allaqachon davom etmoqda. /status — holat.")
        return
    u = msg.get("from") or {}
    g = {
        "phase": "join",
        "starter": str(u.get("id", "")),
        "starter_name": _pname(u),
        "players": {},
        "day": 1,
        "created": time.time(),
        "night": {},
        "votes": {},
        "status_msg": None,
        "join_msg": None,
    }
    st["games"][key] = g
    save_state(st)
    try:
        r = _apiq(
            "sendMessage",
            {
                "chat_id": cid,
                "text": _join_text(g),
                "reply_markup": json.dumps(
                    {"inline_keyboard": _join_kb(key)}
                ),
            },
        )
        g["join_msg"] = r.get("message_id")
        save_state(st)
    except Exception:
        pass


def _do_join(cid: str, uid: str, name: str, pm_check_id: int | None) -> str | None:
    """Qo'shish. Xato qaytarsa, muvaffaqiyatli bo'lsa None."""
    st = load_state()
    if st is None:
        return "Server bilan aloqa yo'q — keyinroq urinib ko'ring."
    g = st["games"].get(cid)
    if not g or g.get("phase") != "join":
        return "O'yin topilmadi yoki yakunlangan."
    if uid in g.get("players", {}):
        return "Siz allaqachon o'yindasiz."
    if len(g.get("players", {})) >= MAX_N:
        return "O'yin to'ldi (20 ta)."
    if pm_check_id is not None:
        try:
            _apiq(
                "sendMessage",
                {
                    "chat_id": pm_check_id,
                    "text": "🎭 Siz MAFIA o'yiniga qo'shildingiz!\n"
                    "Rollar boshlanishda shu yerga yuboriladi.",
                },
            )
        except Exception:
            return "Avval bot bilan shaxsiy chatda /start bosing (DM ochiq bo'lsin)."
    g.setdefault("players", {})[uid] = {
        "name": name,
        "alive": True,
        "role": None,
    }
    save_state(st)
    mid = g.get("join_msg")
    if mid:
        _edit(int(cid), mid, _join_text(g), _join_kb(cid))
    return None


def _do_start(cb_id: str, cid: str, uid: str) -> None:
    st = load_state()
    if st is None:
        _answer(cb_id, "Server bilan aloqa yo'q — keyinroq.", alert=True)
        return
    g = st["games"].get(cid)
    if not g or g.get("phase") != "join":
        _answer(cb_id, "O'yin topilmadi.")
        return
    if uid != g.get("starter"):
        _answer(cb_id, "Faqat boshlovchi boshlaydi.", alert=True)
        return
    n = len(g.get("players", {}))
    if n < MIN_N:
        _answer(cb_id, f"Kamida {MIN_N} kishi kerak (hozir {n}).", alert=True)
        return
    roles = _assign_roles(n)
    order = list(g["players"].keys())
    random.shuffle(order)
    failed = False
    for uid_p, role in zip(order, roles):
        p = g["players"][uid_p]
        p["role"] = role
        try:
            _apiq(
                "sendMessage",
                {
                    "chat_id": int(uid_p),
                    "text": f"🎭 MAFIA boshlanadi!\n\n{ROLE_TEXT[role]}",
                },
            )
        except Exception:
            failed = True
            break
    if failed:
        st["games"].pop(cid, None)
        save_state(st)
        _answer(cb_id, "Bir oyinchi DMni yopdi — o'yin bekor.")
        mid = g.get("join_msg") or g.get("status_msg")
        if mid:
            _edit(int(cid), mid, "❌ O'yin bekor qilindi (DM muammosi).")
        return
    now = time.time()
    g["phase"] = "night"
    g["night"] = {"kill": {}, "save": None, "check": None}
    g["night_end"] = now + NIGHT_T
    g["day"] = 1
    # Join xabarni o'ynash holatiga o'tkazish
    try:
        r = _apiq(
            "sendMessage",
            {
                "chat_id": int(cid),
                "text": f"🎭 O'yin boshlandi! O'yinchilar: {n}\n🌙1-TUN…",
            },
        )
        g["status_msg"] = r.get("message_id")
    except Exception:
        g["status_msg"] = None
    if g.get("join_msg"):
        _edit(int(cid), g["join_msg"], "✅ O'yin boshlandi!", [])
    save_state(st)
    _answer(cb_id, "O'yin boshlandi! Rollar yuborildi.")
    _send_night_prompts(cid, g)
    save_state(st)
    _maybe_resolve_night(st, cid, g, now)


def _do_cancel(cb_id: str, cid: str, uid: str) -> None:
    st = load_state()
    if st is None:
        _answer(cb_id, "Server bilan aloqa yo'q — keyinroq.", alert=True)
        return
    g = st["games"].get(cid)
    if not g:
        _answer(cb_id, "O'yin topilmadi.")
        return
    if uid != g.get("starter"):
        _answer(cb_id, "Faqat boshlovchi bekor qiladi.", alert=True)
        return
    st["games"].pop(cid, None)
    save_state(st)
    _answer(cb_id, "O'yin bekor qilindi.")
    mid = g.get("join_msg") or g.get("status_msg")
    if mid:
        _edit(int(cid), mid, "✕ O'yin bekor qilindi.")


def _night_action(cb_id: str, cid: str, uid: str, target: str, pref: str) -> None:
    st = load_state()
    if st is None:
        _answer(cb_id, "Server bilan aloqa yo'q — keyinroq.", alert=True)
        return
    g = st["games"].get(cid)
    if not g or g.get("phase") != "night":
        _answer(cb_id, "Tun tugagan.")
        return
    p = g.get("players", {}).get(uid)
    if not p or not p.get("alive"):
        _answer(cb_id, "Siz o'yinda emassiz.")
        return
    want = {"mn": "mafia", "md": "doctor", "mc": "sheriff"}[pref]
    if p.get("role") != want:
        _answer(cb_id, "Bu sizning rolingiz emas.", alert=True)
        return
    if target not in _alive(g):
        _answer(cb_id, "Bu o'yinchi yo'q.")
        return
    n = g.setdefault("night", {"kill": {}, "save": None, "check": None})
    if pref == "mn":
        n.setdefault("kill", {})[uid] = target
        label = f"o'ldirish: {g['players'][target]['name']}"
    elif pref == "md":
        n["save"] = target
        label = f"davolash: {g['players'][target]['name']}"
    else:
        n["check"] = target
        label = f"tekshirish: {g['players'][target]['name']}"
    save_state(st)
    _answer(cb_id, f"✅ Tanlandi: {label}")
    _maybe_resolve_night(st, cid, g, time.time())
    save_state(st)


def _day_vote(cb_id: str, cid: str, uid: str, target: str) -> None:
    st = load_state()
    if st is None:
        _answer(cb_id, "Server bilan aloqa yo'q — keyinroq.", alert=True)
        return
    g = st["games"].get(cid)
    if not g or g.get("phase") != "day":
        _answer(cb_id, "Hozir ovoz berish vaqti emas.")
        return
    p = g.get("players", {}).get(uid)
    if not p or not p.get("alive"):
        _answer(cb_id, "Siz o'yinda emassiz.")
        return
    if target not in _alive(g):
        _answer(cb_id, "Bu o'yinchi yo'q.")
        return
    g.setdefault("votes", {})[uid] = target
    save_state(st)
    _answer(cb_id, f"🗳 Ovozingiz: {g['players'][target]['name']}")
    # Status xabarni yangilash (ovozlar soni)
    base = (
        f"☀️ KUN {g.get('day', 1)}\n\n"
        "🗳 Kimni chiqaramiz? Tugmani bosing (o'zingizga ovoz hisoblanmaydi).\n"
        "Ovozlar: {v}"
    )
    _day_text_update(st, cid, g, base)
    _maybe_resolve_day(st, cid, g, time.time())
    save_state(st)


def mafia_callback(cb: dict) -> None:
    data = cb.get("data") or ""
    parts = data.split("|")
    pre = parts[0]
    if pre not in ("mj", "ms", "mx", "mn", "md", "mc", "mv"):
        return
    u = cb.get("from") or {}
    uid = str(u.get("id", ""))
    name = _pname(u)
    cb_id = cb.get("id") or ""
    try:
        if pre == "mj":
            cid = parts[1] if len(parts) > 1 else ""
            err = _do_join(cid, uid, name, int(uid))
            _answer(cb_id, err or "✅ Qo'shildingiz!")
            return
        if pre in ("ms", "mx"):
            cid = parts[1]
            if pre == "ms":
                _do_start(cb_id, cid, uid)
            else:
                _do_cancel(cb_id, cid, uid)
            return
        if pre in ("mn", "md", "mc"):
            cid, target = parts[1], parts[2]
            _night_action(cb_id, cid, uid, target, pre)
            return
        if pre == "mv":
            cid, target = parts[1], parts[2]
            _day_vote(cb_id, cid, uid, target)
            return
    except Exception:
        _answer(cb_id, "Xatolik — qayta urinib ko'ring.", alert=True)


def mafia_message(msg: dict) -> bool:
    """Guruh buyruqlarini qayta ishlaydi. True — qayta ishlandi."""
    chat = msg.get("chat") or {}
    ctype = chat.get("type")
    cid = chat.get("id")
    text = (msg.get("text") or "").strip()
    if not cid or not text:
        return False
    cmd = text.split()[0].split("@")[0] if text.startswith("/") else ""
    u = msg.get("from") or {}
    uid = str(u.get("id", ""))
    name = _pname(u)

    if cmd == "/mafia":
        if ctype in ("group", "supergroup"):
            _new_game(msg, cid)
        else:
            send(cid, "👥 " + GROUP_MAFIA_HELP)
        return True
    if cmd == "/join":
        if ctype in ("group", "supergroup"):
            err = _do_join(str(cid), uid, name, int(uid))
            if err:
                send(cid, f"⚠️ {err}")
            else:
                send(cid, f"🎮 {name} o'yinga qo'shildi!")
        else:
            send(cid, "👥 /join faqat guruhda ishlaydi. /mafia bilan boshlang.")
        return True
    if cmd == "/status":
        st = load_state()
        if st is None:
            send(cid, "⏳ Server bilan aloqa yo'q — keyinroq urinib ko'ring.")
            return True
        g = st["games"].get(str(cid))
        if not g:
            send(cid, "🎭 Bu guruhda faol o'yin yo'q. /mafia bilan boshlang.")
        else:
            ph = {"join": "Qo'shilish", "night": "🌙 Tun", "day": "☀️ Kun"}.get(
                g.get("phase"), "?"
            )
            send(
                cid,
                f"🎭 Holat: {ph}\nO'yinchilar: {len(g.get('players', {}))}\n"
                f"Tirik: {len(_alive(g))}",
            )
        return True
    if cmd == "/mafiahelp":
        send(cid, GROUP_MAFIA_HELP)
        return True
    return False


def tick() -> dict:
    """Timeoutlarni ilgari surish — GitHub Actions har2 daqiqada chaqiradi."""
    st = load_state()
    if st is None:
        return {"ok": False, "error": "state-unavailable", "processed": []}
    now = time.time()
    done = []
    for cid, g in list(st.get("games", {}).items()):
        try:
            ph = g.get("phase")
            if ph == "join" and now - float(g.get("created", now)) > JOIN_T:
                mid = g.get("join_msg")
                if mid:
                    _edit(int(cid), mid, "⏰30+ daqiqa o'tdi — o'yin bekor qilindi.")
                st["games"].pop(cid, None)
                done.append(f"{cid}:join-expire")
            elif ph == "night" and now >= float(g.get("night_end", 0)):
                resolve_night(st, cid, g, now)
                done.append(f"{cid}:night→day")
            elif ph == "day" and now >= float(g.get("day_end", 0)):
                resolve_day(st, cid, g, now)
                done.append(f"{cid}:day→night/over")
        except Exception as e:
            done.append(f"{cid}:err:{type(e).__name__}")
    if done:
        save_state(st)
    return {"ok": True, "processed": done, "games": len(st.get("games", {}))}


# =========================================================================
# Yangi xabarlarni qayta ishlash
# =========================================================================

def handle(update: dict) -> None:
    # Har qanday yangilanishda timeoutlarni ilgari surish (avtomatik tick)
    try:
        tick()
    except Exception:
        pass

    # ---- Callback (Mafia tugmalari) ----
    cb = update.get("callback_query")
    if cb:
        mafia_callback(cb)
        return

    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    ctype = chat.get("type") or "private"
    text = (msg.get("text") or "").strip()
    if not chat_id or not text:
        return
    first = (msg.get("from") or {}).get("first_name") or "do'st"

    # ---- Guruh: faqat buyruqlar (spam yo'q) ----
    if ctype in ("group", "supergroup"):
        if text.startswith("/"):
            if mafia_message(msg):
                return
            # /start, /help guruhda ham ishlaydi
            if text.split()[0].split("@")[0] in ("/start", "/help"):
                send(
                    chat_id,
                    f"Assalomu alaykum, {first}! 👋\n\n" + GROUP_MAFIA_HELP,
                )
                return
        return  # guruhdagi oddiy matn — jim o'tamiz

    # ---- /start va "Boshlash" ----
    if text.startswith("/start") or _btn(text, "Boshlash"):
        send(
            chat_id,
            f"Assalomu alaykum, {first}!\n\n"
            "ONE SUPER APP'ga xush kelibsiz!\n\n"
            "🚀 O'yinlar, mazali retseptlar va foydali imkoniyatlar "
            "sizni kutmoqda.\n\n"
            "boshlash uchun Boshlash tugmasini bosing",
            inline=OPEN_APP_INLINE,
        )
        send(
            chat_id,
            "👇 Quyidagi menyu orqali tanlang:",
            menu=True,
        )
        return

    # ---- Guruhda mafia (eski "Mafia" tugmasi ham ishlaydi) ----
    if _btn(text, "Mafia") or _btn(text, "Guruhda mafia") or _btn(text, "🎭 Guruhda mafia"):
        send(
            chat_id,
            "👥 GURUHDA MAFIA\n\n"
            "Botni guruhga qo'shing va /mafia deb yozing — "
            "o'yin guruhda boshlanadi.\n\n"
            "Quyidagi tugma bilan to'g'ridan-to'g'ri guruhga qo'shing 👇",
            inline=[
                [
                    {
                        "text": "➕ Guruhga qo'shish",
                        "url": "https://t.me/onesuperapp?startgroup=true",
                    }
                ]
            ],
        )
        return

    # ---- Retseptlar ----
    if _btn(text, "Retseptlar"):
        send(
            chat_id,
            "🍳 Retseptlar mini-app'da!\n\n"
            "O'zbek taomlari va xalqaro retseptlar — barchasi bitta "
            "joyda. Boshlash tugmasini bosing 👇",
            inline=OPEN_APP_INLINE,
        )
        return

    # ---- Qo'llab-quvvatlash ----
    if _btn(text, "Qo'llab-quvvatlash"):
        send(
            chat_id,
            "💬 Qo'llab-quvvatlash\n\n"
            "Savol va murojaatlaringizni shu yerga yozing — "
            "tez javob beramiz! 😊",
        )
        return

    # ---- /help va eski tugmalar ----
    if text.startswith("/help") or _btn(text, "ℹ️ Yordam"):
        send(
            chat_id,
            "Buyruqlar:\n"
            "/start — botni boshlash\n"
            "/help — bu yordam\n"
            "/mafia — guruhda Mafia o'yini\n\n"
            "Menyu tugmalari: Boshlash, Mafia, Retseptlar, "
            "Qo'llab-quvvatlash",
            menu=True,
        )
        return
    if _btn(text, "🏠 Menyu"):
        send(chat_id, "👇 Menyu:", menu=True)
        return

    if text.startswith("/mafia"):
        send(chat_id, "👥 " + GROUP_MAFIA_HELP)
        return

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
    path = environ.get("PATH_INFO") or "/"

    if method == "GET":
        if path == "/tick":
            body = json.dumps(tick()).encode("utf-8")
            return _reply(start_response, "200 OK", body)
        body = json.dumps(
            {"status": "ok", "service": "onesuperapp-bot", "token_set": bool(TOKEN)}
        ).encode("utf-8")
        return _reply(start_response, "200 OK", body)

    if method == "POST":
        if path == "/tick":
            body = json.dumps(tick()).encode("utf-8")
            return _reply(start_response, "200 OK", body)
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

    return _reply(start_response, "405 Method Not Allowed", b"method not allowed")
