"""ONE MAFIA — aiogram3 handlerlar + effect bajaruvchi (run_fx) + feed/tick.

index.py (WSGI) yangilanishlarni shu modulga uzatadi:
  • mf:* callbacklar va mafiyaga tegishli buyruqlar
  • 🎮 O'yinlar menyusi matnlari
"""

from __future__ import annotations

import asyncio
import logging
import time

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    Update,
)

from ...config import (
    ADMIN_IDS,
    ADD_GROUP_URL,
    BOT_USERNAME,
    TOKEN,
)
from . import database, day_phase, game_engine, keyboards, statistics
from .game_engine import EngineError

log = logging.getLogger("one-mafia")

router = Router()
_CMD_DONE = False


# ─────────────────────────── yordamchilar ───────────────────────────

def _markup(kb) -> InlineKeyboardMarkup | None:
    if not kb:
        return None
    rows = []
    for row in kb:
        r = []
        for b in row:
            r.append(
                InlineKeyboardButton(
                    text=b.get("text", ""),
                    callback_data=b.get("cb"),
                    url=b.get("url"),
                )
            )
        rows.append(r)
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _probe_pm(bot: Bot, data: dict, cid: int) -> list[int]:
    """Barcha o'yinchilar botga /start bosganmi? (getChat — xabar yubormaydi)."""
    g = (data.get("games") or {}).get(cid)
    if not g:
        return []
    failed = []
    for uid in list(g.get("players") or {}):
        try:
            await bot.get_chat(int(uid))
        except Exception:
            failed.append(int(uid))
    return failed


async def run_fx(bot: Bot, data: dict, fx: list) -> dict:
    """Effect'larni bajaradi. → {"failed":[uid], "stats":[...]}"""
    failed: set[int] = set()
    stats: list[dict] = []
    i = 0
    while i < len(fx):
        e = fx[i]
        i += 1
        t = e.get("t")
        try:
            if t == "need_start":
                cid = int(e["cid"])
                bad = await _probe_pm(bot, data, cid)
                fx.extend(game_engine.start_commit(data, cid, bad))
                continue
            if t == "send":
                m = await bot.send_message(
                    e["chat"], e["text"], reply_markup=_markup(e.get("kb"))
                )
                if e.get("mark") == "board" and e.get("cid") is not None:
                    g = (data.get("games") or {}).get(int(e["cid"]))
                    if g is not None:
                        g["board"] = m.message_id
            elif t == "edit":
                if not e.get("msg"):
                    continue
                await bot.edit_message_text(
                    e["text"],
                    chat_id=e["chat"],
                    message_id=int(e["msg"]),
                    reply_markup=_markup(e.get("kb")),
                )
            elif t == "dm":
                try:
                    m = await bot.send_message(
                        e["uid"], e["text"], reply_markup=_markup(e.get("kb"))
                    )
                except Exception:
                    failed.add(int(e["uid"]))
                    continue
                cid, uid = e.get("cid"), int(e["uid"])
                mark = e.get("mark")
                if mark and cid is not None:
                    g = (data.get("games") or {}).get(int(cid))
                    if g:
                        if mark == "ndm" and isinstance(g.get("night"), dict):
                            g["night"].setdefault("dm", {})[uid] = m.message_id
                        elif mark == "vdm" and isinstance(g.get("day"), dict):
                            g["day"].setdefault("dm", {})[uid] = m.message_id
            elif t == "answer":
                try:
                    await bot.answer_callback_query(
                        e["cb"],
                        text=e.get("text"),
                        show_alert=bool(e.get("alert")),
                    )
                except Exception:
                    pass
            elif t == "stats":
                stats.extend(e.get("results") or [])
        except Exception as ex:
            # tahrirlash xato (masalan o'zgartirilmagan) — jiddiy emas
            if t == "edit" and e.get("mark") == "board":
                try:
                    m = await bot.send_message(e["chat"], e["text"],
                                               reply_markup=_markup(e.get("kb")))
                    g = (data.get("games") or {}).get(int(e.get("cid") or -1))
                    if g is not None:
                        g["board"] = m.message_id
                except Exception:
                    pass
            else:
                log.warning("fx %s failed: %s", t, ex)
    return {"failed": sorted(failed), "stats": stats}


