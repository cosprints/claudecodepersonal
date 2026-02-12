"""Tests for data models and storage layer."""

from datetime import datetime

from second_brain.models import Message, MessageRole, Source, ZoomTranscriptSegment


def test_message_creation():
    msg = Message(
        id="test-1",
        source=Source.WHATSAPP,
        role=MessageRole.SELF,
        sender_name="Me",
        chat_name="Work Group",
        content="Hello world",
        timestamp=datetime(2025, 1, 15, 10, 30),
    )
    assert msg.id == "test-1"
    assert msg.source == Source.WHATSAPP
    assert msg.display_timestamp == "2025-01-15 10:30"


def test_zoom_segment_to_message():
    segment = ZoomTranscriptSegment(
        meeting_id="123",
        meeting_topic="Standup",
        speaker="Alice",
        text="Let's discuss the roadmap",
        start_time=60.0,
        end_time=65.0,
        timestamp=datetime(2025, 1, 15, 9, 1),
    )
    msg = segment.to_message()
    assert msg.source == Source.ZOOM
    assert msg.sender_name == "Alice"
    assert msg.chat_name == "Standup"
    assert "roadmap" in msg.content
