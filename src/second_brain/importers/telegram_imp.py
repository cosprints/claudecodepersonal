"""Telegram importer using Telethon (MTProto client).

Telethon connects as a user client, giving access to all your personal
chats, groups, and channels — not just bot-accessible messages.

Setup:
1. Go to https://my.telegram.org and create an application
2. Note your api_id and api_hash
3. Set TELEGRAM_BOT_TOKEN in .env (or use api_id/api_hash for user client)
4. On first run, you'll authenticate with your phone number
"""

from __future__ import annotations

from datetime import datetime

from telethon import TelegramClient
from telethon.tl.types import (
    MessageMediaDocument,
    MessageMediaGeo,
    MessageMediaPhoto,
    MessageMediaWebPage,
    User,
)

from second_brain.config import TelegramConfig
from second_brain.importers.base import BaseImporter
from second_brain.models import Message, MessageRole, Source


class TelegramImporter(BaseImporter):
    def __init__(self, config: TelegramConfig, session_path: str = "data/db/telegram") -> None:
        self._config = config
        self._session_path = session_path
        self._client: TelegramClient | None = None

    @property
    def source_name(self) -> str:
        return "Telegram"

    def is_configured(self) -> bool:
        return self._config.is_configured

    async def _ensure_client(self) -> TelegramClient:
        if self._client is None:
            # When using bot token, api_id and api_hash can be placeholders
            # For full user access, use real api_id/api_hash from my.telegram.org
            self._client = TelegramClient(
                self._session_path,
                api_id=0,  # Set via env or prompt on first run
                api_hash="",
            )
            await self._client.start(bot_token=self._config.bot_token)
        return self._client

    async def fetch_messages(self, limit: int | None = None) -> list[Message]:
        """Fetch messages from all configured dialogs."""
        client = await self._ensure_client()
        messages: list[Message] = []
        per_chat_limit = limit or 200

        dialogs = await client.get_dialogs()
        target_dialogs = dialogs

        if self._config.chat_ids:
            target_ids = set(self._config.chat_ids)
            target_dialogs = [d for d in dialogs if str(d.id) in target_ids]

        for dialog in target_dialogs:
            chat_messages = await self._fetch_dialog_messages(
                client, dialog, limit=per_chat_limit
            )
            messages.extend(chat_messages)

        return messages

    async def _fetch_dialog_messages(
        self, client: TelegramClient, dialog, limit: int = 200
    ) -> list[Message]:
        """Fetch messages from a single dialog (chat/group/channel)."""
        messages: list[Message] = []
        me = await client.get_me()

        async for tg_msg in client.iter_messages(dialog, limit=limit):
            if not tg_msg.text and not tg_msg.media:
                continue

            content = self._extract_content(tg_msg)
            if not content:
                continue

            sender = await tg_msg.get_sender()
            sender_name = self._get_sender_name(sender)
            is_self = sender and hasattr(sender, "id") and me and sender.id == me.id

            media_type = self._get_media_type(tg_msg)

            messages.append(
                Message(
                    id=f"tg-{dialog.id}-{tg_msg.id}",
                    source=Source.TELEGRAM,
                    role=MessageRole.SELF if is_self else MessageRole.OTHER,
                    sender_name=sender_name,
                    chat_name=dialog.name or str(dialog.id),
                    content=content,
                    timestamp=tg_msg.date or datetime.utcnow(),
                    media_type=media_type,
                    reply_to_id=(
                        f"tg-{dialog.id}-{tg_msg.reply_to_msg_id}"
                        if tg_msg.reply_to_msg_id
                        else None
                    ),
                    raw_metadata={
                        "tg_message_id": tg_msg.id,
                        "tg_chat_id": dialog.id,
                        "forwards": tg_msg.forwards or 0,
                    },
                )
            )

        return messages

    @staticmethod
    def _extract_content(tg_msg) -> str:
        if tg_msg.text:
            return tg_msg.text

        media = tg_msg.media
        if isinstance(media, MessageMediaPhoto):
            return "[Photo]"
        if isinstance(media, MessageMediaDocument):
            doc = media.document
            if doc and hasattr(doc, "mime_type"):
                if "audio" in doc.mime_type:
                    return "[Voice message]"
                if "video" in doc.mime_type:
                    return "[Video]"
            return "[Document]"
        if isinstance(media, MessageMediaGeo):
            return f"[Location: {media.geo.lat}, {media.geo.long}]"
        if isinstance(media, MessageMediaWebPage):
            return f"[Link: {media.webpage.url}]" if media.webpage else "[Link]"

        return ""

    @staticmethod
    def _get_sender_name(sender) -> str:
        if sender is None:
            return "Unknown"
        if isinstance(sender, User):
            parts = [sender.first_name or "", sender.last_name or ""]
            name = " ".join(p for p in parts if p)
            return name or sender.username or "Unknown"
        # Could be a Channel or Chat
        return getattr(sender, "title", None) or getattr(sender, "username", None) or "Unknown"

    @staticmethod
    def _get_media_type(tg_msg) -> str | None:
        media = tg_msg.media
        if media is None:
            return None
        if isinstance(media, MessageMediaPhoto):
            return "image"
        if isinstance(media, MessageMediaDocument):
            doc = media.document
            if doc and hasattr(doc, "mime_type"):
                if "audio" in doc.mime_type:
                    return "audio"
                if "video" in doc.mime_type:
                    return "video"
            return "document"
        if isinstance(media, MessageMediaGeo):
            return "location"
        return "other"

    async def close(self) -> None:
        if self._client:
            await self._client.disconnect()