def _apply_stats(res: dict) -> None:
    if not res.get("stats"):
        return
    try:
        st = database.load_stats()
        statistics.record(st, res["stats"])
        database.save_stats(st)
    except Exception as ex:
        log.warning("stats save failed: %s", ex)


async def is_admin(bot: Bot, cid: int, uid: int, creator: int | None = None) -> bool:
    """Bot egasi | xonochi | guruh Telegram adminlari (10 daq kesh)."""
    if uid in ADMIN_IDS:
        return True
    if creator is not None and uid == creator:
        return True
    now = time.time()
    c = _ADM_CACHE.get(cid)
    if not c or now - c[0] > 600:
        ids: set[int] = set()
        try:
            for m in await bot.get_chat_administrators(cid):
                if m.user:
                    ids.add(m.user.id)
        except Exception:
            ids = set()
        _ADM_CACHE[cid] = (now, ids)
    return uid in _ADM_CACHE.get(cid, (0, set()))[1]


_ADM_CACHE: dict = {}


def _args(message: Message) -> list[str]:
    return (message.text or "").split()[1:]


def _target_user(message: Message) -> tuple[int, str] | None:
    """/cheklash uchun: javob (reply) yoki ID argument."""
    r = message.reply_to_message
    if r and r.from_user and not r.from_user.is_bot:
        u = r.from_user
        return u.id, (u.first_name or str(u.id))
    a = _args(message)
    if a and a[0].lstrip("-").isdigit():
        return int(a[0]), f"ID {a[0]}"
    return None


# ─────────────────────────── o'yin buyruqlari (guruh) ───────────────────────────

@router.message(Command("mafiya", "mafia"))
async def cmd_mafiya(message: Message) -> None:
    cid = message.chat.id
    if message.chat.type == "private":
        await message.answer(
            "🎭 ONE MAFIA — guruhda o'ynaladi!\n\n"
            "1️⃣ Botni guruhga qo'shing\n"
            "2️⃣ Guruhda /mafiya yozing\n"
            "3️⃣ Do'stlaringiz qo'shilsin — o'yin boshlanadi!",
            reply_markup=_markup(keyboards.add_group()),
        )
        return
    data = database.load_games(fresh=True)
    try:
        fx = game_engine.create_room(data, cid, message.from_user.id)
    except EngineError as e:
        await message.answer(str(e))
        return
    bot = message.bot
    res = await run_fx(bot, data, fx)
    _apply_stats(res)
    database.save_games(data)


@router.message(Command("qoshilish", "join"))
async def cmd_join(message: Message) -> None:
    cid = message.chat.id
    if message.chat.type == "private":
        await message.answer("O'yinga qo'shilish guruhda ishlaydi. 🎭 /mafiya bilan boshlang.")
        return
    data = database.load_games(fresh=True)
    u = message.from_user
    try:
        fx = game_engine.join(data, cid, u.id, u.first_name or str(u.id))
    except EngineError as e:
        await message.answer(str(e))
        return
    res = await run_fx(message.bot, data, fx)
    _apply_stats(res)
    database.save_games(data)
    await message.answer(f"✅ {u.first_name} o'yinga qo'shildi!")


@router.message(Command("chiqish"))
async def cmd_leave(message: Message) -> None:
    cid = message.chat.id
    if message.chat.type == "private":
        await message.answer("Chiqish guruhda ishlaydi. 🚪")
        return
    data = database.load_games(fresh=True)
    try:
        fx = game_engine.leave(data, cid, message.from_user.id)
    except EngineError as e:
        await message.answer(str(e))
        return
    res = await run_fx(message.bot, data, fx)
    _apply_stats(res)
    database.save_games(data)


async def _start_flow(message: Message, as_admin: bool) -> None:
    cid = message.chat.id
    data = database.load_games(fresh=True)
    try:
        fx = game_engine.start_request(
            data, cid, message.from_user.id, as_admin=as_admin
        )
    except EngineError as e:
        await message.answer(str(e))
        return
    res = await run_fx(message.bot, data, fx)
    _apply_stats(res)
    database.save_games(data)


@router.message(Command("boshlash"))
async def cmd_start_game(message: Message) -> None:
    if message.chat.type == "private":
        await message.answer("Boshlash guruhda ishlaydi. 🎮 /mafiya bilan boshlang.")
        return
    data = database.load_games(fresh=True)
    g = (data.get("games") or {}).get(message.chat.id)
    as_admin = await is_admin(
        message.bot, message.chat.id, message.from_user.id,
        creator=(g or {}).get("creator"),
    )
    await _start_flow(message, as_admin=as_admin)


