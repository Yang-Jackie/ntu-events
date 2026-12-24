from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from telethon import TelegramClient
from telethon.errors import FloodWaitError, ServerError, TimedOutError
from telethon.tl.types import MessageEntityTextUrl, MessageEntityUrl

from ingestion.errors import RetryableIngestionError

SINGAPORE_TIMEZONE = timezone(timedelta(hours=8), "Asia/Singapore")


class TelegramConfigurationError(RuntimeError):
    pass


class TelegramAuthenticationRequired(RuntimeError):
    pass


@dataclass(frozen=True)
class TelegramLink:
    kind: str
    text: str
    url: str


@dataclass(frozen=True)
class TelegramMessage:
    message_id: int
    channel_id: int
    channel_title: str
    channel_username: str | None
    source_url: str
    published_at: datetime
    edited_at: datetime | None
    text: str
    reply_to_message_id: int | None
    forwarded_from: dict[str, str | None] | None
    retrieved_at: datetime
    content_hash: str
    links: tuple[TelegramLink, ...] = ()

    @property
    def identity(self) -> str:
        return str(self.message_id)

    def prompt_record(self) -> dict[str, Any]:
        return {
            "message_identity": self.identity,
            "channel_title": self.channel_title,
            "channel_username": self.channel_username,
            "is_forwarded": self.forwarded_from is not None,
            "forwarded_from": self.forwarded_from,
            "published_at": self.published_at.astimezone(SINGAPORE_TIMEZONE).isoformat(),
            "source_url": self.source_url,
            "text": self.text,
            "links": [asdict(link) for link in self.links],
        }

    def raw_bytes(self) -> bytes:
        payload = asdict(self)
        for key in ("published_at", "edited_at", "retrieved_at"):
            value = payload[key]
            payload[key] = value.isoformat() if value else None
        return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")


@dataclass(frozen=True)
class TelegramFetchResult:
    messages: list[TelegramMessage]
    latest_message_id: int | None


@dataclass(frozen=True)
class TelegramChannel:
    channel_id: int
    title: str
    username: str


class TelegramFetcher:
    def __init__(self, *, api_id: int, api_hash: str, session_path: Path):
        self.api_id = api_id
        self.api_hash = api_hash
        self.session_path = session_path

    async def fetch(
        self,
        *,
        source_configuration: dict[str, Any],
        message_limit: int,
        overlap: int,
    ) -> TelegramFetchResult:
        reference = source_configuration.get("username") or source_configuration.get("channel_id")
        if not reference:
            raise TelegramConfigurationError(
                "Telegram source configuration requires username or channel_id"
            )
        cursor = int(source_configuration.get("last_message_id") or 0)
        pending_ids = [int(value) for value in source_configuration.get("pending_message_ids", [])]
        self.session_path.parent.mkdir(parents=True, exist_ok=True)
        client = TelegramClient(str(self.session_path), self.api_id, self.api_hash)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                raise TelegramAuthenticationRequired(
                    "The saved Telegram session is missing or expired; run telegram_login"
                )
            entity = await client.get_entity(reference)
            if getattr(entity, "megagroup", False):
                raise TelegramConfigurationError("Configured source is a group, not a channel")
            username = getattr(entity, "username", None)
            if not username:
                raise TelegramConfigurationError("Configured Telegram channel is not public")

            raw_messages: dict[int, Any] = {}
            if pending_ids:
                for message in await client.get_messages(entity, ids=pending_ids):
                    if message is not None:
                        raw_messages[message.id] = message
            if cursor:
                async for message in client.iter_messages(
                    entity,
                    min_id=cursor,
                    reverse=True,
                    limit=message_limit,
                ):
                    raw_messages[message.id] = message
                if overlap:
                    async for message in client.iter_messages(
                        entity,
                        max_id=cursor + 1,
                        limit=overlap,
                    ):
                        raw_messages[message.id] = message
            else:
                async for message in client.iter_messages(entity, limit=message_limit):
                    raw_messages[message.id] = message

            retrieved_at = datetime.now(UTC)
            normalized = [
                _normalize_message(message, entity, username, retrieved_at)
                for message in raw_messages.values()
                if message.raw_text
            ]
            return TelegramFetchResult(
                messages=sorted(normalized, key=lambda item: item.message_id),
                latest_message_id=max(raw_messages, default=None),
            )
        except FloodWaitError as exc:
            raise RetryableIngestionError(
                f"Telegram requested a flood wait of {exc.seconds} seconds",
                retry_after_seconds=exc.seconds,
            ) from exc
        except (OSError, TimeoutError, ServerError, TimedOutError) as exc:
            raise RetryableIngestionError(str(exc)) from exc
        finally:
            await client.disconnect()

    async def list_public_channels(self, limit: int = 100) -> list[TelegramChannel]:
        self.session_path.parent.mkdir(parents=True, exist_ok=True)
        client = TelegramClient(str(self.session_path), self.api_id, self.api_hash)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                raise TelegramAuthenticationRequired(
                    "The saved Telegram session is missing or expired; run telegram_login"
                )
            result: list[TelegramChannel] = []
            async for dialog in client.iter_dialogs():
                entity = dialog.entity
                username = getattr(entity, "username", None)
                if not getattr(dialog, "is_channel", False):
                    continue
                if getattr(entity, "megagroup", False) or not username:
                    continue
                result.append(
                    TelegramChannel(
                        channel_id=int(entity.id),
                        title=dialog.name,
                        username=username,
                    )
                )
                if len(result) >= limit:
                    break
            return result
        finally:
            await client.disconnect()


