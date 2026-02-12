"""Base class for all importers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from second_brain.models import Message


class BaseImporter(ABC):
    """Base class for all communication source importers."""

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Human-readable source name."""

    @abstractmethod
    async def fetch_messages(self, limit: int | None = None) -> list[Message]:
        """Fetch messages from the source. Returns normalized Message objects."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Check if the required credentials/config are present."""
