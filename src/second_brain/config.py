"""Configuration management loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


@dataclass
class LLMConfig:
    provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "anthropic"))
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))


@dataclass
class WhatsAppConfig:
    access_token: str = field(default_factory=lambda: os.getenv("WHATSAPP_ACCESS_TOKEN", ""))
    phone_number_id: str = field(default_factory=lambda: os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""))
    business_account_id: str = field(
        default_factory=lambda: os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "")
    )
    verify_token: str = field(default_factory=lambda: os.getenv("WHATSAPP_VERIFY_TOKEN", ""))

    @property
    def is_configured(self) -> bool:
        return bool(self.access_token and self.phone_number_id)


@dataclass
class TelegramConfig:
    bot_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    chat_ids: list[str] = field(default_factory=lambda: [
        cid.strip()
        for cid in os.getenv("TELEGRAM_CHAT_IDS", "").split(",")
        if cid.strip()
    ])

    @property
    def is_configured(self) -> bool:
        return bool(self.bot_token)


@dataclass
class ZoomConfig:
    account_id: str = field(default_factory=lambda: os.getenv("ZOOM_ACCOUNT_ID", ""))
    client_id: str = field(default_factory=lambda: os.getenv("ZOOM_CLIENT_ID", ""))
    client_secret: str = field(default_factory=lambda: os.getenv("ZOOM_CLIENT_SECRET", ""))

    @property
    def is_configured(self) -> bool:
        return bool(self.account_id and self.client_id and self.client_secret)


@dataclass
class StorageConfig:
    database_path: Path = field(
        default_factory=lambda: PROJECT_ROOT / os.getenv("DATABASE_PATH", "data/db/second_brain.db")
    )
    chroma_path: Path = field(
        default_factory=lambda: PROJECT_ROOT / os.getenv("CHROMA_PATH", "data/db/chroma")
    )


@dataclass
class Config:
    llm: LLMConfig = field(default_factory=LLMConfig)
    whatsapp: WhatsAppConfig = field(default_factory=WhatsAppConfig)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    zoom: ZoomConfig = field(default_factory=ZoomConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)


def load_config() -> Config:
    return Config()
