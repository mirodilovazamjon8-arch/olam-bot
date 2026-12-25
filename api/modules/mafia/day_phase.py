"""ONE MAFIA — kun bosqichi: munozara (60s) + yashirin ovoz (30s, tenglikda qayta)."""

from __future__ import annotations

from . import voting


def init_discuss(g: dict, now: float, times: dict) -> None:
    """Tong e'loni —60 soniyalik muhokama."""
    g["phase"] = "discuss"
    g["day"] = {
        "end": now + float(times.get("discuss", 60)),
        "vote": {},
        "dm": {},
        "round": 1,
        "cands": None,
    }


def init_vote(g: dict, now: float, times: dict, cands: list | None = None) -> None:
    """Yashirin ovoz boshlanadi. cands — faqat shu nomzodlar (qayta ovoz)."""
    g["phase"] = "vote"
    day = g.setdefault("day", {})
    day.update(
        {
            "end": now + float(times.get("vote", 30)),
            "vote": {},
            "dm": {},
            "round": 2 if cands else 1,
            "cands": cands,
        }
    )


def alive(g: dict) -> list[int]:
    return [u for u, p in (g.get("players") or {}).items() if p.get("alive")]


def vote_targets(g: dict, uid: int) -> list[int]:
    """Ovoz beruvchi uchun nomzodlar: tirik, o'zi emas, (2-turda faqat tied)."""
    day = g.get("day") or {}
    cands = day.get("cands")
    out = [u for u in alive(g) if u != uid]
    if cands:
        cset = set(cands)
        out = [u for u in out if u in cset]
    return out


def cast(g: dict, uid: int, target: int, now: float) -> str | None:
    """Yashirin ovoz. Xato → matn, muvaffaqiyat → None. Takroriy ovoz blok."""
    if g.get("phase") != "vote":
        return "Hozir ovoz vaqti emas. ⏳"
    day = g.get("day") or {}
    if now >= float(day.get("end", 0)):
        return "⏰ Ovoz berish tugadi."
    if uid not in alive(g):
        return "Siz o'yindan chiqgansiz — ovoz bera olmaysiz. 🚫"
    if target not in vote_targets(g, uid):
        return "Bu o'ychini tanlab bo'lmaydi. 🚫"
    votes = day.setdefault("vote", {})
    if uid in votes:
        return "Ovozingiz allaqachon qabul qilindi. 🔒"
    votes[uid] = target
    return None


def all_voted(g: dict) -> bool:
    """Barcha tirik o'yinchilar ovoz berdimi? (erta hal uchun)."""
    day = g.get("day") or {}
    votes = day.get("vote") or {}
    return all(u in votes for u in alive(g))


def tally(g: dict) -> dict:
    day = g.get("day") or {}
    return voting.tally(day.get("vote") or {})
