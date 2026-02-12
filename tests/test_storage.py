"""Tests for the SQLite storage layer."""

import tempfile
from datetime import datetime
from pathlib import Path

from second_brain.models import Message, MessageRole, Source
from second_brain.storage.database import Database


def _make_msg(id: str, content: str, source: Source = Source.WHATSAPP, **kwargs) -> Message:
    defaults = dict(
        id=id,
        source=source,
        role=MessageRole.OTHER,
        sender_name="Alice",
        chat_name="Test Chat",
        content=content,
        timestamp=datetime(2025, 3, 10, 12, 0),
    )
    defaults.update(kwargs)
    return Message(**defaults)


def test_upsert_and_retrieve():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        msg = _make_msg("m1", "Hello there")
        db.upsert_message(msg)

        retrieved = db.get_message("m1")
        assert retrieved is not None
        assert retrieved.content == "Hello there"
        db.close()


def test_search_by_keyword():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        db.upsert_messages([
            _make_msg("m1", "Meeting at 3pm tomorrow"),
            _make_msg("m2", "Lunch plans for Friday"),
            _make_msg("m3", "Meeting notes from Monday"),
        ])

        results = db.search_messages(keyword="Meeting")
        assert len(results) == 2
        db.close()


def test_search_by_source():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        db.upsert_messages([
            _make_msg("m1", "WhatsApp msg", source=Source.WHATSAPP),
            _make_msg("m2", "Telegram msg", source=Source.TELEGRAM),
            _make_msg("m3", "Zoom msg", source=Source.ZOOM),
        ])

        results = db.search_messages(source=Source.TELEGRAM)
        assert len(results) == 1
        assert results[0].content == "Telegram msg"
        db.close()


def test_get_stats():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        db.upsert_messages([
            _make_msg("m1", "a", source=Source.WHATSAPP),
            _make_msg("m2", "b", source=Source.WHATSAPP),
            _make_msg("m3", "c", source=Source.TELEGRAM),
        ])

        stats = db.get_stats()
        assert stats["total_messages"] == 3
        assert stats["by_source"]["whatsapp"] == 2
        assert stats["by_source"]["telegram"] == 1
        db.close()


def test_upsert_deduplication():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        db.upsert_message(_make_msg("m1", "Original"))
        db.upsert_message(_make_msg("m1", "Updated"))

        msg = db.get_message("m1")
        assert msg is not None
        assert msg.content == "Updated"

        stats = db.get_stats()
        assert stats["total_messages"] == 1
        db.close()