def _normalize_message(
    message: Any,
    entity: Any,
    username: str,
    retrieved_at: datetime,
) -> TelegramMessage:
    text = message.raw_text or ""
    links = _extract_links(message)
    reply = getattr(message, "reply_to", None)
    return TelegramMessage(
        message_id=int(message.id),
        channel_id=int(entity.id),
        channel_title=str(getattr(entity, "title", username)),
        channel_username=username,
        source_url=f"https://t.me/{username}/{message.id}",
        published_at=message.date,
        edited_at=getattr(message, "edit_date", None),
        text=text,
        reply_to_message_id=getattr(reply, "reply_to_msg_id", None),
        forwarded_from=_forward_origin(message),
        retrieved_at=retrieved_at,
        content_hash=_content_hash(text, links),
        links=links,
    )


def _forward_origin(message: Any) -> dict[str, str | None] | None:
    """Describe the channel a post was forwarded from, or return None for an original post.

    A forward whose channel is unknown still returns a record, so it never counts as original.
    A person who was forwarded is not named.
    """
    forward = getattr(message, "forward", None)
    if not forward:
        return None
    channel_username = getattr(forward.chat, "username", None)
    has_link = channel_username and forward.channel_post
    return {
        "channel_title": getattr(forward.chat, "title", None),
        "channel_username": channel_username,
        "source_url": f"https://t.me/{channel_username}/{forward.channel_post}"
        if has_link
        else None,
        "published_at": forward.date.astimezone(SINGAPORE_TIMEZONE).isoformat()
        if forward.date
        else None,
    }


def _extract_links(message: Any) -> tuple[TelegramLink, ...]:
    links: list[TelegramLink] = []
    get_entities_text = getattr(message, "get_entities_text", None)
    if callable(get_entities_text):
        for entity, inner_text in get_entities_text():
            if isinstance(entity, MessageEntityTextUrl):
                _append_link(
                    links,
                    kind="TEXT_LINK",
                    text=inner_text,
                    url=entity.url,
                )
            elif isinstance(entity, MessageEntityUrl):
                _append_link(
                    links,
                    kind="VISIBLE_URL",
                    text=inner_text,
                    url=inner_text,
                )

    reply_markup = getattr(message, "reply_markup", None)
    for row in getattr(reply_markup, "rows", ()) or ():
        for button in getattr(row, "buttons", ()) or ():
            url = getattr(button, "url", None)
            if url:
                _append_link(
                    links,
                    kind="BUTTON",
                    text=getattr(button, "text", ""),
                    url=url,
                )
    return tuple(links)


def _append_link(
    links: list[TelegramLink],
    *,
    kind: str,
    text: str | None,
    url: str | None,
) -> None:
    normalized_url = (url or "").strip()
    if not normalized_url:
        return
    link = TelegramLink(
        kind=kind,
        text=(text or "").strip(),
        url=normalized_url,
    )
    if link not in links:
        links.append(link)


def _content_hash(text: str, links: tuple[TelegramLink, ...]) -> str:
    if not links:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
    payload = {
        "text": text,
        "links": [asdict(link) for link in links],
    }
    normalized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
