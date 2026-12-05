# OpenQuery Studio

**Zero-Spend-Lock (`$0.00`) Local AI Router, OpenAI-Compatible Proxy & Workstation CLI**

OpenQuery unifies free-tier cloud LLM providers (Groq, Google AI Studio, NVIDIA NIM, OpenRouter, Mistral, Hugging Face, Cerebras) and local Ollama models behind a single **Web Studio (`:3000`)**, an **OpenAI-compatible `/v1` API (`:8000`)**, and an **interactive terminal CLI (`oq`)**—with automatic failover, SQLite FTS5 memory, and a strict **$0.00 spend lock** so you never incur surprise API bills.

---

## Prerequisites

Before cloning and launching OpenQuery Studio, ensure the following tools are installed on your system:

| Requirement | Minimum Version | Required For | Install Command / Link |
| :--- | :--- | :--- | :--- |
| **Git** | Any recent | Cloning the repository | [git-scm.com](https://git-scm.com) / `winget install Git.Git` |
| **Python** | **3.10+** (with `pip` & `venv`) | FastAPI backend, `oq` CLI, Python SDK | [python.org](https://python.org) / `winget install Python.Python.3.12` |
| **Node.js** | **18+** (with `npm`) | Next.js Web Studio (`:3000`) | [nodejs.org](https://nodejs.org) / `winget install OpenJS.NodeJS.LTS` |
| **Ollama** *(Optional)* | Latest | Offline / local GPU or CPU inference | [ollama.com](https://ollama.com) |
| **Docker** *(Optional)* | Docker Desktop / Engine | Containerized deployment (Option 2) | [docker.com](https://docker.com) |

> **Linux (Ubuntu / Debian) Tip:** Ensure `python3-venv` is installed (`sudo apt update && sudo apt install -y python3-venv python3-pip nodejs npm git`) so `start.py` can create `.venv` automatically.


## Quick Start (Windows, macOS & Linux)

### Option 1: One-Command Launcher (No WSL or Docker Required)
Requires **Python 3.10+** and **Node.js 18+**:

```bash
git clone https://github.com/gopalaidagurMay2026/openquery.git
cd openquery
python start.py
```

`start.py` automatically creates `.venv`, installs dependencies, checks if local Ollama is running (optional), starts the FastAPI backend (`http://localhost:8000`) and Next.js Web Studio (`http://localhost:3000/dashboard`), and opens your browser.

### Option 2: Docker Compose
```bash
cp .env.example .env
docker compose up -d
```

### Option 3: CLI & Python SDK Only
```bash
pip install -e .
oq
```

---

## Bring Your Own Free Keys (`$0.00` Spend Lock)

Copy `.env.example` to `backend/.env` (or configure keys directly inside **Tab 4: Keys, Quota & New Models** in the Web Studio). All providers below offer free tiers with no credit card required:

| Provider | Environment Variable | Free Key Portal |
| :--- | :--- | :--- |
| **Groq** | `GROQ_API_KEY` | [https://groq.com](https://groq.com) |
| **Google AI Studio** | `GEMINI_API_KEY` | [https://google.com](https://google.com) |
| **NVIDIA NIM** | `NVIDIA_API_KEY` | [https://nvidia.com](https://nvidia.com) |
| **OpenRouter (`:free`)** | `OPENROUTER_API_KEY` | [openrouter.ai](https://openrouter.ai) |
| **Mistral** | `MISTRAL_API_KEY` | [console.mistral.ai](https://mistral.ai) |
| **Hugging Face** | `HUGGINGFACE_API_KEY` | [huggingface.co/settings/tokens](https://huggingface.co) |
| **Local Ollama** | `OLLAMA_BASE_URL` | Optional local inference (`http://localhost:11434`) |

---

## Interactive CLI (`oq`) Shortcuts & Slash Commands

Launch the interactive workstation REPL with `oq` (or run one-shot queries with `oq "explain this diff"`):

* **`Shift+Tab` / `Tab`** — Cycle execution modes: `[AUTO]` → `[AGENT]` → `[PLAN]` → `[CHAT]`
* **`@path/to/file`** — Fuzzy-autocomplete and attach workspace files inline
* **`!<command>`** — Execute local shell commands directly (`!git status`, `!pytest`)
* **`/sessions` & `/resume`** — Persist and resume cross-mode SQLite sessions
* **`/undo`** — Revert file edits from the last `[AGENT]` turn
* **`/usage`** — View session token savings and live free-tier quotas (`$0.00`)
* **`/doctor`** — Probe backend health, active providers, and local dev tools

---

## Drop-In OpenAI Proxy (`/v1`)

Point any OpenAI-compatible tool (Continue, Cline, OpenCode, LangChain, Python `openai` SDK) to OpenQuery:

```bash
export OPENAI_BASE_URL=http://localhost:8000/v1
export OPENAI_API_KEY=openquery-local
```

---

## License

MIT License — see [LICENSE](LICENSE) for details.
