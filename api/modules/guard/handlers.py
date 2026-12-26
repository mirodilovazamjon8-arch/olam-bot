"""GUARD — guruh va kanallarni boshqarish (asosiy qatlam).

1-bosqich: reklama/spam/flood/APK/havolalarni avtomatik o'chirish,
ogohlantirish → mute → ban, /warn /mute /ban buyruqlari, jurnal va statistika.

Chaqirish: `index.handle()` ichida `guard.handle_update(update)`.
Modul hech qachon raise qilmaydi — botning asosiy oqimi buzilmasligi kerak.
"""

from __future__ import annotations

import logging
import time

from ...config import ADMIN_IDS
from . import detect, settings, store, tg

log = logging.getLogger("onesuperapp.guard")

BOT_COMMANDS = {"/guard", "/warn", "/mute", "/ban", "/unmute", "/unban",
                "/warns", "/resetwarn", "/badword", "/badwords", "/rules",
                "/setrules", "/log", "/stats", "/del", "/himoya"}

HELP = (
    "🛡 <b>Guruh himoyasi</b>\n\n"
    "<b>Egası uchun buyruqlar</b> (admin)\n"
    "/guard — panel (yoqish/o'chirish)\n"
    "/warn — ogohlantirish (javob qilib)\n"
    "/mute [daqiqa] — yozishni to'xtatish\n"
    "/ban — guruhdan chiqarish\n"
    "/unmute, /unban — bekor qilish\n"
    "/warns — ogohlantirishlar soni\n"
    "/resetwarn — hisobni tozalash\n"
    "/badword add|del so'z — taqiqlangan so'z\n"
    "/setrules matn · /rules — qoidalar\n"
    "/del — javob qilingan xabarni o'chirish\n"
    "/log — oxirgi harakatlar · /stats — statistika\n\n"
    "<b>Guruh a'zolari</b>\n"
    "/rules — guruh qoidalari\n"
    "/help — yordam"
)


# =========================================================================
# Yordamchi
# =========================================================================
def _parse(text: str):
    """('/warn', 'rest matn') yoki ('', '')"""
    text = (text or "").strip()
    if not text.startswith("/"):
        return "", ""
    head, _, rest = text.partition(" ")
    cmd = head.split("@")[0].lower()
    return cmd, rest.strip()


def _cfg(chat_id) -> dict:
    try:
        return settings.get(chat_id)
    except Exception:
        return dict(settings.DEFAULTS)


def _is_staff(chat_id, user_id) -> bool:
    return bool(user_id) and (
        user_id in ADMIN_IDS or tg.is_admin(chat_id, user_id)
    )


def _target(msg: dict):
    """Javob berilgan a'zo: (id, user dict) yoki (None, None)."""
    rt = msg.get("reply_to_message") or {}
    user = rt.get("from") or {}
    if user.get("id"):
        return user["id"], user
    return None, None


def _minutes(arg: str, default: int) -> int:
    for tok in (arg or "").split():
        tok = tok.strip().lower()
        if tok.isdigit():
            return max(1, min(int(tok), 10080))     # 1 daqiqa … 7 kun
        if tok.endswith("m") and tok[:-1].isdigit():
            return max(1, min(int(tok[:-1]), 10080))
        if tok.endswith("h") and tok[:-1].isdigit():
            return max(1, min(int(tok[:-1]) * 60, 10080))
        if tok.endswith("d") and tok[:-1].isdigit():
            return max(1, min(int(tok[:-1]) * 1440, 10080))
    return default


def _clean_reason(rest: str) -> str:
    words = [w for w in (rest or "").split() if not w.isdigit()
             and not (w[:-1].isdigit() and w[-1:] in "mhd")]
    return " ".join(words)[:90]


def _notice(chat_id, text: str, reply_to=None) -> None:
    try:
        tg.send(chat_id, text, reply_to=reply_to)
    except Exception:
        pass


