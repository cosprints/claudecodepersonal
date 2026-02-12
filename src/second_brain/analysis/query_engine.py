"""RAG-based query engine for asking questions about your communications."""

from __future__ import annotations

from anthropic import Anthropic
from openai import OpenAI

from second_brain.config import LLMConfig
from second_brain.models import AnalysisResult
from second_brain.storage.database import Database
from second_brain.storage.vector_store import VectorStore

SYSTEM_PROMPT = """You are a personal communications analyst. You have access to the user's \
messages from WhatsApp, Telegram, and Zoom meeting transcripts.

Your job is to answer questions about these communications accurately and helpfully. \
When answering:
- Reference specific messages, conversations, or meetings when relevant
- Include dates and sender names for context
- If you're not sure about something, say so rather than guessing
- Respect the privacy of the data — provide insights, not gossip

The context below contains relevant messages retrieved from the user's communications database."""

CONTEXT_TEMPLATE = """Here are the relevant messages from your communications:

{context}

---
User question: {question}"""


class QueryEngine:
    def __init__(self, llm_config: LLMConfig, db: Database, vector_store: VectorStore) -> None:
        self._llm_config = llm_config
        self._db = db
        self._vs = vector_store

    def query(
        self,
        question: str,
        source_filter: str | None = None,
        chat_filter: str | None = None,
        n_context: int = 20,
    ) -> AnalysisResult:
        """Ask a question about your communications using RAG."""
        # 1. Retrieve relevant messages via semantic search
        results = self._vs.search(
            query=question,
            n_results=n_context,
            source_filter=source_filter,
            chat_filter=chat_filter,
        )

        # 2. Build context from retrieved messages
        context_parts = []
        source_ids = []
        for r in results:
            meta = r.get("metadata", {})
            line = (
                f"[{meta.get('timestamp', '?')}] "
                f"[{meta.get('source', '?')}] "
                f"{meta.get('chat_name', '?')} — "
                f"{meta.get('sender_name', '?')}: "
                f"{r.get('content', '')}"
            )
            context_parts.append(line)
            source_ids.append(r["id"])

        context = "\n".join(context_parts) if context_parts else "(No relevant messages found.)"
        user_message = CONTEXT_TEMPLATE.format(context=context, question=question)

        # 3. Send to LLM
        answer = self._call_llm(user_message)

        return AnalysisResult(
            query=question,
            answer=answer,
            source_messages=source_ids,
            confidence=min(len(results) / n_context, 1.0),
        )

    def _call_llm(self, user_message: str) -> str:
        if self._llm_config.provider == "anthropic":
            return self._call_anthropic(user_message)
        return self._call_openai(user_message)

    def _call_anthropic(self, user_message: str) -> str:
        client = Anthropic(api_key=self._llm_config.anthropic_api_key)
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
        )
        return response.content[0].text

    def _call_openai(self, user_message: str) -> str:
        client = OpenAI(api_key=self._llm_config.openai_api_key)
        response = client.chat.completions.create(
            model="gpt-4o",
            max_tokens=2048,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        )
        return response.choices[0].message.content or ""
