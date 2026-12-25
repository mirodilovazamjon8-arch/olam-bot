"""ONE MAFIA — callback tugmalari (mf:*).

Tungi/ovoz promptlari SHAXSIY xabarda keladi — u yerda cid ma'lumotiga
"mf:n:{kind}:{cid}:{target}" ko'rinishida signal beriladi.
"""

from __future__ import annotations

import logging
import time

from aiogram import Router
from aiogram.types import CallbackQuery

from ...config import ADD_GROUP_URL
from . import database, game_engine, keyboards, statistics
from .game_engine import EngineError
from .handlers import _markup, is_admin, run_fx, _apply_stats

log = logging.getLogger("one-mafia")
router = Router()


async def _ok(cb: CallbackQuery, text: str | None = None) -> None:
    try:
        await cb.answer(text, show_alert=False)
    except Exception:
        pass


async def _err(cb: CallbackQuery, text: str) -> None:
    try:
        await cb.answer(text, show_alert=True)
    except Exception:
        pass


@router.callback_query(lambda c: bool(c.data and c.data.startswith("mf:")))
async def on_mf(cb: CallbackQuery) -> None:
    parts = (cb.data or "").split(":")
    try:
        await _dispatch(cb, parts)
    except EngineError as e:
        await _err(cb, str(e))
    except Exception as ex:
        log.warning("callback error %s: %s", cb.data, ex)
        await _err(cb, "Xatolik — qayta urinib ko'ring.")


async def _dispatch(cb: CallbackQuery, p: list[str]) -> None:
    # p = ["mf", kind, ...]
    if len(p) < 2:
        await _err(cb, "Noto'g'ri tugma.")
        return
    kind = p[1]
    bot = cb.bot
    uid = cb.from_user.id

    # ── menyu bandlari (shaxsiy chat) ──
    if kind == "m":
        await _ok(cb)
        await _menu(cb, p[2] if len(p) > 2 else "")
        return

    # ── admin panel ──
    if kind == "d":
        await _admin(cb, p, uid)
        return

    if len(p) < 3:
        await _err(cb, "Noto'g'ri tugma.")
        return
    data = database.load_games(fresh=True)

    # ── tungi harakat (SHAXSIY xabar): mf:n:{kind}:{cid}:{target} ──
    if kind == "n":
        if len(p) < 5:
            await _err(cb, "Noto'g'ri tugma.")
            return
        act_kind, cid_s, target = p[2], p[3], p[4]
        if not target.isdigit():
            await _err(cb, "Noto'g'ri maqsad.")
            return
        fx = game_engine.night_action(data, int(cid_s), uid, act_kind, int(target))
        fx.insert(0, {"t": "answer", "cb": cb.id, "text": "✅"})
        res = await run_fx(bot, data, fx)
        _apply_stats(res)
        database.save_games(data)
        return

    if len(p) < 3:
        await _err(cb, "Noto'g'ri tugma.")
        return
    cid = int(p[2])

    # ── qo'shilish / chiqish / ro'yxat / holat / qayta ──
    if kind == "j":  # join
        u = cb.from_user
        fx = game_engine.join(data, cid, u.id, u.first_name or str(u.id))
        res = await run_fx(bot, data, fx)
        _apply_stats(res)
        database.save_games(data)
        await _ok(cb, "✅ O'yinga qo'shildingiz!")
        return

    if kind == "x":  # leave
        fx = game_engine.leave(data, cid, uid)
        res = await run_fx(bot, data, fx)
        _apply_stats(res)
        database.save_games(data)
        await _ok(cb, "🚪 Chiqdingiz.")
        return

    if kind == "l":  # list
        g = (data.get("games") or {}).get(cid)
        if not g:
            await _err(cb, "Faol o'yin yo'q.")
            return
        await _ok(cb)
        if cb.message:
            await cb.message.answer(game_engine.players_text(g))
        return

    if kind == "s":  # status
        g = (data.get("games") or {}).get(cid)
        if not g:
            await _err(cb, "Faol o'yin yo'q.")
            return
        await _ok(cb)
        if cb.message:
            await cb.message.answer(game_engine.status_text(g, time.time()))
        return

    if kind == "a":  # again
        fx = game_engine.again(data, cid)
        res = await run_fx(bot, data, fx)
        _apply_stats(res)
        database.save_games(data)
        await _ok(cb, "🔄 Yangi tur boshlandi!")
        return

    # ── kun ovozi (shaxsiy xabar): mf:v:{cid}:{target} ──
    if kind == "v":
        if len(p) < 4 or not p[3].isdigit():
            await _err(cb, "Noto'g'ri tugma.")
            return
        fx = game_engine.vote_action(data, cid, uid, int(p[3]))
        fx.insert(0, {"t": "answer", "cb": cb.id, "text": "🗳"})
        res = await run_fx(bot, data, fx)
        _apply_stats(res)
        database.save_games(data)
        return

    await _err(cb, "Noto'g'ri tugma.")