@router.message(Command("majburiyboshlash"))
async def cmd_force(message: Message) -> None:
    if message.chat.type == "private":
        await message.answer("Guruhda ishlatiladi. 🎮")
        return
    data = database.load_games(fresh=True)
    g = (data.get("games") or {}).get(message.chat.id)
    as_admin = await is_admin(
        message.bot, message.chat.id, message.from_user.id,
        creator=(g or {}).get("creator"),
    )
    if not as_admin:
        await message.answer("Faqat admin boshlaydi. 🎛")
        return
    await _start_flow(message, as_admin=True)


@router.message(Command("oyinchilar"))
async def cmd_players(message: Message) -> None:
    data = database.load_games(fresh=True)
    g = (data.get("games") or {}).get(message.chat.id)
    if not g:
        await message.answer("Faol o'yin yo'q. 🎭 /mafiya")
        return
    await message.answer(game_engine.players_text(g))


@router.message(Command("holat", "status"))
async def cmd_status(message: Message) -> None:
    data = database.load_games(fresh=True)
    g = (data.get("games") or {}).get(message.chat.id)
    if not g:
        if message.chat.type == "private":
            await message.answer("Guruhda /mafiya bilan o'yin ochiladi. 🎭")
        else:
            await message.answer("Faol o'yin yo'q. 🎭 /mafiya bilan boshlang.")
        return
    await message.answer(game_engine.status_text(g, time.time()))


@router.message(Command("ovoz"))
async def cmd_vote(message: Message) -> None:
    cid = message.chat.id
    if message.chat.type == "private":
        await message.answer("Ovoz berish guruhda — bot sizga shaxsiy xabar yuboradi. 🗳")
        return
    data = database.load_games(fresh=True)
    g = (data.get("games") or {}).get(cid)
    if not g:
        await message.answer("Faol o'yin yo'q. 🎭 /mafiya")
        return
    uid = message.from_user.id
    ph = g.get("phase")
    if ph != "vote":
        await message.answer(
            "Hozir ovoz vaqti emas. ⏳\n"
            + ("☀️ Munozara davom etmoqda — ovoz keyin boshlanadi." if ph == "discuss"
               else f"Hozirgi bosqich: {ph}")
        )
        return
    if not (g["players"].get(uid) or {}).get("alive"):
        await message.answer("Siz o'yindan chiqgansiz — ovoz bera olmaysiz. 🚫")
        return
    tgts = day_phase.vote_targets(g, uid)
    nm = game_engine.names(g)
    day = g.get("day") or {}
    res = await run_fx(message.bot, data, [{
        "t": "dm", "uid": uid, "cid": cid, "mark": "vdm",
        "text": "🗳 YASHIRIN OVОZ — tanlang:",
        "kb": keyboards.vote(cid, tgts, nm),
    }])
    _apply_stats(res)
    database.save_games(data)
    await message.answer("🗳 Ovoz yashirin — shaxsiy xabarga qarang!")


@router.message(Command("bekor"))
async def cmd_cancel(message: Message) -> None:
    cid = message.chat.id
    data = database.load_games(fresh=True)
    g = (data.get("games") or {}).get(cid)
    if not g:
        await message.answer("Bekor qilish uchun faol o'yin yo'q.")
        return
    as_admin = await is_admin(message.bot, cid, message.from_user.id,
                              creator=g.get("creator"))
    try:
        fx = game_engine.cancel(data, cid, message.from_user.id, as_admin=as_admin)
    except EngineError as e:
        await message.answer(str(e))
        return
    res = await run_fx(message.bot, data, fx)
    _apply_stats(res)
    database.save_games(data)


@router.message(Command("tugatish"))
async def cmd_stop(message: Message) -> None:
    if message.chat.type == "private":
        await message.answer("Guruhda ishlatiladi. ⛔")
        return
    data = database.load_games(fresh=True)
    g = (data.get("games") or {}).get(message.chat.id)
    if not g:
        await message.answer("Faol o'yin yo'q.")
        return
    as_admin = await is_admin(message.bot, message.chat.id, message.from_user.id,
                              creator=g.get("creator"))
    if not as_admin:
        await message.answer("Faqat admin tugatadi. 🎛")
        return
    try:
        fx = game_engine.cancel(data, message.chat.id, message.from_user.id, as_admin=True)
    except EngineError as e:
        await message.answer(str(e))
        return
    res = await run_fx(message.bot, data, fx)
    _apply_stats(res)
    database.save_games(data)


