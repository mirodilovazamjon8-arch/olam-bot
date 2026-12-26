"""GUARD — guruh va kanallarni boshqarish (asosiy qatlam).

1-bosqich: reklama/spam/flood/APK/havolalarni avtomatik o'chirish,
ogohlantirish → mute → ban, /warn /mute /ban buyruqlari, jurnal va statistika.

Chaqirish: `index.handle()` ichida `guard.handle_update(update)`.
Modul hech qachon raise qilmaydi — botning asosiy oqimi buzilmasligi kerak.
"""

from __future__ import annotations

import logging
import time

from ...config import ADD_GROUP_URL, ADMIN_IDS
from . import captcha, detect, schedule, settings, store, tg, welcome

log = logging.getLogger("onesuperapp.guard")

BOT_COMMANDS = {"/guard", "/warn", "/mute", "/ban", "/unmute", "/unban",
                "/warns", "/resetwarn", "/badword", "/badwords", "/rules",
                "/setrules", "/log", "/stats", "/del", "/himoya",
                "/setwelcome", "/setgoodbye", "/captcha",
                "/rejalash", "/rejalar", "/bekorreja"}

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
    "<b>Captcha va salomlashuv</b>\n"
    "/captcha on|off — yangi a'zolar tekshiruvi\n"
    "/setwelcome matn — salom matni ({name}, {chat})\n"
    "/setgoodbye matn — xayrlashuv matni\n\n"
    "<b>Rejali xabarlar</b>\n"
    "/rejalash 2h matn — 2 soatdan keyin\n"
    "/rejalash har 6h matn — har 6 soatda\n"
    "/rejalar — ro'yxat · /bekorreja 1 — o'chirish\n\n"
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
    ("captcha", "🤖 Captcha"),
    ("welcome_on", "👋 Salom"),
    ("goodbye_on", "🚪 Xayr"),
    ("clean_service", "🧹 Xizmat"),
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
    stl = (f"\n\n📊 O'chirilgan {st.get('delete', 0)} · warn {st.get('warn', 0)} "
           f"· mute {st.get('mute', 0)} · ban {st.get('ban', 0)} "
           f"· captcha {st.get('captcha', 0)}") if st else ""
    warn = ""
    try:
        if not tg.bot_can_restrict(chat.get("id")):
            warn = ("\n\n⚠️ Botga <b>admin</b> huquqi bering: "
                    "xabarlarni o'chirish + a'zolarni cheklash.")
    except Exception:
        pass
    return head + "\n" + body + stl + warn


def _panel_kb(cfg: dict, target=None) -> list:
    tail = f":{target}" if target is not None else ""
    kb, row = [], []
    for key, label in TOGGLES:
        val = bool(cfg.get("badwords")) if key == "badwords" else bool(cfg.get(key))
        row.append({"text": f"{label} {ON if val else OFF}",
                    "callback_data": f"gd:t:{key}{tail}"})
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    kb.append([{"text": "🔄 Yangilash", "callback_data": f"gd:ref{tail}"},
               {"text": "✖️ Yopish", "callback_data": "gd:close"}])
    return kb


def _panel(chat: dict, message_id: int | None = None, send_to=None) -> None:
    """Panelni ko'rsatadi. chat — sozlamalari, send_to — xabar joyi."""
    cfg = _cfg(chat["id"])
    text, kb = _panel_text(chat, cfg), _panel_kb(cfg, chat["id"])
    dest = send_to or chat.get("id")
    if message_id:
        ok, _ = tg.edit(dest, message_id, text, kb)
        if ok:
            return
    tg.send(dest, text, inline=kb)