async def _menu(cb: CallbackQuery, item: str) -> None:
    uid = cb.from_user.id
    if item == "menu" or item == "":
        await cb.message.answer(
            game_engine.menu_text(), reply_markup=_markup(keyboards.menu())
        )
        return
    if item == "create":
        await cb.message.answer(
            "🎮 O'YIN YARATISH\n"
            "━━━━━━━━━━━━━\n"
            "1️⃣ Botni guruhga qo'shing\n"
            "2️⃣ Guruhda /mafiya yozing — xona ochiladi\n"
            "3️⃣ Do'stlaringiz qo'shilsin (5-20 kishi)\n"
            "4️⃣ /boshlash — o'yin boshlanadi!\n\n"
            "⚙️ Boshqaruv: /boshqaruv",
            reply_markup=_markup(keyboards.add_group()),
        )
        return
    if item == "rules":
        await cb.message.answer(game_engine.rules_text())
        return
    if item == "rating":
        try:
            st = database.load_stats()
        except Exception:
            st = {"users": {}}
        await cb.message.answer(statistics.format_top(st))
        return
    if item == "profile":
        try:
            st = database.load_stats()
        except Exception:
            st = {"users": {}}
        await cb.message.answer(statistics.format_profile(st, uid))
        return
    if item == "stats":
        try:
            st = database.load_stats()
        except Exception:
            st = {"users": {}}
        await cb.message.answer(statistics.format_stats(st, uid))
        return
    await _err(cb, "Noto'g'ri band.")


async def _admin(cb: CallbackQuery, p: list[str], uid: int) -> None:
    if len(p) < 4:
        await _err(cb, "Noto'g'ri tugma.")
        return
    action, cid = p[2], int(p[3])
    bot = cb.bot
    data = database.load_games(fresh=True)
    g = (data.get("games") or {}).get(cid)
    ok = await is_admin(bot, cid, uid, creator=(g or {}).get("creator"))
    if not ok:
        await _err(cb, "Faqat admin uchun. 🎛")
        return

    if action == "force":
        fx = game_engine.force_start(data, cid, uid, as_admin=True)
        res = await run_fx(bot, data, fx)
        _apply_stats(res)
        database.save_games(data)
        await _ok(cb, "▶️ Boshlanmoqda...")
        return
    if action == "stop":
        fx = game_engine.cancel(data, cid, uid, as_admin=True)
        res = await run_fx(bot, data, fx)
        _apply_stats(res)
        database.save_games(data)
        await _ok(cb, "⛔ O'yin yopildi.")
        return
    if action == "ban":
        await _ok(cb)
        if cb.message:
            await cb.message.answer(game_engine.ban_list(data, cid))
        return
    if action == "refresh":
        await _ok(cb)
        if cb.message:
            await cb.message.answer(
                game_engine.admin_panel(data, cid),
                reply_markup=_markup(keyboards.admin(cid)),
            )
        return
    await _err(cb, "Noto'g'ri tugma.")
