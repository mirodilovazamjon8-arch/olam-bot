"""ONE MAFIA — ovoz berish mantiqi (tenglik, ko'pchilik, birinchi ovoz)."""

from __future__ import annotations


def tally(votes: dict) -> dict:
    """Ovozlarni hisoblaydi.

    votes: {voter_uid: target_uid}
    → {"top": uid|None, "tied": [uid...], "counts": {uid: n}}
    top — eng ko'p ovoz olgan yagona; teng bo'lsa top=None va tied ro'yxat.
    """
    counts: dict = {}
    for t in votes.values():
        counts[t] = counts.get(t, 0) + 1
    if not counts:
        return {"top": None, "tied": [], "counts": {}}
    mx = max(counts.values())
    tied = sorted(u for u, c in counts.items() if c == mx)
    if len(tied) == 1:
        return {"top": tied[0], "tied": [], "counts": counts}
    return {"top": None, "tied": tied, "counts": counts}


def first_only(votes: dict, uid: int) -> bool:
    """True — bu o'yinchi hali ovoz bermagan (takroriy ovoz bloklanadi)."""
    return uid not in votes
