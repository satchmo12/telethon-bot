import asyncio
import logging

from telethon import TelegramClient

logger = logging.getLogger(__name__)


async def run_basic_flow(client: TelegramClient) -> None:
    me = await client.get_me()
    logger.info("Login success: id=%s username=%s", me.id, me.username)

    # Basic anti-flood rhythm. Keep message frequency low.
    await asyncio.sleep(1.2)

    await client.send_message("me", "[telethon-starter] 项目已成功连通 Telegram")
    logger.info("Sent a verification message to Saved Messages")
