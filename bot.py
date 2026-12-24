"""Olam bot — /start salomlashuvi va boshqa buyruqlar.

Telegram polling va sog'liq (health) endpoint birga ishlaydi:
health endpoint tashqi ping (masalan UptimeRobot) uchun —
Render kabi bepul platformalarda xizmat uxlamaydi.
"""

import asyncio
import logging
import os
import sys

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from aiohttp import web

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
PORT = int(os.environ.get("PORT", "8080"))

logging.basicConfig(level=logging.INFO, stream=sys.stdout)
log = logging.getLogger("olam-bot")

router = Router()

keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🏠 Menyu"), KeyboardButton(text="ℹ️ Yordam")],
    ],
    resize_keyboard=True,
)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """Start buyrug'i — salom xabari."""
    name = message.from_user.full_name if message.from_user else "do'st"
    await message.answer(
        f"Assalomu alaykum, {name}! 👋\n\n"
        "Men Olam botman.\n"
        "Bu yerdan o'ynaylasiz, yangi retseptlar o'rganasiz va "
        "kundalik ishlarni tez bajarasiz.\n\n"
        "Bot hozircha rivojlanmoqda — tez orada ko'proq funksiyalar "
        "qo'shiladi! 🚀",
        reply_markup=keyboard,
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "Buyruqlar:\n"
        "/start — botni boshlash\n"
        "/help — bu yordam",
        reply_markup=keyboard,
    )


@router.message(lambda m: m.text in {"ℹ️ Yordam", "🏠 Menyu"})
async def on_buttons(message: Message) -> None:
    if message.text == "ℹ️ Yordam":
        await cmd_help(message)
    else:
        await cmd_start(message)


async def health_handler(_: web.Request) -> web.Response:
    return web.json_response({"status": "ok", "service": "olam-bot"})


async def run() -> None:
    if not TOKEN:
        raise SystemExit(
            "TELEGRAM_TOKEN topilmadi — uni environment variable sifatida kiriting."
        )

    bot = Bot(TOKEN)
    dp = Dispatcher()
    dp.include_router(router)

    # Tashqi ping uchun kichik HTTP server (Render/UptimeRobot keep-alive)
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    log.info("Health server :%s da ishga tushdi", PORT)

    log.info("Bot polling boshlanmoqda...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(run())