# =========================================================================
# Ogohlantirish → mute → ban
# =========================================================================
def add_warn(chat_id, user, why: str, reply_to=None, silent: bool = False) -> int:
    """Ogohlantirish qo'shadi va chegaraga yetganda jazo qo'llaydi."""
    uid = user.get("id")
    cfg = _cfg(chat_id)
    n = settings.warn_add(chat_id, uid)
    name = tg.link(user)

    if n >= int(cfg["warn_ban"]):
        tg.ban(chat_id, uid)
        settings.warn_reset(chat_id, uid)
        store.record(chat_id, "ban", uid, why or "ogohlantirishlar", {"n": n})
        _notice(chat_id, f"🚫 {name} guruhdan chiqarildi ({n} ogohlantirish).",
                reply_to=reply_to)
        return 0

    if n >= int(cfg["warn_mute"]):
        mins = int(cfg["mute_minutes"])
        tg.mute(chat_id, uid, mins)
        store.record(chat_id, "mute", uid, why or "ogohlantirishlar",
                     {"n": n, "min": mins})
        _notice(chat_id,
                f"🔇 {name} {mins} daqiqaga yozishdan to'xtatildi "
                f"({n} ogohlantirish).", reply_to=reply_to)
        return n

    store.record(chat_id, "warn", uid, why or "")
    if not silent:
        left = max(0, int(cfg["warn_ban"]) - n)
        _notice(chat_id,
                f"⚠️ {name} ogohlantirish oldi — {n}/{cfg['warn_ban']}. "
                f"{left} tadan keyin chiqariladi."
                + (f"\nSabab: {tg.esc(why)}" if why else ""),
                reply_to=reply_to)
    return n


# =========================================================================
# Avtomatik filtr
# =========================================================================
def _filter(msg: dict, chat: dict, cfg: dict) -> None:
    chat_id = chat.get("id")
    user = msg.get("from") or msg.get("sender_chat") or {}
    uid = user.get("id")
    if uid is None and chat.get("type") == "channel":
        uid = chat_id          # kanal postida 'from' bo'lmaydi
    if not uid or user.get("is_bot"):
        return
    if cfg["log"] and msg.get("message_id") is None:
        return

    text = (msg.get("text") or msg.get("caption") or "").strip()
    detect.note(chat_id, uid, text)
    reason = ""

    if cfg["apk"]:
        name = detect.danger_file(msg)
        if name:
            reason = f"xavfli fayl: {name[:40]}"
    if not reason and cfg["links"] and detect.has_link(text, cfg["mentions"]):
        reason = "havola"
    if not reason and cfg["badwords"]:
        w = detect.badword(text, cfg["badwords"])
        if w:
            reason = f"taqiqlangan so'z: {w}"
    if not reason and cfg["repeat"] and detect.repeat(chat_id, uid, text):
        reason = "takroriy spam"
    if not reason and cfg["flood"] and detect.flood(
            chat_id, uid, int(cfg["flood_msgs"]), int(cfg["flood_secs"])):
        reason = "flood"

    if not reason:
        return

    ok, _ = tg.delete(chat_id, msg["message_id"])
    if not ok:
        # Bot admin emas yoki huquqi yo'q — bir marta ogohlantiramiz
        _notice(chat_id,
                "⚠️ Xabarni o'chira olmadim — botga <b>admin</b> huquqi bering "
                "(xabarlarni o'chirish + a'zolarni cheklash).", reply_to=None)
        store.record(chat_id, "fail", uid, reason, stat=False)
        return

    store.record(chat_id, "delete", uid, reason)
    # o'chirilgan xabar → ogohlantirish (3 tada mute, 5 tada ban)
    add_warn(chat_id, user, reason, silent=True)
    if reason == "flood":
        mins = int(cfg["mute_minutes"])
        tg.mute(chat_id, uid, mins)
        store.record(chat_id, "mute", uid, "flood", {"min": mins})


# =========================================================================
# Panel
# =========================================================================
TOGGLES = [
    ("on", "🛡 Himoya"),
    ("links", "🔗 Havolalar"),
    ("apk", "📦 Xavfli fayl"),
    ("flood", "🌊 Flood"),
    ("repeat", "🔁 Takror"),
    ("badwords", "🚫 So'zlar"),
    ("log", "📝 Jurnal"),
]

