import asyncio
import json
import logging
import random
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from telethon import TelegramClient
from telethon.errors import FloodWaitError, RPCError
from telethon.tl.functions.channels import InviteToChannelRequest
from telethon.tl.functions.messages import AddChatUserRequest
from telethon.tl.types import Channel, Chat, User, UserStatusOffline, UserStatusOnline
from telethon.utils import get_peer_id

from src.config import Settings

logger = logging.getLogger(__name__)

_INVITE_QUOTA_FILE = Path("sessions/invite_quota.json")
_INVITED_USERS_FILE = Path("sessions/invited_users.json")
_GROUP_SYNC_DAILY_FILE = Path("sessions/group_sync_daily.json")
_GROUP_USERS_DIR = Path("group_users")


def _load_invite_quota() -> dict:
    if not _INVITE_QUOTA_FILE.exists():
        return {}
    try:
        return json.loads(_INVITE_QUOTA_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_invite_quota(data: dict) -> None:
    _INVITE_QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
    _INVITE_QUOTA_FILE.write_text(
        json.dumps(data, ensure_ascii=True, indent=2), encoding="utf-8"
    )


def _load_invited_users() -> dict:
    if not _INVITED_USERS_FILE.exists():
        return {}
    try:
        return json.loads(_INVITED_USERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_invited_users(data: dict) -> None:
    _INVITED_USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    _INVITED_USERS_FILE.write_text(
        json.dumps(data, ensure_ascii=True, indent=2), encoding="utf-8"
    )


def _load_group_sync_daily() -> dict:
    if not _GROUP_SYNC_DAILY_FILE.exists():
        return {}
    try:
        return json.loads(_GROUP_SYNC_DAILY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_group_sync_daily(data: dict) -> None:
    _GROUP_SYNC_DAILY_FILE.parent.mkdir(parents=True, exist_ok=True)
    _GROUP_SYNC_DAILY_FILE.write_text(
        json.dumps(data, ensure_ascii=True, indent=2), encoding="utf-8"
    )


def _normalize_global_invited_users(raw: dict) -> dict:
    if not isinstance(raw, dict):
        return {"groups": {}}

    # 新结构：{"groups": {...}}
    groups = raw.get("groups")
    if isinstance(groups, dict):
        return {"groups": groups}

    # 兼容旧结构：{session_name: {group_key: [username,...]}}
    merged: dict[str, set[str]] = {}
    for by_session in raw.values():
        if not isinstance(by_session, dict):
            continue
        for group_key, user_list in by_session.items():
            if not isinstance(group_key, str) or not isinstance(user_list, list):
                continue
            bucket = merged.setdefault(group_key, set())
            for item in user_list:
                if isinstance(item, str) and item.strip():
                    bucket.add(item.strip().lower())

    groups_out = {}
    for group_key, usernames in merged.items():
        groups_out[group_key] = {
            "users": sorted(usernames),
            "stats": {
                "attempted": 0,
                "success": 0,
                "failed": 0,
                "skipped": 0,
            },
            "session_stats": {},
            "user_sessions": {},
        }
    return {"groups": groups_out}


def _load_existing_group_usernames(group_peer_id: int) -> set[str]:
    file_path = _GROUP_USERS_DIR / f"{group_peer_id}.json"
    if not file_path.exists():
        return set()

    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except Exception:
        return set()

    usernames: set[str] = set()
    if not isinstance(payload, dict):
        return usernames

    for item in payload.values():
        if not isinstance(item, dict):
            continue

        username = item.get("username")
        if isinstance(username, str) and username.strip():
            usernames.add(username.strip().lstrip("@").lower())

        history = item.get("username_history", [])
        if isinstance(history, list):
            for old_name in history:
                if isinstance(old_name, str) and old_name.strip():
                    usernames.add(old_name.strip().lstrip("@").lower())

    return usernames


def _user_last_seen_epoch(user: User) -> Optional[int]:
    status = getattr(user, "status", None)
    if isinstance(status, UserStatusOffline):
        return int(status.was_online.timestamp())
    if isinstance(status, UserStatusOnline):
        return int(status.expires.timestamp())
    return None


def _user_full_name(user: User) -> str:
    first_name = (user.first_name or "").strip()
    last_name = (user.last_name or "").strip()
    return f"{first_name} {last_name}".strip()


async def _dump_target_group_users(
    client: TelegramClient, group_entity: Union[Channel, Chat], settings: Settings
) -> Path:
    peer_id = get_peer_id(group_entity)
    export_path = _GROUP_USERS_DIR / f"{peer_id}.json"

    existing_payload: dict[str, dict] = {}
    if export_path.exists():
        try:
            loaded = json.loads(export_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing_payload = loaded
        except Exception:
            existing_payload = {}

    payload: dict[str, dict] = {}
    try:
        async for participant in client.iter_participants(
            group_entity, limit=settings.sync_max_users
        ):
            if not isinstance(participant, User):
                continue

            uid = str(participant.id)
            existing = existing_payload.get(uid, {})
            existing_username = existing.get("username")
            existing_history = existing.get("username_history", [])
            if not isinstance(existing_history, list):
                existing_history = []

            username = participant.username
            username_history = [x for x in existing_history if isinstance(x, str) and x]
            if (
                isinstance(existing_username, str)
                and existing_username
                and existing_username != username
                and existing_username not in username_history
            ):
                username_history.append(existing_username)

            payload[uid] = {
                "full_name": _user_full_name(participant),
                "username": username,
                "username_history": username_history,
                "last_seen": _user_last_seen_epoch(participant),
            }

            if (
                settings.sync_batch_interval_seconds > 0
                and len(payload) % settings.sync_batch_size == 0
            ):
                await asyncio.sleep(settings.sync_batch_interval_seconds)
    except FloodWaitError as exc:
        logger.warning(
            "Sync participants hit flood wait: sleep %s seconds and keep partial result.",
            exc.seconds,
        )
        await asyncio.sleep(exc.seconds)

    _GROUP_USERS_DIR.mkdir(parents=True, exist_ok=True)
    export_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return export_path


async def _list_joined_groups(client: TelegramClient) -> list[Union[Channel, Chat]]:
    groups: list[Union[Channel, Chat]] = []
    seen: set[int] = set()
    async for dialog in client.iter_dialogs():
        if not dialog.is_group:
            continue
        entity = dialog.entity
        if not isinstance(entity, (Channel, Chat)):
            continue
        peer_id = get_peer_id(entity)
        if peer_id in seen:
            continue
        seen.add(peer_id)
        groups.append(entity)
    return groups


async def _sync_all_joined_groups(
    client: TelegramClient,
    settings: Settings,
    *,
    priority_group: Optional[Union[Channel, Chat]] = None,
) -> None:
    groups = await _list_joined_groups(client)
    if not groups:
        logger.info("No joined groups found for background sync.")
        return

    priority_peer_id = get_peer_id(priority_group) if priority_group else None
    if priority_peer_id is not None:
        groups.sort(key=lambda g: 0 if get_peer_id(g) == priority_peer_id else 1)

    total = len(groups)
    logger.info("Background sync started: %s groups", total)
    today = datetime.now().date().isoformat()
    sync_daily = _load_group_sync_daily()
    if sync_daily.get("date") != today:
        sync_daily = {"date": today, "groups": {}}
    synced_groups = sync_daily.setdefault("groups", {})

    for index, group_entity in enumerate(groups, start=1):
        peer_id = get_peer_id(group_entity)
        peer_key = str(peer_id)
        if peer_key in synced_groups:
            logger.info(
                "Background sync %s/%s skip (already synced today): group=%s",
                index,
                total,
                peer_id,
            )
            continue
        try:
            export_path = await _dump_target_group_users(client, group_entity, settings)
            synced_groups[peer_key] = {
                "session": settings.session_name,
                "ts": datetime.now().isoformat(timespec="seconds"),
            }
            _save_group_sync_daily(sync_daily)
            logger.info(
                "Background sync %s/%s done: group=%s -> %s",
                index,
                total,
                peer_id,
                export_path,
            )
        except Exception as exc:
            logger.warning(
                "Background sync %s/%s failed: group=%s error=%s",
                index,
                total,
                peer_id,
                exc,
            )

        if index < total:
            await asyncio.sleep(max(0.3, settings.sync_batch_interval_seconds))

    logger.info("Background sync finished: %s/%s groups", total, total)


def _load_usernames_from_json_file(path: Path) -> list[str]:
    if not path.exists():
        raise ValueError(f"INVITE_USERS_FILE not found: {path}")

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"Failed to parse INVITE_USERS_FILE as JSON: {path}") from exc

    usernames: list[str] = []

    # Expected schema: { "<user_id>": { "username": "xxx", ... }, ... }
    if isinstance(payload, dict):
        for item in payload.values():
            if not isinstance(item, dict):
                continue
            username = item.get("username")
            if isinstance(username, str) and username.strip():
                usernames.append(username.strip())

    # Fallback schema: [ {"username":"xxx"}, ... ]
    if not usernames and isinstance(payload, list):
        for item in payload:
            if not isinstance(item, dict):
                continue
            username = item.get("username")
            if isinstance(username, str) and username.strip():
                usernames.append(username.strip())

    # Deduplicate while preserving order.
    deduped = list(dict.fromkeys(usernames))
    return deduped


def _load_usernames_from_json_dir(dir_path: Path) -> list[str]:
    if not dir_path.exists() or not dir_path.is_dir():
        raise ValueError(f"INVITE_USERS_DIR not found or not a directory: {dir_path}")

    files = sorted(dir_path.glob("*.json"))
    if not files:
        raise ValueError(f"No JSON files found in INVITE_USERS_DIR: {dir_path}")

    merged: list[str] = []
    for file_path in files:
        try:
            merged.extend(_load_usernames_from_json_file(file_path))
        except ValueError as exc:
            logger.warning("Skip invalid invite users JSON %s: %s", file_path, exc)

    deduped = list(dict.fromkeys(merged))
    logger.info(
        "Loaded %s usernames from %s json files in %s",
        len(deduped),
        len(files),
        dir_path,
    )
    return deduped


def _resolve_invite_usernames(settings: Settings) -> tuple[str, ...]:
    merged: list[str] = []

    if settings.invite_users_dir:
        dir_path = Path(settings.invite_users_dir)
        merged.extend(_load_usernames_from_json_dir(dir_path))

    if settings.invite_users_file:
        file_path = Path(settings.invite_users_file)
        if file_path.is_dir():
            merged.extend(_load_usernames_from_json_dir(file_path))
        else:
            usernames = _load_usernames_from_json_file(file_path)
            logger.info("Loaded %s usernames from %s", len(usernames), file_path)
            merged.extend(usernames)

    if settings.invite_usernames:
        merged.extend(settings.invite_usernames)

    deduped = tuple(dict.fromkeys(merged))
    if deduped:
        return deduped

    raise ValueError(
        "No invite users provided. Set INVITE_USERS_DIR or INVITE_USERS_FILE or INVITE_USERNAMES."
    )


async def _resolve_target_group_entity(
    client: TelegramClient, group_ref: str
) -> Union[Channel, Chat]:
    try:
        entity = await client.get_entity(group_ref)
        if isinstance(entity, (Channel, Chat)):
            return entity
    except ValueError:
        pass

    target_id: Optional[int] = None
    try:
        target_id = int(group_ref)
    except ValueError:
        target_id = None

    if target_id is not None:
        available_group_ids: list[int] = []
        async for dialog in client.iter_dialogs():
            if not dialog.is_group:
                continue
            entity = dialog.entity
            if not isinstance(entity, (Channel, Chat)):
                continue

            peer_id = get_peer_id(entity)
            available_group_ids.append(peer_id)
            if target_id in (peer_id, entity.id, -1000000000000 + entity.id):
                return entity

        preview = ", ".join(str(x) for x in available_group_ids[:10]) or "none"
        raise ValueError(
            "Cannot find target group entity by id. "
            "Make sure this account has joined the group and use a valid id/username. "
            f"Provided={group_ref}. Visible group ids sample: {preview}"
        )

    raise ValueError(
        "Cannot resolve INVITE_TARGET_GROUP. "
        "Use public username or a group id this account can access."
    )


def _random_wait_seconds(min_seconds: float, max_seconds: float) -> float:
    if max_seconds <= 0:
        return 0.0
    if min_seconds == max_seconds:
        return min_seconds
    return random.uniform(min_seconds, max_seconds)


async def run_invite_users(client: TelegramClient, settings: Settings) -> None:
    if not settings.invite_target_group:
        raise ValueError("INVITE_TARGET_GROUP is empty. Example: my_group_username")
    invite_usernames = _resolve_invite_usernames(settings)

    group_ref = settings.invite_target_group
    group_entity = await _resolve_target_group_entity(client, group_ref)

    # 主邀请流程运行期间，后台空闲并发同步所有已加入群成员。
    sync_task = asyncio.create_task(
        _sync_all_joined_groups(client, settings, priority_group=group_entity)
    )

    logger.info("Invite target group: %s", group_ref)
    logger.info("Invite users count: %s", len(invite_usernames))
    logger.info(
        "Invite controls: daily_limit=%s fixed_interval=%s random_interval=[%s,%s] long_pause_every_n=%s long_pause=[%s,%s]",
        settings.invite_daily_limit,
        settings.invite_interval_seconds,
        settings.invite_interval_min_seconds,
        settings.invite_interval_max_seconds,
        settings.invite_long_pause_every_n,
        settings.invite_long_pause_min_seconds,
        settings.invite_long_pause_max_seconds,
    )

    quota_data = _load_invite_quota()
    invited_users_data = _normalize_global_invited_users(_load_invited_users())
    today = datetime.now().date().isoformat()
    if quota_data.get("date") != today:
        quota_data = {"date": today, "counts": {}}
    counts = quota_data.setdefault("counts", {})
    used_today = int(counts.get(settings.session_name, 0))
    remaining = settings.invite_daily_limit - used_today
    if remaining <= 0:
        logger.warning(
            "Daily invite limit reached or disabled for session=%s (limit=%s).",
            settings.session_name,
            settings.invite_daily_limit,
        )
        if not sync_task.done():
            logger.info("Invite disabled. Waiting background sync to finish...")
        try:
            await sync_task
        except Exception as exc:
            logger.warning("Background sync task ended with error: %s", exc)
        return

    if isinstance(group_entity, Channel):
        group_key = f"channel:{group_entity.id}"
    elif isinstance(group_entity, Chat):
        group_key = f"chat:{group_entity.id}"
    else:
        raise ValueError(
            "INVITE_TARGET_GROUP must be a group/supergroup (not private chat)"
        )

    groups_bucket = invited_users_data.setdefault("groups", {})
    group_record = groups_bucket.setdefault(
        group_key,
        {
            "users": [],
            "stats": {"attempted": 0, "success": 0, "failed": 0, "skipped": 0},
            "session_stats": {},
            "user_sessions": {},
        },
    )
    invited_list = group_record.setdefault("users", [])
    if not isinstance(invited_list, list):
        invited_list = []
        group_record["users"] = invited_list
    invited_set = set(
        item.strip().lower()
        for item in invited_list
        if isinstance(item, str) and item.strip()
    )
    session_stats = group_record.setdefault("session_stats", {})
    if not isinstance(session_stats, dict):
        session_stats = {}
        group_record["session_stats"] = session_stats
    user_sessions = group_record.setdefault("user_sessions", {})
    if not isinstance(user_sessions, dict):
        user_sessions = {}
        group_record["user_sessions"] = user_sessions
    target_group_peer_id = get_peer_id(group_entity)
    existing_member_usernames = _load_existing_group_usernames(target_group_peer_id)

    success_count = 0
    fail_count = 0
    attempts_count = 0
    skipped_count = 0

    for index, raw_username in enumerate(invite_usernames):
        if attempts_count >= remaining:
            logger.warning(
                "Stop inviting: reached daily limit %s for session=%s.",
                settings.invite_daily_limit,
                settings.session_name,
            )
            break

        username = raw_username.lstrip("@")
        username_key = username.lower()
        if username_key in existing_member_usernames:
            skipped_count += 1
            logger.info("Skip existing group member: @%s", username)
            continue
        if username_key in invited_set:
            skipped_count += 1
            logger.info("Skip already-invited user: @%s", username)
            continue

        attempted_remote_invite = False
        try:
            user_entity = await client.get_entity(username)

            if isinstance(group_entity, Channel):
                attempted_remote_invite = True
                await client(
                    InviteToChannelRequest(channel=group_entity, users=[user_entity])
                )
            elif isinstance(group_entity, Chat):
                attempted_remote_invite = True
                await client(
                    AddChatUserRequest(
                        chat_id=group_entity.id,
                        user_id=user_entity,
                        fwd_limit=0,
                    )
                )
            else:
                raise ValueError(
                    "INVITE_TARGET_GROUP must be a group/supergroup (not private chat)"
                )

            success_count += 1
            logger.info("Invite success: @%s", username)
        except RPCError as exc:
            fail_count += 1
            logger.error("Invite failed: @%s -> %s", username, exc)
        except Exception as exc:
            fail_count += 1
            logger.error("Invite failed: @%s -> %s", username, exc)

        if attempted_remote_invite:
            invited_list.append(username_key)
            invited_set.add(username_key)
            user_sessions[username_key] = {
                "session": settings.session_name,
                "ts": datetime.now().isoformat(timespec="seconds"),
            }
            _save_invited_users(invited_users_data)

        attempts_count += 1
        counts[settings.session_name] = used_today + attempts_count
        _save_invite_quota(quota_data)

        has_more_users = index < len(invite_usernames) - 1
        has_remaining_quota = attempts_count < remaining
        if (
            has_more_users
            and has_remaining_quota
        ):
            # Long pause every N invite attempts.
            if (
                settings.invite_long_pause_every_n > 0
                and attempts_count % settings.invite_long_pause_every_n == 0
            ):
                long_pause = _random_wait_seconds(
                    settings.invite_long_pause_min_seconds,
                    settings.invite_long_pause_max_seconds,
                )
                if long_pause > 0:
                    logger.info(
                        "Long pause after %s attempts: sleep %.1f seconds",
                        attempts_count,
                        long_pause,
                    )
                    await asyncio.sleep(long_pause)
                    continue

            # Default short interval: random range first, fixed interval as fallback.
            short_pause = _random_wait_seconds(
                settings.invite_interval_min_seconds,
                settings.invite_interval_max_seconds,
            )
            if short_pause <= 0:
                short_pause = settings.invite_interval_seconds
            if short_pause > 0:
                logger.info("Short pause: sleep %.1f seconds", short_pause)
                await asyncio.sleep(short_pause)

    logger.info(
        "Invite finished. success=%s failed=%s skipped=%s attempted_today=%s/%s",
        success_count,
        fail_count,
        skipped_count,
        counts.get(settings.session_name, used_today),
        settings.invite_daily_limit,
    )
    stats = group_record.setdefault(
        "stats", {"attempted": 0, "success": 0, "failed": 0, "skipped": 0}
    )
    stats["attempted"] = int(stats.get("attempted", 0)) + attempts_count
    stats["success"] = int(stats.get("success", 0)) + success_count
    stats["failed"] = int(stats.get("failed", 0)) + fail_count
    stats["skipped"] = int(stats.get("skipped", 0)) + skipped_count
    session_bucket = session_stats.setdefault(
        settings.session_name,
        {"attempted": 0, "success": 0, "failed": 0, "skipped": 0},
    )
    session_bucket["attempted"] = int(session_bucket.get("attempted", 0)) + attempts_count
    session_bucket["success"] = int(session_bucket.get("success", 0)) + success_count
    session_bucket["failed"] = int(session_bucket.get("failed", 0)) + fail_count
    session_bucket["skipped"] = int(session_bucket.get("skipped", 0)) + skipped_count
    group_record["last_session"] = settings.session_name
    _save_invited_users(invited_users_data)

    if not sync_task.done():
        logger.info("Invite flow done. Waiting background sync to finish...")
    try:
        await sync_task
    except Exception as exc:
        logger.warning("Background sync task ended with error: %s", exc)
