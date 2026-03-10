from telethon import TelegramClient

from .config import Settings


def build_client(settings: Settings) -> TelegramClient:
    session_path = settings.session_dir / settings.session_name
    return TelegramClient(str(session_path), settings.api_id, settings.api_hash)