ON, OFF = "✅", "⛔️"


def _panel_text(chat: dict, cfg: dict) -> str:
    st = store.stats(chat.get("id"))
    rows = []
    for key, label in TOGGLES:
        if key == "badwords":
            val = bool(cfg.get("badwords"))
        else:
            val = bool(cfg.get(key))
        rows.append(f"{label}: {ON if val else OFF}")
    head = (f"🛡 <b>Himoya paneli</b> — {tg.esc(chat.get('title') or 'guruh')}\n"
            f"{'✅ yoqilgan' if cfg['on'] else '⛔️ o‘chirilgan'} · "
            f"ogohlantirish: {cfg['warn_mute']} → mute, {cfg['warn_ban']} → ban\n")
    body = "\n".join(rows)
    stl = (f"\n\n📊 Bugun: o'chirilgan {st.get('delete', 0)} · "
           f"warn {st.get('warn', 0)} · mute {st.get('mute', 0)} · "
           f"ban {st.get('ban', 0)}") if st else ""
    return head + "\n" + body + stl


def _panel_kb(cfg: dict) -> list:
    kb, row = [], []
    for key, label in TOGGLES:
        val = bool(cfg.get("badwords")) if key == "badwords" else bool(cfg.get(key))
        row.append({"text": f"{label} {ON if val else OFF}",
                    "callback_data": f"gd:t:{key}"})
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    kb.append([{"text": "🔄 Yangilash", "callback_data": "gd:ref"},
               {"text": "✖️ Yopish", "callback_data": "gd:close"}])
    return kb


def _panel(chat: dict, message_id: int | None = None) -> None:
    cfg = _cfg(chat["id"])
    text, kb = _panel_text(chat, cfg), _panel_kb(cfg)
    if message_id:
        ok, _ = tg.edit(chat["id"], message_id, text, kb)
        if ok:
            return
    tg.send(chat["id"], text, inline=kb)


def _callback(cb: dict) -> None:
    data = str(cb.get("data") or "")
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    uid = (cb.get("from") or {}).get("id")
    if not chat_id or not data.startswith("gd:"):
        return
    if not _is_staff(chat_id, uid):
        tg.answer(cb.get("id"), "Faqat adminlar uchun.", alert=True)
        return
    if data == "gd:close":
        tg.answer(cb.get("id"))
        tg.delete(chat_id, msg.get("message_id"))
        return
    if data == "gd:ref":
        tg.answer(cb.get("id"), "Yangilandi")
        _panel(chat, msg.get("message_id"))
        return
    if data.startswith("gd:t:"):
        key = data.split(":", 2)[2]
        if key == "badwords":
            tg.answer(cb.get("id"),
                      "So'zlarni /badword add so'z bilan qo'shing.", alert=True)
            return
        settings.toggle(chat_id, key)
        tg.answer(cb.get("id"))
        _panel(chat, msg.get("message_id"))


