# Second Brain — Data Workspace

Unified workspace for communications intelligence and customer research.

## Workspace Structure

```
.
├── custdev/                        # Customer development research
│   ├── transcripts/                #   Interview transcripts (.md/.txt)
│   │   └── example_interview.md    #   Example — Sarah K. onboarding interview
│   ├── templates/                  #   Interview scripts and guides
│   │   ├── interview_template.md   #   Blank template for new interviews
│   │   └── interview_guide.md      #   Question framework and tips
│   └── outcomes/                   #   Analysis results and insights
│
├── data/                           # App data (auto-generated, gitignored)
│   ├── raw/                        #   Raw imported messages
│   ├── processed/                  #   Processed data
│   └── db/                         #   SQLite + ChromaDB storage
│
├── src/second_brain/               # Python app — CLI tools and analysis engine
│   ├── cli.py                      #   CLI entry point (brain command)
│   ├── config.py                   #   Environment-based configuration
│   ├── models.py                   #   Data models (Message, Source, etc.)
│   ├── importers/                  #   Data importers
│   │   ├── whatsapp.py             #     WhatsApp Business Cloud API
│   │   ├── telegram_imp.py         #     Telegram via Telethon
│   │   ├── zoom.py                 #     Zoom meeting transcripts
│   │   └── interview.py            #     Local interview transcript files
│   ├── analysis/                   #   AI-powered analysis
│   │   ├── query_engine.py         #     RAG-based Q&A
│   │   ├── tone.py                 #     Tone analysis & idea extraction
│   │   └── interview.py            #     Interview analysis (pain, JTBD, quotes)
│   └── storage/                    #   Storage backends
│       ├── database.py             #     SQLite message storage & search
│       └── vector_store.py         #     ChromaDB semantic search index
│
└── tests/                          # Test suite
```

## Quick Start

### Adding an interview

1. Copy `custdev/templates/interview_template.md`
2. Fill in the front-matter (customer, date, company, tags)
3. Paste the transcript with `Speaker: text` format
4. Save it in `custdev/transcripts/`

### Analyzing interviews (CLI)

```bash
# Import all transcripts into the searchable database
brain interview import

# Or import a single file
brain interview import custdev/transcripts/my_interview.md

# Run analyses
brain interview summary --name "Interview Title"
brain interview pain --name "Interview Title"     # Pain points
brain interview jtbd --name "Interview Title"     # Jobs-To-Be-Done
brain interview quotes --name "Interview Title"   # Key customer quotes
brain interview synthesize                         # Cross-interview patterns
```

### Communications (WhatsApp, Telegram, Zoom)

```bash
brain sync                 # Import from all sources
brain ask "question"       # Ask about your data
brain search "keyword"     # Full-text search
brain tone                 # Analyze communication style
brain ideas                # Extract ideas and action items
```

## Setup

```bash
pip install -e ".[dev]"
cp .env.example .env       # Add your API keys
```

See `.env.example` for configuration details (WhatsApp, Telegram, Zoom, LLM provider).
