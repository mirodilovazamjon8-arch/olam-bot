"""GUARD — rejali xabarlar.

/rejalash 2h ertalabki eslatma   → 2 soatdan keyin bir marta
/rejalash har 6h reklama matni   → har 6 soatda takrorlanadi
Bajarilishi `tick()` orqali (har yangilanishda + GET /tick).
"""

from __future__ import annotations

import time

from . import store, tg

MAX_PER_CHAT = 20


def parse_when(tok: str) -> int | None:
    """'30m' | '2h' | '1d' | '90' (sekund) → soniya."""
    tok = (tok or "").strip().lower()
    if not tok:
        return None
    unit = tok[-1]
    num = tok[:-1] if unit.isalpha() else tok
    if not num.isdigit():
        return None
    n = int(num)
    if n <= 0:
        return None
    if unit == "m":
        return n * 60
    if unit == "h":
        return n * 3600
    if unit == "d":
        return n * 86400
    if unit.isalpha():
        return None
    return n          # sekundsiz raqam — sekund


def parse(text: str):
    """('har' bo'lsa interval, qolgan matn) yoki (None, '')."""
    text = (text or "").strip()
    if not text:
        return None, ""
    words = text.split(maxsplit=2)
    repeat = False
    if words[0].lower() in ("har", "har.", "every"):
        repeat = True
        words = text.split(maxsplit=2)[1:]
        if not words:
            return None, ""
    if not words:
        return None, ""
    secs = parse_when(words[0])
    if not secs:
        return None, ""
    body = text.split(maxsplit=2 if repeat else 1)
    body = (body[2] if repeat and len(body) > 2 else
            (body[1] if not repeat and len(body) > 1 else ""))
    return (secs, bool(repeat)), body.strip()


def add(chat_id, body: str, secs: int, repeat: bool, by=None) -> dict | None:
    if not body:
        return None
    data, rec = store.chat_mut(chat_id)
    items = rec.setdefault("schedules", [])
    if len(items) >= MAX_PER_CHAT:
        return None
    sid = max([int(x.get("id", 0)) for x in items] + [0]) + 1
    item = {
        "id": sid,
        "at": int(time.time()) + secs,
        "every": secs if repeat else 0,
        "text": body[:900],
        "by": by,
    }
    items.append(item)
    store.save(data)
    return item


def items(chat_id) -> list[dict]:
    return list((store.chat(chat_id) or {}).get("schedules") or [])


def remove(chat_id, sid) -> bool:
    data, rec = store.chat_mut(chat_id)
    items = rec.get("schedules") or []
    left = [x for x in items if int(x.get("id", 0)) != int(sid)]
    if len(left) == len(items):
        return False
    rec["schedules"] = left
    store.save(data)
    return True


def fmt(item: dict) -> str:
    when = time.strftime("%d.%m %H:%M", time.localtime(item.get("at", 0)))
    every = item.get("every") or 0
    per = f" · har {every // 60} daq" if every and every < 3600 else (
        f" · har {every // 3600} soat" if every else "")
    text = (item.get("text") or "").replace("\n", " ")[:60]
    return f"<code>#{item.get('id')}</code> · {when}{per} · {tg.esc(text)}"


def run_due(now: float | None = None) -> int:
    """Vaqti kelgan xabarlarni yuboradi. Nechta yuborilganini qaytaradi."""
    now = time.time() if now is None else now
    data = store.load(fresh=True)
    sent = 0
    changed = False
    for chat_key, rec in list((data.get("chats") or {}).items()):
        items = rec.get("schedules") or []
        if not items:
            continue
        keep = []
        for item in items:
            if float(item.get("at") or 0) > now:
                keep.append(item)
                continue
            tg.send(chat_key, item.get("text") or "")
            sent += 1
            changed = True
            every = int(item.get("every") or 0)
            if every:
                item["at"] = int(now) + every
                keep.append(item)
            st = data.setdefault("stats", {}).setdefault(str(chat_key), {})
            st["scheduled"] = int(st.get("scheduled", 0)) + 1
        rec["schedules"] = keep
    if changed:
        store.save(data)
    return sent