# =========================================================================
# Buyruqlar
# =========================================================================
def _command(msg: dict, chat: dict, cmd: str, rest: str) -> bool:
    chat_id = chat.get("id")
    user = msg.get("from") or {}
    uid = user.get("id")
    staff = _is_staff(chat_id, uid)
    reply_to = msg.get("message_id")

    # hamma uchun
    if cmd in ("/rules", "/qoidalar"):
        rules = _cfg(chat_id).get("rules")
        _notice(chat_id, f"📜 <b>Qoidalar</b>\n\n{tg.esc(rules)}" if rules
                else "📜 Qoidalar hali kiritilmagan. Admin /setrules bilan yozadi.")
        return True

    if not staff:
        if cmd in BOT_COMMANDS:
            _notice(chat_id, "🔒 Bu buyruq faqat adminlar uchun.", reply_to=reply_to)
        return True

    if cmd in ("/guard", "/himoya"):
        arg = rest.lower()
        if arg in ("off", "o'chir", "ochir"):
            settings.set_many(chat_id, on=False)
            _notice(chat_id, "⛔️ Himoya o'chirildi.")
        elif arg in ("on", "yoq"):
            settings.set_many(chat_id, on=True)
            _notice(chat_id, "✅ Himoya yoqildi.")
        else:
            _panel(chat)
        return True

    if cmd in ("/warn", "/ogohlantir"):
        tid, tuser = _target(msg)
        if not tid:
            _notice(chat_id, "↩️ Ogohlantirish uchun a'zo xabariga <b>javob</b> qilib yozing.",
                    reply_to=reply_to)
            return True
        n = add_warn(chat_id, tuser, _clean_reason(rest), reply_to=reply_to)
        return True

    if cmd == "/mute":
        tid, tuser = _target(msg)
        if not tid:
            _notice(chat_id, "↩️ Javob qilib yozing: /mute 30 sabab", reply_to=reply_to)
            return True
        mins = _minutes(rest, int(_cfg(chat_id)["mute_minutes"]))
        ok, err = tg.mute(chat_id, tid, mins)
        if ok:
            store.record(chat_id, "mute", tid, _clean_reason(rest), {"min": mins})
            _notice(chat_id, f"🔇 {tg.link(tuser)} — {mins} daqiqa.", reply_to=reply_to)
        else:
            _notice(chat_id, f"⚠️ Bo'lmadi: {tg.esc(err)}", reply_to=reply_to)
        return True

    if cmd == "/ban":
        tid, tuser = _target(msg)
        if not tid:
            _notice(chat_id, "↩️ Javob qilib yozing: /ban sabab", reply_to=reply_to)
            return True
        ok, err = tg.ban(chat_id, tid)
        if ok:
            settings.warn_reset(chat_id, tid)
            store.record(chat_id, "ban", tid, _clean_reason(rest))
            _notice(chat_id, f"🚫 {tg.link(tuser)} chiqarildi.", reply_to=reply_to)
        else:
            _notice(chat_id, f"⚠️ Bo'lmadi: {tg.esc(err)}", reply_to=reply_to)
        return True

    if cmd in ("/unmute", "/unban"):
        tid, tuser = _target(msg)
        if not tid:
            _notice(chat_id, "↩️ Javob qilib yozing.", reply_to=reply_to)
            return True
        if cmd == "/unban":
            tg.unban(chat_id, tid)
        tg.unmute(chat_id, tid)
        store.record(chat_id, "unmute", tid, "")
        _notice(chat_id, f"🔊 {tg.link(tuser)} — cheklov olib tashlandi.", reply_to=reply_to)
        return True

    if cmd == "/warns":
        tid, tuser = _target(msg)
        if not tid:
            _notice(chat_id, "↩️ Javob qilib yozing.", reply_to=reply_to)
            return True
        n = settings.warns(chat_id, tid)
        cfg = _cfg(chat_id)
        _notice(chat_id,
                f"⚠️ {tg.link(tuser)} — {n} ogohlantirish "
                f"({cfg['warn_mute']} → mute, {cfg['warn_ban']} → ban).",
                reply_to=reply_to)
        return True

    if cmd == "/resetwarn":
        tid, tuser = _target(msg)
        if not tid:
            _notice(chat_id, "↩️ Javob qilib yozing.", reply_to=reply_to)
            return True
        settings.warn_reset(chat_id, tid)
        _notice(chat_id, f"♻️ {tg.link(tuser)} — ogohlantirishlar tozalandi.",
                reply_to=reply_to)
        return True

    if cmd == "/badword":
        parts = rest.split(maxsplit=1)
        if len(parts) < 2:
            _notice(chat_id, "Misol: <code>/badword add reklama</code>")
            return True
        op, word = parts[0].lower(), parts[1].strip()
        if op in ("add", "qosh", "qo'sh"):
            lst = settings.badword_add(chat_id, word)
            _notice(chat_id, f"🚫 Qo'shildi: <code>{tg.esc(word)}</code> "
                             f"({len(lst)} ta so'z).")
        else:
            lst = settings.badword_del(chat_id, word)
            _notice(chat_id, f"✅ Olib tashlandi: <code>{tg.esc(word)}</code> "
                             f"({len(lst)} ta so'z).")
        return True

    if cmd == "/badwords":
        lst = _cfg(chat_id)["badwords"]
        _notice(chat_id, "🚫 Taqiqlangan so'zlar: " +
                (", ".join(f"<code>{tg.esc(w)}</code>" for w in lst) if lst else "yo'q"))
        return True

    if cmd == "/setrules":
        settings.set_many(chat_id, rules=rest[:1500] or None)
        _notice(chat_id, "📜 Qoidalar saqlandi. Ko'rish: /rules")
        return True

    if cmd == "/del":
        tid, _ = _target(msg)
        ok, _ = tg.delete(chat_id, (msg.get("reply_to_message") or {}).get("message_id"))
        if ok:
            store.record(chat_id, "delete", tid, "qo'lda")
        return True

    if cmd == "/log":
        rows = store.recent(chat_id, 12)
        if not rows:
            _notice(chat_id, "📝 Jurnal bo'sh.")
            return True
        lines = []
        for e in rows:
            when = time.strftime("%d.%m %H:%M", time.localtime(e.get("t", 0)))
            lines.append(f"<code>{when}</code> · {tg.esc(e.get('act'))} · "
                         f"{tg.esc(e.get('why') or '')}")
        _notice(chat_id, "📝 <b>Oxirgi harakatlar</b>\n" + "\n".join(lines))
        return True

    if cmd == "/stats":
        st = store.stats(chat_id)
        if not st:
            _notice(chat_id, "📊 Hali ma'lumot yo'q.")
            return True
        names = {"delete": "🗑 o'chirilgan", "warn": "⚠️ warn", "mute": "🔇 mute",
                 "ban": "🚫 ban", "join": "👋 kirdi", "leave": "🚪 chiqdi",
                 "captcha": "🤖 captcha"}
        body = "\n".join(f"{names.get(k, k)}: <b>{v}</b>"
                         for k, v in sorted(st.items(), key=lambda x: -x[1]))
        _notice(chat_id, f"📊 <b>Statistika</b> — {tg.esc(chat.get('title') or '')}\n\n{body}")
        return True

    if cmd == "/help":
        _notice(chat_id, HELP)
        return True

    return True


