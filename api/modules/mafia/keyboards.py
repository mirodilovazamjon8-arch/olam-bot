"""ONE MAFIA — premium keyboardlar (qora/oltin/oq/qizil — Telegram tugmalari).

Barcha builder'lar SOF ma'lumot qaytaradi: [[{"text","cb"} | {"text","url"}]]
— aiogramga aylantirish handlers.py `run_fx` da bo'ladi.
"""

from __future__ import annotations

from ...config import ADD_GROUP_URL


def _b(text: str, cb: str | None = None, url: str | None = None) -> dict:
    d = {"text": text}
    if cb:
        d["cb"] = cb
    if url:
        d["url"] = url
    return d


def join(cid: int) -> list:
    """Qo'shilish xabari tugmalari."""
    return [
        [_b("🎮 O'yinga qo'shilish", f"mf:j:{cid}")],
        [
            _b("🚪 O'yindan chiqish", f"mf:x:{cid}"),
            _b("👥 O'yinchilar", f"mf:l:{cid}"),
        ],
    ]


def board(cid: int, phase: str) -> list:
    """O'yin taxtasi (status xabari) tugmalari — bosqichga qarab."""
    state = {
        "join": "⏳ Kutishda",
        "night": "🌙 Tun",
        "discuss": "☀️ Munozara",
        "vote": "🗳 Ovoz berish",
        "end": "🏆 Natijalar",
    }.get(phase, "🎭 Holat")
    rows = [
        [
            _b("👥 O'yinchilar", f"mf:l:{cid}"),
            _b(state, f"mf:s:{cid}"),
        ]
    ]
    if phase == "join":
        rows.insert(0, [_b("🎮 O'yinga qo'shilish", f"mf:j:{cid}")])
        rows.append([_b("🚪 O'yindan chiqish", f"mf:x:{cid}")])
    elif phase == "end":
        rows = [[_b("🔄 Qayta o'ynash", f"mf:a:{cid}"), _b("🏆 Reyting", "mf:m:rating")]]
    return rows


def night(kind: str, cid: int, targets: list[int], names: dict[int, str]) -> list:
    """Tungi harakat: kind = kill | save | check.3 ustunli ro'yxat."""
    rows: list = []
    row: list = []
    for uid in targets:
        row.append(_b(names.get(uid, str(uid)), f"mf:n:{kind}:{cid}:{uid}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return rows or [[_b("O'yinchilar yo'q", f"mf:n:{kind}:{cid}:0")]]


def vote(cid: int, targets: list[int], names: dict[int, str]) -> list:
    """Kun ovozi — yashirin, faqat tirik o'yinchilar."""
    rows: list = []
    row: list = []
    for uid in targets:
        row.append(_b(names.get(uid, str(uid)), f"mf:v:{cid}:{uid}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return rows or [[_b("O'yinchilar yo'q", f"mf:v:{cid}:0")]]


def menu() -> list:
    """🎮 O'yinlar — ONE MAFIA menyusi (shaxsiy chat)."""
    return [
        [
            _b("🎮 O'yin yaratish", "mf:m:create"),
            _b("📖 Qoidalar", "mf:m:rules"),
        ],
        [
            _b("🏆 Reyting", "mf:m:rating"),
            _b("👤 Mening profilim", "mf:m:profile"),
        ],
        [_b("📊 Statistikam", "mf:m:stats")],
    ]


def add_group() -> list:
    return [[_b("➕ Guruhga qo'shish", url=ADD_GROUP_URL)]]


def result(cid: int) -> list:
    """O'yin yakuni tugmalari."""
    return [
        [_b("🔄 Qayta o'ynash", f"mf:a:{cid}")],
        [
            _b("🏆 Reyting", "mf:m:rating"),
            _b("📖 Qoidalar", "mf:m:rules"),
        ],
    ]


def admin(cid: int) -> list:
    """ /boshqaruv paneli tugmalari."""
    return [
        [
            _b("▶️ Majburiy boshlash", f"mf:d:force:{cid}"),
            _b("⛔ Tugatish", f"mf:d:stop:{cid}"),
        ],
        [
            _b("📋 Cheklanganlar", f"mf:d:ban:{cid}"),
            _b("🔄 Yangilash", f"mf:d:refresh:{cid}"),
        ],
        [[_b("🔙 Orqaga", f"mf:m:menu")]],
    ]


def hint(text: str) -> list:
    """Oddiy yordam tugmasi (masalan havola bilan)."""
    return [[_b(text, url=ADD_GROUP_URL)]]
