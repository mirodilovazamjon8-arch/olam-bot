"""GUARD — salomlashuv va xayrlashuv.

Matn shablonida: {name} — a'zo, {chat} — guruh nomi, {count} — a'zolar soni.
Adminlar uchun /setwelcome va /setgoodbye buyruqlari (handlers.py da).
"""

from __future__ import annotations

from . import settings, tg

DEFAULT_WELCOME = (
    "👋 {name}, <b>{chat}</b> ga xush kelibsiz!\n"
    "Guruh qoidalari: /rules"
)
DEFAULT_GOODBYE = "🚪 {name} guruhdan chiqdi. Yana kutamiz!"


def render(tpl: str, chat: dict, user: dict, count: int | None = None) -> str:
    try:
        return tpl.format(
            name=tg.link(user),
            chat=tg.esc(chat.get("title") or ""),
            count=count if count is not None else "",
        )
    except Exception:          # noto'g'ri shablon — xom matn
        return tg.esc(tpl)


def greet(chat: dict, user: dict, cfg: dict, count: int | None = None) -> None:
    tpl = cfg.get("welcome") or DEFAULT_WELCOME
    tg.send(chat.get("id"), render(tpl, chat, user, count))


def bye(chat: dict, user: dict, cfg: dict) -> None:
    tpl = cfg.get("goodbye") or DEFAULT_GOODBYE
    tg.send(chat.get("id"), render(tpl, chat, user))


__all__ = ["greet", "bye", "render", "DEFAULT_WELCOME", "DEFAULT_GOODBYE",
           "settings"]