# =========================================================================
# Kirish nuqtasi
# =========================================================================
def handle_update(update: dict) -> bool:
    """Guruh/kanal yangilanishlarini qayta ishlaydi. True — o'zi yutib yubordi."""
    try:
        cb = update.get("callback_query")
        if cb and str(cb.get("data") or "").startswith("gd:"):
            _callback(cb)
            return True

        msg = None
        for key in ("message", "edited_message", "channel_post",
                    "edited_channel_post"):
            if update.get(key):
                msg = update[key]
                break
        if not msg:
            return False

        chat = msg.get("chat") or {}
        if chat.get("type") not in ("group", "supergroup", "channel"):
            return False
        chat_id = chat.get("id")
        if not chat_id:
            return False

        text = (msg.get("text") or msg.get("caption") or "").strip()
        cmd, rest = _parse(text)
        if cmd in BOT_COMMANDS:
            return _command(msg, chat, cmd, rest)

        sender = msg.get("from") or msg.get("sender_chat") or {}
        if sender.get("is_bot"):
            return False

        cfg = _cfg(chat_id)
        if not cfg["on"]:
            return False

        # xizmat xabarlari (kirdi/chiqdi) — 3-bosqichda to'liq ishlaydi
        kind = detect.service_kind(msg)
        if kind and cfg.get("clean_service") and kind in ("join", "leave"):
            uid = (msg.get("new_chat_members") or [msg.get("left_chat_member")] or
                   [{}])[0].get("id")
            if not uid or not tg.is_admin(chat_id, uid):
                tg.delete(chat_id, msg["message_id"])
            return False

        # adminlar tekshirilmaydi (kanal postlarida 'from' bo'lmaydi)
        uid = sender.get("id")
        if uid and tg.is_admin(chat_id, uid):
            return False
        if not uid and chat.get("type") != "channel":
            return False

        _filter(msg, chat, cfg)
        return False
    except Exception:
        log.exception("guard update failed")
        return False