def _captcha_cb(cb: dict) -> None:
    """cp:<uid>:<idx>:<tok> — a'zo topshiriqni bajardi."""
    data = str(cb.get("data") or "").split(":")
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    user = cb.get("from") or {}
    if not chat_id or len(data) != 4:
        return
    try:
        target = int(data[1])
        idx = int(data[2])
    except ValueError:
        return
    if int(user.get("id") or 0) != target:
        tg.answer(cb.get("id"), "Bu sizning tekshiruvingiz emas 🙂", alert=True)
        return
    ok, why = captcha.press(chat_id, target, idx, data[3])
    if not ok:
        tg.answer(cb.get("id"), why, alert=True)
        return
    tg.answer(cb.get("id"), "✅ Tasdiqlandi")
    captcha.solved(chat_id, user)
    cfg = _cfg(chat_id)
    if cfg.get("welcome_on"):
        welcome.greet(chat, user, cfg)


def _chat_info(chat_id) -> dict:
    """Saqlangan guruh ma'lumoti (id + nom)."""
    rec = store.chat(chat_id) or {}
    return {"id": int(chat_id),
            "title": rec.get("title") or str(chat_id),
            "type": rec.get("type") or "supergroup"}


def my_groups(uid: int) -> list[dict]:
    """Foydalanuvchi admin bo'lgan, bot qo'shilgan guruhlar."""
    out = []
    for item in store.known_chats():
        try:
            if tg.is_admin(item["id"], uid):
                out.append(item)
        except Exception:
            continue
    return out


NO_GROUPS = (
    "👥 <b>Guruhlaringiz</b>\n\n"
    "Hozircha ro'yxat bo'sh.\n"
    "1) Pastdagi tugma bilan botni guruhga qo'shing\n"
    "2) Guruhda bir marta <b>/guard</b> yozing\n\n"
    "Shundan keyin guruh shu yerda ko'rinadi va sozlamalarini "
    "shu yerdan boshqarasiz."
)


def groups_card(uid: int) -> tuple[str, list]:
    """(matn, inline klaviatura) — guruhlar ro'yxati."""
    groups = my_groups(uid)
    add_row = [{"text": "➕ Guruhga qo'shish", "url": ADD_GROUP_URL,
                "style": "success"}]
    if not groups:
        return NO_GROUPS, [add_row]
    kb = [[{"text": f"👥 {g['title']}"[:60], "callback_data": f"gm:{g['id']}"}]
          for g in groups[:20]]
    kb.append([{"text": "🔄 Yangilash", "callback_data": "gm:ref"}, add_row[0]])
    text = ("👥 <b>Guruhlaringiz</b> — " + str(len(groups)) + " ta\n\n"
            "Sozlamalarni ochish uchun guruh nomini bosing.")
    return text, kb


