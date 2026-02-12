"""WhatsApp Business Cloud API importer.

Uses the WhatsApp Business Cloud API to fetch messages received by your
business phone number. Messages are received via webhooks in production,
but this importer also supports pulling conversation history.

Setup:
1. Create a Meta Business App at https://developers.facebook.com
2. Add WhatsApp product and get a permanent access token
3. Configure webhook URL to receive real-time messages
4. Set WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID in .env
"""

from __future__ import annotations

from datetime import datetime

import httpx

from second_brain.config import WhatsAppConfig
from second_brain.importers.base import BaseImporter
from second_brain.models import Message, MessageRole, Source

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"


class WhatsAppImporter(BaseImporter):
    def __init__(self, config: WhatsAppConfig) -> None:
        self._config = config
        self._client = httpx.AsyncClient(
            base_url=GRAPH_API_BASE,
            headers={"Authorization": f"Bearer {config.access_token}"},
            timeout=30.0,
        )

    @property
    def source_name(self) -> str:
        return "WhatsApp"

    def is_configured(self) -> bool:
        return self._config.is_configured

    async def fetch_messages(self, limit: int | None = None) -> list[Message]:
        """Fetch recent conversations via the WhatsApp Business API.

        The Cloud API provides messages through webhooks. This method fetches
        the conversation list and recent messages for each conversation.
        """
        conversations = await self._get_conversations(limit=limit or 50)
        messages: list[Message] = []

        for conv in conversations:
            conv_messages = await self._get_conversation_messages(conv["id"])
            messages.extend(conv_messages)

        return messages

    async def _get_conversations(self, limit: int = 50) -> list[dict]:
        """Get list of conversations (contacts who messaged you)."""
        resp = await self._client.get(
            f"/{self._config.phone_number_id}/conversations",
            params={"limit": limit},
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("data", [])

    async def _get_conversation_messages(self, conversation_id: str) -> list[Message]:
        """Get messages for a specific conversation."""
        resp = await self._client.get(
            f"/{self._config.phone_number_id}/messages",
            params={"conversation_id": conversation_id},
        )
        resp.raise_for_status()
        data = resp.json()

        messages = []
        for msg_data in data.get("data", []):
            msg = self._parse_message(msg_data)
            if msg:
                messages.append(msg)
        return messages

    def _parse_message(self, data: dict) -> Message | None:
        """Parse a raw WhatsApp API message into our unified format."""
        msg_type = data.get("type", "text")
        content = ""

        if msg_type == "text":
            content = data.get("text", {}).get("body", "")
        elif msg_type == "image":
            content = data.get("image", {}).get("caption", "[Image]")
        elif msg_type == "video":
            content = data.get("video", {}).get("caption", "[Video]")
        elif msg_type == "audio":
            content = "[Voice message]"
        elif msg_type == "document":
            content = data.get("document", {}).get("filename", "[Document]")
        elif msg_type == "sticker":
            content = "[Sticker]"
        elif msg_type == "location":
            loc = data.get("location", {})
            content = f"[Location: {loc.get('latitude')}, {loc.get('longitude')}]"
        elif msg_type == "reaction":
            content = f"[Reaction: {data.get('reaction', {}).get('emoji', '')}]"
        else:
            content = f"[{msg_type}]"

        if not content:
            return None

        timestamp_str = data.get("timestamp", "")
        try:
            timestamp = datetime.fromtimestamp(int(timestamp_str))
        except (ValueError, TypeError):
            timestamp = datetime.utcnow()

        is_outgoing = data.get("from") == self._config.phone_number_id
        contact_name = data.get("contacts", [{}])[0].get("profile", {}).get("name", "Unknown")

        return Message(
            id=f"wa-{data.get('id', '')}",
            source=Source.WHATSAPP,
            role=MessageRole.SELF if is_outgoing else MessageRole.OTHER,
            sender_name="Me" if is_outgoing else contact_name,
            chat_name=contact_name,
            content=content,
            timestamp=timestamp,
            media_type=msg_type if msg_type != "text" else None,
            raw_metadata={"wa_message_type": msg_type, "wa_id": data.get("id")},
        )

    @staticmethod
    def parse_webhook_message(payload: dict) -> list[Message]:
        """Parse incoming webhook notification into Message objects.

        This is used when you set up a webhook endpoint to receive
        real-time messages from WhatsApp.
        """
        messages: list[Message] = []
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                contacts = {
                    c["wa_id"]: c.get("profile", {}).get("name", "Unknown")
                    for c in value.get("contacts", [])
                }
                for msg_data in value.get("messages", []):
                    sender_id = msg_data.get("from", "")
                    sender_name = contacts.get(sender_id, "Unknown")

                    content = ""
                    msg_type = msg_data.get("type", "text")
                    if msg_type == "text":
                        content = msg_data.get("text", {}).get("body", "")
                    else:
                        content = f"[{msg_type}]"

                    try:
                        timestamp = datetime.fromtimestamp(int(msg_data.get("timestamp", 0)))
                    except (ValueError, TypeError):
                        timestamp = datetime.utcnow()

                    if content:
                        messages.append(
                            Message(
                                id=f"wa-{msg_data.get('id', '')}",
                                source=Source.WHATSAPP,
                                role=MessageRole.OTHER,
                                sender_name=sender_name,
                                chat_name=sender_name,
                                content=content,
                                timestamp=timestamp,
                                media_type=msg_type if msg_type != "text" else None,
                                raw_metadata={"wa_id": msg_data.get("id")},
                            )
                        )
        return messages

    async def close(self) -> None:
        await self._client.aclose()