@router.message(Command("qayta"))
async def cmd_again(message: Message) -> None:
    cid = message.chat.id
    data = database.load_games(fresh=True)
    try:
        fx = game_engine.again(data, cid)
    except EngineError as e:
        await message.answer(str(e))
        return
    res = await run_fx(message.bot, data, fx)
    _apply_stats(res)
    database.save_games(data)


# ─────────────────────────── ma'lumot buyruqlari (guruh + shaxsiy) ───────────────────────────

@router.message(Command("qoidalar"))
async def cmd_rules(message: Message) -> None:
    await message.answer(game_engine.rules_text())


@router.message(Command("reyting"))
async def cmd_rating(message: Message) -> None:
    try:
        st = database.load_stats()
    except Exception:
        st = {"users": {}}
    await message.answer(statistics.format_top(st))


@router.message(Command("profil"))
async def cmd_profile(message: Message) -> None:
    try:
        st = database.load_stats()
    except Exception:
        st = {"users": {}}
    await message.answer(statistics.format_profile(st, message.from_user.id))


# ─────────────────────────── admin buyruqlari ───────────────────────────

async def _need_admin(message: Message, data: dict) -> bool:
    cid = message.chat.id
    g = (data.get("games") or {}).get(cid)
    ok = await is_admin(message.bot, cid, message.from_user.id,
                        creator=(g or {}).get("creator"))
    if not ok:
        await message.answer("Bu buyruq faqat admin uchun. 🎛 /boshqaruv")
    return ok


@router.message(Command("boshqaruv"))
async def cmd_admin(message: Message) -> None:
    if message.chat.type == "private":
        await message.answer("Boshqaruv paneli guruhda ochiladi. 🎛")
        return
    data = database.load_games(fresh=True)
    if not await _need_admin(message, data):
        return
    await message.answer(
        game_engine.admin_panel(data, message.chat.id),
        reply_markup=_markup(keyboards.admin(message.chat.id)),
    )


@router.message(Command("minson"))
async def cmd_min(message: Message) -> None:
    data = database.load_games(fresh=True)
    if not await _need_admin(message, data):
        return
    a = _args(message)
    if not a or not a[0].isdigit():
        await message.answer("Misol: /minson 6")
        return
    try:
        txt = game_engine.set_limit(data, message.chat.id, "min", int(a[0]))
    except EngineError as e:
        await message.answer(str(e))
        return
    database.save_games(data)
    await message.answer(txt)


@router.message(Command("maxson"))
async def cmd_max(message: Message) -> None:
    data = database.load_games(fresh=True)
    if not await _need_admin(message, data):
        return
    a = _args(message)
    if not a or not a[0].isdigit():
        await message.answer("Misol: /maxson 15")
        return
    try:
        txt = game_engine.set_limit(data, message.chat.id, "max", int(a[0]))
    except EngineError as e:
        await message.answer(str(e))
        return
    database.save_games(data)
    await message.answer(txt)


@router.message(Command("vaqt"))
async def cmd_time(message: Message) -> None:
    data = database.load_games(fresh=True)
    if not await _need_admin(message, data):
        return
    a = _args(message)
    if len(a) < 2 or not a[1].isdigit():
        await message.answer(
            "Misol: /vaqt night 45\n\n"
            "Kalitlar: join | night | discuss | vote"
        )
        return
    try:
        txt = game_engine.set_time(data, message.chat.id, a[0], int(a[1]))
    except EngineError as e:
        await message.answer(str(e))
        return
    database.save_games(data)
    await message.answer(txt)


@router.message(Command("cheklash"))
async def cmd_ban(message: Message) -> None:
    data = database.load_games(fresh=True)
    if not await _need_admin(message, data):
        return
    t = _target_user(message)
    if not t:
        await message.answer(
            "Foydalanuvchiga javob bering yoki ID yozing.\n"
            "Misol: (xabarga javob) /cheklash"
        )
        return
    uid, name = t
    try:
        txt = game_engine.ban(data, message.chat.id, uid, name)
    except EngineError as e:
        await message.answer(str(e))
        return
    database.save_games(data)
    await message.answer(txt)


