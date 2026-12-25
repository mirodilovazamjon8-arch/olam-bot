"""ONE MAFIA — rollar: taqsimot, oilaviy jihat va shaxsiy xabar matnlari."""

import random

ROLES = ("don", "mafia", "komissar", "doktor", "civ")

EMOJI = {
    "don": "🔫",
    "mafia": "🔫",
    "komissar": "🕵️",
    "doktor": "👨‍⚕️",
    "civ": "👨‍🌾",
}

NAME_UZ = {
    "don": "DON",
    "mafia": "MAFIYA",
    "komissar": "KOMISSAR",
    "doktor": "DOKTOR",
    "civ": "TINCH AHOLI",
}


def family(role: str) -> str:
    """Roli oilasi: don va mafiya → 'mafia', qolganlari → 'civ'."""
    return "mafia" if role in ("don", "mafia") else "civ"


def assign(n: int, rng: random.Random | None = None) -> list[str]:
    """n kishi uchun rollar (spetsifikatsiya:10 kishi →1 Don,1 Mafia,1 Komissar,1 Doktor,6 Tinch).

    Mafiya soni = max(1, n //4): 5→1,10→2,20→5.
    Mafiya1 ta bo'lsa — u DON (bosh);2+ bo'lsa —1 Don + qolganlari Mafia.
    """
    if n < 5:
        raise ValueError("kamida5 kishi kerak")
    n_mafia = max(1, n // 4)
    roles = ["don"] + ["mafia"] * (n_mafia - 1)
    roles += ["komissar", "doktor"]
    roles += ["civ"] * (n - len(roles))
    r = rng or random.Random()
    r.shuffle(roles)
    return roles


def role_card(role: str) -> str:
    """DMga yuboriladigan shaxsiy roli kartasi."""
    base = f"{EMOJI[role]} SIZNING RO'LINGIZ: {NAME_UZ[role]}"
    if role == "don":
        body = (
            "Siz mafiyaboshlig'isiz. 🩸\n"
            "Tunda mafiya jamoasi bilan birga qurbon tanlaysiz.\n"
            "Jamoada tenglik bo'lsa — so'nggi so'z sizniki."
        )
    elif role == "mafia":
        body = (
            "Siz mafiyasaniz. 🩸\n"
            "Tunda Don bilan birgalikda qurbon tanlaysiz.\n"
            "Kunduzda o'zingizni himoya qiling — tinch aholi ovqat qilmoqda."
        )
    elif role == "komissar":
        body = (
            "Siz komissarsiz. 🕵️\n"
            "Tunda bitta o'yinchini tekshirasiz va u mafiya ekanini bilib olasiz.\n"
            "Kunduzda topganingizni aytib, jamoani boshqaring."
        )
    elif role == "doktor":
        body = (
            "Siz doktorsiz. 👨‍⚕️\n"
            "Tunda bitta o'yinchini o'limdan saqlaysiz (o'zingizni ham mumkin).\n"
            "Yanlisiz hech kim o'lmaydi."
        )
    else:
        body = (
            "Siz tinch aholisiz. 👨‍🌾\n"
            "Vazifangiz: mafiyani topib, ovoz berib chiqarish.\n"
            "Kunduzda kim mafiya emasligini tekshiring."
        )
    return f"{base}\n\n{body}"
