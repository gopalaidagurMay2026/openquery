# How to Restart OpenQuery Studio (After Ubuntu Reboot or Crash)

OpenQuery Studio runs on three local components:
1. **Backend API (`:8000`)** — FastAPI + Uvicorn (Swagger UI at `http://localhost:8000/docs`), which automatically starts all internal background loops:
   - **6-hour Key Watchdog & `$0` Spend Lock** (`app/services/key_watchdog.py`)
   - **5-minute Background Job & Stall Monitor** (`app/services/job_monitor.py`)
   - **4-hour Local Memory Summarizer** via RTX 5090 Ollama (`app/services/scheduler.py`)
   - **12-hour New Free-Model Discovery Radar** (`app/services/scheduler.py`)
   - **SQLite Memory & Truth Store** (`backend/data/openquery_memory.db` — persists automatically across crashes/reboots)
2. **Frontend Studio UI (`:3000`)** — Next.js production server (`http://localhost:3000/dashboard`)
3. **Local Ollama Service (`:11434`)** — System service serving `qwen2.5:14b` and `qwen2.5:32b` on your RTX 5090

---

## Option 1 — One-Command / One-Click Restart (Recommended)

From any Ubuntu terminal:
```bash
./launch_openquery.sh
```
Or launch **OpenQuery Studio** directly from your Ubuntu Applications menu (`~/.local/share/applications/openquery-studio.desktop`).

To start servers **without opening a browser window**:
```bash
./launch_openquery.sh --no-browser
```

To check whether everything is running:
```bash
./launch_openquery.sh --check
```

---

## Option 2 — Step-by-Step Manual Restart

### 1. Ensure Ollama (`:11434`) is running
```bash
systemctl is-active ollama || sudo systemctl start ollama
curl -s http://localhost:11434/api/tags | head -c 200
```

### 2. Start Backend (`:8000`) with all background watchdogs
```bash
cd ./backend
nohup python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 > /tmp/openquery_backend.log 2>&1 < /dev/null &
```

### 3. Start Frontend (`:3000`)
```bash
cd ./frontend
nohup npm run start -- -p 3000 > /tmp/openquery_frontend.log 2>&1 < /dev/null &
```
*(If you edited frontend code and `.next` wasn't rebuilt yet, run `npm run build` inside `frontend/` first.)*

---

## Verify Health & Probe All Providers

```bash
# Check ports and binaries
./launch_openquery.sh --check

# Check backend health, 5m job monitor, Swagger docs, and UI
curl -s http://localhost:8000/health
curl -s -X POST http://localhost:8000/api/jobs/check
curl -sI http://localhost:3000/dashboard | head -n 3
curl -sI http://localhost:8000/docs | head -n 3

# Probe all providers & refresh live quota numbers
curl -s -X POST http://localhost:8000/api/keys/probe -H "Content-Type: application/json" -d '{}' | head -c 400
```

Then open:
- **Studio UI:** `http://localhost:3000/dashboard`
- **API Docs (Swagger):** `http://localhost:8000/docs`

---

## Everyday Smoke Tests & Usage Quick Reference

Once `:8000` and `:3000` are running, use any interface below:

### 1. Terminal CLI (`oq`)
```bash
# Quick prompt
oq "Give me 3 bash tips for log analysis"

# Pipe logs/files into COMPLEX routing
cat /tmp/openquery_backend.log | tail -n 100 | oq "Summarize errors" --complexity COMPLEX

# Structured JSON output (provider, model, latency, tokens_used, complexity_tier)
oq "Explain REST vs gRPC" --json
```

### 2. Local Python SDK (`OpenQueryClient`)
```python
from openquery import OpenQueryClient

client = OpenQueryClient(base_url="http://localhost:8000", workspace="automation")
print(client.text("Give me 3 bash tips for log analysis"))

res = client.ask("Compare SRAM vs DRAM", complexity="SIMPLE")
print(res["provider"], res["model"], res["latency"], res["tokens_used"])

batch_results = client.batch(["Define CDC", "Define setup slack"], complexity="SIMPLE")
```

### 3. OpenAI-Compatible Endpoint (`http://localhost:8000/v1`)
```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="openquery-local")
resp = client.chat.completions.create(
    model="openquery-auto",  # or "openquery-complex" / "openquery-fast"
    messages=[{"role": "user", "content": "Hello OpenQuery"}],
)
print(resp.model, resp.choices[0].message.content)
```

### 4. Direct REST API (`curl`)
```bash
curl -s -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "Ping OpenQuery router health"}'
```

### 5. Web Studio Tips (`http://localhost:3000/dashboard`)
- Click **`? Usage Guide`** in the top bar anytime for copyable SDK, CLI, and OpenAI examples, or hover any control for inline `<HelpTooltip>` help.
- **Tab 1 (`Ask & Memory`):** Workspace chat + SQLite FTS5 memory lookup.
- **Tab 2 (`Code Agent`):** Bounded workspace file/shell tool loop.
- **Tab 3 (`Scripts & Doc Tools`):** Storage governance, `doc_to_md.py` / `repo_digest.py`, Skill Forge scripts, and the **Automation & SDK Builder** (with 1-click Copy snippets).
- **Tab 4 (`Keys, Quota & New Models`):** `$0.00` Spend Lock watchdog, remaining tokens/quota bars, `GCP ADC` and `Local RTX 5090` status, 12h free model radar, and 5m job stall monitor.

---

## Logs, Database & Clean Stop

- **Backend log:** `/tmp/openquery_backend.log`
- **Frontend log:** `/tmp/openquery_frontend.log`
- **SQLite memory & quota DB:** `./backend/data/openquery_memory.db`
- **API keys config:** `./backend/.env` *(manage keys via `.env` or Tab 4 — never paste real secrets into docs or git)*

To cleanly stop stuck processes after a crash:
```bash
pkill -f "uvicorn app.main:app" || true
pkill -f "next start -p 3000" || true
```

---

## Optional: Run Backend & Frontend via `tmux`

If you want persistent detachable terminals that survive SSH/terminal close:
```bash
tmux new -d -s openquery_api "cd ./backend && python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000"
tmux new -d -s openquery_ui  "cd ./frontend && npm run start -- -p 3000"
```
Attach anytime with `tmux attach -t openquery_api` or `tmux attach -t openquery_ui`.
