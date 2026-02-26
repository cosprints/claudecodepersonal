"""Unified data models for all communication sources."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class Source(str, Enum):
    WHATSAPP = "whatsapp"
    TELEGRAM = "telegram"
    ZOOM = "zoom"
    INTERVIEW = "interview"


class MessageRole(str, Enum):
    """Who sent the message — you or someone else."""
    SELF = "self"
    OTHER = "other"
    SYSTEM = "system"


class Message(BaseModel):
    """A single message from any source, normalized to a common format."""

    id: str = Field(description="Unique identifier (source-specific)")
    source: Source
    role: MessageRole
    sender_name: str
    chat_name: str = Field(description="Group/contact/meeting name")
    content: str
    timestamp: datetime
    media_type: str | None = Field(default=None, description="image, video, audio, document, etc.")
    media_url: str | None = None
    reply_to_id: str | None = Field(default=None, description="ID of the message this replies to")
    raw_metadata: dict = Field(default_factory=dict, description="Source-specific extra data")

    @property
    def display_timestamp(self) -> str:
        return self.timestamp.strftime("%Y-%m-%d %H:%M")


class ZoomTranscriptSegment(BaseModel):
    """A single segment of a Zoom meeting transcript."""

    meeting_id: str
    meeting_topic: str
    speaker: str
    text: str
    start_time: float = Field(description="Seconds from start of meeting")
    end_time: float
    timestamp: datetime = Field(description="Absolute wall-clock time")

    def to_message(self) -> Message:
        return Message(
            id=f"zoom-{self.meeting_id}-{self.start_time}",
            source=Source.ZOOM,
            role=MessageRole.OTHER,
            sender_name=self.speaker,
            chat_name=self.meeting_topic,
            content=self.text,
            timestamp=self.timestamp,
            raw_metadata={
                "meeting_id": self.meeting_id,
                "start_time": self.start_time,
                "end_time": self.end_time,
            },
        )


class AnalysisResult(BaseModel):
    """Result from an analysis operation (tone, ideas, etc.)."""

    query: str
    answer: str
    source_messages: list[str] = Field(
        default_factory=list, description="IDs of messages used for context"
    )
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class InterviewMetadata(BaseModel):
    """Metadata parsed from the front-matter of an interview transcript file."""

    filename: str
    customer: str = "Unknown"
    role: str = ""
    company: str = ""
    date: str = ""
    product_area: str = ""
    tags: list[str] = Field(default_factory=list)
    title: str = ""
