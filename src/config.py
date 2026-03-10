from dataclasses import dataclass
from pathlib import Path
import os

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    api_id: int
    api_hash: str
    phone_number: str
    session_name: str
    session_dir: Path
    task_mode: str
    monitor_source_chats: tuple[str, ...]
    monitor_keywords: tuple[str, ...]
    monitor_forward_to: str
    list_groups_export_file: str
    invite_target_group: str
    invite_usernames: tuple[str, ...]
    invite_users_file: str
    invite_users_dir: str
    invite_daily_limit: int
    invite_interval_seconds: float
    invite_interval_min_seconds: float
    invite_interval_max_seconds: float
    invite_long_pause_every_n: int
    invite_long_pause_min_seconds: float
    invite_long_pause_max_seconds: float
    sync_max_users: int
    sync_batch_size: int
    sync_batch_interval_seconds: float
    chat_clone_learn_from_chat: str
    chat_clone_send_to_chat: str
    chat_clone_active_interval_minutes: float
    chat_clone_memory_file: str
    chat_clone_control_chat: str
    chat_clone_state_file: str
    simple_clone_learn_chat: str
    simple_clone_send_chat: str
    simple_clone_interval_minutes: float
    invite_accounts: tuple[tuple[str, str], ...]
    invite_sessions_auto: bool
    invite_sessions_exclude: tuple[str, ...]


