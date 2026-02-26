"""CLI interface for the Second Brain.

Usage:
    brain sync              — Import messages from all configured sources
    brain sync whatsapp     — Import from WhatsApp only
    brain sync telegram     — Import from Telegram only
    brain sync zoom         — Import from Zoom only
    brain ask "question"    — Ask a question about your communications
    brain tone              — Analyze your tone of voice
    brain ideas             — Extract key ideas from conversations
    brain stats             — Show database statistics
    brain chats             — List all imported chats
    brain search "keyword"  — Full-text search across messages

    brain interview list                    — List imported interview transcripts
    brain interview import [FILE]           — Import one or all transcript files
    brain interview summary [--name NAME]   — Structured interview summary
    brain interview pain [--name NAME]      — Extract pain points
    brain interview jtbd [--name NAME]      — Extract Jobs-To-Be-Done
    brain interview quotes [--name NAME]    — Pull key customer quotes
    brain interview synthesize              — Cross-interview pattern analysis
"""

from __future__ import annotations

import asyncio

import click
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from second_brain.config import load_config
from second_brain.models import Source
from second_brain.storage.database import Database
from second_brain.storage.vector_store import VectorStore

console = Console()


def _get_db() -> Database:
    config = load_config()
    return Database(config.storage.database_path)


def _get_vector_store() -> VectorStore:
    config = load_config()
    return VectorStore(config.storage.chroma_path)


@click.group()
@click.version_option(version="0.1.0", prog_name="second-brain")
def main():
    """Your Second Brain — unified communications intelligence."""


# ── Sync ─────────────────────────────────────────────────────────────────


@main.command()
@click.argument("source", required=False, type=click.Choice(["whatsapp", "telegram", "zoom", "interviews"]))
@click.option("--limit", "-l", default=None, type=int, help="Max messages per source")
def sync(source: str | None, limit: int | None):
    """Import messages from communication platforms and interview transcripts."""
    config = load_config()
    db = _get_db()
    vs = _get_vector_store()

    sources_to_sync = []
    if source is None or source == "whatsapp":
        sources_to_sync.append("whatsapp")
    if source is None or source == "telegram":
        sources_to_sync.append("telegram")
    if source is None or source == "zoom":
        sources_to_sync.append("zoom")
    if source is None or source == "interviews":
        sources_to_sync.append("interviews")

    async def _sync():
        total = 0
        for src in sources_to_sync:
            importer = _create_importer(src, config)
            if importer is None:
                continue

            if not importer.is_configured():
                console.print(f"[yellow]⚠ {importer.source_name}: not configured, skipping[/]")
                continue

            console.print(f"[blue]Syncing {importer.source_name}...[/]")
            try:
                messages = await importer.fetch_messages(limit=limit)
                count = db.upsert_messages(messages)
                vs.index_messages(messages)
                db.set_sync_state(src)
                console.print(f"[green]  ✓ {count} messages imported from {importer.source_name}[/]")
                total += count
            except Exception as e:
                console.print(f"[red]  ✗ {importer.source_name} failed: {e}[/]")
            finally:
                await importer.close()

        console.print(f"\n[bold]Total: {total} messages synced[/]")
        console.print(f"Vector store: {vs.count} indexed documents")

    asyncio.run(_sync())
    db.close()


def _create_importer(source: str, config):
    from second_brain.importers import (
        InterviewImporter,
        TelegramImporter,
        WhatsAppImporter,
        ZoomImporter,
    )

    if source == "whatsapp":
        return WhatsAppImporter(config.whatsapp)
    if source == "telegram":
        return TelegramImporter(config.telegram)
    if source == "zoom":
        return ZoomImporter(config.zoom)
    if source == "interviews":
        return InterviewImporter()
    return None


# ── Query ────────────────────────────────────────────────────────────────


@main.command()
@click.argument("question")
@click.option("--source", "-s", type=click.Choice(["whatsapp", "telegram", "zoom", "interview"]), default=None)
@click.option("--chat", "-c", default=None, help="Filter to a specific chat/group name")
@click.option("--context", "-n", default=20, help="Number of context messages to retrieve")
def ask(question: str, source: str | None, chat: str | None, context: int):
    """Ask a question about your communications."""
    from second_brain.analysis.query_engine import QueryEngine

    config = load_config()
    db = _get_db()
    vs = _get_vector_store()
    engine = QueryEngine(config.llm, db, vs)

    with console.status("Thinking..."):
        result = engine.query(
            question=question,
            source_filter=source,
            chat_filter=chat,
            n_context=context,
        )

    console.print(Panel(Markdown(result.answer), title="Answer", border_style="green"))
    console.print(
        f"[dim]Based on {len(result.source_messages)} messages "
        f"(confidence: {result.confidence:.0%})[/]"
    )
    db.close()


