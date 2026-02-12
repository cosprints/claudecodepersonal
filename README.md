# Second Brain

Unified communications intelligence — connect your WhatsApp, Telegram, and Zoom into one searchable, queryable knowledge base.

## What it does

- **Imports** messages from WhatsApp (Business Cloud API), Telegram (MTProto via Telethon), and Zoom (meeting transcripts via OAuth)
- **Stores** everything in SQLite (metadata) + ChromaDB (vector embeddings for semantic search)
- **Answers questions** about your communications using Claude or GPT-4o via RAG
- **Analyzes your tone** of voice and communication patterns
- **Extracts ideas**, decisions, and action items from conversations

## Setup

```bash
# 1. Clone and install
pip install -e ".[dev]"

# 2. Configure credentials
cp .env.example .env
# Edit .env with your API keys (see sections below)

# 3. Sync your messages
brain sync

# 4. Start asking questions
brain ask "What did Alice say about the product launch?"
```

## API Setup

### WhatsApp Business Cloud API
1. Create a Meta Business App at https://developers.facebook.com
2. Add the WhatsApp product and generate a permanent access token
3. Set `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` in `.env`

### Telegram
1. Go to https://my.telegram.org and create an application
2. Set `TELEGRAM_BOT_TOKEN` in `.env`
3. Optionally restrict to specific chats with `TELEGRAM_CHAT_IDS`

### Zoom
1. Create a Server-to-Server OAuth app at https://marketplace.zoom.us
2. Add scopes: `recording:read:admin`, `meeting:read:admin`
3. Set `ZOOM_ACCOUNT_ID`, `ZOOM_CLIENT_ID`, `ZOOM_CLIENT_SECRET` in `.env`

### LLM Provider
Set `LLM_PROVIDER` to `anthropic` or `openai`, and provide the corresponding API key.

## CLI Commands

| Command | Description |
|---|---|
| `brain sync` | Import from all configured sources |
| `brain sync whatsapp` | Import from WhatsApp only |
| `brain sync telegram` | Import from Telegram only |
| `brain sync zoom` | Import from Zoom only |
| `brain ask "question"` | Ask about your communications |
| `brain tone` | Analyze your communication style |
| `brain ideas` | Extract ideas, decisions, action items |
| `brain search "keyword"` | Full-text keyword search |
| `brain stats` | Database statistics |
| `brain chats` | List all imported conversations |

### Filtering

Most commands support `--source` and `--chat` filters:

```bash
brain ask "What was decided about pricing?" --source telegram --chat "Product Team"
brain tone --source whatsapp --limit 200
brain ideas --chat "Weekly Standup"
```

## Project Structure

```
src/second_brain/
  cli.py              — CLI entry point (click)
  config.py           — Environment-based configuration
  models.py           — Pydantic data models (Message, Source, etc.)
  storage/
    database.py       — SQLite message storage & search
    vector_store.py   — ChromaDB semantic search index
  importers/
    whatsapp.py       — WhatsApp Business Cloud API
    telegram_imp.py   — Telegram via Telethon
    zoom.py           — Zoom transcripts via OAuth
  analysis/
    query_engine.py   — RAG-based Q&A over messages
    tone.py           — Tone analysis & idea extraction
```

## Running Tests

```bash
pytest
```
