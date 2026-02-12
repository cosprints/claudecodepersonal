"""Tone of voice, communication style, and idea extraction analysis."""

from __future__ import annotations

from anthropic import Anthropic
from openai import OpenAI

from second_brain.config import LLMConfig
from second_brain.models import AnalysisResult, Source
from second_brain.storage.database import Database

TONE_SYSTEM_PROMPT = """You are an expert communication coach and analyst. You analyze the user's \
own messages to provide constructive feedback on their communication style.

Analyze the provided messages and give feedback on:
1. **Tone of voice** — Is it professional, casual, warm, cold, assertive, passive?
2. **Communication patterns** — Do they ask questions, give orders, use hedging language?
3. **Strengths** — What they do well in communication
4. **Areas for improvement** — Constructive suggestions
5. **Key themes/ideas** — Recurring topics or ideas they discuss

Be specific. Quote actual messages where helpful. Be honest but constructive."""

IDEAS_SYSTEM_PROMPT = """You are a knowledge analyst. Your job is to extract and organize the key \
ideas, decisions, plans, and commitments from the user's communications.

For the provided messages, produce a structured summary:
1. **Key Ideas** — Important thoughts, proposals, or concepts discussed
2. **Decisions Made** — Things that were decided or agreed upon
3. **Action Items** — Tasks or commitments mentioned
4. **Open Questions** — Unresolved topics or pending decisions
5. **Recurring Themes** — Topics that come up repeatedly

Be specific and reference the conversations where these appeared."""


class ToneAnalyzer:
    def __init__(self, llm_config: LLMConfig, db: Database) -> None:
        self._llm_config = llm_config
        self._db = db

    def analyze_tone(
        self,
        chat_name: str | None = None,
        source: Source | None = None,
        limit: int = 100,
    ) -> AnalysisResult:
        """Analyze the tone of your own messages."""
        from second_brain.models import MessageRole

        messages = self._db.search_messages(
            source=source, chat_name=chat_name, limit=limit
        )

        # Filter to only your own messages for tone analysis
        my_messages = [m for m in messages if m.role == MessageRole.SELF]
        if not my_messages:
            return AnalysisResult(
                query="Tone analysis",
                answer="No messages from you found in the selected scope. "
                       "Make sure your messages are imported and marked as 'self'.",
                source_messages=[],
            )

        context = "\n".join(
            f"[{m.display_timestamp}] [{m.chat_name}]: {m.content}" for m in my_messages
        )
        user_message = (
            f"Here are my recent messages:\n\n{context}\n\n"
            f"Please analyze my tone of voice and communication style."
        )

        answer = self._call_llm(TONE_SYSTEM_PROMPT, user_message)
        return AnalysisResult(
            query="Tone analysis",
            answer=answer,
            source_messages=[m.id for m in my_messages],
            confidence=min(len(my_messages) / limit, 1.0),
        )

    def extract_ideas(
        self,
        chat_name: str | None = None,
        source: Source | None = None,
        limit: int = 200,
    ) -> AnalysisResult:
        """Extract key ideas, decisions, and action items from conversations."""
        messages = self._db.search_messages(
            source=source, chat_name=chat_name, limit=limit
        )

        if not messages:
            return AnalysisResult(
                query="Idea extraction",
                answer="No messages found in the selected scope.",
                source_messages=[],
            )

        context = "\n".join(
            f"[{m.display_timestamp}] [{m.chat_name}] {m.sender_name}: {m.content}"
            for m in messages
        )
        user_message = (
            f"Here are the recent conversations:\n\n{context}\n\n"
            f"Please extract and organize the key ideas, decisions, and action items."
        )

        answer = self._call_llm(IDEAS_SYSTEM_PROMPT, user_message)
        return AnalysisResult(
            query="Idea extraction",
            answer=answer,
            source_messages=[m.id for m in messages],
            confidence=min(len(messages) / limit, 1.0),
        )

    def _call_llm(self, system_prompt: str, user_message: str) -> str:
        if self._llm_config.provider == "anthropic":
            return self._call_anthropic(system_prompt, user_message)
        return self._call_openai(system_prompt, user_message)

    def _call_anthropic(self, system_prompt: str, user_message: str) -> str:
        client = Anthropic(api_key=self._llm_config.anthropic_api_key)
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        return response.content[0].text

    def _call_openai(self, system_prompt: str, user_message: str) -> str:
        client = OpenAI(api_key=self._llm_config.openai_api_key)
        response = client.chat.completions.create(
            model="gpt-4o",
            max_tokens=4096,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
        )
        return response.choices[0].message.content or ""
