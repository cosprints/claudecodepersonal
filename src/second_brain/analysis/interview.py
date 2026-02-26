"""Customer dev interview analysis — pain points, JTBD, key quotes, and cross-interview patterns."""

from __future__ import annotations

from anthropic import Anthropic
from openai import OpenAI

from second_brain.config import LLMConfig
from second_brain.models import AnalysisResult, Source
from second_brain.storage.database import Database

# ── Prompts ───────────────────────────────────────────────────────────────────

PAIN_POINTS_PROMPT = """You are a product researcher expert in customer development (custdev).
You will receive a transcript of a customer interview and extract pain points.

For each pain point produce:
- **Pain** — a one-sentence description of the problem/frustration
- **Evidence** — a direct quote that reveals it
- **Severity** — High / Medium / Low (based on emotional intensity and frequency of mention)
- **Workaround** — what the customer currently does to cope (if mentioned)

Group related pains together. End with a 2-3 sentence summary of the most critical theme."""

JTBD_PROMPT = """You are a Jobs-To-Be-Done (JTBD) framework expert.
Analyze this customer interview transcript and extract the underlying jobs the customer is hiring
a product to do.

For each job:
- **Job statement** — "When [situation], I want to [motivation], so I can [outcome]"
- **Functional dimension** — the practical task
- **Emotional dimension** — how they want to feel
- **Social dimension** — how they want to be perceived (if mentioned)
- **Supporting quote** — exact words from the transcript

List jobs from most to least central to the conversation."""

QUOTES_PROMPT = """You are a UX researcher extracting key quotes for a product team.
From this customer interview, pull out the most valuable quotes — the ones that reveal:
- Surprising insights or unexpected mental models
- Strong emotions (frustration, delight, fear, confusion)
- Concrete workflows or habits worth preserving
- Explicit wish-list statements ("I wish…", "What I really need is…")

For each quote:
- **Quote** — exact words (preserve the speaker's voice)
- **Speaker** — who said it
- **Why it matters** — 1 sentence explaining the insight

Aim for 5–10 high-signal quotes, not every interesting sentence."""

SUMMARY_PROMPT = """You are a product manager summarizing a customer development interview.
Produce a concise, structured summary:

## TL;DR
One paragraph — who is this customer, what do they struggle with, what do they want?

## Context
- Role, company size, industry (if mentioned)
- Current workflow / stack they described

## Key Insights
Bullet list of 4-6 most important learnings

## Risks & Red Flags
Anything that suggests this person might NOT be a good target customer, or that their
problem is already solved, or that they have unusual constraints.

## Next Steps
What follow-up questions would you ask in the next interview?"""

CROSS_INTERVIEW_PROMPT = """You are a product researcher synthesizing multiple customer interviews.
Identify patterns across all the interviews provided.

## Common Pain Points
Pains that appeared in 2 or more interviews (note frequency)

## Divergent Views
Cases where customers had notably different or opposing perspectives

## Strongest Signal
The 3 most consistent, high-confidence insights across the dataset

## Gaps
Important topics that came up in some interviews but weren't covered in others

## Recommended Next Steps
What to explore in the next round of interviews"""


# ── Analyzer class ────────────────────────────────────────────────────────────


