import asyncio
import contextlib
import json
import logging
import random
import re
import time
from pathlib import Path
from typing import Any, Optional

from telethon import TelegramClient, events
from telethon.tl.types import User

from src.config import Settings

logger = logging.getLogger(__name__)

MIN_TEXT_LEN = 2
MAX_TEXT_LEN = 120
MAX_PAIR_WINDOW_SECONDS = 600
BLOCK_PATTERNS = (r"https?://", r"t\.me/", r"@\w+")


def _normalize(text: str) -> str:
    t = text.strip().lower()
    t = re.sub(r"https?://\S+|t\.me/\S+|@\S+", "", t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"(.)\1{2,}", r"\1\1", t)
    t = re.sub(r"[。！!？?]+$", "", t)
    return t


def _looks_ok(text: str) -> bool:
    if not text:
        return False
    if len(text) < MIN_TEXT_LEN or len(text) > MAX_TEXT_LEN:
        return False
    if "@" in text:
        return False
    if any(re.search(pattern, text, flags=re.I) for pattern in BLOCK_PATTERNS):
        return False
    if re.fullmatch(r"[\W_]+", text):
        return False
    return True


def _load_memory(memory_file: Path) -> dict[str, Any]:
    if not memory_file.exists():
        return {}
    try:
        data = json.loads(memory_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        logger.warning("Memory file parse failed, fallback to empty: %s", memory_file)
        return {}


def _save_memory(memory_file: Path, memory: dict[str, Any]) -> None:
    memory_file.parent.mkdir(parents=True, exist_ok=True)
    memory_file.write_text(
        json.dumps(memory, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _load_state(state_file: Path) -> dict[str, Any]:
    if not state_file.exists():
        return {}
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        logger.warning("State file parse failed, fallback to empty: %s", state_file)
        return {}


def _save_state(state_file: Path, state: dict[str, Any]) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _add_pair(memory: dict[str, Any], q_text: str, a_text: str) -> None:
    nq = _normalize(q_text)
    if nq not in memory:
        memory[nq] = {"answers": {}, "total": 0}
    answers = memory[nq]["answers"]
    answers[a_text] = int(answers.get(a_text, 0)) + 1
    memory[nq]["total"] = int(memory[nq].get("total", 0)) + 1


def _pick_active_text(memory: dict[str, Any]) -> Optional[str]:
    if not memory:
        return None
    question_pool: list[str] = []
    answer_pool: dict[str, int] = {}

    for q, info in memory.items():
        if isinstance(q, str) and _looks_ok(q):
            question_pool.append(q)
        answers = info.get("answers", {}) if isinstance(info, dict) else {}
        if not isinstance(answers, dict):
            continue
        for ans, cnt in answers.items():
            if isinstance(ans, str) and _looks_ok(ans):
                try:
                    count_num = int(cnt)
                except Exception:
                    count_num = 1
                answer_pool[ans] = answer_pool.get(ans, 0) + max(1, count_num)

    if not question_pool and not answer_pool:
        return None
    if question_pool and (not answer_pool or random.random() < 0.5):
        return random.choice(question_pool)

    answers = list(answer_pool.keys())
    weights = [answer_pool[item] for item in answers]
    return random.choices(answers, weights=weights, k=1)[0]


async def _resolve_chat_id(client: TelegramClient, chat_ref: str) -> int:
    if re.fullmatch(r"-?\d+", str(chat_ref).strip()):
        return int(str(chat_ref).strip())
    entity = await client.get_input_entity(chat_ref)
    return int(await client.get_peer_id(entity))


async def run_chat_clone(client: TelegramClient, settings: Settings) -> None:
    memory_file = Path(settings.chat_clone_memory_file)
    state_file = Path(settings.chat_clone_state_file)

    memory = _load_memory(memory_file)
    last_msg: dict[str, Any] = {}
    dirty_since_save = 0
    save_every_n_pairs = 10

    control_chat_id = await _resolve_chat_id(client, settings.chat_clone_control_chat)
    learn_chat_id = None
    send_chat_id = None
    if settings.chat_clone_learn_from_chat:
        learn_chat_id = await _resolve_chat_id(client, settings.chat_clone_learn_from_chat)
    if settings.chat_clone_send_to_chat:
        send_chat_id = await _resolve_chat_id(client, settings.chat_clone_send_to_chat)
    interval_seconds = settings.chat_clone_active_interval_minutes * 60.0

    runtime: dict[str, Any] = {
        "enabled": bool(learn_chat_id and send_chat_id),
        "learn_all": False,
        "learn_chat_id": int(learn_chat_id) if learn_chat_id is not None else None,
        "send_chat_id": int(send_chat_id) if send_chat_id is not None else None,
        "control_chat_id": int(control_chat_id),
        "interval_seconds": float(interval_seconds),
    }
    state = _load_state(state_file)
    if isinstance(state.get("enabled"), bool):
        runtime["enabled"] = state["enabled"]
    if isinstance(state.get("learn_all"), bool):
        runtime["learn_all"] = state["learn_all"]
    if "learn_chat_id" in state:
        learn_val = state.get("learn_chat_id")
        if learn_val is None or isinstance(learn_val, int):
            runtime["learn_chat_id"] = learn_val
    if "send_chat_id" in state:
        send_val = state.get("send_chat_id")
        if send_val is None or isinstance(send_val, int):
            runtime["send_chat_id"] = send_val
    if "interval_seconds" in state:
        interval_val = state.get("interval_seconds")
        if isinstance(interval_val, (int, float)) and float(interval_val) > 0:
            runtime["interval_seconds"] = float(interval_val)

    logger.info("chat_clone learn_from=%s", runtime["learn_chat_id"])
    logger.info("chat_clone send_to=%s", runtime["send_chat_id"])
    logger.info("chat_clone control=%s", runtime["control_chat_id"])
    logger.info("chat_clone interval=%.2f minutes", runtime["interval_seconds"] / 60.0)
    logger.info("chat_clone memory_file=%s", memory_file)
    logger.info("chat_clone state_file=%s", state_file)

    @client.on(events.NewMessage())
    async def learn_handler(event: events.NewMessage.Event) -> None:
        nonlocal last_msg, dirty_since_save

        if not event.message:
            return
        if event.out:
            return
        sender = await event.get_sender()
        if isinstance(sender, User) and bool(getattr(sender, "bot", False)):
            return
        if not runtime["learn_all"]:
            if runtime["learn_chat_id"] is None:
                return
            if int(event.chat_id or 0) != int(runtime["learn_chat_id"]):
                return
        if int(event.chat_id or 0) == int(runtime["control_chat_id"]):
            return
        if not bool(runtime["enabled"]):
            return

        text = (event.raw_text or "").strip()
        if not _looks_ok(text):
            return

        ts = time.time()
        sender_id = event.sender_id or 0

        prev = last_msg
        if (
            prev
            and prev.get("text")
            and sender_id != prev.get("sender_id")
            and ts - float(prev.get("ts", 0)) <= MAX_PAIR_WINDOW_SECONDS
            and _looks_ok(prev["text"])
        ):
            _add_pair(memory, prev["text"], text)
            dirty_since_save += 1
            if dirty_since_save >= save_every_n_pairs:
                _save_memory(memory_file, memory)
                dirty_since_save = 0

        last_msg = {"text": text, "sender_id": sender_id, "ts": ts}

    async def _render_status() -> str:
        return (
            "chat_clone 当前配置\n"
            f"- 开关: {'开启' if runtime['enabled'] else '关闭'}\n"
            f"- 学习群: {'全部群' if runtime['learn_all'] else (runtime['learn_chat_id'] or '未设置')}\n"
            f"- 发送群ID: {runtime['send_chat_id'] or '未设置'}\n"
            f"- 控制聊天ID: {runtime['control_chat_id']}\n"
            f"- 间隔: {runtime['interval_seconds'] / 60.0:.2f} 分钟\n"
            "命令:\n"
            "克隆 状态\n"
            "克隆 开启\n"
            "克隆 关闭\n"
            "克隆 学习群 <群ID或username|全部>\n"
            "克隆 发送群 <群ID或username>\n"
            "克隆 间隔 <分钟>"
        )

    @client.on(events.NewMessage(chats=[runtime["control_chat_id"]]))
    async def control_handler(event: events.NewMessage.Event) -> None:
        nonlocal last_msg
        if not event.out:
            return
        text = (event.raw_text or "").strip()
        if not text:
            return

        if not (text.startswith("克隆") or text.lower().startswith("/clone")):
            return

        parts = text.replace("/clone", "克隆", 1).split()
        if len(parts) == 1:
            await event.reply(await _render_status())
            return

        action = parts[1].strip().lower()
        if action in {"状态", "status", "帮助", "help"}:
            await event.reply(await _render_status())
            return

        if action in {"开启", "on", "start"}:
            if (not runtime["learn_all"] and runtime["learn_chat_id"] is None) or runtime["send_chat_id"] is None:
                await event.reply("请先设置学习群和发送群，再开启。")
                return
            runtime["enabled"] = True
            _save_state(
                state_file,
                {
                    "enabled": runtime["enabled"],
                    "learn_all": runtime["learn_all"],
                    "learn_chat_id": runtime["learn_chat_id"],
                    "send_chat_id": runtime["send_chat_id"],
                    "interval_seconds": runtime["interval_seconds"],
                },
            )
            await event.reply("已开启 chat_clone")
            return

        if action in {"关闭", "off", "stop"}:
            runtime["enabled"] = False
            _save_state(
                state_file,
                {
                    "enabled": runtime["enabled"],
                    "learn_all": runtime["learn_all"],
                    "learn_chat_id": runtime["learn_chat_id"],
                    "send_chat_id": runtime["send_chat_id"],
                    "interval_seconds": runtime["interval_seconds"],
                },
            )
            await event.reply("已关闭 chat_clone")
            return

        if action in {"学习群", "learn", "source"}:
            if len(parts) < 3:
                await event.reply("用法: 克隆 学习群 <群ID或username|全部>")
                return
            if parts[2].strip().lower() in {"全部", "all", "*"}:
                runtime["learn_all"] = True
                runtime["learn_chat_id"] = None
                last_msg = {}
                if runtime["send_chat_id"] is not None:
                    runtime["enabled"] = True
                _save_state(
                    state_file,
                    {
                        "enabled": runtime["enabled"],
                        "learn_all": runtime["learn_all"],
                        "learn_chat_id": runtime["learn_chat_id"],
                        "send_chat_id": runtime["send_chat_id"],
                        "interval_seconds": runtime["interval_seconds"],
                    },
                )
                await event.reply("已更新学习范围: 全部群")
                return
            try:
                runtime["learn_all"] = False
                runtime["learn_chat_id"] = await _resolve_chat_id(client, parts[2])
                last_msg = {}
                if runtime["send_chat_id"] is not None:
                    runtime["enabled"] = True
                _save_state(
                    state_file,
                    {
                        "enabled": runtime["enabled"],
                        "learn_all": runtime["learn_all"],
                        "learn_chat_id": runtime["learn_chat_id"],
                        "send_chat_id": runtime["send_chat_id"],
                        "interval_seconds": runtime["interval_seconds"],
                    },
                )
                await event.reply(f"已更新学习群: {runtime['learn_chat_id']}")
            except Exception as exc:
                await event.reply(f"学习群解析失败: {exc}")
            return

        if action in {"发送群", "target", "send"}:
            if len(parts) < 3:
                await event.reply("用法: 克隆 发送群 <群ID或username>")
                return
            try:
                runtime["send_chat_id"] = await _resolve_chat_id(client, parts[2])
                if runtime["learn_chat_id"] is not None:
                    runtime["enabled"] = True
                _save_state(
                    state_file,
                    {
                        "enabled": runtime["enabled"],
                        "learn_all": runtime["learn_all"],
                        "learn_chat_id": runtime["learn_chat_id"],
                        "send_chat_id": runtime["send_chat_id"],
                        "interval_seconds": runtime["interval_seconds"],
                    },
                )
                await event.reply(f"已更新发送群: {runtime['send_chat_id']}")
            except Exception as exc:
                await event.reply(f"发送群解析失败: {exc}")
            return

        if action in {"间隔", "频率", "interval", "rate"}:
            if len(parts) < 3:
                await event.reply("用法: 克隆 间隔 <分钟>")
                return
            try:
                minutes = float(parts[2])
                if minutes <= 0:
                    raise ValueError("分钟必须 > 0")
                runtime["interval_seconds"] = minutes * 60.0
                _save_state(
                    state_file,
                    {
                        "enabled": runtime["enabled"],
                        "learn_all": runtime["learn_all"],
                        "learn_chat_id": runtime["learn_chat_id"],
                        "send_chat_id": runtime["send_chat_id"],
                        "interval_seconds": runtime["interval_seconds"],
                    },
                )
                await event.reply(f"已更新间隔: {minutes:.2f} 分钟")
            except Exception as exc:
                await event.reply(f"间隔设置失败: {exc}")
            return

        await event.reply("未知命令。发送 `克隆 状态` 查看可用命令。")

    async def active_speaker_loop() -> None:
        next_send_at = time.monotonic() + float(runtime["interval_seconds"])
        while True:
            await asyncio.sleep(1.0)
            if not bool(runtime["enabled"]):
                next_send_at = time.monotonic() + float(runtime["interval_seconds"])
                continue
            if runtime["send_chat_id"] is None:
                continue
            now = time.monotonic()
            if now < next_send_at:
                continue
            try:
                text = _pick_active_text(memory)
                if text:
                    await client.send_message(int(runtime["send_chat_id"]), text)
                    logger.info(
                        "chat_clone sent active message to %s", runtime["send_chat_id"]
                    )
                else:
                    logger.info("chat_clone skipped send: memory is empty")
            except Exception as exc:
                logger.warning("chat_clone send failed: %s", exc)
            next_send_at = time.monotonic() + float(runtime["interval_seconds"])

    speaker_task = asyncio.create_task(active_speaker_loop())
    try:
        logger.info("chat_clone is running. Press Ctrl+C to stop.")
        await client.run_until_disconnected()
    finally:
        speaker_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await speaker_task
        if dirty_since_save > 0:
            _save_memory(memory_file, memory)