def get_settings() -> Settings:
    api_id_raw = os.getenv("API_ID", "").strip()
    api_hash = os.getenv("API_HASH", "").strip()
    phone_number = os.getenv("PHONE_NUMBER", "").strip()
    session_name = os.getenv("SESSION_NAME", "main").strip() or "main"
    task_mode = os.getenv("TASK_MODE", "monitor").strip().lower() or "monitor"
    monitor_source_chats_raw = os.getenv("MONITOR_SOURCE_CHATS", "").strip()
    monitor_keywords_raw = os.getenv("MONITOR_KEYWORDS", "").strip()
    monitor_forward_to = os.getenv("MONITOR_FORWARD_TO", "me").strip() or "me"
    list_groups_export_file = (
        os.getenv("LIST_GROUPS_EXPORT_FILE", "outputs/groups.txt").strip()
        or "outputs/groups.txt"
    )
    invite_target_group = os.getenv("INVITE_TARGET_GROUP", "").strip()
    invite_usernames_raw = os.getenv("INVITE_USERNAMES", "").strip()
    invite_phones_raw = os.getenv("INVITE_PHONES", "").strip()
    invite_users_file = os.getenv("INVITE_USERS_FILE", "").strip()
    invite_users_dir = os.getenv("INVITE_USERS_DIR", "").strip()
    invite_daily_limit_raw = os.getenv("INVITE_DAILY_LIMIT", "30").strip() or "30"
    invite_interval_seconds_raw = (
        os.getenv("INVITE_INTERVAL_SECONDS", "20").strip() or "20"
    )
    invite_interval_min_seconds_raw = (
        os.getenv("INVITE_INTERVAL_MIN_SECONDS", "0").strip() or "0"
    )
    invite_interval_max_seconds_raw = (
        os.getenv("INVITE_INTERVAL_MAX_SECONDS", "0").strip() or "0"
    )
    invite_long_pause_every_n_raw = (
        os.getenv("INVITE_LONG_PAUSE_EVERY_N", "0").strip() or "0"
    )
    invite_long_pause_min_seconds_raw = (
        os.getenv("INVITE_LONG_PAUSE_MIN_SECONDS", "0").strip() or "0"
    )
    invite_long_pause_max_seconds_raw = (
        os.getenv("INVITE_LONG_PAUSE_MAX_SECONDS", "0").strip() or "0"
    )
    sync_max_users_raw = os.getenv("SYNC_MAX_USERS", "500").strip() or "500"
    sync_batch_size_raw = os.getenv("SYNC_BATCH_SIZE", "50").strip() or "50"
    sync_batch_interval_seconds_raw = (
        os.getenv("SYNC_BATCH_INTERVAL_SECONDS", "0.8").strip() or "0.8"
    )
    chat_clone_learn_from_chat = os.getenv("CHAT_CLONE_LEARN_FROM_CHAT", "").strip()
    chat_clone_send_to_chat = os.getenv("CHAT_CLONE_SEND_TO_CHAT", "").strip()
    chat_clone_active_interval_minutes_raw = (
        os.getenv("CHAT_CLONE_ACTIVE_INTERVAL_MINUTES", "120").strip() or "120"
    )
    chat_clone_memory_file = (
        os.getenv("CHAT_CLONE_MEMORY_FILE", "sessions/chat_clone_memory.json").strip()
        or "sessions/chat_clone_memory.json"
    )
    chat_clone_control_chat = os.getenv("CHAT_CLONE_CONTROL_CHAT", "me").strip() or "me"
    chat_clone_state_file = (
        os.getenv("CHAT_CLONE_STATE_FILE", "sessions/chat_clone_state.json").strip()
        or "sessions/chat_clone_state.json"
    )
    simple_clone_learn_chat = (
        os.getenv(
            "SIMPLE_LEARN_CHAT",
            os.getenv("CHAT_CLONE_LEARN_FROM_CHAT", ""),
        ).strip()
        or ""
    )
    simple_clone_send_chat = (
        os.getenv(
            "SIMPLE_SEND_CHAT",
            os.getenv("CHAT_CLONE_SEND_TO_CHAT", ""),
        ).strip()
        or ""
    )
    simple_clone_interval_minutes_raw = (
        os.getenv(
            "SIMPLE_INTERVAL_MINUTES",
            os.getenv("CHAT_CLONE_ACTIVE_INTERVAL_MINUTES", "120"),
        ).strip()
        or "120"
    )
    invite_accounts_raw = os.getenv("INVITE_ACCOUNTS", "").strip()
    invite_sessions_auto_raw = os.getenv("INVITE_SESSIONS_AUTO", "").strip()
    invite_sessions_exclude_raw = os.getenv("INVITE_SESSIONS_EXCLUDE", "").strip()

    if not api_id_raw or not api_hash or not phone_number:
        raise ValueError(
            "Missing required env. Please set API_ID, API_HASH, PHONE_NUMBER in .env"
        )

    session_dir = Path("sessions")
    session_dir.mkdir(parents=True, exist_ok=True)

    source_chats = tuple(
        item.strip() for item in monitor_source_chats_raw.split(",") if item.strip()
    )
    keywords = tuple(
        item.strip().lower() for item in monitor_keywords_raw.split(",") if item.strip()
    )
    invite_usernames = tuple(
        item.strip() for item in invite_usernames_raw.split(",") if item.strip()
    )
    try:
        invite_daily_limit = int(invite_daily_limit_raw)
    except ValueError as exc:
        raise ValueError("INVITE_DAILY_LIMIT must be an integer") from exc
    if invite_daily_limit < 0:
        raise ValueError("INVITE_DAILY_LIMIT must be >= 0")

    try:
        invite_interval_seconds = float(invite_interval_seconds_raw)
    except ValueError as exc:
        raise ValueError("INVITE_INTERVAL_SECONDS must be a number") from exc
    if invite_interval_seconds < 0:
        raise ValueError("INVITE_INTERVAL_SECONDS must be >= 0")
    try:
        invite_interval_min_seconds = float(invite_interval_min_seconds_raw)
    except ValueError as exc:
        raise ValueError("INVITE_INTERVAL_MIN_SECONDS must be a number") from exc
    if invite_interval_min_seconds < 0:
        raise ValueError("INVITE_INTERVAL_MIN_SECONDS must be >= 0")

    try:
        invite_interval_max_seconds = float(invite_interval_max_seconds_raw)
    except ValueError as exc:
        raise ValueError("INVITE_INTERVAL_MAX_SECONDS must be a number") from exc
    if invite_interval_max_seconds < 0:
        raise ValueError("INVITE_INTERVAL_MAX_SECONDS must be >= 0")
    if invite_interval_max_seconds and (
        invite_interval_min_seconds > invite_interval_max_seconds
    ):
        raise ValueError(
            "INVITE_INTERVAL_MIN_SECONDS must be <= INVITE_INTERVAL_MAX_SECONDS"
        )

    try:
        invite_long_pause_every_n = int(invite_long_pause_every_n_raw)
    except ValueError as exc:
        raise ValueError("INVITE_LONG_PAUSE_EVERY_N must be an integer") from exc
    if invite_long_pause_every_n < 0:
        raise ValueError("INVITE_LONG_PAUSE_EVERY_N must be >= 0")

    try:
        invite_long_pause_min_seconds = float(invite_long_pause_min_seconds_raw)
    except ValueError as exc:
        raise ValueError("INVITE_LONG_PAUSE_MIN_SECONDS must be a number") from exc
    if invite_long_pause_min_seconds < 0:
        raise ValueError("INVITE_LONG_PAUSE_MIN_SECONDS must be >= 0")

    try:
        invite_long_pause_max_seconds = float(invite_long_pause_max_seconds_raw)
    except ValueError as exc:
        raise ValueError("INVITE_LONG_PAUSE_MAX_SECONDS must be a number") from exc
    if invite_long_pause_max_seconds < 0:
        raise ValueError("INVITE_LONG_PAUSE_MAX_SECONDS must be >= 0")
    if invite_long_pause_max_seconds and (
        invite_long_pause_min_seconds > invite_long_pause_max_seconds
    ):
        raise ValueError(
            "INVITE_LONG_PAUSE_MIN_SECONDS must be <= INVITE_LONG_PAUSE_MAX_SECONDS"
        )

    try:
        sync_max_users = int(sync_max_users_raw)
    except ValueError as exc:
        raise ValueError("SYNC_MAX_USERS must be an integer") from exc
    if sync_max_users <= 0:
        raise ValueError("SYNC_MAX_USERS must be > 0")

    try:
        sync_batch_size = int(sync_batch_size_raw)
    except ValueError as exc:
        raise ValueError("SYNC_BATCH_SIZE must be an integer") from exc
    if sync_batch_size <= 0:
        raise ValueError("SYNC_BATCH_SIZE must be > 0")

    try:
        sync_batch_interval_seconds = float(sync_batch_interval_seconds_raw)
    except ValueError as exc:
        raise ValueError("SYNC_BATCH_INTERVAL_SECONDS must be a number") from exc
    if sync_batch_interval_seconds < 0:
        raise ValueError("SYNC_BATCH_INTERVAL_SECONDS must be >= 0")

    try:
        chat_clone_active_interval_minutes = float(chat_clone_active_interval_minutes_raw)
    except ValueError as exc:
        raise ValueError("CHAT_CLONE_ACTIVE_INTERVAL_MINUTES must be a number") from exc
    if chat_clone_active_interval_minutes <= 0:
        raise ValueError("CHAT_CLONE_ACTIVE_INTERVAL_MINUTES must be > 0")

    try:
        simple_clone_interval_minutes = float(simple_clone_interval_minutes_raw)
    except ValueError as exc:
        raise ValueError("SIMPLE_INTERVAL_MINUTES must be a number") from exc
    if simple_clone_interval_minutes <= 0:
        raise ValueError("SIMPLE_INTERVAL_MINUTES must be > 0")

    invite_accounts: list[tuple[str, str]] = []
    invite_sessions_auto = invite_sessions_auto_raw.lower() in {"1", "true", "yes", "on"}
    invite_sessions_exclude = tuple(
        x.strip()
        for x in invite_sessions_exclude_raw.split(",")
        if x.strip()
    )
    if invite_phones_raw:
        # format: +9715xxxx,+86xxxx (session name defaults to phone without +)
        for item in invite_phones_raw.split(","):
            phone = item.strip()
            if not phone:
                continue
            session = phone.lstrip("+")
            if not session:
                raise ValueError("INVITE_PHONES format error, expected +<phone>")
            invite_accounts.append((session, phone))
    elif invite_accounts_raw:
        # legacy format: session_a:+9715xxxx;session_b:+86xxxx
        for item in invite_accounts_raw.split(";"):
            text = item.strip()
            if not text:
                continue
            if ":" not in text:
                raise ValueError(
                    "INVITE_ACCOUNTS format error, expected session:phone;session2:phone2"
                )
            session, phone = text.split(":", 1)
            session = session.strip()
            phone = phone.strip()
            if not session or not phone:
                raise ValueError(
                    "INVITE_ACCOUNTS format error, expected session:phone"
                )
            invite_accounts.append((session, phone))
    elif invite_sessions_auto:
        session_dir = Path(os.getenv("SESSION_DIR", "sessions")).expanduser()
        for session_path in sorted(session_dir.glob("*.session")):
            session_name = session_path.stem
            if not session_name:
                continue
            if session_name in invite_sessions_exclude:
                continue
            invite_accounts.append((session_name, ""))

    return Settings(
        api_id=int(api_id_raw),
        api_hash=api_hash,
        phone_number=phone_number,
        session_name=session_name,
        session_dir=session_dir,
        task_mode=task_mode,
        monitor_source_chats=source_chats,
        monitor_keywords=keywords,
        monitor_forward_to=monitor_forward_to,
        list_groups_export_file=list_groups_export_file,
        invite_target_group=invite_target_group,
        invite_usernames=invite_usernames,
        invite_users_file=invite_users_file,
        invite_users_dir=invite_users_dir,
        invite_daily_limit=invite_daily_limit,
        invite_interval_seconds=invite_interval_seconds,
        invite_interval_min_seconds=invite_interval_min_seconds,
        invite_interval_max_seconds=invite_interval_max_seconds,
        invite_long_pause_every_n=invite_long_pause_every_n,
        invite_long_pause_min_seconds=invite_long_pause_min_seconds,
        invite_long_pause_max_seconds=invite_long_pause_max_seconds,
        sync_max_users=sync_max_users,
        sync_batch_size=sync_batch_size,
        sync_batch_interval_seconds=sync_batch_interval_seconds,
        chat_clone_learn_from_chat=chat_clone_learn_from_chat,
        chat_clone_send_to_chat=chat_clone_send_to_chat,
        chat_clone_active_interval_minutes=chat_clone_active_interval_minutes,
        chat_clone_memory_file=chat_clone_memory_file,
        chat_clone_control_chat=chat_clone_control_chat,
        chat_clone_state_file=chat_clone_state_file,
        simple_clone_learn_chat=simple_clone_learn_chat,
        simple_clone_send_chat=simple_clone_send_chat,
        simple_clone_interval_minutes=simple_clone_interval_minutes,
        invite_accounts=tuple(invite_accounts),
        invite_sessions_auto=invite_sessions_auto,
        invite_sessions_exclude=invite_sessions_exclude,
    )