# ── Tone Analysis ────────────────────────────────────────────────────────


@main.command()
@click.option("--source", "-s", type=click.Choice(["whatsapp", "telegram", "zoom", "interview"]), default=None)
@click.option("--chat", "-c", default=None, help="Filter to a specific chat/group name")
@click.option("--limit", "-l", default=100, help="Number of messages to analyze")
def tone(source: str | None, chat: str | None, limit: int):
    """Analyze your tone of voice across communications."""
    from second_brain.analysis.tone import ToneAnalyzer

    config = load_config()
    db = _get_db()
    analyzer = ToneAnalyzer(config.llm, db)

    source_enum = Source(source) if source else None
    with console.status("Analyzing your communication style..."):
        result = analyzer.analyze_tone(chat_name=chat, source=source_enum, limit=limit)

    console.print(Panel(Markdown(result.answer), title="Tone Analysis", border_style="cyan"))
    console.print(f"[dim]Analyzed {len(result.source_messages)} of your messages[/]")
    db.close()


# ── Ideas Extraction ─────────────────────────────────────────────────────


@main.command()
@click.option("--source", "-s", type=click.Choice(["whatsapp", "telegram", "zoom", "interview"]), default=None)
@click.option("--chat", "-c", default=None, help="Filter to a specific chat/group name")
@click.option("--limit", "-l", default=200, help="Number of messages to analyze")
def ideas(source: str | None, chat: str | None, limit: int):
    """Extract key ideas, decisions, and action items from conversations."""
    from second_brain.analysis.tone import ToneAnalyzer

    config = load_config()
    db = _get_db()
    analyzer = ToneAnalyzer(config.llm, db)

    source_enum = Source(source) if source else None
    with console.status("Extracting ideas and decisions..."):
        result = analyzer.extract_ideas(chat_name=chat, source=source_enum, limit=limit)

    console.print(Panel(Markdown(result.answer), title="Ideas & Decisions", border_style="magenta"))
    console.print(f"[dim]Analyzed {len(result.source_messages)} messages[/]")
    db.close()


# ── Search ───────────────────────────────────────────────────────────────


@main.command()
@click.argument("keyword")
@click.option("--source", "-s", type=click.Choice(["whatsapp", "telegram", "zoom", "interview"]), default=None)
@click.option("--chat", "-c", default=None, help="Filter to a specific chat name")
@click.option("--sender", default=None, help="Filter by sender name")
@click.option("--limit", "-l", default=50, help="Max results")
def search(keyword: str, source: str | None, chat: str | None, sender: str | None, limit: int):
    """Search messages by keyword."""
    db = _get_db()
    source_enum = Source(source) if source else None

    messages = db.search_messages(
        source=source_enum, chat_name=chat, sender=sender, keyword=keyword, limit=limit
    )

    if not messages:
        console.print("[yellow]No messages found.[/]")
        db.close()
        return

    table = Table(title=f"Search: '{keyword}' ({len(messages)} results)")
    table.add_column("Date", style="dim", width=16)
    table.add_column("Source", width=10)
    table.add_column("Chat", width=20)
    table.add_column("Sender", width=15)
    table.add_column("Message", overflow="fold")

    for msg in messages:
        table.add_row(
            msg.display_timestamp,
            msg.source.value,
            msg.chat_name[:20],
            msg.sender_name[:15],
            msg.content[:120],
        )

    console.print(table)
    db.close()


# ── Stats & Info ─────────────────────────────────────────────────────────


@main.command()
def stats():
    """Show database statistics."""
    db = _get_db()
    vs = _get_vector_store()
    s = db.get_stats()

    console.print(Panel.fit(
        f"[bold]Total messages:[/] {s['total_messages']}\n"
        + "\n".join(f"  {src}: {cnt}" for src, cnt in s.get("by_source", {}).items())
        + f"\n[bold]Vector index:[/] {vs.count} documents",
        title="Second Brain Stats",
    ))
    db.close()


@main.command()
def chats():
    """List all imported chats and conversations."""
    db = _get_db()
    chat_list = db.get_chats()

    if not chat_list:
        console.print("[yellow]No chats imported yet. Run `brain sync` first.[/]")
        db.close()
        return

    table = Table(title="Imported Chats")
    table.add_column("Chat", style="bold")
    table.add_column("Source", width=10)
    table.add_column("Messages", justify="right")
    table.add_column("First Message", width=16)
    table.add_column("Last Message", width=16)

    for c in chat_list:
        table.add_row(
            c["chat_name"],
            c["source"],
            str(c["msg_count"]),
            c["first_msg"][:16],
            c["last_msg"][:16],
        )

    console.print(table)
    db.close()


# ── Interviews ───────────────────────────────────────────────────────────────


@main.group()
def interview():
    """Manage and analyze customer dev interview transcripts."""