@router.message(Command("cheklovniolish"))
async def cmd_unban(message: Message) -> None:
    data = database.load_games(fresh=True)
    if not await _need_admin(message, data):
        return
    t = _target_user(message)
    if not t:
        await message.answer("Foydalanuvchiga javob bering yoki ID yozing.")
        return
    uid, name = t
    try:
        txt = game_engine.unban(data, message.chat.id, uid, name)
    except EngineError as e:
        await message.answer(str(e))
        return
    database.save_games(data)
    await message.answer(txt)


# ─────────────────────────── 🎮 O'yinlar menyusi (shaxsiy + guruh) ───────────────────────────

@router.message(Command("menu"))
async def cmd_menu(message: Message) -> None:
    await message.answer(
        game_engine.menu_text(), reply_markup=_markup(keyboards.menu())
    )


@router.message(lambda m: bool(m.text) and _is_menu(m.text))
async def on_menu_text(message: Message) -> None:
    await message.answer(
        game_engine.menu_text(), reply_markup=_markup(keyboards.menu())
    )


def _is_menu(text: str) -> bool:
    from ...config import is_menu_text
    return is_menu_text(text)


# ─────────────────────────── feed / tick (index.py kirish nuqtasi) ───────────────────────────

def _commands() -> list[BotCommand]:
    pairs = [
        ("start", "Botni boshlash"),
        ("help", "Yordam"),
        ("menu", "🎮 O'yinlar menyusi"),
        ("mafiya", "Yangi Mafia o'yini (guruhda)"),
        ("qoshilish", "O'yinga qo'shilish"),
        ("chiqish", "O'yindan chiqish"),
        ("boshlash", "O'yinni boshlash"),
        ("oyinchilar", "O'yinchilar ro'yxati"),
        ("holat", "O'yin holati"),
        ("ovoz", "Ovoz berish"),
        ("bekor", "O'yinni bekor qilish"),
        ("qayta", "Qayta o'ynash"),
        ("qoidalar", "O'yin qoidalari"),
        ("reyting", "TOP10 reyting"),
        ("profil", "Mening profilim"),
        ("boshqaruv", "Boshqaruv paneli (admin)"),
        ("minson", "Minimal ishtirokchi (admin)"),
        ("maxson", "Maksimal ishtirokchi (admin)"),
        ("vaqt", "Vaqlarni sozlash (admin)"),
        ("majburiyboshlash", "Darhol boshlash (admin)"),
        ("tugatish", "O'yinni tugatish (admin)"),
        ("cheklash", "O'yinchini cheklash (admin)"),
        ("cheklovniolish", "Cheklovni olib tashlash (admin)"),
    ]
    return [BotCommand(command=c, description=d) for c, d in pairs]


_DP: Dispatcher | None = None


def _dispatcher() -> Dispatcher:
    """Dispatcher BIR marta quriladi (router qayta biriktirib bo'lmaydi)."""
    global _DP
    if _DP is None:
        from .callbacks import router as cb_router  # chaqirish paytida — tsiklsiz
        dp = Dispatcher()
        dp.include_router(router)
        dp.include_router(cb_router)
        _DP = dp
    return _DP


async def feed_update(update: dict) -> None:
    """index.py dan: bitta yangilanishni aiogram orqali o'tkazadi."""
    if not TOKEN:
        return
    global _CMD_DONE
    bot = Bot(TOKEN)
    try:
        if not _CMD_DONE:
            try:
                await bot.set_my_commands(_commands())
                _CMD_DONE = True
            except Exception as ex:
                log.warning("set_my_commands: %s", ex)
        dp = _dispatcher()
        await dp.feed_update(bot, Update.model_validate(update))
    finally:
        try:
            await bot.session.close()
        except Exception:
            pass


async def tick_async(data: dict) -> dict:
    """Vaqt bo'yicha ilgari surish + bajarish + saqlash."""
    fx = game_engine.tick_games(data)
    if not fx:
        return {"ok": True, "fx": 0}
    if not TOKEN:
        return {"ok": False, "error": "no-token"}
    bot = Bot(TOKEN)
    try:
        res = await run_fx(bot, data, fx)
    finally:
        try:
            await bot.session.close()
        except Exception:
            pass
    _apply_stats(res)
    if data.get("_dirty"):
        database.save_games(data)
    return {"ok": True, "fx": len(fx)}
