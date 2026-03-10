import asyncio
import json
import logging
import random
import re
from pathlib import Path
from typing import Any, Optional

from telethon import TelegramClient, events

from src.config import Settings

logger = logging.getLogger(__name__)

MEMORY_FILE = Path("sessions/simple_clone_memory.json")
MIN_LEN = 2
MAX_LEN = 120


def _ok(text: str) -> bool:
    if not text:
        return False
    if len(text) < MIN_LEN or len(text) > MAX_LEN:
        return False
    if re.search(r"https?://|t\.me/|@\w+", text, flags=re.I):
        return False
    return True


def _norm(text: str) -> str:
    t = text.strip().lower()
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"[。！!？?]+$", "", t)
    return t


def _load_memory() -> dict[str, Any]:
    if not MEMORY_FILE.exists():
        return {}
    try:
        data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_memory(memory: dict[str, Any]) -> None:
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    MEMORY_FILE.write_text(
        json.dumps(memory, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _learn(memory: dict[str, Any], q: str, a: str) -> None:
    key = _norm(q)
    if key not in memory:
        memory[key] = {"answers": {}, "total": 0}
    memory[key]["answers"][a] = int(memory[key]["answers"].get(a, 0)) + 1
    memory[key]["total"] = int(memory[key].get("total", 0)) + 1


def _pick(memory: dict[str, Any]) -> Optional[str]:
    if not memory:
        return None
    answers: list[str] = []
    weights: list[int] = []
    for item in memory.values():
        ans_map = item.get("answers", {})
        if not isinstance(ans_map, dict):
            continue
        for ans, cnt in ans_map.items():
            if isinstance(ans, str) and _ok(ans):
                answers.append(ans)
                weights.append(max(1, int(cnt or 1)))
    if not answers:
        return None
    return random.choices(answers, weights=weights, k=1)[0]


async def run_simple_clone(client: TelegramClient, settings: Settings) -> None:
    if not settings.simple_clone_learn_chat or not settings.simple_clone_send_chat:
        raise ValueError("Set SIMPLE_LEARN_CHAT and SIMPLE_SEND_CHAT in .env")

    interval_sec = settings.simple_clone_interval_minutes * 60.0
    learn_chat = settings.simple_clone_learn_chat
    send_chat = settings.simple_clone_send_chat

    memory = _load_memory()
    last_text = ""
    dirty = 0

    logger.info(
        "simple_clone learn=%s send=%s interval=%.1fmin",
        learn_chat,
        send_chat,
        settings.simple_clone_interval_minutes,
    )

    @client.on(events.NewMessage(chats=[learn_chat]))
    async def on_msg(event: events.NewMessage.Event) -> None:
        nonlocal last_text, dirty
        if event.out:
            return
        text = (event.raw_text or "").strip()
        if not _ok(text):
            return
        if last_text and _ok(last_text):
            _learn(memory, last_text, text)
            dirty += 1
            if dirty >= 10:
                _save_memory(memory)
                dirty = 0
        last_text = text

    async def speaker() -> None:
        await asyncio.sleep(interval_sec)
        while True:
            text = _pick(memory)
            if text:
                await client.send_message(send_chat, text)
            await asyncio.sleep(interval_sec)

    task = asyncio.create_task(speaker())
    try:
        await client.run_until_disconnected()
    finally:
        task.cancel()
        if dirty > 0:
            _save_memory(memory)
