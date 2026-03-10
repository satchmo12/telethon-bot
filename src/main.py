import asyncio
import logging
from dataclasses import replace

from telethon.errors import FloodWaitError

from src.client import build_client
from src.config import get_settings
from src.tasks.basic import run_basic_flow
from src.tasks.chat_clone import run_chat_clone
from src.tasks.invite_users import run_invite_users
from src.tasks.list_groups import run_list_groups
from src.tasks.monitor import run_keyword_monitor
from src.tasks.simple_clone import run_simple_clone
from src.utils.logger import setup_logger


async def _run() -> None:
    setup_logger()
    settings = get_settings()
    logger = logging.getLogger(__name__)

    if settings.task_mode == "invite_users" and settings.invite_accounts:
        logger.info("Multi-account invite mode: %s accounts", len(settings.invite_accounts))
        for idx, (session_name, phone_number) in enumerate(settings.invite_accounts, start=1):
            account_settings = replace(
                settings,
                session_name=session_name,
                phone_number=phone_number,
            )
            client = build_client(account_settings)
            try:
                logger.info("Start account %s/%s: session=%s", idx, len(settings.invite_accounts), session_name)
                if account_settings.phone_number:
                    await client.start(phone=account_settings.phone_number)
                else:
                    await client.start()
                await run_invite_users(client, account_settings)
            except FloodWaitError as exc:
                logger.error(
                    "Account %s hit flood control, sleep %s seconds before next account",
                    session_name,
                    exc.seconds,
                )
            finally:
                await client.disconnect()
        return

    client = build_client(settings)
    try:
        if settings.phone_number:
            await client.start(phone=settings.phone_number)
        else:
            await client.start()
        if settings.task_mode == "basic":
            await run_basic_flow(client)
        elif settings.task_mode == "monitor":
            await run_keyword_monitor(client, settings)
        elif settings.task_mode == "list_groups":
            await run_list_groups(client, settings)
        elif settings.task_mode == "invite_users":
            await run_invite_users(client, settings)
        elif settings.task_mode == "chat_clone":
            await run_chat_clone(client, settings)
        elif settings.task_mode == "simple_clone":
            await run_simple_clone(client, settings)
        else:
            raise ValueError(
                "TASK_MODE must be one of: basic, monitor, list_groups, invite_users, chat_clone, simple_clone"
            )
    except FloodWaitError as exc:
        logger.error("Hit flood control, sleep %s seconds before retry", exc.seconds)
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(_run())
