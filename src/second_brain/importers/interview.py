"""Importer for local customer dev interview transcript files.

Reads .md or .txt files from data/raw/interviews/.

Transcript format (markdown with optional YAML-style front-matter):
    # Title
    date: 2026-02-20
    customer: Alice
    role: Head of Growth
    company: Acme Corp
    product_area: Onboarding
    tags: onboarding, activation

    ---

    Interviewer: Tell me about your workflow...
    Alice: Sure, so we currently...

Any line of the form "Speaker: text" is treated as a turn.
Lines that don't match that pattern are attached to the previous speaker
(allows multi-sentence turns).
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from second_brain.importers.base import BaseImporter
from second_brain.models import InterviewMetadata, Message, MessageRole, Source


_FRONT_MATTER_KEYS = {"date", "customer", "role", "company", "product_area", "tags", "title"}
# Matches "Speaker Name: rest of text" — speaker may contain spaces but not ':'
_TURN_RE = re.compile(r"^([^:]{1,50}):\s+(.+)$")


def _parse_file(path: Path) -> tuple[InterviewMetadata, list[tuple[str, str]]]:
    """Return (metadata, [(speaker, text), ...]) from a transcript file."""
    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()

    meta_dict: dict = {"filename": path.name}
    title = ""
    body_lines: list[str] = []
    in_front_matter = False
    past_separator = False

    for line in lines:
        stripped = line.strip()

        # Markdown H1 → title
        if stripped.startswith("# ") and not title:
            title = stripped[2:].strip()
            meta_dict["title"] = title
            in_front_matter = True  # expect key:value lines after H1
            continue

        if in_front_matter and not past_separator:
            if stripped == "---":
                past_separator = True
                continue
            # key: value line
            if ":" in stripped:
                key, _, value = stripped.partition(":")
                key = key.strip().lower().replace(" ", "_")
                value = value.strip()
                if key in _FRONT_MATTER_KEYS:
                    if key == "tags":
                        meta_dict["tags"] = [t.strip() for t in value.split(",") if t.strip()]
                    else:
                        meta_dict[key] = value
                    continue
            # Not a key:value line and not '---' → treat as body
            in_front_matter = False

        body_lines.append(line)

    metadata = InterviewMetadata(**meta_dict)

    # Parse speaker turns
    turns: list[tuple[str, str]] = []
    for line in body_lines:
        line = line.strip()
        if not line:
            continue
        m = _TURN_RE.match(line)
        if m:
            turns.append((m.group(1).strip(), m.group(2).strip()))
        elif turns:
            # Continuation of the previous turn
            speaker, prev_text = turns[-1]
            turns[-1] = (speaker, prev_text + " " + line)

    return metadata, turns


def _turns_to_messages(
    meta: InterviewMetadata,
    turns: list[tuple[str, str]],
    interviewer_aliases: frozenset[str] | None = None,
) -> list[Message]:
    """Convert parsed turns into Message objects."""
    if interviewer_aliases is None:
        interviewer_aliases = frozenset({"interviewer", "moderator", "host", "researcher"})

    # Detect a consistent "self" speaker (the interviewer)
    speakers = [t[0].lower() for t in turns]
    is_interviewer = [s in interviewer_aliases for s in speakers]

    date_str = meta.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        base_dt = datetime.fromisoformat(date_str).replace(tzinfo=timezone.utc)
    except ValueError:
        base_dt = datetime.now(timezone.utc)

    chat_name = meta.title or meta.filename
    messages: list[Message] = []

    for idx, (speaker, text) in enumerate(turns):
        role = MessageRole.SELF if is_interviewer[idx] else MessageRole.OTHER
        # Offset each turn by 1 minute so they sort correctly
        ts = base_dt.replace(minute=base_dt.minute + idx % 60, second=idx % 60)
        msg_id = f"interview-{meta.filename}-{idx}"
        messages.append(
            Message(
                id=msg_id,
                source=Source.INTERVIEW,
                role=role,
                sender_name=speaker,
                chat_name=chat_name,
                content=text,
                timestamp=ts,
                raw_metadata={
                    "customer": meta.customer,
                    "company": meta.company,
                    "role": meta.role,
                    "product_area": meta.product_area,
                    "tags": meta.tags,
                    "turn_index": idx,
                },
            )
        )

    return messages


class InterviewImporter(BaseImporter):
    """Imports transcript files from data/raw/interviews/."""

    def __init__(self, interviews_dir: Path | str | None = None) -> None:
        if interviews_dir is None:
            # Default: look in custdev/transcripts/ at the repo root
            here = Path(__file__).resolve()
            repo_root = here.parents[3]  # src/second_brain/importers/interview.py → repo root
            interviews_dir = repo_root / "custdev" / "transcripts"
        self.interviews_dir = Path(interviews_dir)

    @property
    def source_name(self) -> str:
        return "Interviews"

    def is_configured(self) -> bool:
        return self.interviews_dir.exists()

    async def fetch_messages(self, limit: int | None = None) -> list[Message]:
        """Read all transcript files and return messages."""
        if not self.interviews_dir.exists():
            return []

        files = sorted(
            p
            for p in self.interviews_dir.iterdir()
            if p.suffix in {".md", ".txt"} and not p.name.startswith(".")
        )

        all_messages: list[Message] = []
        for path in files:
            try:
                meta, turns = _parse_file(path)
                msgs = _turns_to_messages(meta, turns)
                all_messages.extend(msgs)
            except Exception as exc:  # noqa: BLE001
                # Surface parse errors without crashing the whole import
                print(f"[interview] skipping {path.name}: {exc}")

        if limit is not None:
            all_messages = all_messages[:limit]

        return all_messages

    def list_interviews(self) -> list[InterviewMetadata]:
        """Return metadata for all transcript files (without parsing turns)."""
        if not self.interviews_dir.exists():
            return []

        result = []
        for path in sorted(self.interviews_dir.iterdir()):
            if path.suffix in {".md", ".txt"} and not path.name.startswith("."):
                try:
                    meta, _ = _parse_file(path)
                    result.append(meta)
                except Exception:  # noqa: BLE001
                    result.append(InterviewMetadata(filename=path.name))
        return result

    async def close(self) -> None:
        pass
