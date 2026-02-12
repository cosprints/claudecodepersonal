"""SQLite storage for message metadata and raw content."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from second_brain.models import Message, MessageRole, Source


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                role TEXT NOT NULL,
                sender_name TEXT NOT NULL,
                chat_name TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                media_type TEXT,
                media_url TEXT,
                reply_to_id TEXT,
                raw_metadata TEXT DEFAULT '{}',
                indexed_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_messages_source ON messages(source);
            CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_name);
            CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp);
            CREATE INDEX IF NOT EXISTS idx_messages_sender ON messages(sender_name);

            CREATE TABLE IF NOT EXISTS sync_state (
                source TEXT PRIMARY KEY,
                last_sync TEXT NOT NULL,
                cursor TEXT,
                extra TEXT DEFAULT '{}'
            );
        """)
        self._conn.commit()

    def upsert_message(self, msg: Message) -> None:
        self._conn.execute(
            """
            INSERT INTO messages (id, source, role, sender_name, chat_name, content,
                                  timestamp, media_type, media_url, reply_to_id,
                                  raw_metadata, indexed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                content = excluded.content,
                raw_metadata = excluded.raw_metadata,
                indexed_at = excluded.indexed_at
            """,
            (
                msg.id,
                msg.source.value,
                msg.role.value,
                msg.sender_name,
                msg.chat_name,
                msg.content,
                msg.timestamp.isoformat(),
                msg.media_type,
                msg.media_url,
                msg.reply_to_id,
                json.dumps(msg.raw_metadata),
                datetime.utcnow().isoformat(),
            ),
        )
        self._conn.commit()

    def upsert_messages(self, messages: list[Message]) -> int:
        count = 0
        for msg in messages:
            self.upsert_message(msg)
            count += 1
        return count

    def get_message(self, message_id: str) -> Message | None:
        row = self._conn.execute(
            "SELECT * FROM messages WHERE id = ?", (message_id,)
        ).fetchone()
        if not row:
            return None
        return self._row_to_message(row)

    def search_messages(
        self,
        *,
        source: Source | None = None,
        chat_name: str | None = None,
        sender: str | None = None,
        keyword: str | None = None,
        after: datetime | None = None,
        before: datetime | None = None,
        limit: int = 100,
    ) -> list[Message]:
        conditions: list[str] = []
        params: list[str] = []

        if source:
            conditions.append("source = ?")
            params.append(source.value)
        if chat_name:
            conditions.append("chat_name LIKE ?")
            params.append(f"%{chat_name}%")
        if sender:
            conditions.append("sender_name LIKE ?")
            params.append(f"%{sender}%")
        if keyword:
            conditions.append("content LIKE ?")
            params.append(f"%{keyword}%")
        if after:
            conditions.append("timestamp >= ?")
            params.append(after.isoformat())
        if before:
            conditions.append("timestamp <= ?")
            params.append(before.isoformat())

        where = " AND ".join(conditions) if conditions else "1=1"
        query = f"SELECT * FROM messages WHERE {where} ORDER BY timestamp DESC LIMIT ?"
        params.append(str(limit))

        rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_message(r) for r in rows]

    def get_chats(self) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT chat_name, source, COUNT(*) as msg_count,
                   MIN(timestamp) as first_msg, MAX(timestamp) as last_msg
            FROM messages
            GROUP BY chat_name, source
            ORDER BY last_msg DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def get_stats(self) -> dict:
        total = self._conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        by_source = {}
        for row in self._conn.execute(
            "SELECT source, COUNT(*) as cnt FROM messages GROUP BY source"
        ).fetchall():
            by_source[row["source"]] = row["cnt"]
        return {"total_messages": total, "by_source": by_source}

    def get_sync_state(self, source: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM sync_state WHERE source = ?", (source,)
        ).fetchone()
        return dict(row) if row else None

    def set_sync_state(self, source: str, cursor: str | None = None, extra: dict | None = None):
        self._conn.execute(
            """
            INSERT INTO sync_state (source, last_sync, cursor, extra)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(source) DO UPDATE SET
                last_sync = excluded.last_sync,
                cursor = excluded.cursor,
                extra = excluded.extra
            """,
            (source, datetime.utcnow().isoformat(), cursor, json.dumps(extra or {})),
        )
        self._conn.commit()

    def _row_to_message(self, row: sqlite3.Row) -> Message:
        return Message(
            id=row["id"],
            source=Source(row["source"]),
            role=MessageRole(row["role"]),
            sender_name=row["sender_name"],
            chat_name=row["chat_name"],
            content=row["content"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            media_type=row["media_type"],
            media_url=row["media_url"],
            reply_to_id=row["reply_to_id"],
            raw_metadata=json.loads(row["raw_metadata"]) if row["raw_metadata"] else {},
        )

    def close(self) -> None:
        self._conn.close()
