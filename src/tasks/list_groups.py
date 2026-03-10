from pathlib import Path
import logging

from telethon import TelegramClient

from src.config import Settings

logger = logging.getLogger(__name__)


async def run_list_groups(client: TelegramClient, settings: Settings) -> None:
    rows: list[str] = []
    rows.append("title\tusername\tchat_id")

    async for dialog in client.iter_dialogs():
        if not dialog.is_group:
            continue

        entity = dialog.entity
        title = (dialog.title or "").replace("\n", " ").strip()
        username = getattr(entity, "username", None) or ""
        chat_id = str(getattr(entity, "id", ""))

        rows.append(f"{title}\t{username}\t{chat_id}")

    export_path = Path(settings.list_groups_export_file)
    export_path.parent.mkdir(parents=True, exist_ok=True)
    export_path.write_text("\n".join(rows) + "\n", encoding="utf-8")

    logger.info("Exported %s groups to %s", len(rows) - 1, export_path)

    # Also print concise lines in terminal for quick copy.
    for line in rows[1:]:
        title, username, chat_id = line.split("\t", 2)
        if username:
            logger.info("%s -> @%s", title, username)
        else:
            logger.info("%s -> id:%s", title, chat_id)
