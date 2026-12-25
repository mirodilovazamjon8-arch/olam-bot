"""ONE MAFIA — tun bosqichi: turgmalar, tekshiruv, himoya, yakuniy hukm."""

from __future__ import annotations

from . import voting
from .role_manager import family

ACTORS = ("kill", "save", "check")  # mafiya, doktor, komissar


def init(g: dict, now: float, times: dict) -> None:
    """Xonani tungi bosqichga o'tkazadi (takroriy chaqiruv xavfsiz)."""
    g["phase"] = "night"
    g["night"] = {
        "end": now + float(times.get("night", 30)),
        "kill": {},
        "save": {},
        "check": {},
        "dm": {},
    }


def actors(g: dict) -> dict:
    """Hozir harakat qila oladigan tirik o'yinchilar (rol bo'yicha)."""
    pl = g.get("players") or {}
    out: dict = {"kill": [], "save": [], "check": []}
    for uid, p in pl.items():
        if not p.get("alive"):
            continue
        role = p.get("role")
        if role in ("don", "mafia"):
            out["kill"].append(uid)
        elif role == "doktor":
            out["save"].append(uid)
        elif role == "komissar":
            out["check"].append(uid)
    return out


def targets(g: dict, uid: int, kind: str) -> list[int]:
    """Bu o'yinchi uchun mumkin bo'lgan maqsadlar."""
    pl = g.get("players") or {}
    alive = [u for u, p in pl.items() if p.get("alive")]
    role = (pl.get(uid) or {}).get("role")
    if kind == "kill":
        return [u for u in alive if family((pl.get(u) or {}).get("role") or "civ") == "civ"]
    if kind == "save":
        return list(alive)
    if kind == "check":
        return [u for u in alive if u != uid]
    return []


def act(g: dict, uid: int, kind: str, target: int, now: float) -> str | None:
    """Harakatni qabul qiladi. Xato bo'lsa matn, muvaffaqiyatda None.

    Takroriy ovoz BLOKLANADI (birinchi qaror qoladi) — spetsifikatsiya.
    """
    if g.get("phase") != "night":
        return "Hozir tun emas. ⏳"
    night = g.get("night") or {}
    if now >= float(night.get("end", 0)):
        return "⏰ Tun tugadi."
    pl = g.get("players") or {}
    p = pl.get(uid)
    if not p or not p.get("alive"):
        return "Siz o'yindan chiqgansiz. 🚫"
    if kind not in ACTORS:
        return "Noto'g'ri harakat."
    act_uids = actors(g)
    if uid not in act_uids.get(kind, []):
        return "Bu harakat sizga tegishli emas. 🚫"
    if target not in targets(g, uid, kind):
        return "Bu o'yinchini tanlab bo'lmaydi. 🚫"
    bucket = night.setdefault(kind, {})
    if uid in bucket:
        return "Ovozingiz allaqachon qabul qilindi. 🔒"
    bucket[uid] = target
    return None


def done(g: dict) -> bool:
    """Barcha TIRIK aktyorlar harakat qilganmi? (tiket kutmasdan erta hal)."""
    night = g.get("night") or {}
    for kind, uids in actors(g).items():
        bucket = night.get(kind) or {}
        for uid in uids:
            if uid not in bucket:
                return False
    return True


def resolve(g: dict) -> dict:
    """Tungi hukm: qurbon, himoya, komissar natijasi.

    → {"victim": uid|None, "saved": bool,
       "reason": "kill"|"saved"|"stalemate"|"empty",
       "check": {komissar_uid: bool_mafia}}
    Mafiya qarori: ko'pchilik ovoz; tenglikda Don tanlovi; Don ovozi bo'lmasa — kelishuv yo'q.
    """
    night = g.get("night") or {}
    pl = g.get("players") or {}
    kill_votes = night.get("kill") or {}
    res = {"victim": None, "saved": False, "reason": "empty", "check": {}}

    # --- qurbon ---
    if kill_votes:
        t = voting.tally(kill_votes)
        victim = t["top"]
        if victim is None and t["tied"]:
            don_uids = [
                u for u, p in pl.items()
                if p.get("alive") and p.get("role") == "don"
            ]
            don_pick = None
            for d in don_uids:
                if kill_votes.get(d) in t["tied"]:
                    don_pick = kill_votes[d]
                    break
            victim = don_pick  # Don tenglikda hal qiladi; ovozi bo'lmasa None
        if victim is not None and (pl.get(victim) or {}).get("alive"):
            res["victim"] = victim
            res["reason"] = "kill"

    # --- doktor himoyasi ---
    if res["victim"] is not None:
        for _doc, saved in (night.get("save") or {}).items():
            if saved == res["victim"]:
                res["saved"] = True
                res["reason"] = "saved"
                res["victim"] = None
                break

    if res["reason"] == "empty" and kill_votes:
        res["reason"] = "stalemate"  # ovozlar bo'ldi, lekin qurbon aniqlanmadi

    # --- komissar tekshiruvi ---
    for kom, target in (night.get("check") or {}).items():
        tp = pl.get(target) or {}
        res["check"][kom] = family(tp.get("role") or "civ") == "mafia"
    return res