class InterviewAnalyzer:
    """Analyze one or more customer dev interview transcripts."""

    def __init__(self, llm_config: LLMConfig, db: Database) -> None:
        self._llm_config = llm_config
        self._db = db

    # ── Per-interview analyses ────────────────────────────────────────────────

    def extract_pain_points(
        self,
        chat_name: str | None = None,
        limit: int = 500,
    ) -> AnalysisResult:
        """Extract pain points from one interview (or all if chat_name is None)."""
        messages = self._db.search_messages(
            source=Source.INTERVIEW, chat_name=chat_name, limit=limit
        )
        if not messages:
            return self._empty("Pain point extraction", chat_name)

        transcript = self._format_transcript(messages)
        answer = self._call_llm(PAIN_POINTS_PROMPT, transcript)
        return AnalysisResult(
            query=f"Pain points — {chat_name or 'all interviews'}",
            answer=answer,
            source_messages=[m.id for m in messages],
            confidence=1.0,
        )

    def extract_jtbd(
        self,
        chat_name: str | None = None,
        limit: int = 500,
    ) -> AnalysisResult:
        """Extract Jobs-To-Be-Done from an interview."""
        messages = self._db.search_messages(
            source=Source.INTERVIEW, chat_name=chat_name, limit=limit
        )
        if not messages:
            return self._empty("JTBD extraction", chat_name)

        transcript = self._format_transcript(messages)
        answer = self._call_llm(JTBD_PROMPT, transcript)
        return AnalysisResult(
            query=f"JTBD — {chat_name or 'all interviews'}",
            answer=answer,
            source_messages=[m.id for m in messages],
            confidence=1.0,
        )

    def extract_quotes(
        self,
        chat_name: str | None = None,
        limit: int = 500,
    ) -> AnalysisResult:
        """Pull out the most valuable customer quotes."""
        messages = self._db.search_messages(
            source=Source.INTERVIEW, chat_name=chat_name, limit=limit
        )
        if not messages:
            return self._empty("Key quotes extraction", chat_name)

        transcript = self._format_transcript(messages)
        answer = self._call_llm(QUOTES_PROMPT, transcript)
        return AnalysisResult(
            query=f"Key quotes — {chat_name or 'all interviews'}",
            answer=answer,
            source_messages=[m.id for m in messages],
            confidence=1.0,
        )

    def summarize(
        self,
        chat_name: str | None = None,
        limit: int = 500,
    ) -> AnalysisResult:
        """Produce a structured summary of an interview."""
        messages = self._db.search_messages(
            source=Source.INTERVIEW, chat_name=chat_name, limit=limit
        )
        if not messages:
            return self._empty("Interview summary", chat_name)

        transcript = self._format_transcript(messages)
        answer = self._call_llm(SUMMARY_PROMPT, transcript)
        return AnalysisResult(
            query=f"Summary — {chat_name or 'all interviews'}",
            answer=answer,
            source_messages=[m.id for m in messages],
            confidence=1.0,
        )

    # ── Cross-interview synthesis ─────────────────────────────────────────────

    def synthesize(self, limit_per_interview: int = 300) -> AnalysisResult:
        """Find patterns across ALL imported interviews."""
        all_messages = self._db.search_messages(source=Source.INTERVIEW, limit=9999)
        if not all_messages:
            return self._empty("Cross-interview synthesis", None)

        # Group by chat_name (one entry per interview)
        grouped: dict[str, list] = {}
        for m in all_messages:
            grouped.setdefault(m.chat_name, []).append(m)

        if len(grouped) < 2:
            return AnalysisResult(
                query="Cross-interview synthesis",
                answer="Need at least 2 imported interviews to synthesize. "
                       "Add more transcripts to data/raw/interviews/ and run `brain interview import`.",
                source_messages=[m.id for m in all_messages],
            )

        # Build multi-interview context
        parts = []
        source_ids = []
        for chat, msgs in grouped.items():
            msgs_subset = msgs[:limit_per_interview]
            source_ids.extend(m.id for m in msgs_subset)
            parts.append(f"=== Interview: {chat} ===\n" + self._format_transcript(msgs_subset))

        combined = "\n\n".join(parts)
        answer = self._call_llm(CROSS_INTERVIEW_PROMPT, combined)
        return AnalysisResult(
            query="Cross-interview synthesis",
            answer=answer,
            source_messages=source_ids,
            confidence=min(len(grouped) / 5, 1.0),
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _format_transcript(messages: list) -> str:
        return "\n".join(f"{m.sender_name}: {m.content}" for m in messages)

    @staticmethod
    def _empty(query: str, chat_name: str | None) -> AnalysisResult:
        scope = f"'{chat_name}'" if chat_name else "any interview"
        return AnalysisResult(
            query=query,
            answer=f"No interview messages found for {scope}. "
                   "Import transcripts with `brain interview import <file>`.",
            source_messages=[],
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