def _callback(cb: dict) -> None:
    data = str(cb.get("data") or "")
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    where = chat.get("id")
    uid = (cb.get("from") or {}).get("id")
    if data.startswith("cp:"):
        _captcha_cb(cb)
        return
    if not where or not data.startswith(("gd:", "gm:")):
        return

    # ---- Guruhim: guruhlar ro'yxati (shaxsiy chat) ----
    if data == "gm:ref":
        text, kb = groups_card(uid)
        tg.answer(cb.get("id"), "Yangilandi")
        ok, _ = tg.edit(where, msg.get("message_id"), text, kb)
        if not ok:
            tg.send(where, text, inline=kb)
        return
    if data.startswith("gm:"):
        try:
            target = int(data.split(":", 1)[1])
        except ValueError:
            return
        if not _is_staff(target, uid):
            tg.answer(cb.get("id"), "Bu guruhda siz admin emassiz.", alert=True)
            return
        tg.answer(cb.get("id"))
        _panel(_chat_info(target), msg.get("message_id"), send_to=where)
        return

    # ---- Panel tugmalari: gd:t:<kalit>[:<guruh>] / gd:ref[:<guruh>] ----
    parts = data.split(":")
    target = where
    if len(parts) > 2 and str(parts[-1]).lstrip("-").isdigit():
        target = int(parts[-1])
    if not _is_staff(target, uid):
        tg.answer(cb.get("id"), "Faqat adminlar uchun.", alert=True)
        return
    if data == "gd:close":
        tg.answer(cb.get("id"))
        tg.delete(where, msg.get("message_id"))
        return
    if parts[1] == "ref":
        tg.answer(cb.get("id"), "Yangilandi")
        _panel(_chat_info(target), msg.get("message_id"), send_to=where)
        return
    if parts[1] == "t":
        key = parts[2]
        if key == "badwords":
            tg.answer(cb.get("id"),
                      "So'zlarni guruhda /badword add so'z bilan qo'shing.",
                      alert=True)
            return
        settings.toggle(target, key)
        tg.answer(cb.get("id"))
        _panel(_chat_info(target), msg.get("message_id"), send_to=where)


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

    if cmd in ("/setwelcome", "/setgoodbye"):
        key = "welcome" if cmd == "/setwelcome" else "goodbye"
        if not rest:
            _notice(chat_id, "Misol: <code>/setwelcome 👋 {name}, xush kelibsiz!</code>")
            return True
        settings.set_many(chat_id, **{key: rest[:600]})
        _notice(chat_id, "✅ Matn saqlandi. Sinash: " +
                ("/captcha test" if key == "welcome" else "/captcha test"))
        return True

    if cmd == "/captcha":
        arg = rest.lower()
        if arg in ("off", "o'chir", "ochir"):
            settings.set_many(chat_id, captcha=False)
            _notice(chat_id, "⛔️ Captcha o'chirildi — yangi a'zolar darhol yoza oladi.")
        elif arg in ("on", "yoq"):
            settings.set_many(chat_id, captcha=True)
            _notice(chat_id, f"✅ Captcha yoqildi ({_cfg(chat_id)['captcha_secs']} sekund).")
        elif arg == "test":
            _notice(chat_id, "🤖 Test: " + welcome.render(
                _cfg(chat_id).get("welcome") or welcome.DEFAULT_WELCOME,
                chat, user))
        else:
            cfg = _cfg(chat_id)
            _notice(chat_id,
                    f"🤖 Captcha: {'✅ yoqilgan' if cfg['captcha'] else '⛔️ o‘chirilgan'}"
                    f" · {cfg['captcha_secs']} sekund\n"
                    "Yoqish: <code>/captcha on</code> · O'chirish: <code>/captcha off</code>")
        return True

    if cmd == "/rejalash":
        parsed, body = schedule.parse(rest)
        if not parsed:
            _notice(chat_id,
                    "Misol:\n<code>/rejalash 30m Eslatma matni</code>\n"
                    "<code>/rejalash 2h Reklama</code>\n"
                    "<code>/rejalash har 6h Har 6 soatda</code>")
            return True
        (secs, repeat), body = parsed, body
        if not body:
            _notice(chat_id, "❗️ Matn yozilmadi. Misol: <code>/rejalash 2h Salom</code>")
            return True
        item = schedule.add(chat_id, body, secs, repeat, by=uid)
        if not item:
            _notice(chat_id, "⚠️ Reja qo'shilmadi (chegara: 20 ta).")
            return True
        store.record(chat_id, "schedule", uid, body[:40], stat=False)
        _notice(chat_id, "⏰ Reja qo'shildi:\n" + schedule.fmt(item))
        return True

    if cmd == "/rejalar":
        rows = schedule.items(chat_id)
        if not rows:
            _notice(chat_id, "⏰ Rejali xabar yo'q. Qo'shish: <code>/rejalash 2h matn</code>")
            return True
        _notice(chat_id, "⏰ <b>Rejali xabarlar</b>\n" + "\n".join(schedule.fmt(x) for x in rows)
                + "\n\nO'chirish: <code>/bekorreja 1</code>")
        return True

    if cmd == "/bekorreja":
        try:
            sid = int(_clean_reason(rest) or rest.strip() or 0)
        except ValueError:
            sid = 0
        ok = schedule.remove(chat_id, sid) if sid else False
        _notice(chat_id, "✅ O'chirildi." if ok else "⚠️ Bunday reja topilmadi.")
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
# Kirdi / chiqdi
# =========================================================================
def _on_service(msg: dict, chat: dict, cfg: dict, kind: str) -> None:
    chat_id = chat.get("id")
    if cfg.get("clean_service"):
        tg.delete(chat_id, msg["message_id"])

    if kind == "leave":
        user = msg.get("left_chat_member") or {}
        if user.get("id"):
            store.record(chat_id, "leave", user["id"], "", stat=False)
            if cfg.get("goodbye_on") and not user.get("is_bot"):
                welcome.bye(chat, user, cfg)
        return

    members = [u for u in (msg.get("new_chat_members") or []) if not u.get("is_bot")]
    if not members:
        return
    for user in members:
        _arrived(chat, user, cfg)


