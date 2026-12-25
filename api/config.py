"""ONE SUPER APP — umumiy konfiguratsiya (token, adminlar, menyu matnlari).

Token hech qachon kod ichida ochiq bo'lmaydi — faqat muhit o'zgaruvchisi.
"""

import os

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}" if TOKEN else ""
BOT_USERNAME = os.environ.get("BOT_USERNAME", "onesuperapp").lstrip("@")

# Bot egasi va qo'shimcha administratorlar (vergul bilan)
OWNER_ID = 9034716064
ADMIN_IDS = {OWNER_ID}
for _a in os.environ.get("ADMIN_IDS", "").replace(" ", "").split(","):
    if _a.isdigit():
        ADMIN_IDS.add(int(_a))

# Maxfiy holat repo'si (GitHub Contents API)
GH_TOKEN = os.environ.get("GH_TOKEN", "")
STATE_REPO = os.environ.get("STATE_REPO", "")

# ONE MAFIA — standart vaqt va o'yinchilar chegaralari (/vaqt /minson /maxson bilan o'zgaradi)
DEFAULT_TIMES = {"join": 120, "night": 30, "discuss": 60, "vote": 30}
MIN_PLAYERS = 5      # spetsifikatsiya: minimal ishtirokchi
MAX_PLAYERS = 20     # spetsifikatsiya: maksimal ishtirokchi
MAX_CAP = 50         # /maxson uchun yuqori chegara

# Guruhga qo'shish havolasi
ADD_GROUP_URL = "https://t.me/onesuperapp?startgroup=true"
BOT_LINK = "https://t.me/onesuperapp"

# O'yinlar menyusi matnlari — index.py shu matnlarni aiogramga uzatadi
MENU_TRIGGERS = {"O'yinlar", "Guruhda mafia", "Mafia"}

# Mafiyaga tegishli buyruqlar (index.py shularni aiogramga uzatadi).
# /start va /help ESKI (legacy) yo'lda qoladi — bu to'plamda yo'q.
MAFIA_COMMANDS = {
    "/menu",
    "/mafiya", "/mafia",
    "/qoshilish", "/join",
    "/chiqish",
    "/boshlash",
    "/oyinchilar",
    "/holat", "/status",
    "/ovoz",
    "/bekor",
    "/qayta",
    "/qoidalar",
    "/reyting",
    "/profil",
    # boshqaruv
    "/boshqaruv",
    "/minson",
    "/maxson",
    "/vaqt",
    "/majburiyboshlash",
    "/tugatish",
    "/cheklash",
    "/cheklovniolish",
}


def is_menu_text(text: str) -> bool:
    """Menyu tugmasi matnini aniqlaydi (ikonkali va oddiy variantlar)."""
    t = (text or "").strip()
    if not t:
        return False
    for label in MENU_TRIGGERS:
        if t == label or t.endswith(" " + label):
            return True
    return False


def mafia_command(text: str) -> str:
    """Matn mafiya buyruqi bo'lsa — normalizatsiyalangan buyruqni qaytaradi."""
    t = (text or "").strip()
    if not t.startswith("/"):
        return ""
    cmd = t.split()[0].split("@")[0].lower()
    return cmd if cmd in MAFIA_COMMANDS else ""