@interview.command("list")
def interview_list():
    """List all transcript files in data/raw/interviews/."""
    from second_brain.importers.interview import InterviewImporter

    importer = InterviewImporter()
    interviews = importer.list_interviews()

    if not interviews:
        console.print(
            "[yellow]No transcripts found.[/] "
            "Drop .md or .txt files into [bold]data/raw/interviews/[/]"
        )
        return

    table = Table(title=f"Interviews ({len(interviews)})")
    table.add_column("File", style="bold")
    table.add_column("Customer")
    table.add_column("Company")
    table.add_column("Role")
    table.add_column("Date", width=12)
    table.add_column("Tags")

    for m in interviews:
        table.add_row(
            m.filename,
            m.customer,
            m.company,
            m.role,
            m.date,
            ", ".join(m.tags) if m.tags else "",
        )

    console.print(table)


@interview.command("import")
@click.argument("file", required=False, type=click.Path(exists=False))
def interview_import(file: str | None):
    """Import transcript(s) into the searchable database.

    FILE — path to a single .md/.txt file.  Omit to import all files in
    data/raw/interviews/.
    """
    import asyncio
    from pathlib import Path

    from second_brain.importers.interview import InterviewImporter

    db = _get_db()
    vs = _get_vector_store()

    if file:
        p = Path(file)
        if not p.exists():
            console.print(f"[red]File not found: {file}[/]")
            return
        importer = InterviewImporter(interviews_dir=p.parent)
    else:
        importer = InterviewImporter()

    async def _import():
        messages = await importer.fetch_messages()
        if file:
            # Filter to just the requested file
            stem = Path(file).name
            messages = [m for m in messages if stem in m.id]
        count = db.upsert_messages(messages)
        vs.index_messages(messages)
        console.print(f"[green]✓ {count} turns imported from {len(set(m.chat_name for m in messages))} interview(s)[/]")

    asyncio.run(_import())
    db.close()


@interview.command("summary")
@click.option("--name", "-n", default=None, help="Interview name (chat name) to summarize. Omit for all.")
def interview_summary(name: str | None):
    """Produce a structured summary of an interview."""
    from second_brain.analysis.interview import InterviewAnalyzer

    config = load_config()
    db = _get_db()
    analyzer = InterviewAnalyzer(config.llm, db)

    with console.status("Summarizing..."):
        result = analyzer.summarize(chat_name=name)

    console.print(Panel(Markdown(result.answer), title=result.query, border_style="blue"))
    db.close()


@interview.command("pain")
@click.option("--name", "-n", default=None, help="Interview name to analyze. Omit for all.")
def interview_pain(name: str | None):
    """Extract pain points from an interview."""
    from second_brain.analysis.interview import InterviewAnalyzer

    config = load_config()
    db = _get_db()
    analyzer = InterviewAnalyzer(config.llm, db)

    with console.status("Extracting pain points..."):
        result = analyzer.extract_pain_points(chat_name=name)

    console.print(Panel(Markdown(result.answer), title=result.query, border_style="red"))
    db.close()


@interview.command("jtbd")
@click.option("--name", "-n", default=None, help="Interview name to analyze. Omit for all.")
def interview_jtbd(name: str | None):
    """Extract Jobs-To-Be-Done from an interview."""
    from second_brain.analysis.interview import InterviewAnalyzer

    config = load_config()
    db = _get_db()
    analyzer = InterviewAnalyzer(config.llm, db)

    with console.status("Extracting jobs-to-be-done..."):
        result = analyzer.extract_jtbd(chat_name=name)

    console.print(Panel(Markdown(result.answer), title=result.query, border_style="yellow"))
    db.close()


@interview.command("quotes")
@click.option("--name", "-n", default=None, help="Interview name to analyze. Omit for all.")
def interview_quotes(name: str | None):
    """Pull the most valuable customer quotes from an interview."""
    from second_brain.analysis.interview import InterviewAnalyzer

    config = load_config()
    db = _get_db()
    analyzer = InterviewAnalyzer(config.llm, db)

    with console.status("Extracting key quotes..."):
        result = analyzer.extract_quotes(chat_name=name)

    console.print(Panel(Markdown(result.answer), title=result.query, border_style="cyan"))
    db.close()


@interview.command("synthesize")
def interview_synthesize():
    """Find patterns and themes across ALL imported interviews."""
    from second_brain.analysis.interview import InterviewAnalyzer

    config = load_config()
    db = _get_db()
    analyzer = InterviewAnalyzer(config.llm, db)

    with console.status("Synthesizing across interviews..."):
        result = analyzer.synthesize()

    console.print(Panel(Markdown(result.answer), title="Cross-Interview Synthesis", border_style="magenta"))
    console.print(f"[dim]Based on {len(result.source_messages)} turns[/]")
    db.close()


if __name__ == "__main__":
    main()