def _arrived(chat: dict, user: dict, cfg: dict) -> None:
    """Yangi a'zo: captcha yoki salomlashuv."""
    chat_id = chat.get("id")
    uid = user.get("id")
    if not uid or user.get("is_bot"):
        return
    store.record(chat_id, "join", uid, "", stat=False)
    if tg.is_admin(chat_id, uid):
        return
    if cfg.get("captcha"):
        if captcha.start(chat, user, cfg):
            return
    if cfg.get("welcome_on"):
        welcome.greet(chat, user, cfg)


def _on_my_member(cm: dict) -> None:
    """Bot guruhga qo'shildi/olib tashlandi."""
    chat = cm.get("chat") or {}
    if chat.get("type") not in ("group", "supergroup", "channel"):
        return
    new = (cm.get("new_chat_member") or {}).get("status")
    if new in ("member", "administrator"):
        store.remember_chat(chat)          # "Guruhim" ro'yxati uchun
    elif new in ("left", "kicked"):
        store.forget_chat(chat.get("id"))


def _on_chat_member(cm: dict) -> None:
    """chat_member: left/kicked → member bo'lsa, yangi a'zo sifatida qaraymiz."""
    chat = cm.get("chat") or {}
    if chat.get("type") not in ("group", "supergroup"):
        return
    old = (cm.get("old_chat_member") or {}).get("status")
    new = (cm.get("new_chat_member") or {}).get("status")
    user = cm.get("new_chat_member", {}).get("user") or {}
    if new in ("member", "restricted") and old in ("left", "kicked"):
        _arrived(chat, user, _cfg(chat.get("id")))
    elif new in ("left", "kicked") and old in ("member", "restricted"):
        store.record(chat.get("id"), "leave", user.get("id"), "", stat=False)


# =========================================================================
# Tick — captcha muddati va rejali xabarlar
# =========================================================================
_last_tick = {"t": 0.0}


def tick(force: bool = False) -> dict:
    """Vaqtga bog'liq ishlar: captcha expire + rejali xabarlar.

    Har yangilanishda chaqiriladi, lekin 15 sekundda bir martadan ko'p emas
    (GitHub API'ni behuda ishlatmaslik uchun). /tick → force=True.
    """
    now = time.time()
    if not force and now - _last_tick["t"] < 15:
        return {"skipped": True}
    _last_tick["t"] = now
    res = {"captcha": 0, "scheduled": 0}
    try:
        res["captcha"] = captcha.expire()
    except Exception:
        log.exception("captcha tick failed")
    try:
        res["scheduled"] = schedule.run_due()
    except Exception:
        log.exception("schedule tick failed")
    return res


# =========================================================================
# Kirish nuqtasi
# =========================================================================
def handle_update(update: dict) -> bool:
    """Guruh/kanal yangilanishlarini qayta ishlaydi. True — o'zi yutib yubordi."""
    try:
        cb = update.get("callback_query")
        if cb and str(cb.get("data") or "").startswith(("gd:", "gm:", "cp:")):
            _callback(cb)
            return True

        # --- botning o'zi qo'shildi/chiqarildi ---
        mine = update.get("my_chat_member")
        if mine:
            _on_my_member(mine)
            return True

        # --- a'zo qo'shildi/chiqdi (chat_member yangilanishi) ---
        cm = update.get("chat_member")
        if cm:
            _on_chat_member(cm)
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

        store.remember_chat(chat)
        cfg = _cfg(chat_id)
        if not cfg["on"]:
            return False

        # xizmat xabarlari: kirdi / chiqdi
        kind = detect.service_kind(msg)
        if kind in ("join", "leave"):
            _on_service(msg, chat, cfg, kind)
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
