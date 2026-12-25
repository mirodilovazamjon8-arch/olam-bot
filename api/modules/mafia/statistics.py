"""ONE MAFIA — statistika va reyting (spetsifikatsiya bo'yicha maydonlar)."""

from __future__ import annotations

from .role_manager import EMOJI, NAME_UZ, family


def empty_user(name: str = "") -> dict:
    return {
        "name": name,
        "games": 0,
        "wins": 0,
        "losses": 0,
        "w_mafia": 0,     # mafiya (Don bilan) sifatida g'alaba
        "w_civ": 0,       # tinch aholi sifatida g'alaba
        "w_com": 0,       # komissar sifatida g'alaba
        "w_doc": 0,       # doktor sifatida g'alaba
    }


def record(stats: dict, results: list[dict]) -> None:
    """O'yin yakunini yozadi.

    results: [{"uid", "name", "role", "won": bool}, ...]
    """
    users = stats.setdefault("users", {})
    for r in results:
        uid = str(r.get("uid"))
        u = users.get(uid) or empty_user(r.get("name") or "")
        if r.get("name"):
            u["name"] = r["name"]
        u["games"] = int(u.get("games", 0)) + 1
        if r.get("won"):
            u["wins"] = int(u.get("wins", 0)) + 1
            role = r.get("role")
            if role in ("don", "mafia"):
                u["w_mafia"] = int(u.get("w_mafia", 0)) + 1
            elif role == "komissar":
                u["w_com"] = int(u.get("w_com", 0)) + 1
            elif role == "doktor":
                u["w_doc"] = int(u.get("w_doc", 0)) + 1
            else:
                u["w_civ"] = int(u.get("w_civ", 0)) + 1
        else:
            u["losses"] = int(u.get("losses", 0)) + 1
        users[uid] = u


def win_pct(u: dict) -> float:
    g = int(u.get("wins", 0)) + int(u.get("losses", 0))
    if g <= 0:
        return 0.0
    return round(100.0 * int(u.get("wins", 0)) / g, 1)


def top(stats: dict, n: int = 10) -> list[tuple[str, dict]]:
    """TOP-10: g'alabalar soni → g'alaba foizi bo'yicha."""
    users = stats.get("users") or {}
    rows = sorted(
        users.items(),
        key=lambda kv: (
            -int(kv[1].get("wins", 0)),
            -win_pct(kv[1]),
            -int(kv[1].get("games", 0)),
        ),
    )
    return rows[:n]


def format_top(stats: dict) -> str:
    rows = top(stats, 10)
    lines = ["🏆 ONE MAFIA — TOP10", ""]
    if not rows:
        lines.append("Hali o'yin o'ynalmagan. Birinchi bo'ling! 🎭")
    medals = ["🥇", "🥈", "🥉"]
    for i, (uid, u) in enumerate(rows, start=1):
        badge = medals[i - 1] if i <= 3 else f"{i}."
        nm = u.get("name") or f"ID {uid}"
        lines.append(
            f"{badge} {nm} — {u.get('wins',0)} g'alaba "
            f"({win_pct(u)}%, {u.get('games',0)} o'yin)"
        )
    return "\n".join(lines)


def format_profile(stats: dict, uid: int) -> str:
    u = (stats.get("users") or {}).get(str(uid))
    if not u:
        return (
            "👤 Mening profilim\n\n"
            "Hali o'yin yo'q. 🎭\n"
            "Guruhda /mafiya yozing va birinchi o'yiningizni boshlang!"
        )
    pct = win_pct(u)
    return (
        f"👤 MENING PROFILIM\n"
        f"━━━━━━━━━━━━━\n"
        f"🎮 Jami o'yinlar: {u.get('games',0)}\n"
        f"🏆 G'alabalar: {u.get('wins',0)}\n"
        f"❌ Mag'lubiyatlar: {u.get('losses',0)}\n"
        f"📈 G'alaba foizi: {pct}%\n"
        f"━━━━━━━━━━━━━\n"
        f"🔫 Mafiya sifatida: {u.get('w_mafia',0)}\n"
        f"👨‍🌾 Tinch aholi sifatida: {u.get('w_civ',0)}\n"
        f"🕵️ Komissar sifatida: {u.get('w_com',0)}\n"
        f"👨‍⚕️ Doktor sifatida: {u.get('w_doc',0)}"
    )


def format_stats(stats: dict, uid: int) -> str:
    u = (stats.get("users") or {}).get(str(uid))
    if not u:
        return "📊 Statistikangiz hali bo'sh. O'yin o'ynang — shu yerda ko'rinadi!"
    pct = win_pct(u)
    games = int(u.get("games", 0))
    return (
        f"📊 STATISTIKAM\n"
        f"━━━━━━━━━━━━━\n"
        f"🎮 O'ynangan: {games}\n"
        f"🏆 G'alaba: {u.get('wins',0)}  |  ❌ Mag'lubiyat: {u.get('losses',0)}\n"
        f"🎯 G'alaba foizi: {pct}%\n"
        f"━━━━━━━━ ROLLAR BO'YICHA ━━━━━━━\n"
        f"🔫 Mafia (Don+Mafia): {u.get('w_mafia',0)} g'alaba\n"
        f"👨‍🌾 Tinch aholi: {u.get('w_civ',0)} g'alaba\n"
        f"🕵️ Komissar: {u.get('w_com',0)} g'alaba\n"
        f"👨‍⚕️ Doktor: {u.get('w_doc',0)} g'alaba\n"
        f"━━━━━━━━━━━━━\n"
        f"ID: {uid}"
    )


def role_line(role: str) -> str:
    return f"{EMOJI.get(role,'')} {NAME_UZ.get(role, role)}"


__all__ = [
    "empty_user", "record", "win_pct", "top",
    "format_top", "format_profile", "format_stats", "role_line", "family",
]
