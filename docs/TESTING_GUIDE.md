# AI Query Router — Testing Guide

> **Date:** July 12, 2026
> **Status:** Active

---

## Quick Start (3 Steps)

### Step 1: Start the Backend

```bash
cd ./backend
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

You should see:
```
INFO:     Started server process [xxxx]
INFO:     Database not available: ... Running without persistence.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000
```

### Step 2: Open the Test Console

Open this file in your browser:
```
./test_console.html
```

The console auto-connects to `http://localhost:8000`.

### Step 3: Start Typing Queries

Type any query and press Enter or click Send.

---

## What You'll See

### Without API Key (Demo Mode)
- Provider is selected by the routing engine
- Response shows a helpful message explaining how to add the key
- Quality scores, latency, and cost are still calculated

### With API Key (Live Mode)
- Real AI responses from the selected provider
- Full quality evaluation
- Actual latency and token counts

---

## Environment Setup

### API Keys

The `.env` file is at `backend/.env`. Add keys as needed:

```bash
# Free tier (no credit card)
GROQ_API_KEY=gsk_xxxxx           # https://console.groq.com
GOOGLE_AI_API_KEY=xxxxx          # https://aistudio.google.com
MISTRAL_API_KEY=xxxxx            # https://console.mistral.ai
CEREBRAS_API_KEY=xxxxx           # https://cloud.cerebras.ai

# Trial credits
OPENAI_API_KEY=sk-xxxxx          # https://platform.openai.com
ANTHROPIC_API_KEY=sk-ant-xxxxx   # https://console.anthropic.com
DEEPSEEK_API_KEY=xxxxx           # https://platform.deepseek.com
```

### Minimum for Testing
At minimum, add a **Groq API key** — it's free, no credit card, and gives you real AI responses.

---

## Test Console Features

### Sidebar
- **Configuration** — Backend URL (default: `http://localhost:8000`)
- **Test Connection** — Checks if backend is reachable
- **Stats** — Total queries, total cost, avg latency, avg quality
- **Recent Queries** — Last 5 queries with provider and cost
- **Providers (19)** — All providers with tier labels (FREE/TRIAL/AGG/LOCAL)

### Chat Area
- **Query responses** — Shows provider, model, cost, latency, tokens, quality score
- **Feedback buttons** — Thumbs up/down (stored when backend has database)

---

## Routing Behavior

The classifier routes queries based on:

| Query Type | Example | Typical Route |
|------------|---------|---------------|
| **Coding** | "Write a Python function..." | Groq (fast inference) |
| **Writing** | "Write an essay about..." | Groq (balanced) |
| **Analysis** | "Compare React and Vue.js..." | Groq (quality) |
| **Creative** | "Design a logo for..." | Groq (fast) |
| **Chat** | "Hello, how are you?" | Groq (fastest) |

All routes currently go to Groq because it scores highest across all criteria (free, fast, high quality). With more API keys configured, the selector will distribute across providers.

---

## Stopping the Backend

Press **Ctrl+C** in the terminal running the backend.

---

## Troubleshooting

### "Address already in use" error
```bash
pkill -f "uvicorn app.main"
```
Then restart.

### "Failed to fetch" in test console
1. Make sure backend is running on port 8000
2. Check the backend terminal for errors
3. Click "Test Connection" in the sidebar

### "Provider error: Illegal header value"
The API key is empty or invalid. Check `backend/.env`.

### Quality scores seem low
Short responses get lower quality scores because the heuristic engine has less text to evaluate. Longer, more detailed responses score higher.

---

## File Locations

| File | Purpose |
|------|---------|
| `backend/app/main.py` | FastAPI application entry point |
| `backend/app/api/query.py` | Query processing pipeline |
| `backend/app/services/providers.py` | 19 AI provider implementations |
| `backend/app/services/query_classifier.py` | Rule-based query classification |
| `backend/app/services/provider_selector.py` | Provider selection/scoring |
| `backend/app/services/quality_engine.py` | Response quality evaluation |
| `backend/app/core/config.py` | Application settings |
| `backend/.env` | API keys and configuration |
| `test_console.html` | Standalone testing UI |
| `docs/DEVELOPMENT_PROGRESS.md` | Development status and next steps |

---

*Guide version 1.0 — July 12, 2026*
