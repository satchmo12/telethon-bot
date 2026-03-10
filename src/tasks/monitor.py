import logging

from telethon import TelegramClient, events

from src.config import Settings

logger = logging.getLogger(__name__)


def _contains_keyword(text: str, keywords: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(keyword in lowered for keyword in keywords)


async def run_keyword_monitor(client: TelegramClient, settings: Settings) -> None:
    if not settings.monitor_source_chats:
        raise ValueError("MONITOR_SOURCE_CHATS is empty. Example: groupA,groupB")
    if not settings.monitor_keywords:
        raise ValueError("MONITOR_KEYWORDS is empty. Example: btc,eth,urgent")

    logger.info("Monitor source chats: %s", settings.monitor_source_chats)
    logger.info("Monitor keywords: %s", settings.monitor_keywords)
    logger.info("Forward target: %s", settings.monitor_forward_to)

    @client.on(events.NewMessage(chats=list(settings.monitor_source_chats)))
    async def handler(event: events.NewMessage.Event) -> None:
        message_text = event.raw_text or ""
        if not message_text or not _contains_keyword(message_text, settings.monitor_keywords):
            return

        sender = await event.get_sender()
        sender_name = getattr(sender, "username", None) or getattr(
            sender, "first_name", None
        ) or "unknown"
        chat = await event.get_chat()
        chat_title = getattr(chat, "title", None) or getattr(chat, "username", None) or "unknown"

        summary = (
            f"[keyword-hit]\n"
            f"chat: {chat_title}\n"
            f"sender: {sender_name}\n"
            f"text: {message_text[:700]}"
        )
        await client.send_message(settings.monitor_forward_to, summary)
        logger.info("Keyword hit forwarded from chat=%s sender=%s", chat_title, sender_name)

    logger.info("Keyword monitor is running. Press Ctrl+C to stop.")
    await client.run_until_disconnected()
